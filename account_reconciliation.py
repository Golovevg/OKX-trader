"""Compare collected account evidence against the local order and fill ledgers."""
from decimal import Decimal as D
from account_snapshot import collect,decimal
from order_lifecycle import ACTIVE
import sqlite3

def reconcile_account(client,orders,fills,*,session=None):
    cursor=session.cursor() if session is not None else None
    snap=collect(client);issues=list(snap["issues"]);data=snap["data"]
    config=data.get("config")
    if not config or len(config)!=1 or config[0].get("uid")!=fills.account:
        issues.append("account_identity_unconfirmed")
    else:
        if data.get("fills") is not None:
            try:fills.merge(data["fills"])
            except (ValueError,KeyError,TypeError,ArithmeticError,OSError,sqlite3.Error):issues.append("fill_ledger_conflict")
    states=orders.states()
    known={s["ord_id"]:s for s in states if s["ord_id"]}
    intents={e["id"]:e["payload"] for e in orders.entries()}
    sums={};position_deltas={};fees_by_currency={}
    for f in fills.entries():
        oid=f["ordId"]
        if oid not in known:issues.append("unattributed_fill")
        else:
            intent=intents.get(known[oid]["id"],{})
            if f["instId"]!=intent.get("instId") or f["side"]!=intent.get("side"):issues.append("fill_identity_mismatch")
        qty=decimal(f["fillSz"])
        sums[oid]=sums.get(oid,D(0))+qty
        name=f["instId"]
        position_deltas[name]=position_deltas.get(name,D(0))+(qty if f["side"]=="buy" else -qty)
        currency=f["feeCcy"]
        fees_by_currency[currency]=fees_by_currency.get(currency,D(0))+decimal(f["fee"])
    for oid,s in known.items():
        if sums.get(oid,D(0))!=decimal(s["filled"]):issues.append("fill_quantity_mismatch")
    if data.get("pending") is not None:
        pending={p["ordId"] for p in data["pending"]}
        for row in data["pending"]:
            state=known.get(row["ordId"])
            if state is None:continue
            intent=intents.get(state["id"],{})
            try:
                if row["instId"]!=intent["instId"] or row["side"]!=intent["side"] or decimal(row["sz"])!=decimal(intent["sz"]) or decimal(row["accFillSz"])!=decimal(state["filled"]):issues.append("pending_order_detail_mismatch")
            except (ValueError,TypeError,KeyError,ArithmeticError):issues.append("pending_order_fields_incomplete")
        if pending!=set(s["ord_id"] for s in states if s["state"] in ACTIVE):issues.append("pending_order_mismatch")
    if any(s["state"] in ("unknown","acknowledged") for s in states):issues.append("unresolved_order")
    stream_evidence=None
    if session is not None:
        try:
            events=session.evidence_since(cursor)
            stream_evidence={"event_count":len(events),"channels":sorted({e[1] for e in events})}
            # A quiet collection interval is necessary for this conservative
            # read-only observation, never sufficient for reconciliation.
            if events:issues.append("stream_changed_during_collection")
        except (ValueError,TypeError,AttributeError):issues.append("stream_evidence_incomplete")
    # Account-wide cash/position reconstruction, historic coverage, protection
    # attribution and WS synchronization are independent mandatory gates.
    issues.extend(("historical_coverage_unverified","position_cash_reconstruction_pending","stream_snapshot_alignment_pending"))
    return {"issues":sorted(set(issues)),"collection_complete":snap["collection_complete"],"debts":snap["debts"],"position_count":None if data.get("positions") is None else len(data["positions"]),"fill_count":len(fills.entries()),"stream_evidence":stream_evidence,"observed_fill_deltas":{k:str(v) for k,v in position_deltas.items()},"observed_fees_by_currency":{k:str(v) for k,v in fees_by_currency.items()},"reconciled":False,"trading_enabled":False}
