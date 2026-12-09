"""Offline single-process coordinator. No exchange access or automatic resume."""
from pathlib import Path
from threading import RLock
from execution_sim import ExecutionSimulator, Order
from risk_engine import RiskEngine, Decision
from recovery import save, restore

class Runtime:
    def __init__(self, path, store):
        self.path = Path(path)
        self.store = store
        self.lock = RLock()
        self.risk = RiskEngine()
        self.sim = ExecutionSimulator()
        self.recovered = self.path.exists() or self.path.with_name(self.path.name+'.bak').exists()
        if self.recovered:
            self.sim, _ = restore(self.path)
            self.risk.halted = True
        else:
            save(self.path, self.sim)

    def halt(self):
        with self.lock:
            self.risk.halted = True
            self.sim.halt()
            save(self.path, self.sim)

    def ready(self):
        if self.risk.halted or self.sim.halted:
            return False
        try:
            s = self.store.status()
            return s['mode'] == 'research' and s['paused'] is False
        except Exception:
            self.halt()
            raise

    def submit(self, snapshot, request, now_ms):
        with self.lock:
            if not self.ready():
                return Decision(False, 'paused_or_halted')
            # Until position accounting exists, never admit another order after a fill.
            if self.sim.fills:
                return Decision(False, 'position_accounting_required')
            if request.fee != self.sim.fee:
                return Decision(False, 'fee_mismatch')
            decision = self.risk.reserve(snapshot, request, now_ms)
            if not decision.accepted:
                if self.risk.halted: self.halt()
                return decision
            try:
                self.sim.submit(Order(request.id, request.instrument, request.side,
                                      decision.lots * request.base_per_lot, now_ms,
                                      request.price * (1 + request.side * request.slippage)))
                save(self.path, self.sim)
            except Exception:
                self.halt()
                raise
            return decision

    def tick(self, instrument, timestamp_ms, bid, ask, available):
        with self.lock:
            if not self.ready():
                self.halt()
                return []
            try:
                fills = self.sim.tick(instrument, timestamp_ms, bid, ask, available)
                if fills:
                    # No position ledger or stop executor yet: stop all further execution.
                    self.risk.halted = True
                    self.sim.halt()
                save(self.path, self.sim)
                return fills
            except Exception:
                self.halt()
                raise

    def status(self):
        with self.lock:
            return dict(mode='offline_simulation', halted=self.sim.halted or self.risk.halted,
                        recovered=self.recovered, orders=len(self.sim.orders), fills=len(self.sim.fills))
