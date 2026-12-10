"""Demo credentials from explicitly supplied environment; no persistence or logging."""
import os
from dataclasses import dataclass,field

@dataclass(frozen=True)
class Credentials:
    key:str=field(repr=False)
    secret:str=field(repr=False)
    passphrase:str=field(repr=False)
    def __post_init__(self):
        if any(not isinstance(v,str) or not v or any(c in v for c in "\r\n") for v in (self.key,self.secret,self.passphrase)):
            raise ValueError("Invalid demo credentials")
    @classmethod
    def from_env(cls):
        return cls(*(os.environ.get("OKX_DEMO_"+n,"") for n in ("API_KEY","API_SECRET","PASSPHRASE")))
