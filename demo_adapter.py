"""Offline OKX demo protocol adapter. No network transport or credentials."""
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
