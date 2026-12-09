"""Install a local read-only dashboard LaunchAgent. Never starts trading."""
import argparse
import os
import plistlib
import subprocess
import sys
import tempfile
from pathlib import Path

LABEL = 'local.okx.research.dashboard'

def configuration(root):
    root = Path(root).resolve()
    return {'Label': LABEL, 'ProgramArguments': [str(root/'.venv/bin/python'), '-m', 'streamlit', 'run', str(root/'dashboard.py'), '--server.address=127.0.0.1', '--server.port=8501', '--server.headless=true', '--browser.gatherUsageStats=false'], 'WorkingDirectory': str(root), 'RunAtLoad': True, 'KeepAlive': {'SuccessfulExit': False}, 'ThrottleInterval': 30, 'StandardOutPath': str(root/'logs/dashboard.stdout.log'), 'StandardErrorPath': str(root/'logs/dashboard.stderr.log')}

def install(root):
    if sys.platform != 'darwin': raise RuntimeError('macOS required')
    root = Path(root).resolve()
    python = root/'.venv/bin/python'
    if not (root/'dashboard.py').is_file() or not python.is_file(): raise ValueError('run setup_macos.sh first')
    subprocess.run([str(python), '-c', 'import streamlit, pandas'], check=True)
    (root/'logs').mkdir(exist_ok=True)
    folder = Path.home()/'Library/LaunchAgents'; folder.mkdir(parents=True, exist_ok=True)
    path = folder/(LABEL+'.plist')
    domain = f'gui/{os.getuid()}'
    if subprocess.run(['launchctl','print',domain+'/'+LABEL],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode == 0:
        subprocess.run(['launchctl','bootout',domain+'/'+LABEL],check=True)
    fd, tmp = tempfile.mkstemp(dir=folder)
    try:
        with os.fdopen(fd,'wb') as f: plistlib.dump(configuration(root),f)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
    subprocess.run(['launchctl','bootstrap',domain,str(path)],check=True)
    return path

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('action',choices=['preview','install','status','stop']); a=p.parse_args()
    root=Path(__file__).resolve().parent
    if a.action=='preview': print(plistlib.dumps(configuration(root)).decode()); return
    if sys.platform!='darwin': p.error('macOS required')
    if a.action=='install': print(install(root)); return
    cmd='print' if a.action=='status' else 'bootout'
    subprocess.run(['launchctl',cmd,f'gui/{os.getuid()}/{LABEL}'],check=True)

if __name__=='__main__': main()
