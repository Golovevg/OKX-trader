import unittest
from decimal import Decimal as D
from types import SimpleNamespace
from unittest.mock import patch
from strategy_router import Scanner, Rule, Quote
from strategies import Signal, StrategyState
from risk_engine import Decision

class RouterTests(unittest.TestCase):
    def setUp(self):
        self.calls=[]
        self.rt=SimpleNamespace(risk=SimpleNamespace(limits=SimpleNamespace(max_age_ms=15000)),sim=SimpleNamespace(fee=D('.0005')),submit=self.submit)
        self.q=Quote(1000,D(99),D(100),'crypto',D(1),D(1),D(1),D(1))
        self.rows=[[i*1000,100,101,99,100,0,0,0,'1'] for i in range(-60,1)]+[[1000,100,101,99,100,0,0,0,'0']]
    def submit(self,r,target,now):
        self.calls.append(r); return Decision(True,'reserved',D(1))
    def mock_kernel(self,targets):
        def push(state,row):
            state.count+=1; state.prev_ts=int(row[0]); state.last=Signal(state.prev_ts,targets[state.strategy],5)
            return state.last
        return patch('strategy_router.StrategyState.push',autospec=True,side_effect=push)
    def test_closed_and_duplicate(self):
        s=Scanner(self.rt,[Rule('BTC','momentum',1000)])
        with self.mock_kernel({'momentum':1}) as f:
            for _ in range(2): s.scan({('BTC',1000):self.rows},{'BTC':self.q},1000)
            self.assertEqual(f.call_count,61)
            self.assertEqual([tuple(call.args[1]) for call in f.call_args_list], [tuple(row) for row in self.rows[:-1]])
        self.assertEqual(len(self.calls),1)
    def test_nonintegral_clock_and_bar_timestamps_do_not_submit(self):
        from dataclasses import replace
        s=Scanner(self.rt,[Rule('BTC','momentum',1000)])
        for bad in (True,0.5,'0.5'):
            rows=[list(x) for x in self.rows];rows[-2][0]=bad
            with self.subTest(timestamp=bad),self.mock_kernel({'momentum':1}):
                with self.assertRaises(ValueError):s.scan({('BTC',1000):rows},{'BTC':self.q},1000)
                self.assertFalse(s.states)
                self.assertFalse(self.calls)
        for bad in (True,1000.5):
            s.scan({('BTC',1000):self.rows},{'BTC':replace(self.q,timestamp=bad)},1001)
            with self.assertRaises(ValueError):s.scan({('BTC',1000):self.rows},{'BTC':self.q},bad)
        self.assertFalse(self.calls)
        with self.mock_kernel({'momentum':1}):
            s.scan({('BTC',1000):self.rows},{'BTC':self.q},1000)
        self.assertEqual(len(self.calls),1)
    def test_conflict(self):
        s=Scanner(self.rt,[Rule('BTC','momentum',1000),Rule('BTC','donchian',1000)])
        with self.mock_kernel({'momentum':1,'donchian':-1}):
            s.scan({('BTC',1000):self.rows},{'BTC':self.q},1000)
        self.assertFalse(self.calls)
    def test_priority(self):
        s=Scanner(self.rt,[Rule('BTC','momentum',1000),Rule('BTC','donchian',1000,2)])
        with self.mock_kernel({'momentum':1,'donchian':1}):
            s.scan({('BTC',1000):self.rows},{'BTC':self.q},1000)
        self.assertIn('donchian',self.calls[0].id)

    def test_spread_allowance_in_risk_request(self):
        for side in (-1,1):
            with self.subTest(side=side):
                self.calls.clear()
                s=Scanner(self.rt,[Rule('BTC','momentum',1000)])
                with self.mock_kernel({'momentum':side}):
                    s.scan({('BTC',1000):self.rows},{'BTC':self.q},1000)
                self.assertEqual(len(self.calls),1)
                self.assertEqual(self.calls[0].slippage,D(1)/D(99))

    def test_overlapping_history_keeps_original_seed(self):
        from dataclasses import replace
        from strategies import signals
        rows=[[i*1000,100+i%7,102+i%7,99+i%7,100+i%7,1,1,1,'1'] for i in range(90)]
        for strategy in ('donchian','ema_trend','pullback','momentum'):
            with self.subTest(strategy=strategy):
                params=dict(fast=3,slow=8,entry=4,exit=2,lookback=4,atr_n=3)
                scanner=Scanner(self.rt,[Rule('BTC',strategy,1000,parameters=params)])
                scanner.scan({('BTC',1000):rows[:60]},{'BTC':replace(self.q,timestamp=60000)},60000)
                scanner.scan({('BTC',1000):rows[30:]},{'BTC':replace(self.q,timestamp=90000)},90000)
                state=scanner.states[('BTC',strategy,1000)]
                self.assertEqual(state.count,90)
                self.assertEqual(state.last,signals(rows,strategy,**params)[-1])
                self.assertEqual(len(scanner.history_cache[('BTC',strategy,1000)]),60)
    def test_revised_closed_history_rejected(self):
        s=Scanner(self.rt,[Rule('BTC','momentum',1000)])
        s.scan({('BTC',1000):self.rows},{'BTC':self.q},1000)
        changed=[list(x) for x in self.rows]
        changed[0][5]=1
        with self.assertRaisesRegex(ValueError,'closed candle revised'):
            s.scan({('BTC',1000):changed},{'BTC':self.q},1000)

    def test_history_capacity_slides_without_reseeding(self):
        from dataclasses import replace
        s=Scanner(self.rt,[Rule('BTC','momentum',1000)])
        s.MAX_HISTORY_ROWS=61
        s.scan({('BTC',1000):self.rows},{'BTC':self.q},1000)
        incoming=[list(x) for x in self.rows[1:]]
        incoming[-1][8]='1'
        s.scan({('BTC',1000):incoming},{'BTC':replace(self.q,timestamp=2000)},2000)
        self.assertEqual(len(s.history_cache[('BTC','momentum',1000)]),61)
        self.assertEqual(s.states[('BTC','momentum',1000)].count,62)

    def test_checkpoint_restart_matches_uninterrupted(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from dataclasses import replace
        from strategies import signals
        rows=[[i*1000,100+i%7,102+i%7,99+i%7,100+i%7,1,1,1,'1'] for i in range(90)]
        with TemporaryDirectory() as temp:
            for strategy in ('donchian','ema_trend','pullback','momentum'):
                params=dict(fast=3,slow=8,entry=4,exit=2,lookback=4,atr_n=3)
                rule=Rule('BTC',strategy,1000,parameters=params)
                path=Path(temp)/strategy
                s=Scanner(self.rt,[rule],checkpoint=path)
                s.scan({('BTC',1000):rows[:60]},{'BTC':replace(self.q,timestamp=60000)},60000)
                restored=Scanner(self.rt,[rule],checkpoint=path)
                restored.scan({('BTC',1000):rows[30:]},{'BTC':replace(self.q,timestamp=90000)},90000)
                state=restored.states[('BTC',strategy,1000)]
                self.assertEqual(state.count,90)
                self.assertEqual(state.last,signals(rows,strategy,**params)[-1])
    def test_checkpoint_rejects_configuration_and_corruption(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as temp:
            path=Path(temp)/'state'
            rule=Rule('BTC','momentum',1000)
            s=Scanner(self.rt,[rule],checkpoint=path)
            s.scan({('BTC',1000):self.rows},{'BTC':self.q},1000)
            with self.assertRaises(ValueError):
                Scanner(self.rt,[Rule('BTC','momentum',1000,parameters={'lookback':10})],checkpoint=path)
            path.write_text('{}')
            with self.assertRaises((ValueError,KeyError)):
                Scanner(self.rt,[rule],checkpoint=path)

    def test_checkpoint_rejects_noncanonical_signal_even_with_valid_checksum(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import json
        from recovery import checksummed
        with TemporaryDirectory() as temp:
            path=Path(temp)/'state'
            rules=[Rule('BTC','momentum',1000)]
            rows=[list(x) for x in self.rows]
            for i,row in enumerate(rows[:-1]):
                price=100+i
                row[1:5]=[price,price+1,price-1,price]
            s=Scanner(self.rt,rules,checkpoint=path)
            s.scan({('BTC',1000):rows},{'BTC':self.q},1000)
            original=path.read_bytes()
            self.assertEqual(s.states[('BTC','momentum',1000)].last.target,1)
            for field,value in (('version',True),('target',True),('target',1.0),('ts',0.0),('pos',True),('stop_distance',0)):
                with self.subTest(field=field,value=value):
                    payload=json.loads(original)['payload']
                    state=payload['streams'][0]['state']
                    if field=='version':payload[field]=value
                    elif field=='pos':state[field]=value
                    else:state['last'][field]=value
                    path.write_bytes(checksummed(payload,'payload')[0])
                    with self.assertRaises(ValueError):
                        Scanner(self.rt,rules,checkpoint=path)

    def test_checkpoint_prevents_replay_after_uncertain_submission(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as temp:
            path=Path(temp)/'state'
            rules=[Rule('BTC','momentum',1000)]
            s=Scanner(self.rt,rules,checkpoint=path)
            rows=[list(x) for x in self.rows]
            for i,row in enumerate(rows[:-1]):
                price=100+i
                row[1:5]=[price,price+1,price-1,price]
            with patch.object(self.rt,'submit',side_effect=RuntimeError('uncertain submission')):
                with self.assertRaises(RuntimeError):
                    s.scan({('BTC',1000):rows},{'BTC':self.q},1000)
            restored=Scanner(self.rt,rules,checkpoint=path)
            self.assertIn(('BTC','momentum',1000,0),restored.seen)
            self.assertEqual(restored.audit,[('BTC:momentum:1000:0','submission_unconfirmed')])
            restored.scan({('BTC',1000):rows},{'BTC':self.q},1000)
            self.assertEqual(self.calls,[])

    def test_same_candle_source_shared_without_merging_indicators(self):
        rules=[Rule('BTC',strategy,1000) for strategy in ('donchian','ema_trend','pullback','momentum')]
        scanner=Scanner(self.rt,rules)
        scanner.scan({('BTC',1000):self.rows},{'BTC':self.q},1000)
        self.assertEqual(len(scanner.states),4)
        self.assertEqual(len({id(v) for v in scanner.states.values()}),4)
        self.assertEqual(len({id(v) for v in scanner.history_cache.values()}),1)
        self.assertIsInstance(next(iter(scanner.history_cache.values())),tuple)

    def test_unchanged_strategy_checkpoint_not_rewritten(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from recovery import atomic_write
        with TemporaryDirectory() as temp:
            path=Path(temp)/'state'
            scanner=Scanner(self.rt,[Rule('BTC','momentum',1000)],checkpoint=path)
            with patch('strategy_router.atomic_write',wraps=atomic_write) as write:
                scanner.scan({('BTC',1000):self.rows},{'BTC':self.q},1000)
                self.assertEqual(write.call_count,1)
                write.reset_mock()
                scanner.scan({('BTC',1000):self.rows},{'BTC':self.q},1000)
                scanner.save()
                write.assert_not_called()
            restored=Scanner(self.rt,scanner.rules,checkpoint=path)
            self.assertEqual(restored.states[('BTC','momentum',1000)].last,scanner.states[('BTC','momentum',1000)].last)

    def test_disconnected_history_rejected_before_kernel_update(self):
        from dataclasses import replace
        s=Scanner(self.rt,[Rule('BTC','momentum',1000)])
        s.scan({('BTC',1000):self.rows},{'BTC':self.q},1000)
        key=('BTC','momentum',1000)
        before=s.states[key].count
        calls=len(self.calls)
        for times in ((2000,3000),(-64000,-63000)):
            incoming=[[t,100,101,99,100,0,0,0,'1'] for t in times]
            with self.subTest(times=times):
                with self.assertRaisesRegex(ValueError,'history continuity lost'):
                    s.scan({('BTC',1000):incoming},{'BTC':replace(self.q,timestamp=4000)},4000)
                self.assertEqual(s.states[key].count,before)
                self.assertEqual(len(self.calls),calls)

    def test_failed_incremental_poll_preserves_cursor_and_history(self):
        from dataclasses import replace
        from copy import deepcopy
        s=Scanner(self.rt,[Rule('BTC','momentum',1000)])
        s.scan({('BTC',1000):self.rows},{'BTC':self.q},1000)
        key=('BTC','momentum',1000)
        before=deepcopy(vars(s.states[key]))
        history=deepcopy(s.history_cache[key])
        calls=len(self.calls)
        good=[[1000,100,101,99,100,0,0,0,'1'],[2000,100,101,99,100,0,0,0,'1']]
        bad=deepcopy(good);bad[-1][2]=90
        q=replace(self.q,timestamp=3000)
        with self.assertRaisesRegex(ValueError,'invalid or unordered bar'):
            s.scan({('BTC',1000):bad},{'BTC':q},3000)
        self.assertEqual(vars(s.states[key]),before)
        self.assertEqual(s.history_cache[key],history)
        self.assertEqual(len(self.calls),calls)
        s.scan({('BTC',1000):good},{'BTC':q},3000)
        self.assertEqual(s.states[key].count,before['count']+2)
        self.assertEqual(s.states[key].prev_ts,2000)

    def test_strategy_fork_preserves_values_and_isolates_all_mutable_fields(self):
        from copy import deepcopy
        for strategy in ('donchian','ema_trend','pullback','momentum'):
            for count in (0,1,13,14,61):
                with self.subTest(strategy=strategy,count=count):
                    state=StrategyState(strategy)
                    for row in self.rows[:count]:state.push(row)
                    before=deepcopy(vars(state))
                    clone=state.fork()
                    self.assertEqual(vars(clone),before)
                    self.assertIsNot(clone,state)
                    mutable={k for k,v in vars(state).items() if isinstance(v,(dict,list,set))}
                    self.assertEqual(mutable,{'params','highs','lows','closes','tr'})
                    for k in mutable:self.assertIsNot(getattr(clone,k),getattr(state,k))
                    row=[1000,100,101,99,100,0,0,0,'1']
                    expected=deepcopy(state)
                    self.assertEqual(clone.push(row),expected.push(row))
                    self.assertEqual(vars(clone),vars(expected))
                    self.assertEqual(vars(state),before)
