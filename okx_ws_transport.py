"""Bounded read-only demo stream. No order messages or automatic reconnect."""
import json
import ssl
import time
from datetime import datetime
from okx_ws_protocol import Session

def connect_socket(url):
    from websockets.sync.client import connect
    return connect(url,ssl=ssl.create_default_context(),proxy=None,
                   open_timeout=10,close_timeout=3,ping_interval=None,
                   max_size=1024*1024,max_queue=16)

def observe_once(session,rest,credentials,supervisor,stop,*,connector=connect_socket,max_seconds=300,monotonic=time.monotonic):
    if not isinstance(session,Session):raise ValueError("Invalid protocol session")
    if rest.credentials!=credentials:raise ValueError("REST/WS credential mismatch")
    pairs={"wss://wspap.okx.com/ws/v5/private":"openapi.okx.com","wss://wseeapap.okx.com/ws/v5/private":"eea.okx.com","wss://wsuspap.okx.com/ws/v5/private":"us.okx.com"}
    if pairs.get(session.url)!=rest.host:raise ValueError("REST/WS region mismatch")
    if not 0<max_seconds<=3600:raise ValueError("Invalid observation duration")
    supervisor.latch("stream_connecting")
    reason="stream_ended";outcome=None
    try:
        rest.sync()
        deadline=monotonic()+max_seconds
        with connector(session.url) as socket:
            t=int(datetime.fromisoformat(rest.clock.timestamp().replace("Z","+00:00")).timestamp())
            socket.send(json.dumps(session.login(credentials,t),separators=(",",":")))
            while not stop.is_set() and monotonic()<deadline:
                ping=session.heartbeat()
                if session.state=="fault":raise ValueError("Heartbeat failed")
                if ping:socket.send(ping)
                try:message=socket.recv(timeout=1)
                except TimeoutError:continue
                if not isinstance(message,str):raise ValueError("Expected text message")
                session.receive(message)
                if session.state=="authenticated":
                    socket.send(json.dumps(session.subscriptions(),separators=(",",":")))
            outcome=session.status()
            reason="stream_operator_stop" if stop.is_set() else "stream_duration_elapsed"
    except Exception as exc:
        reason="stream_fault:"+type(exc).__name__
        outcome=session.status()
    finally:
        session.disconnect()
        supervisor.latch(reason)
    return {"state":"blocked","reason":reason,"last_observation":outcome,"trading_enabled":False}
