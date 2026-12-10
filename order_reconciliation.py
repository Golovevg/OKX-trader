"""Read-only REST reconciliation. No automatic resend, release or trading authorization."""
from order_lifecycle import TERMINAL,ACTIVE
from account_snapshot import pages

def reconcile(ledger,client):
    entries={r["id"]:r for r in ledger.entries()}
    issues=[];observed=[]
    for s in ledger.states():
        r=entries[s["id"]]
        try:
            rows=client.request("/api/v5/trade/order",{"instId":r["payload"]["instId"],"clOrdId":r["client_id"]})
            if len(rows)!=1:raise ValueError("Order lookup ambiguous")
            ledger.observe(s["id"],rows[0]);observed.append(s["id"])
        except (ValueError,KeyError,TypeError,ArithmeticError,OSError,RuntimeError) as exc:
            issues.append({"id":s["id"],"reason":type(exc).__name__})
    # Enumerate bounded pages; absence still cannot prove cancellation.
    try:
        pending=pages(client,"/api/v5/trade/orders-pending","ordId")
        known={r["client_id"] for r in entries.values()}
        for p in pending:
            if p.get("clOrdId") not in known:issues.append({"reason":"unrecognized_pending_order"})

        positions=client.request("/api/v5/account/positions")
    except (ValueError,KeyError,TypeError,ArithmeticError,OSError,RuntimeError):
        issues.append({"reason":"account_snapshot_unavailable"});positions=None
    unresolved=[r["id"] for r in ledger.states() if r["state"] not in TERMINAL]
    # Even terminal observations do not prove complete fills, balances or protection.
    return {"observed":observed,"issues":issues,"unresolved":unresolved,"positions_observed":positions is not None,"reconciled":False,"trading_enabled":False}
