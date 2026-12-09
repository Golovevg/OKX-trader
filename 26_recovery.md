# Stage 26: offline recovery
Use recovery.save(path, simulator) at explicit checkpoints and recovery.restore(path) to load a halted simulator and the source path. Single writer only. Backup may be stale; do not resume execution automatically. No integration with launchd or PostgreSQL yet. Tests: python -m unittest discover -v (144 passed on Linux). No live trading or market data.
