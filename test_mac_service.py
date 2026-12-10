import plistlib
import unittest
from unittest.mock import patch
from pathlib import Path
from mac_service import configuration, install, LABEL

class ServiceTests(unittest.TestCase):
    def test_roundtrip(self):
        c=configuration('/tmp/research folder')
        self.assertEqual(plistlib.loads(plistlib.dumps(c)),c)
        self.assertEqual(c['Label'],LABEL)
        self.assertEqual(c['WorkingDirectory'],str(Path('/tmp/research folder').resolve()))
    def test_local_only(self):
        c=configuration('/tmp/research')
        self.assertIn('--server.address=127.0.0.1',c['ProgramArguments'])
        self.assertNotIn('EnvironmentVariables',c)
        self.assertTrue(c['ProgramArguments'][4].endswith('/dashboard.py'))
    def test_restart_policy(self):
        c=configuration('/tmp/research')
        self.assertTrue(c['RunAtLoad']); self.assertEqual(c['KeepAlive'],{'SuccessfulExit':False}); self.assertGreaterEqual(c['ThrottleInterval'],30)
    def test_nonmac_refused(self):
        with patch('mac_service.sys.platform','linux'), self.assertRaises(RuntimeError): install('/tmp/research')
