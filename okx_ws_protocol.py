"""Offline private WebSocket protocol. No network connection or trading."""
import time
import json
import sqlite3
from threading import RLock
from collections import deque
from copy import deepcopy
from okx_rest_core import signature
from okx_credentials import Credentials

HOSTS={"wspap.okx.com","wseeapap.okx.com","wsuspap.okx.com"}
CHANNELS=("orders","positions","account")

class Session:
    def __init__(self,host,ledger,monotonic=time.monotonic):
        if host not in HOSTS:raise ValueError("Explicit demo WebSocket host required")
        self.url="wss://"+host+"/ws/v5/private";self.ledger=ledger;self.clock=monotonic
        self.lock=RLock();self.generation=0
        self.disconnect()
    def disconnect(self):
        with self.lock:self._disconnect()
    def _disconnect(self):
        self.generation+=1;self.sequence=0;self.events=deque(maxlen=4096)
        self.state="disconnected";self.subscribed=set();self.last=None;self.ping_at=None;self.issues=[]
    def login(self,credentials,epoch_seconds):
        if not isinstance(credentials,Credentials) or type(epoch_seconds) is not int or epoch_seconds<=0:raise ValueError("Invalid login")
        self.disconnect();self.state="login_pending";self.last=self.clock()
        t=str(epoch_seconds)
        return {"op":"login","args":[{"apiKey":credentials.key,"passphrase":credentials.passphrase,"timestamp":t,"sign":signature(credentials.secret,t,"GET","/users/self/verify")}]}
    def subscriptions(self):
        if self.state!="authenticated":raise ValueError("Login not confirmed")
        self.state="subscribing";self.last=self.clock()
        return {"op":"subscribe","args":[{"channel":"orders","instType":"ANY"},{"channel":"positions","instType":"ANY"},{"channel":"account"}]}
    def receive(self,message):
        with self.lock:return self._receive(message)
    def _receive(self,message):
        if self.state in ("disconnected","fault"):raise ValueError("Session inactive")
        try:
            if message=="pong":
                if self.ping_at is None:raise ValueError("Unexpected pong")
                self.ping_at=None;self.last=self.clock();return
            p=json.loads(message) if isinstance(message,str) else message
            event=p.get("event")
            if event in ("error","notice","channel-conn-count-error"):raise ValueError("Exchange session event")
            if event=="login":
                if self.state!="login_pending" or p.get("code")!="0":raise ValueError("Login rejected")
                self.state="authenticated"
            elif event=="subscribe":
                if self.state!="subscribing":raise ValueError("Unexpected subscription")
                arg=p["arg"];channel=arg["channel"]
                if channel not in CHANNELS or (channel!="account" and arg.get("instType")!="ANY"):raise ValueError("Subscription mismatch")
                self.subscribed.add(channel)
                if self.subscribed==set(CHANNELS):self.state="observing_unreconciled"
            elif event=="channel-conn-count":
                if p.get("channel") not in CHANNELS:raise ValueError("Unexpected channel count")
            elif event is None:
                if self.state not in ("subscribing","observing_unreconciled"):raise ValueError("Unexpected data")
                channel=p["arg"]["channel"]
                if channel not in self.subscribed or not isinstance(p["data"],list):raise ValueError("Unverified channel")
                if channel=="orders":
                    known={x["client_id"]:x["id"] for x in self.ledger.entries()}
                    for row in p["data"]:
                        ident=known.get(row.get("clOrdId"))
                        if ident is None:raise ValueError("Unknown exchange order")
                        self.ledger.observe(ident,row)
                for row in p["data"]:
                    if not isinstance(row,dict):raise ValueError("Invalid stream row")
                    self.sequence+=1
                    self.events.append((self.sequence,channel,deepcopy(row)))
            else:raise ValueError("Unknown session event")
            self.last=self.clock()
        except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError,OSError,sqlite3.Error) as exc:
            self.state="fault";self.issues.append(type(exc).__name__);raise
    def heartbeat(self):
        if self.state in ("disconnected","fault"):return None
        now=self.clock()
        if self.ping_at is not None:
            if now-self.ping_at>=10:self.state="fault";self.issues.append("pong_timeout")
            return None
        if self.state in ("login_pending","authenticated","subscribing") and now-self.last>=20:
            self.state="fault";self.issues.append("handshake_timeout");return None
        if now-self.last>=20:self.ping_at=now;return "ping"
        return None
    def cursor(self):
        with self.lock:return (self.generation,self.sequence)
    def evidence_since(self,cursor):
        with self.lock:
            generation,seq=cursor
            if self.state!='observing_unreconciled' or generation!=self.generation or not 0<=seq<=self.sequence or (self.events and seq<self.events[0][0]-1):raise ValueError('Stream evidence incomplete')
            return deepcopy([e for e in self.events if e[0]>seq])
    def status(self):
        return {"state":self.state,"channels":sorted(self.subscribed),"issues":list(self.issues),"reconciled":False,"trading_enabled":False}
