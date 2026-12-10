"""Container-only local paper dashboard. No credentials or private order transport."""
import argparse
import fcntl
import signal
import threading
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path

from paper_dashboard import Dashboard, dashboard_handler


@contextmanager
def exclusive_state(directory):
    """Prevent two instances of this launcher from writing one checkpoint."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / '.docker-paper.lock').open('a+b') as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError('paper state already locked by another instance') from exc
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def make_server(config, directory, port=8765):
    console = Dashboard(config, directory)
    # The existing Host allowlist still permits only 127.0.0.1:<port>.
    # Compose publishes the internal wildcard bind on host loopback only.
    server = ThreadingHTTPServer(('0.0.0.0', port), dashboard_handler(console))
    return console, server


def run(config, directory):
    with exclusive_state(directory):
        console, server = make_server(config, directory)
        stop = threading.Event()

        failures=[]
        def worker():
            try:
                while not stop.is_set():
                    console.step()
                    stop.wait(console.config['interval'])
            except Exception as exc:
                failures.append(type(exc).__name__)
                stop.set()
                server.shutdown()

        def terminate(signum, frame):
            raise KeyboardInterrupt

        previous = signal.signal(signal.SIGTERM, terminate)
        thread = threading.Thread(target=worker, daemon=True)
        try:
            thread.start()
            print('Local paper simulation only; entries initially paused.', flush=True)
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()
            server.server_close()
            # Retain exclusive lock until the worker actually exits; no second writer.
            thread.join()
            signal.signal(signal.SIGTERM, previous)
        if failures:raise RuntimeError("Paper worker failed: "+failures[0])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--config', required=True)
    p.add_argument('--directory', required=True)
    a = p.parse_args()
    run(a.config, a.directory)


if __name__ == '__main__':
    main()
