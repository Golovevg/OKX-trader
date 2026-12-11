import unittest
from benchmark_runtime import nearest_rank_p95

class BenchmarkLatencyTests(unittest.TestCase):
    def test_nearest_rank_p95(self):
        for n in (1,2,3,19,20,21,99,100,101):
            with self.subTest(n=n):
                self.assertEqual(nearest_rank_p95(list(range(n,0,-1))), (95*n+99)//100)
        with self.assertRaises(ValueError):
            nearest_rank_p95([])
