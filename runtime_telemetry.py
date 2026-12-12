"""Bounded, process-local observations; never a trading or recovery authority."""
import resource
import os
import subprocess
import sys
import time
from pathlib import Path
from collections import deque
from threading import RLock

def memory_metrics():
    """Counters are separate, overlapping categories; do not sum them."""
    result=dict(anonymous_bytes=None,cgroup_memory_bytes=None,cgroup_inactive_file_bytes=None,
                cgroup_anon_bytes=None,cgroup_file_bytes=None,cgroup_shmem_bytes=None,
                cgroup_slab_reclaimable_bytes=None,cgroup_slab_unreclaimable_bytes=None,
                cgroup_working_set_bytes=None,cgroup_version=None)
    if sys.platform!='linux': return result
    try:
        for line in Path('/proc/self/smaps_rollup').read_text().splitlines():
            if line.startswith('Anonymous:'): result['anonymous_bytes']=int(line.split()[1])*1024
    except (OSError,ValueError,IndexError): pass
    try:
        for line in Path('/proc/self/cgroup').read_text().splitlines():
            _,controllers,relative=line.split(':',2)
            if controllers=='':
                root=Path('/sys/fs/cgroup'); version=2; usage='memory.current'
            elif 'memory' in controllers.split(','):
                root=Path('/sys/fs/cgroup/memory'); version=1; usage='memory.usage_in_bytes'
            else: continue
            directory=(root/relative.lstrip('/')).resolve()
            if not directory.is_relative_to(root): continue
            counters={k:int(v) for k,v in (s.split() for s in (directory/'memory.stat').read_text().splitlines())}
            current=int((directory/usage).read_text())
            def value(v2,v1): return counters.get(v2 if version==2 else v1)
            inactive=value('inactive_file','total_inactive_file')
            result.update(cgroup_version=version,cgroup_memory_bytes=current,cgroup_inactive_file_bytes=inactive,
                cgroup_anon_bytes=value('anon','total_rss'),cgroup_file_bytes=value('file','total_cache'),
                cgroup_shmem_bytes=value('shmem','total_shmem'),
                cgroup_slab_reclaimable_bytes=value('slab_reclaimable','total_slab_reclaimable'),
                cgroup_slab_unreclaimable_bytes=value('slab_unreclaimable','total_slab_unreclaimable'),
                cgroup_working_set_bytes=None if inactive is None else max(0,current-inactive))
            break
    except (OSError,ValueError,IndexError): pass
    return result

def process_metrics():
    # ru_maxrss is bytes on macOS and KiB on Linux. It is a high-water mark,
    # not current resident memory. CPU time is process-wide, not thread CPU.
    usage=resource.getrusage(resource.RUSAGE_SELF)
    result=dict(cpu_seconds=usage.ru_utime+usage.ru_stime,
                peak_rss_bytes=int(usage.ru_maxrss*(1 if sys.platform=='darwin' else 1024)) if sys.platform in ('darwin','linux') else None,
                rss_bytes=None,write_bytes=None,output_blocks=int(usage.ru_oublock))
    if sys.platform=='linux':
        try:
            for line in Path('/proc/self/status').read_text().splitlines():
                if line.startswith('VmRSS:'):
                    result['rss_bytes']=int(line.split()[1])*1024
                    break
        except (OSError,ValueError,IndexError): pass
        try:
            for line in Path('/proc/self/io').read_text().splitlines():
                if line.startswith('write_bytes:'):
                    result['write_bytes']=int(line.split()[1])
                    break
        except (OSError,ValueError,IndexError): pass
    elif sys.platform=='darwin':
        # macOS ps reports resident size in KiB; no shell or external dependency.
        try:
            raw=subprocess.check_output(['/bin/ps','-o','rss=','-p',str(os.getpid())],timeout=1,stderr=subprocess.DEVNULL,text=True)
            rss=int(raw.strip())
            if rss>=0: result['rss_bytes']=rss*1024
        except (OSError,ValueError,subprocess.SubprocessError): pass
    result.update(memory_metrics())
    return result

class RuntimeTelemetry:
    WINDOW=256
    def __init__(self):
        self.lock=RLock(); self.samples=deque(maxlen=self.WINDOW)
        self.successes=0; self.failures=0; self.last_ms=None; self.process=None; self.checkpoint_bytes=None; self.cache_metrics=None
    def checkpoint(self,started_ns,success,size=None):
        duration=(time.monotonic_ns()-started_ns)/1_000_000
        with self.lock:
            self.last_ms=duration
            if success:
                self.successes+=1; self.samples.append(duration)
                self.checkpoint_bytes=size
            else: self.failures+=1
    def sample(self):
        try: measured=process_metrics()
        except (OSError,ValueError,OverflowError): return
        try: measured['working_cache']=self.cache_metrics() if self.cache_metrics is not None else None
        except (OSError,ValueError): measured['working_cache']=None
        now=time.monotonic()
        measured.update(cpu_percent_one_core=None,write_bytes_per_second=None)
        with self.lock:
            if self.process is not None:
                previous,old=self.process
                elapsed=now-previous
                if elapsed>0:
                    cpu=measured['cpu_seconds']-old['cpu_seconds']
                    if cpu>=0: measured['cpu_percent_one_core']=100*cpu/elapsed
                    if measured['write_bytes'] is not None and old['write_bytes'] is not None:
                        written=measured['write_bytes']-old['write_bytes']
                        if written>=0: measured['write_bytes_per_second']=written/elapsed
            self.process=(now,measured)
    def snapshot(self):
        with self.lock:
            ordered=sorted(self.samples)
            p95=ordered[(95*len(ordered)+99)//100-1] if ordered else None
            stamp,process=self.process if self.process is not None else (None,None)
            return dict(window=self.WINDOW,checkpoint_successes=self.successes,checkpoint_failures=self.failures,
                        checkpoint_samples=len(ordered),checkpoint_last_ms=self.last_ms,checkpoint_p95_ms=p95,checkpoint_bytes=self.checkpoint_bytes,
                        process_sample_age_ms=None if stamp is None else int((time.monotonic()-stamp)*1000),
                        process=None if process is None else dict(process))
