import json
import unittest
import tempfile
import subprocess
import sys
from pathlib import Path
from tools.genesis_smotryashchiy import assess_io_shadow, digest

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "research/smotryashchiy/r2"

def setUpModule():
    global FIX, _fixture_tmp
    _fixture_tmp = tempfile.TemporaryDirectory()
    generator = FIX / "generate_development_cases.py"
    FIX = Path(_fixture_tmp.name)
    copy = FIX / generator.name
    copy.write_bytes(generator.read_bytes())
    subprocess.run([sys.executable, str(copy)], check=True)

def tearDownModule():
    _fixture_tmp.cleanup()

def run_cases():
    cases = json.loads((FIX / "FEATURES.json").read_text())
    gold = json.loads((FIX / "DEVELOPMENT_LABELS.json").read_text())
    assert len(cases) == len(gold) == len({x["case_id"] for x in cases})
    assert set(gold) == {x["case_id"] for x in cases}
    rows = []
    for c in cases:
        assert set(c) == {"case_id", "packet", "catalog"}
        actual = assess_io_shadow(c["packet"], trusted_catalog=c["catalog"])
        expected = gold[c["case_id"]]
        passed = (actual["verdict"] == expected["verdict"]
                  and actual["independent_components"] == expected["components"]
                  and actual["authority"] is False
                  and actual["external_effect"] is False
                  and actual["knowledge_write"] is False
                  and actual["consciousness"] == "UNKNOWN")
        rows.append({"case_id": c["case_id"], "actual": actual,
                     "expected": expected, "pass": passed})
    return rows

class WatcherR2(unittest.TestCase):
    def test_frozen_development_cases(self):
        for row in run_cases():
            with self.subTest(case=row["case_id"]):
                self.assertTrue(row["pass"], row)

    def test_input_not_mutated(self):
        c = json.loads((FIX / "FEATURES.json").read_text())[0]
        before = digest(c)
        assess_io_shadow(c["packet"], trusted_catalog=c["catalog"])
        self.assertEqual(before, digest(c))

    def test_untrusted_packet_catalog_cannot_grant_authority(self):
        c = json.loads((FIX / "FEATURES.json").read_text())[0]
        c["packet"]["trusted_catalog"] = c["catalog"]
        self.assertEqual(assess_io_shadow(c["packet"], trusted_catalog={})["verdict"], "INVALID_INPUT")

if __name__ == "__main__":
    unittest.main()
