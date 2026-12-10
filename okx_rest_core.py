"""Explicit demo-only read transport. No mutations, redirects or retries."""
import base64
import hashlib
import hmac
import json
import urllib.parse
import urllib.request
from okx_clock import Clock
from okx_credentials import Credentials

HOSTS={"openapi.okx.com","eea.okx.com","us.okx.com"}
PUBLIC={"/api/v5/public/time","/api/v5/public/instruments"}
PRIVATE={"/api/v5/account/config","/api/v5/account/balance","/api/v5/account/positions","/api/v5/account/leverage-info","/api/v5/account/trade-fee","/api/v5/account/instruments","/api/v5/account/max-loan","/api/v5/trade/order","/api/v5/trade/orders-pending","/api/v5/trade/orders-history","/api/v5/trade/fills","/api/v5/trade/orders-algo-pending","/api/v5/account/interest-rate","/api/v5/account/max-size","/api/v5/account/max-avail-size"}

def signature(secret,timestamp,method,path,body=""):
    return base64.b64encode(hmac.new(secret.encode(),(timestamp+method.upper()+path+body).encode(),hashlib.sha256).digest()).decode()

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

class ReadClient:
    def __init__(self,host,credentials=None,clock=None,opener=None):
        if host not in HOSTS:raise ValueError("Explicit supported account host required")
        if credentials is not None and not isinstance(credentials,Credentials):raise ValueError("Invalid credentials")
        self.host=host;self.credentials=credentials;self.clock=clock or Clock()
        self.opener=opener or urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    def request(self,path,params=None):
        if path not in PUBLIC|PRIVATE:raise ValueError("Endpoint not allowlisted")
        query=urllib.parse.urlencode(sorted((params or {}).items()))
        target=path+("?" + query if query else "")
        headers={"Accept":"application/json","x-simulated-trading":"1"}
        if path in PRIVATE:
            if self.credentials is None:raise ValueError("Demo credentials required")
            t=self.clock.timestamp();c=self.credentials
            headers.update({"OK-ACCESS-KEY":c.key,"OK-ACCESS-SIGN":signature(c.secret,t,"GET",target),"OK-ACCESS-TIMESTAMP":t,"OK-ACCESS-PASSPHRASE":c.passphrase})
        req=urllib.request.Request("https://"+self.host+target,headers=headers,method="GET")
        try:
            with self.opener.open(req,timeout=10) as r:
                raw=r.read(8*1024*1024+1)
        except Exception:
            raise RuntimeError("Demo read failed") from None
        if len(raw)>8*1024*1024:raise ValueError("Response too large")
        p=json.loads(raw)
        if not isinstance(p,dict) or p.get("code")!="0" or not isinstance(p.get("data"),list):raise ValueError("OKX read rejected")
        return p["data"]
    def sync(self):
        self.clock.synchronize(lambda:self.request("/api/v5/public/time"))
