"""Demo credentials from explicitly supplied environment; no persistence or logging."""
import os
from dataclasses import dataclass,field

@dataclass(frozen=True)
class Credentials:
    key:str=field(repr=False)
    secret:str=field(repr=False)
    passphrase:str=field(repr=False)
    def __post_init__(self):
        if any(not isinstance(v,str) or not v or any(ord(c)<33 or ord(c)>126 for c in v) for v in (self.key,self.secret,self.passphrase)):
            raise ValueError("Invalid demo credentials")
    @classmethod
    def from_env(cls):
        values=[]
        for name,legacy in (("API_KEY","KEY"),("API_SECRET","SECRET"),("PASSPHRASE","PASSPHRASE")):
            a=os.environ.get("OKX_DEMO_"+name,"");b=os.environ.get("OKX_DEMO_"+legacy,"")
            if a and b and a!=b:raise ValueError("Conflicting demo credential variables")
            values.append(a or b)
        return cls(*values)
