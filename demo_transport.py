"""Legacy read-only interface backed by the single REST implementation."""
import time
from okx_credentials import Credentials
from okx_clock import Clock
from okx_rest_core import ReadClient,signature as sign,NoRedirect
HOSTS={"global":"https://openapi.okx.com","eea":"https://eea.okx.com"}
PUBLIC={"/api/v5/public/time","/api/v5/public/instruments"}
PRIVATE={"/api/v5/account/config","/api/v5/account/instruments","/api/v5/account/balance","/api/v5/account/positions","/api/v5/account/leverage-info","/api/v5/account/trade-fee","/api/v5/account/max-loan","/api/v5/account/interest-rate","/api/v5/account/max-size","/api/v5/account/max-avail-size"}

class DemoReader:
    def __init__(self,region,credentials,*,clock=time.time,monotonic=time.monotonic,opener=None):
        if region not in HOSTS:raise ValueError("Explicit supported account region required")
        self.base=HOSTS[region];self.credentials=credentials
        self.clock=clock;self.monotonic=monotonic;self.last_request=None
        self.core=ReadClient(self.base.removeprefix("https://"),credentials,Clock(clock,monotonic),opener)
    @property
    def sync_at(self):return self.core.clock.checked
    @property
    def offset(self):return self.core.clock.offset
    def get(self,path,params=None):
        if path not in PUBLIC|PRIVATE:raise ValueError("Endpoint not authorized for legacy read-only demo")
        if self.last_request is not None and self.monotonic()-self.last_request<.15:raise ValueError("Local request spacing required")
        self.last_request=self.monotonic()
        return self.core.request(path,params)
    def sync(self):
        self.core.clock.synchronize(lambda:self.get("/api/v5/public/time"))
        return self.offset
