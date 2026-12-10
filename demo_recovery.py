"""Read-only startup/recovery coordinator. Never automatically resumes."""
from order_reconciliation import reconcile
from account_reconciliation import reconcile_account

def recover(supervisor,client,session,protections=(),policy=None,*,fills=None):
    supervisor.latch("recovery_started")
    try:
        report=reconcile(supervisor.ledger,client)
        if fills is not None:
            account=reconcile_account(client,supervisor.ledger,fills,session=session)
            report={**report,"account":account,"reconciled":False,"issues":report.get("issues",[])+[{"reason":x} for x in account["issues"]]}
        return supervisor.inspect(session.status(),report,protections,policy)
    except Exception as exc:
        supervisor.latch("recovery_failed:"+type(exc).__name__)
        return {"state":"blocked","reasons":["recovery_failed"],"demo_enabled":False,"live_enabled":False}
