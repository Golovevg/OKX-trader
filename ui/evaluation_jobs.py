"""Queue frozen evaluations, separate from validation rankings."""
import json
import uuid
import time
from datetime import datetime,timezone
from research_jobs import job_dir,inputs,event,freeze_inputs,queue_transaction,create_job_directory,verified_result
from evaluation_protocol import freeze,SCENARIOS
from okx_reference import timestamp

def enqueue_evaluation(ident,kind,scenario):
    if kind not in ("stress","holdout") or scenario not in SCENARIOS or (kind=="holdout" and scenario!="baseline"):
        raise ValueError("Invalid evaluation mode")
    with queue_transaction() as (c,created):
        c.execute("CREATE TABLE IF NOT EXISTS evaluation_seals (lock_hash TEXT PRIMARY KEY, job_id TEXT NOT NULL)")
        c.execute("CREATE TABLE IF NOT EXISTS holdout_windows (instrument TEXT NOT NULL, start_ms INTEGER NOT NULL, end_ms INTEGER NOT NULL, job_id TEXT NOT NULL, PRIMARY KEY(instrument,start_ms,end_ms))")
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT experiment_id,status,summary FROM research_jobs WHERE id=?",(ident,)).fetchone()
        if row is None or row[1]!="completed":raise ValueError("Completed validation required")
        p=verified_result(ident,json.loads(row[2]) if row[2] else None)
        plan=json.loads(c.execute("SELECT payload FROM experiments WHERE id=?",(row[0],)).fetchone()[0])
        lock=freeze(p,holdout_end=plan["end_exclusive"]);f=lock["frozen"]
        begin=timestamp(f["holdout_start"]) if kind=="holdout" else f["validation_start_ms"]
        end=timestamp(plan["end_exclusive"]) if kind=="holdout" else f["validation_end_ms"]
        start=begin-f["warmup"]*300000
        def iso(t):return datetime.fromtimestamp(t/1000,timezone.utc).isoformat()
        root=inputs()
        entries=json.loads((root/"evaluation_inputs.json").read_text())[kind]
        instruments={}
        def checked(value):
            path=(root/value).resolve()
            if not path.is_relative_to(root) or not path.is_file():raise ValueError("Missing or unsafe evaluation input")
            return str(path)
        for name,spec in f["instruments"].items():
            e=entries[name]
            item={"spec":spec["spec"],"candles":checked(e["candles"])}
            if spec["spec"]["market"]=="swap":
                item.update(funding=checked(e["funding"]),calendar=checked(e["calendar"]))
            elif spec["spec"]["market"]=="margin":item["borrow_per_bar"]=spec["borrow_per_bar"]
            instruments[name]=item
        if c.execute("SELECT COUNT(*) FROM research_jobs WHERE status IN ('queued','running','cancelling')").fetchone()[0]>=140:raise ValueError("Queue capacity reached")
        new=uuid.uuid4().hex
        if kind=="holdout":
            if c.execute("SELECT 1 FROM evaluation_seals WHERE lock_hash=?",(lock["sha256"],)).fetchone():raise ValueError("Holdout already consumed for this lock")
            # Backfill prior seals, fail closed if their evidence is missing.
            for (old,) in c.execute("SELECT job_id FROM evaluation_seals").fetchall():
                if c.execute("SELECT 1 FROM holdout_windows WHERE job_id=?",(old,)).fetchone():continue
                previous=json.loads((job_dir()/old/"manifest.json").read_text())
                a=timestamp(previous["holdout_start"]);b=timestamp(previous["end"])
                if previous.get("evaluation",{}).get("kind")!="holdout" or a>=b:raise ValueError("Invalid previous holdout evidence")
                for name in previous["instruments"]:
                    c.execute("INSERT OR IGNORE INTO holdout_windows VALUES (?,?,?,?)",(name,a,b,old))
            for name in instruments:
                if c.execute("SELECT 1 FROM holdout_windows WHERE instrument=? AND start_ms<? AND end_ms>?",(name,end,begin)).fetchone():
                    raise ValueError("Overlapping holdout already consumed for instrument")
            for name in instruments:
                c.execute("INSERT INTO holdout_windows VALUES (?,?,?,?)",(name,begin,end,new))
            c.execute("INSERT INTO evaluation_seals VALUES (?,?)",(lock["sha256"],new))
        manifest={"mode":"scenario","start":iso(start),"end":iso(end),"holdout_start":f["holdout_start"],"instruments":instruments,"candidates":[f["candidate"]],"settings":{"initial":f["initial"],"warmup":f["warmup"]},"limits":f["limits"],"evaluation":{"kind":kind,"scenario":scenario,"lock":lock,"source_job":ident}}
        freeze_inputs(manifest)
        dest=create_job_directory(new,created)
        (dest/"manifest.json").write_text(json.dumps(manifest,allow_nan=False))
        now=time.time()
        c.execute("INSERT INTO research_jobs VALUES (?,?,?,?,?,?,?)",(new,row[0],"queued",now,now,None,None))
        event(c,new,"queued",kind+" / "+scenario+" / "+ident)
        return {"id":new,"status":"queued","kind":kind,"lock":lock["sha256"]}
