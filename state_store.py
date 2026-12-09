"""Research-only PostgreSQL storage; no credentials or trading execution."""
import hashlib
import json
from pathlib import Path


def canonical(payload):
    if not isinstance(payload, dict) or payload.get('mode') != 'scenario_only':
        raise ValueError('only scenario research results allowed')
    return json.dumps(payload, sort_keys=True, separators=(',', ':'), allow_nan=False, ensure_ascii=False)


class StateStore:
    def __init__(self, connection):
        self.connection = connection

    def migrate(self):
        with self.connection.transaction(), self.connection.cursor() as cur:
            cur.execute('SELECT pg_advisory_xact_lock(583491260)')
            cur.execute(Path(__file__).with_name('state_schema.sql').read_text(encoding='utf-8'))

    def save_result(self, payload):
        encoded = canonical(payload)
        key = hashlib.sha256(encoded.encode('utf-8')).hexdigest()
        with self.connection.transaction(), self.connection.cursor() as cur:
            cur.execute('INSERT INTO research_runs(run_id,payload) VALUES (%s,%s::jsonb) ON CONFLICT DO NOTHING', (key, encoded))
        return key

    def status(self):
        with self.connection.transaction(), self.connection.cursor() as cur:
            cur.execute('SELECT revision,paused,mode FROM system_state WHERE singleton=TRUE')
            row = cur.fetchone()
            if row is None or row[2] != 'research':
                raise RuntimeError('unsafe or missing system state')
            return dict(zip(('revision','paused','mode'), row))

    def set_paused(self, paused, expected_revision, actor):
        if type(paused) is not bool or type(expected_revision) is not int or expected_revision < 0 or not isinstance(actor,str) or not 1 <= len(actor.strip()) <= 128:
            raise ValueError('invalid state change')
        with self.connection.transaction(), self.connection.cursor() as cur:
            cur.execute("UPDATE system_state SET paused=%s, revision=revision+1, updated_at=now() WHERE singleton=TRUE AND mode='research' AND revision=%s RETURNING revision", (paused,expected_revision))
            row = cur.fetchone()
            if row is None:
                raise RuntimeError('stale or missing state')
            cur.execute('INSERT INTO system_audit(revision,paused,actor) VALUES (%s,%s,%s)', (row[0],paused,actor.strip()))
            return row[0]


def main():
    import argparse
    import os
    import psycopg
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['init','status','import-result'])
    p.add_argument('--result',type=Path)
    a=p.parse_args()
    if a.action=='import-result' and a.result is None:
        p.error('--result required')
    with psycopg.connect(os.environ['OKX_RESEARCH_DSN'], autocommit=True) as conn:
        store=StateStore(conn)
        if a.action=='init': store.migrate()
        elif a.action=='status': print(json.dumps(store.status()))
        else: print(store.save_result(json.loads(a.result.read_text(encoding='utf-8'))))

if __name__=='__main__': main()
