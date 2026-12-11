"""Conservative clock synchronization gate."""
import time
from datetime import datetime,timezone
from okx_data import epoch_ms

class Clock:
    def __init__(self,wall=time.time,monotonic=time.monotonic):
        self.wall=wall;self.monotonic=monotonic;self.checked=None;self.offset=None;self.anchor=None
    def synchronize(self,fetch):
        a=self.wall();m=self.monotonic()
        self.checked=None
        rows=fetch()
        b=self.wall();elapsed=self.monotonic()-m
        if not 0<=elapsed<=2 or abs((b-a)-elapsed)>.25 or len(rows)!=1:raise ValueError("Clock sample rejected")
        offset=epoch_ms(rows[0]["ts"])/1000-(a+b)/2
        if abs(offset)>2:raise ValueError("Clock drift exceeds local limit")
        self.offset=offset;self.checked=self.monotonic();self.anchor=b
    def timestamp(self):
        if self.checked is None:raise ValueError("Clock not synchronized")
        age=self.monotonic()-self.checked
        if not 0<=age<=60 or abs(self.wall()-self.anchor-age)>.5:raise ValueError("Clock sample stale or wall clock changed")
        return datetime.fromtimestamp(self.wall()+self.offset,timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")
