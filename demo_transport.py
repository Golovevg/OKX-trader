"""Demo-only, read-only authenticated OKX REST transport. No order mutations."""
import base64
import hashlib
import hmac
import json
import os
import ssl
import time
import urllib.request
import urllib.parse
from dataclasses import dataclass,field
from datetime import datetime,timezone

HOSTS={"global":"https://openapi.okx.com","eea":"https://eea.okx.com"}
PUBLIC={"/api/v5/public/time","/api/v5/public/instruments"}
PRIVATE={"/api/v5/account/config","/api/v5/account/instruments","/api/v5/account/balance","/api/v5/account/positions","/api/v5/account/leverage-info","/api/v5/account/trade-fee","/api/v5/account/max-loan","/api/v5/account/interest-rate","/api/v5/account/max-size","/api/v5/account/max-avail-size"}
@dataclass(frozen=True)
class Credentials:
    key:str=field(repr=False)
    secret:str=field(repr=False)
    passphrase:str=field(repr=False)
    def __post_init__(self):
        if any(not isinstance(x,str) or not x or any(ord(c)<33 or ord(c)>126 for c in x) for x in (self.key,self.secret,self.passphrase)):
            raise ValueError("Invalid demo credentials")
    @classmethod
    def from_env(cls):
        return cls(*(os.environ.get(k,"") for k in ("OKX_DEMO_KEY","OKX_DEMO_SECRET","OKX_DEMO_PASSPHRASE")))

def sign(secret,timestamp,method,path,body=""):
    return base64.b64encode(hmac.new(secret.encode(),(timestamp+method.upper()+path+body).encode(),hashlib.sha256).digest()).decode()

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise ValueError("Redirect forbidden")

class DemoReader:
    def __init__(self,region,credentials,*,clock=time.time,monotonic=time.monotonic,opener=None):
        if region not in HOSTS:raise ValueError("Explicit supported account region required")
        self.base=HOSTS[region];self.credentials=credentials;self.clock=clock;self.monotonic=monotonic
        self.opener=opener or urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
        self.sync_at=None;self.offset=0;self.last_request=None
    def get(self,path,params=None):
        if path not in PUBLIC|PRIVATE:raise ValueError("Endpoint not authorized for read-only demo")
        target=path+("?" + urllib.parse.urlencode(sorted(params.items())) if params else "")
        headers={"Accept":"application/json","x-simulated-trading":"1"}
        if path in PRIVATE:
            if self.sync_at is None or not 0<=self.monotonic()-self.sync_at<=60:raise ValueError("Fresh clock synchronization required")
            if abs(self.offset)>2:raise ValueError("Clock offset too large")
            stamp=datetime.fromtimestamp(self.clock()+self.offset,timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")
            c=self.credentials
            headers.update({"OK-ACCESS-KEY":c.key,"OK-ACCESS-PASSPHRASE":c.passphrase,"OK-ACCESS-TIMESTAMP":stamp,"OK-ACCESS-SIGN":sign(c.secret,stamp,"GET",target)})
        if self.last_request is not None and self.monotonic()-self.last_request<.15:raise ValueError("Local request spacing required")
        self.last_request=self.monotonic()
        req=urllib.request.Request(self.base+target,headers=headers,method="GET")
        try:
            with self.opener.open(req,timeout=10) as r:
                raw=r.read(8*1024*1024+1)
            if len(raw)>8*1024*1024:raise ValueError("Response too large")
            payload=json.loads(raw)
        except Exception:
            raise RuntimeError("Demo read failed") from None
        if not isinstance(payload,dict) or payload.get("code")!="0" or not isinstance(payload.get("data"),list):
            raise ValueError("Unconfirmed demo response")
        return payload["data"]
    def sync(self):
        self.sync_at=None
        wall=self.clock();mono=self.monotonic()
        rows=self.get("/api/v5/public/time")
        elapsed=self.monotonic()-mono
        if len(rows)!=1 or not 0<=elapsed<=1:raise ValueError("Clock measurement unreliable")
        if abs(self.clock()-wall-elapsed)>.1:raise ValueError("Local clock changed")
        self.offset=int(rows[0]["ts"])/1000-wall-elapsed/2
        if abs(self.offset)>2:raise ValueError("Clock offset too large")
        self.sync_at=self.monotonic()
        return self.offset
