"""Read-only research analysis; providers receive metrics, never trading capabilities."""
import argparse
import json
from pathlib import Path
from typing import Protocol
from dashboard import read_result


class Provider(Protocol):
    def analyze(self, metrics: dict) -> dict: ...


class LocalRules:
    """Deterministic baseline, not a language model."""
    def analyze(self, metrics):
        findings = []
        if metrics['halted'] or metrics['drawdown_pct'] >= 15:
            findings.append('Risk limit reached: inspect drawdown and execution assumptions.')
        if metrics['sharpe'] is None or metrics['sharpe'] < 1:
            findings.append('Sharpe criterion not established.')
        if metrics['return_pct'] <= 0:
            findings.append('Nonpositive scenario return.')
        if not findings:
            findings.append('Scenario metrics pass basic checks; independent validation remains required.')
        return {'findings': findings, 'suggestions': ['Validate historical inputs and costs before evaluating parameter changes.']}


def analyze(path, provider=None):
    s = read_result(path)
    metrics = {k: (float(s[k]) if s[k] is not None else None) for k in ('initial','final','return_pct','drawdown_pct','sharpe')}
    metrics['halted'] = s['halted']
    result = (provider if provider is not None else LocalRules()).analyze(dict(metrics))
    if not isinstance(result, dict) or set(result) != {'findings','suggestions'}:
        raise ValueError('invalid advisory response')
    for value in result.values():
        if not isinstance(value,list) or len(value)>50 or any(not isinstance(x,str) or len(x)>2000 for x in value):
            raise ValueError('invalid advisory text')
    return {'mode':'advisory_only','metrics':metrics,'analysis':result,'approval_required':True,'warnings':s['warnings']}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--result',required=True)
    a=p.parse_args()
    print(json.dumps(analyze(Path(a.result)),ensure_ascii=False,allow_nan=False,indent=2))

if __name__=='__main__': main()
