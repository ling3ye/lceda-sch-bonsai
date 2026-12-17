"""python3 tests/test_corrections.py"""

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from corrections import run
from groups import read, validate


class CorrectionTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "override.json"
        self.source = read(ROOT / "evals/groups/source.json")
        self.draft = read(ROOT / "evals/groups/draft.json")
        self.original = validate(self.source, self.draft)
        self.first = self.analyze(move=["C3", "interface"], lock=True)

    def analyze(self, **kwargs):
        return run(self.source, self.draft, self.path, **kwargs)

    def test_cycle(self):
        result = self.first["analysis"]
        self.assertEqual(result["groups"][0]["members"], ["J1", "C3"])
        self.assertEqual(result["groups"][1], self.original["groups"][1])
        self.assertEqual(result["pending"], [])
        self.assertEqual(self.analyze(), self.first)
        self.assertEqual(self.analyze(undo=True)["analysis"], self.original)
        self.assertEqual(self.analyze()["analysis"], self.original)
        self.assertFalse(read(self.path)["active"])

    def test_pending_reasons_follow_members(self):
        self.draft["pending"].append("R8")
        self.draft["groups"][1]["members"].remove("R8")
        reasons = {"C3": "只共享电源轨", "R8": "待确认通道"}
        self.draft["pending_reasons"] = reasons.copy()
        for _ in range(2):
            result = self.analyze()["analysis"]
            self.assertEqual(result["pending"], ["R8"])
            self.assertEqual(result["pending_reasons"], {"R8": reasons["R8"]})
        self.assertEqual(self.analyze(undo=True)["analysis"]["pending_reasons"], reasons)

    def test_recomputed_members(self):
        a, b = self.draft["groups"]
        a["members"] = ["R8"]
        b["members"].remove("R8")
        b["members"].extend(["C3", "J1"])
        self.draft["pending"] = []
        result = self.analyze()
        self.assertEqual(result["analysis"]["groups"][0]["members"], ["J1", "C3"])
        self.assertEqual(result["analysis"]["pending"], ["R8"])
        self.assertIn("R8", result["warnings"][0])
        self.assertIn("R8", result["analysis"]["pending_reasons"])

    def test_project_isolation(self):
        self.source["project"] = self.draft["project"] = "other"
        for args in ({}, {"undo": True}):
            with self.assertRaisesRegex(ValueError, "project"):
                self.analyze(**args)
        other = run(self.source, self.draft, self.path.with_name("other.json"))
        self.assertEqual(other["analysis"]["pending"], ["C3"])

    def test_removed(self):
        del self.source["parts"]["C3"]
        for ends in self.source["nets"].values():
            ends[:] = [p for p in ends if not p.startswith("C3.")]
        with self.assertRaisesRegex(ValueError, "失效.*C3"):
            self.analyze()
        self.assertTrue(read(self.path)["active"])
        self.draft["pending"] = []
        self.assertFalse(self.analyze(undo=True)["override"]["active"])

    def test_changed_pin_on_locked_member(self):
        self.source["nets"]["VCC"].remove("J1.1")
        self.source["nets"]["N17"].append("J1.1")
        with self.assertRaisesRegex(ValueError, "失效.*J1"):
            self.analyze()

    def test_changed_value(self):
        self.source["parts"]["C3"] = "10nF"
        with self.assertRaisesRegex(ValueError, "失效.*C3"):
            self.analyze()

    def test_unrelated_change(self):
        self.source["parts"]["R7"] = "2k"
        result = self.analyze()
        self.assertIn("R7", result["warnings"][0])
        self.assertEqual(result["analysis"], self.first["analysis"])

    def test_order(self):
        self.source["nets"]["VCC"].reverse()
        self.source["parts"] = dict(reversed(self.source["parts"].items()))
        self.draft["groups"].reverse()
        self.assertEqual(self.analyze()["analysis"]["groups"][1]["members"], ["J1", "C3"])

    def test_missing_group(self):
        self.draft["groups"][0]["id"] = "new"
        with self.assertRaisesRegex(ValueError, "失效.*interface"):
            self.analyze()

    def test_no_silent_replacement(self):
        with self.assertRaisesRegex(ValueError, "先撤销"):
            self.analyze(move=["C3", "indicators"])
        self.assertEqual(self.analyze(), self.first)

    def test_unlocked(self):
        self.analyze(undo=True)
        self.analyze(move=["C3", "interface"])
        self.draft["groups"][0]["members"].append("R7")
        self.draft["groups"][1]["members"].remove("R7")
        result = self.analyze()["analysis"]
        self.assertEqual(result["groups"][0]["members"], ["J1", "R7", "C3"])

    def test_invalid_draft_does_not_save_undo(self):
        self.draft["pending"] = []
        with self.assertRaisesRegex(ValueError, "遗漏"):
            self.analyze(undo=True)
        self.assertTrue(read(self.path)["active"])


if __name__ == "__main__":
    unittest.main()
