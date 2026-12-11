import unittest
from benchmark_reproducibility import METRICS, describe, summarize

class ReproducibilityTests(unittest.TestCase):
    def test_summary(self):
        samples=[]
        for mode in ("full","segmented"):
            for value in (1,2,3,4,5):
                samples.append(dict(mode=mode,trades=1,fills=2,checkpoints=2,
                                    result={"net":"1"},**{k:value for k in METRICS}))
        result=summarize(samples)
        for mode in ("full","segmented"):
            self.assertEqual(result[mode]["cpu_seconds"]["median"],3)
            self.assertEqual(result[mode]["cpu_seconds"]["minimum"],1)
            self.assertEqual(result[mode]["cpu_seconds"]["maximum"],5)
            self.assertAlmostEqual(result[mode]["cpu_seconds"]["stdev"],2.5**0.5)
        samples[-1]["result"]={"net":"2"}
        with self.assertRaisesRegex(ValueError,"financial result mismatch"):
            summarize(samples)

    def test_missing_metric_not_zero(self):
        self.assertIsNone(describe([1,None,3]))
