"""Offline isolated single-position USDT margin accounting.
Explicit rates and maintenance assumptions; not an OKX liquidation engine.
No borrowing, repayment or order API.
"""
from dataclasses import dataclass,replace
from decimal import Decimal as D
from risk_engine import valid

def check(*values):
    if not valid(*values):raise ValueError("Finite Decimal inputs required")

@dataclass(frozen=True)
class MarginPosition:
    side:int
    qty:D
    entry:D
    collateral:D
    base_debt:D
    quote_debt:D
    base_interest:D
    quote_interest:D
    base_assets:D
    quote_assets:D
    entry_fee:D

    def accrue(self,base_rate,quote_rate):
        """One explicitly supplied interest period, simple interest on principal."""
        check(base_rate,quote_rate)
        if min(base_rate,quote_rate)<0:raise ValueError("Negative interest rate")
        return replace(self,base_interest=self.base_interest+self.base_debt*base_rate,
                       quote_interest=self.quote_interest+self.quote_debt*quote_rate)

    def mark(self,price,exit_fee_rate,maintenance_rate):
        check(price,exit_fee_rate,maintenance_rate)
        if price<=0 or not 0<=exit_fee_rate<1 or not 0<=maintenance_rate<1:raise ValueError("Invalid mark assumptions")
        base_owed=self.base_debt+self.base_interest
        quote_owed=self.quote_debt+self.quote_interest
        net_assets=self.base_assets*price+self.quote_assets
        debt=base_owed*price+quote_owed
        # For long sell all base holdings; for short purchase principal plus interest.
        exit_qty=self.base_assets if self.side==1 else base_owed
        exit_fee=exit_qty*price*exit_fee_rate
        equity=net_assets-debt
        close_equity=equity-exit_fee
        # Conservative illustrative maintenance on gross traded exposure, including borrowed base interest.
        gross=max(self.qty,base_owed)*price
        maintenance=gross*maintenance_rate
        return {"equity":equity,"close_equity":close_equity,
                "pnl":close_equity-self.collateral,
                "base_owed":base_owed,"quote_owed":quote_owed,
                "debt_quote_value":debt,"exit_fee":exit_fee,
                "maintenance_requirement":maintenance,
                "maintenance_breach":close_equity<=maintenance,
                "repayment_shortfall":max(D(0),-close_equity)}

    def settle(self,price,exit_fee_rate):
        """Hypothetical complete unwind and repayment, no external cash injection."""
        r=self.mark(price,exit_fee_rate,D(0))
        return {"base_repayment":r["base_owed"],"quote_repayment":r["quote_owed"],
                "remaining_quote":max(D(0),r["close_equity"]),
                "shortfall":r["repayment_shortfall"],"pnl":r["pnl"],
                "fully_repayable":r["repayment_shortfall"]==0}

def open_position(side,qty,price,leverage,entry_fee_rate):
    check(qty,price,leverage,entry_fee_rate)
    if type(side) is not int or side not in (-1,1) or min(qty,price)<=0 or not 1<=leverage<=10 or not 0<=entry_fee_rate<1:raise ValueError("Invalid margin parameters")
    n=qty*price
    fee=n*entry_fee_rate
    margin=n/leverage
    collateral=margin+fee
    # Entry fee funded entirely from quote collateral. No fee rebates or base fees.
    if side==1:
        return MarginPosition(side,qty,price,collateral,D(0),n-margin,D(0),D(0),qty,D(0),fee)
    return MarginPosition(side,qty,price,collateral,qty,D(0),D(0),D(0),D(0),margin+n,fee)

def reservation_check(position,reserved_margin):
    """Check that the offline reservation covers entry collateral and quote entry fee."""
    if not isinstance(position,MarginPosition):raise ValueError("Invalid margin position")
    check(reserved_margin)
    if reserved_margin<0:raise ValueError("Negative reserve")
    return {"required":position.collateral,"reserved":reserved_margin,
            "sufficient":reserved_margin>=position.collateral,
            "shortfall":max(D(0),position.collateral-reserved_margin)}
