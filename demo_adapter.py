"""OKX demo protocol and read-only authenticated account transport. No order transmission."""
from dataclasses import dataclass
from decimal import Decimal
import re

@dataclass(frozen=True)
class DemoOrder:
    instrument: str
    client_id: str
    side: str
    size: Decimal
    order_type: str = 'market'
    price: Decimal | None = None
    reduce_only: bool = False


def positive(x):
    return isinstance(x, Decimal) and x.is_finite() and x > 0


def build_demo_request(order: DemoOrder):
    if not re.fullmatch(r'[A-Z0-9]+-USDT-SWAP', order.instrument):
        raise ValueError('only linear USDT swaps supported')
    if not re.fullmatch(r'[A-Za-z0-9]{1,32}', order.client_id):
        raise ValueError('invalid client ID')
    if order.side not in ('buy','sell') or not positive(order.size):
        raise ValueError('invalid order')
    if order.order_type not in ('market','limit') or type(order.reduce_only) is not bool:
        raise ValueError('invalid type')
    if order.order_type == 'limit' and not positive(order.price):
        raise ValueError('limit requires price')
    if order.order_type == 'market' and order.price is not None:
        raise ValueError('market price forbidden')
    payload = dict(instId=order.instrument, tdMode='isolated', clOrdId=order.client_id,
                   side=order.side, posSide='net', ordType=order.order_type,
                   sz=format(order.size,'f'), reduceOnly=order.reduce_only)
    if order.price is not None: payload['px']=format(order.price,'f')
    return {'method':'POST','path':'/api/v5/trade/order',
            'headers':{'x-simulated-trading':'1'},'body':payload}


def parse_ack(response, client_id):
    """An acknowledgement is not proof of fill; ambiguous responses require reconciliation."""
    if not isinstance(response,dict) or response.get('code') != '0':
        raise ValueError('unconfirmed exchange response')
    rows=response.get('data')
    if not isinstance(rows,list) or len(rows)!=1 or not isinstance(rows[0],dict):
        raise ValueError('ambiguous acknowledgement')
    row=rows[0]
    if row.get('sCode')!='0' or row.get('clOrdId')!=client_id or not isinstance(row.get('ordId'),str) or not row['ordId']:
        raise ValueError('unconfirmed order')
    return {'client_id':client_id,'order_id':row['ordId'],'status':'acknowledged_not_filled'}


# No private write endpoint is permitted by this transport.
READ_PATHS=frozenset(('/api/v5/account/config','/api/v5/account/balance','/api/v5/account/positions','/api/v5/trade/orders-pending'))

def read_request(path,key,secret,passphrase,timestamp,base='https://openapi.okx.com'):
    import base64,hmac,hashlib
    from urllib.request import Request
    if path not in READ_PATHS or base not in ('https://openapi.okx.com','https://eea.okx.com','https://us.okx.com'):
        raise ValueError('unsupported demo endpoint')
    if not all(isinstance(x,str) and x and '\r' not in x and '\n' not in x for x in (key,secret,passphrase,timestamp)):
        raise ValueError('invalid credentials or timestamp')
    signature=base64.b64encode(hmac.new(secret.encode(),(timestamp+'GET'+path).encode(),hashlib.sha256).digest()).decode()
    return Request(base+path,method='GET',headers={'OK-ACCESS-KEY':key,'OK-ACCESS-SIGN':signature,'OK-ACCESS-PASSPHRASE':passphrase,'OK-ACCESS-TIMESTAMP':timestamp,'x-simulated-trading':'1','Accept':'application/json'})

def read_demo_account(key,secret,passphrase,base='https://openapi.okx.com',*,opener=None,clock=None):
    """Bounded sequential observations; not an atomic reconciliation snapshot."""
    from datetime import datetime,timezone
    import json
    from urllib.request import build_opener,ProxyHandler,HTTPRedirectHandler
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs): return None
    if opener is None: opener=build_opener(ProxyHandler({}),NoRedirect())
    if clock is None: clock=lambda:datetime.now(timezone.utc)
    result={}
    for path in sorted(READ_PATHS):
        timestamp=clock().isoformat(timespec='milliseconds').replace('+00:00','Z')
        req=read_request(path,key,secret,passphrase,timestamp,base)
        try:
            with opener.open(req,timeout=5) as response: raw=response.read(2_000_001)
            if len(raw)>2_000_000: raise ValueError('oversized response')
            payload=json.loads(raw)
            if payload.get('code')!='0' or not isinstance(payload.get('data'),list) or any(not isinstance(x,dict) for x in payload['data']):
                raise ValueError('invalid response')
        except (OSError,ValueError,TypeError,AttributeError):
            raise RuntimeError('demo read unconfirmed') from None
        result[path]=payload['data']
    config=result['/api/v5/account/config']
    balance=result['/api/v5/account/balance']
    if len(config)!=1 or len(balance)!=1: raise RuntimeError('demo account identity unavailable')
    equity=Decimal(str(balance[0].get('totalEq','NaN')))
    if not equity.is_finite() or equity<0: raise RuntimeError('invalid demo equity')
    return {'mode':'demo','read_connected':True,'execution_available':False,'reconciled':False,'total_equity_usd':str(equity),'position_mode':config[0].get('posMode'),'account_level':config[0].get('acctLv'),'position_records':len(result['/api/v5/account/positions']),'pending_order_records':len(result['/api/v5/trade/orders-pending']),'observed_at':clock().isoformat(),'live_trading':False}
