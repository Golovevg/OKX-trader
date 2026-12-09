# macOS local dashboard service

On Intel macOS with Python 3.11+ installed:

```sh
bash setup_macos.sh
.venv/bin/python -m pip install streamlit pandas
.venv/bin/python mac_service.py preview
.venv/bin/python mac_service.py install
.venv/bin/python mac_service.py status
```

Open http://127.0.0.1:8501 on the Mac. Stop with `.venv/bin/python mac_service.py stop`; this unloads the agent for the current login only. To disable subsequent logins, stop it and remove `~/Library/LaunchAgents/local.okx.research.dashboard.plist`.

This user LaunchAgent starts at login, not before login, and restarts the dashboard after abnormal exit. The dashboard reads local research JSON files only. No trading services, credentials or automatic research runs are enabled. Logs are written to logs/dashboard.stdout.log and logs/dashboard.stderr.log; log rotation remains outstanding. Installation and actual launchctl behavior require macOS verification. Dependencies are not locked; resolve and pin them after checking the target macOS and architecture. Linux tests verify plist construction and platform guard, not a running dashboard. Full suite: 139 tests passed; shell syntax and plist preview checked.
