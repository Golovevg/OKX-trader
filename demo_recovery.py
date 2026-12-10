"""Read-only startup/recovery coordinator. Never automatically resumes."""
from order_reconciliation import reconcile

def recover(supervisor,client,session,protections=(),policy=None):
    supervisor.latch("recovery_started")
    try:
        report=reconcile(supervisor.ledger,client)
        return supervisor.inspect(session.status(),report,protections,policy)
    except Exception as exc:
        supervisor.latch("recovery_failed:"+type(exc).__name__)
        return {"state":"blocked","reasons":["recovery_failed"],"demo_enabled":False,"live_enabled":False}
