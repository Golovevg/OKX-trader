import unittest
from unittest.mock import patch
from runtime_telemetry import RuntimeTelemetry,process_metrics

class TelemetryTests(unittest.TestCase):
    def test_window_is_bounded_and_p95_excludes_failures(self):
        t=RuntimeTelemetry()
        for i in range(300):
            with patch('runtime_telemetry.time.monotonic_ns',return_value=i*1000000):
                t.checkpoint(0,True,100)
        with patch('runtime_telemetry.time.monotonic_ns',return_value=1000000000):
            t.checkpoint(0,False)
        s=t.snapshot()
        self.assertEqual(s['checkpoint_successes'],300)
        self.assertEqual(s['checkpoint_failures'],1)
        self.assertEqual(s['checkpoint_samples'],256)
        self.assertEqual(s['checkpoint_p95_ms'],287)
        self.assertEqual(s['checkpoint_bytes'],100)
    def test_rate_uses_actual_sample_interval_and_missing_disk_stays_unknown(self):
        t=RuntimeTelemetry()
        a=dict(cpu_seconds=1.,peak_rss_bytes=2000,rss_bytes=None,write_bytes=None,output_blocks=1)
        b={**a,'cpu_seconds':2.,'output_blocks':2}
        with patch('runtime_telemetry.process_metrics',side_effect=[a,b]),patch('runtime_telemetry.time.monotonic',side_effect=[10.,12.]):
            t.sample(); t.sample()
        s=t.snapshot()['process']
        self.assertEqual(s['cpu_percent_one_core'],50.)
        self.assertIsNone(s['write_bytes_per_second'])
    def test_resource_measurement_has_real_peak_and_cpu(self):
        m=process_metrics()
        self.assertGreater(m['peak_rss_bytes'],0)
        self.assertGreaterEqual(m['cpu_seconds'],0)

    def test_macos_rss_uses_kib_and_timeout_is_unknown(self):
        import subprocess
        with patch('runtime_telemetry.sys.platform','darwin'),patch('runtime_telemetry.subprocess.check_output',return_value='  12345\n') as ps:
            m=process_metrics()
            self.assertEqual(m['rss_bytes'],12345*1024)
            self.assertIsNone(m['write_bytes'])
            self.assertEqual(ps.call_args.kwargs['timeout'],1)
        with patch('runtime_telemetry.sys.platform','darwin'),patch('runtime_telemetry.subprocess.check_output',side_effect=subprocess.TimeoutExpired('ps',1)):
            self.assertIsNone(process_metrics()['rss_bytes'])
