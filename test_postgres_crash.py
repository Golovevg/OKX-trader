"""Integration-only tests; use a disposable PostgreSQL database."""
import json
import os
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

DSN=os.environ.get('OKX_TEST_POSTGRES_DSN')

@unittest.skipUnless(DSN,'requires disposable PostgreSQL service')
class PostgreSQLCrashTests(unittest.TestCase):
    def setUp(self):
        import psycopg
        from paper_settings import Archive
        self.conn=psycopg.connect(DSN,autocommit=True)
        self.addCleanup(self.conn.close)
        self.schema='crash_'+os.urandom(8).hex()
        self.conn.execute('CREATE SCHEMA '+self.schema)
        self.addCleanup(self.conn.execute,'DROP SCHEMA '+self.schema+' CASCADE')
        self.conn.execute('SET search_path TO '+self.schema)
        self.archive=Archive(self.conn)
        self.archive.migrate()

    def kill_at_barrier(self,source,*args):
        env={**os.environ,'PGOPTIONS':'-c search_path='+self.schema}
        child=subprocess.Popen([sys.executable,'-u','-c',source,*args],stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,text=True)
        try:
            import select
            self.assertTrue(select.select([child.stdout],[],[],15)[0],'child barrier timeout')
            line=child.stdout.readline().strip()
            self.assertEqual(line,'READY',child.stderr.read() if child.poll() is not None else line)
            child.send_signal(signal.SIGKILL)
            self.assertEqual(child.wait(timeout=10),-signal.SIGKILL)
        finally:
            if child.poll() is None: child.kill(); child.wait(timeout=10)
            child.stdout.close(); child.stderr.close()

    def count(self):
        return self.conn.execute('SELECT count(*) FROM paper_events').fetchone()[0]

    def test_uncommitted_archive_transaction_rolls_back_on_sigkill(self):
        self.kill_at_barrier("""
import os,time,psycopg
from paper_settings import Archive
conn=psycopg.connect(os.environ['OKX_TEST_POSTGRES_DSN'])
with conn.transaction():
    Archive(conn).record('decision',{'id':'uncommitted'})
    print('READY',flush=True)
    time.sleep(60)
""")
        self.assertEqual(self.count(),0)
        self.archive.record('decision',{'id':'uncommitted'})
        self.assertEqual(self.count(),1)

    def test_committed_event_replay_after_sigkill_is_idempotent(self):
        self.kill_at_barrier("""
import os,time,psycopg
from paper_settings import Archive
with psycopg.connect(os.environ['OKX_TEST_POSTGRES_DSN']) as conn:
    Archive(conn).record('decision',{'id':'committed'})
    print('READY',flush=True)
    time.sleep(60)
""")
        self.assertEqual(self.count(),1)
        self.archive.record('decision',{'id':'committed'})
        self.assertEqual(self.count(),1)

    def test_admin_replays_pending_after_committed_event_before_cursor(self):
        from paper_admin import Admin
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            cfg=json.loads(Path('paper_config.example.json').read_text())
            cfg['specifications_verified']=True
            path=root/'config.json'
            path.write_text(json.dumps(cfg))
            state=root/'state'
            admin=Admin(path,state,self.archive)
            scanner=admin.cycle.scanner
            scanner.finish_decision(scanner.begin_decision('signal'),'signal','accepted')
            admin.collect()
            self.kill_at_barrier("""
import os,time,sys,psycopg
from paper_admin import Admin
from paper_settings import Archive
with psycopg.connect(os.environ['OKX_TEST_POSTGRES_DSN']) as conn:
    archive=Archive(conn)
    admin=Admin(sys.argv[1],sys.argv[2],archive)
    for kind,payload in admin.pending: archive.record(kind,payload)
    print('READY',flush=True)
    time.sleep(60)
""",str(path),str(state))
            self.assertEqual(self.count(),1)
            restored=Admin(path,state,self.archive)
            self.assertTrue(restored.runtime.risk.halted)
            self.assertEqual(len(restored.pending),1)
            restored.flush()
            self.assertEqual(self.count(),1)
            self.assertEqual(json.loads(restored.journal.read_text()),[])

    def test_scanner_crash_before_archive_preserves_decision_and_attempt(self):
        from paper_admin import Admin
        for stage,reason in [('submit','submission_unconfirmed'),('result','reserved')]:
            with self.subTest(stage=stage),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                cfg=json.loads(Path('paper_config.example.json').read_text())
                cfg['capital']='10000'
                cfg['specifications_verified']=True
                inst=cfg['instruments']['BTC-USDT-SWAP']
                inst['rules']=[dict(strategy='momentum',bar='5m',enabled=True)]
                cfg['instruments']={'BTC-USDT-SWAP':inst}
                path=root/'config.json'
                path.write_text(json.dumps(cfg))
                state=root/'state'
                before=self.count()
                self.kill_at_barrier("""
import os,time,sys,psycopg
from decimal import Decimal as D
from paper_admin import Admin
from paper_settings import Archive
from strategy_router import Quote
with psycopg.connect(os.environ['OKX_TEST_POSTGRES_DSN']) as conn:
    c=Admin(sys.argv[1],sys.argv[2],Archive(conn))
    c.db_ok=True
    c.action('start')
    now=61*300000
    rows=[[i*300000,100+i,101+i,99+i,100+i,1,1,1,'1'] for i in range(61)]
    q=Quote(now,D('159.9'),D(160),'crypto',D(1),D(1),D(1),D(1))
    original=c.runtime.submit
    def submit(*args):
        d=original(*args)
        assert d.accepted,d
        if sys.argv[3]=='submit':
            print('READY',flush=True)
            time.sleep(60)
        return d
    c.runtime.submit=submit
    c.cycle.scanner.scan({('BTC-USDT-SWAP',300000):rows},{'BTC-USDT-SWAP':q},now)
    assert c.cycle.scanner.audit[-1][1]=='reserved'
    print('READY',flush=True)
    time.sleep(60)
""",str(path),str(state),stage)
                restored=Admin(path,state,self.archive)
                scanner=restored.cycle.scanner
                self.assertTrue(restored.runtime.risk.halted)
                self.assertEqual(scanner.audit[-1][1],reason)
                self.assertEqual(len(restored.runtime.sim.orders),1)
                self.assertEqual(scanner.journal.acknowledged(),0)
                restored.collect(); restored.flush()
                self.assertEqual(self.count(),before+1)
                self.assertEqual(scanner.journal.acknowledged(),1)
                again=Admin(path,state,self.archive)
                again.collect(); again.flush()
                self.assertEqual(self.count(),before+1)
                self.assertEqual(again.cycle.scanner.journal.session,scanner.journal.session)

    def test_admin_mixed_batch_crashes_at_each_publication_boundary(self):
        from paper_admin import Admin
        from decimal import Decimal as D
        from execution_sim import Order
        for stage in ('commit','cursor','ack'):
            with self.subTest(stage=stage),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                cfg=json.loads(Path('paper_config.example.json').read_text())
                cfg['specifications_verified']=True
                path=root/'config.json'
                path.write_text(json.dumps(cfg))
                state=root/'state'
                before=self.count()
                self.kill_at_barrier("""
import os,time,sys,psycopg
from decimal import Decimal as D
from execution_sim import Order
from paper_admin import Admin
from paper_settings import Archive
import paper_admin
with psycopg.connect(os.environ['OKX_TEST_POSTGRES_DSN'],autocommit=True) as conn:
    c=Admin(sys.argv[1],sys.argv[2],Archive(conn))
    r=c.runtime
    r.sim.submit(Order('fill-'+sys.argv[3],'BTC',1,D(1),0))
    for f in r.sim.tick('BTC',1,D(100),D(100),D(1)):
        r.ledger.apply(r.sim.orders[f.order_id],f)
    r.meta['BTC']=dict(entry='fill-'+sys.argv[3],stop='90',target='120',leverage='1',exit=None)
    r.marks['BTC']=D(100)
    r.persist()
    scanner=c.cycle.scanner
    scanner.finish_decision(scanner.begin_decision('signal-'+sys.argv[3]),'signal-'+sys.argv[3],'reserved')
    assert c.collect()
    def barrier():
        print('READY',flush=True)
        time.sleep(60)
    original=paper_admin.atomic_write
    def write(path,data):
        if path==c.cursor_path and sys.argv[3]=='commit': barrier()
        original(path,data)
        if path==c.cursor_path and sys.argv[3]=='cursor': barrier()
    paper_admin.atomic_write=write
    ack=scanner.journal.acknowledge
    def acknowledge(seq):
        ack(seq)
        if sys.argv[3]=='ack': barrier()
    scanner.journal.acknowledge=acknowledge
    c.flush()
""",str(path),str(state),stage)
                self.assertEqual(self.count(),before+2)
                restored=Admin(path,state,self.archive)
                self.assertTrue(restored.runtime.risk.halted)
                restored.drain()
                self.assertEqual(self.count(),before+2)
                self.assertEqual(restored.fill_offset,1)
                self.assertEqual(restored.cycle.scanner.journal.acknowledged(),1)
                self.assertEqual(json.loads(restored.journal.read_text()),[])
                again=Admin(path,state,self.archive)
                again.drain()
                self.assertEqual(self.count(),before+2)
                self.assertEqual(again.fill_offset,1)
                self.assertEqual(again.cycle.scanner.journal.acknowledged(),1)
