import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import HTTPError

from docker_paper import exclusive_state, make_server


class DockerPaperTests(unittest.TestCase):
    def test_exclusive_lock_and_release(self):
        with tempfile.TemporaryDirectory() as d:
            with exclusive_state(d):
                with self.assertRaises(RuntimeError):
                    with exclusive_state(d):
                        pass
            with exclusive_state(d):
                pass

    def test_native_and_container_share_state_lock(self):
        from paper_console import exclusive_state as native
        with tempfile.TemporaryDirectory() as d:
            for first,second in ((native,exclusive_state),(exclusive_state,native)):
                with first(d):
                    with self.assertRaises(RuntimeError):
                        with second(d):
                            self.fail("second writer acquired the state")
                with second(d):
                    pass

    def test_legacy_container_lock_blocks_new_writers_without_leak(self):
        import fcntl
        from paper_console import exclusive_state as native
        with tempfile.TemporaryDirectory() as d:
            with (Path(d)/'.docker-paper.lock').open('a') as legacy:
                fcntl.flock(legacy,fcntl.LOCK_EX|fcntl.LOCK_NB)
                for launcher in (native,exclusive_state):
                    with self.assertRaises(RuntimeError):
                        with launcher(d):
                            self.fail("legacy writer still running")
                    with (Path(d)/'.engine.lock').open('a') as probe:
                        fcntl.flock(probe,fcntl.LOCK_EX|fcntl.LOCK_NB)
                        fcntl.flock(probe,fcntl.LOCK_UN)
            with native(d):
                with (Path(d)/'.docker-paper.lock').open('a') as legacy:
                    with self.assertRaises(BlockingIOError):
                        fcntl.flock(legacy,fcntl.LOCK_EX|fcntl.LOCK_NB)

    def test_reject_unverified_config(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            c = json.loads(Path('paper_config.example.json').read_text())
            c['specifications_verified'] = False
            cfg = p / 'config.json'
            cfg.write_text(json.dumps(c))
            with self.assertRaises(ValueError):
                make_server(cfg, p / 'state', 0)

    def test_container_http_and_paused_gate(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            c = json.loads(Path('paper_config.example.json').read_text())
            c['specifications_verified'] = True  # fixture only, no network
            cfg = p / 'config.json'
            cfg.write_text(json.dumps(c))
            console, server = make_server(cfg, p / 'state', 0)
            with server:
                self.assertEqual(server.server_address[0], '0.0.0.0')
                self.assertTrue(console.snapshot()['paused'])
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    url = f'http://127.0.0.1:{server.server_port}/'
                    with urlopen(url, timeout=3) as response:
                        self.assertIn(b'simulation only', response.read())
                    for request in (Request(url, headers={'Host': 'external.invalid'}),
                                    Request(url, data=b'token=wrong&action=start')):
                        with self.assertRaises(HTTPError) as ctx:
                            urlopen(request, timeout=3)
                        self.assertEqual(ctx.exception.code, 403)
                    self.assertTrue(console.snapshot()['paused'])
                finally:
                    server.shutdown()
                    thread.join(timeout=3)
