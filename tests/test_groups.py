"""python3 tests/test_groups.py"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from groups import read, validate

DATA = ROOT / "evals/groups"


class GroupTests(unittest.TestCase):
    def setUp(self):
        self.source = read(DATA / "source.json")
        self.draft = read(DATA / "draft.json")
        self.interface, self.leds = self.draft["groups"]

    def test_independent_branches(self):
        result = validate(self.source, self.draft)
        self.assertEqual(result["pending"], ["C3"])
        self.assertEqual(result["groups"][1]["cross_nets"], ["GND", "VCC"])
        self.assertNotIn("cross_nets", self.leds)
        self.source["nets"]["VCC"].remove("C3.1")
        self.source["nets"]["N18"].append("C3.1")
        self.assertIn("N18", validate(self.source, result)["groups"][1]["cross_nets"])

    def test_duplicate_entity(self):
        self.interface["members"].append("D3")
        with self.assertRaisesRegex(ValueError, "D3.*interface.*indicators"):
            validate(self.source, self.draft)

    def test_missing_unknown_and_invalid(self):
        self.draft["pending"] = ["C4"]
        self.leds["pins"].append("D3.9")
        with self.assertRaises(ValueError) as err:
            validate(self.source, self.draft)
        for item in ("C3", "C4", "indicators", "D3.9"):
            self.assertIn(item, str(err.exception))

    def test_pending_is_exclusive(self):
        self.draft["pending"].append("J1")
        with self.assertRaisesRegex(ValueError, "J1.*pending.*interface"):
            validate(self.source, self.draft)

    def test_reason_for_assigned_part(self):
        self.draft["pending_reasons"] = {"J1": "归属未知"}
        with self.assertRaisesRegex(ValueError, "pending_reasons.*J1"):
            validate(self.source, self.draft)

    def test_multi_output(self):
        self.source["parts"]["U1"] = "双路输出"
        self.source["nets"]["A"] = ["U1.1", "R7.1"]
        self.source["nets"]["B"] = ["U1.2", "R8.1"]
        self.source["nets"]["VCC"] = ["J1.1", "C3.1", "U1.3"]
        self.draft["groups"] = [
            dict(self.interface, id="driver", members=["J1", "U1"], pins=["U1.3"],
                 function="驱动", evidence="U1.3 接 VCC"),
            dict(self.leds, id="a", members=["R7", "D2"], pins=["U1.1", "R7.1"],
                 function="指示 A", evidence="U1.1 经 A 接 R7.1"),
            dict(self.leds, id="b", members=["R8", "D3"], pins=["U1.2", "R8.1"],
                 function="指示 B", evidence="U1.2 经 B 接 R8.1"),
        ]
        groups = validate(self.source, self.draft)["groups"]
        self.assertEqual(sum(g["members"].count("U1") for g in groups), 1)
        self.assertEqual(groups[1]["cross_nets"], ["A", "GND"])
        self.assertEqual(groups[2]["cross_nets"], ["B", "GND"])

    def test_wrong_project(self):
        self.source["project"] = "other"
        with self.assertRaisesRegex(ValueError, "project"):
            validate(self.source, self.draft)

    def test_conflicting_pin(self):
        self.source["nets"]["N17"].append("D3.1")
        with self.assertRaisesRegex(ValueError, "D3.1.*N17.*N18"):
            validate(self.source, self.draft)

    def test_duplicate_id(self):
        self.interface["id"] = self.leds["id"]
        with self.assertRaisesRegex(ValueError, "ID"):
            validate(self.source, self.draft)


if __name__ == "__main__":
    unittest.main()
