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

