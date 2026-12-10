"""Account discovery, no automatic account changes."""
from market_adapters import Market

def discover(client):
    rows=client.request("/api/v5/account/config")
    if len(rows)!=1:raise ValueError("Ambiguous account configuration")
    r=rows[0];mode=r.get("acctLv");pos=r.get("posMode")
    permissions=set(r.get("perm","").split(","))
    # Candidate compatibility only; individual instruments and entitlements require verification.
    candidates=[]
    if "withdraw" in permissions:raise ValueError("Withdrawal-enabled credentials rejected")
    if mode in ("1","2","3","4"):candidates.append(Market.SPOT.value)
    if mode=="2":candidates.append(Market.MARGIN.value)
    if mode=="2" and pos=="net_mode":candidates.extend((Market.SWAP.value,Market.FUTURES.value))
    return {"account_level":mode,"position_mode":pos,"permissions":sorted(permissions),"candidate_markets":candidates,"verified_markets":[],"trading_enabled":False}

def balances(client):
    return client.request("/api/v5/account/balance")

def positions(client):
    return client.request("/api/v5/account/positions")
