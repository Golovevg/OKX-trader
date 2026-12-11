import unittest
from audit_mutation import MUTATIONS,BYPASS_UNAVAILABLE,gate_failures

class GateTests(unittest.TestCase):
    def report(self):
        return {name:{"results":[{"id":m[0],"status":("anchor_unavailable" if name=="bypass" and m[0] in BYPASS_UNAVAILABLE else "killed")} for m in MUTATIONS]} for name in ("main","bypass","g1")}
    def test_accepts_only_expected_bypass_exclusions(self):
        r=self.report()
        self.assertEqual(gate_failures(r),[])
        for name in ("g1","bypass"):
            for status in ("survived","anchor_unavailable","error","timeout","baseline_failed"):
                r=self.report()
                r[name]["results"][0]["status"]=status
                self.assertTrue(gate_failures(r),(name,status))
    def test_missing_duplicate_and_unknown_inventory(self):
        for kind in ("missing","duplicate","unknown"):
            r=self.report()
            rows=r["g1"]["results"]
            if kind=="missing":rows.pop()
            elif kind=="duplicate":rows[-1]=dict(rows[0])
            else:rows[-1]["id"]="unknown"
            self.assertTrue(gate_failures(r),kind)
    def test_baseline_survivor_allowed_but_infrastructure_not(self):
        r=self.report()
        r["main"]["results"][0]["status"]="survived"
        self.assertEqual(gate_failures(r),[])
        r["main"]["results"][0]["status"]="error"
        self.assertTrue(gate_failures(r))
    def test_bypass_allowlist_never_allows_survivors(self):
        r=self.report()
        row=next(x for x in r["bypass"]["results"] if x["id"] in BYPASS_UNAVAILABLE)
        row["status"]="survived"
        self.assertTrue(gate_failures(r))
