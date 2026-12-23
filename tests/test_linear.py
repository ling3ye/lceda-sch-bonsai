"""A complete single-sheet PMIC fixture with buttons, links and real single-pin pads."""

import json
import unittest
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from xml.etree import ElementTree

from plan_cases import setUpModule, tearDownModule
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import acceptance
import draw
import schematic
import topology
from groups import read
from check_net_names import endpoints


class Linear(unittest.TestCase):
    def setUp(self):
        self.spec = read(ROOT / "evals/drawing/linear.json")
        self.lib = read(ROOT / "evals/drawing/linear-library.json")
        self.spec["confirmed"] = True

    def test_prepare_does_not_approve_design(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "inputs"
            data = dict(self.spec)
            del data["schema"], data["nets"]
            data["parts"] = {r: dict(item, pins={}) for r, item in self.spec["parts"].items()}
            for key, n in endpoints(self.spec).items():
                ref, num = key.split(".")
                data["parts"][ref]["pins"][num] = n
            pins = Path(tmp) / "pins.json"
            pins.write_text(json.dumps(data))
            with patch("builtins.print"):
                schematic.main(["prepare", str(pins), str(ROOT / "evals/drawing/linear-library.json"),
                                "--out", str(path)])
            spec = read(path / "design.json")
            self.assertIs(spec["confirmed"], False)
            self.assertEqual(endpoints(spec), endpoints(self.spec))
            self.assertEqual(read(path / "library.json"), self.lib)
            self.assertEqual(endpoints(draw.plan(spec, self.lib)["design"]), endpoints(spec))
            self.assertFalse(list(path.glob("*.eprj3")))

    def test_all_parts_and_endpoints(self):
        schematic.capabilities(self.spec, self.lib)
        p = draw.plan(self.spec, self.lib)
        acceptance.ready(p)
        groups = {g["id"]: g for g in p["topology"]["groups"]}
        self.assertEqual(p["topology"]["pending"], [])
        self.assertEqual(len(p["parts"]), 74)
        self.assertCountEqual([x["ref"] for x in p["parts"]], self.spec["parts"])
        self.assertEqual(endpoints(self.spec), endpoints(p["design"]))
        self.assertEqual(len(endpoints(self.spec)), 164)
        self.assertEqual(len(groups["buttons"]["rows"]), 2)
        self.assertEqual(len(groups["bias"]["rows"]), 4)
        self.assertEqual(len(groups["probes"]["members"]), 23)
        self.assertEqual(groups["regulators"]["rows"][-1]["link"], ["RP13"])
        self.assertEqual([x["ref"] for x in p["parts"] if x.get("dnp")], ["RP12"])
        self.assertEqual(len(p["channels"]), 5)
        self.assertEqual(len(p["legend"]["bars"]), 10)
        svg = draw.svg(p)
        ElementTree.fromstring(svg)
        self.assertIn("DNP", svg)
        self.assertIn("TP23", svg)

    def test_short_recognition_and_switch_clearance(self):
        result = schematic.drawing(SimpleNamespace(command="recognize", summary=True), self.spec, self.lib)
        self.assertEqual(result["groups"]["probes"], 23)
        self.assertEqual(result["pending"], [])
        p = draw.plan(self.spec, self.lib)
        label = next(label for label in p["appearance"]["names"] if label[0] == "PWRON_KEY")
        label[1] += 10
        with self.assertRaisesRegex(ValueError, "预计符号或文字重叠"):
            acceptance.ready(p)

    def test_button_must_have_correct_rc(self):
        self.spec["nets"]["PWRON"].remove("CK1.1")
        self.spec["nets"]["PWRON_KEY"].append("CK1.1")
        with self.assertRaisesRegex(ValueError, "按键"):
            topology.recognize(self.spec, self.lib)

    def test_compatibility_link_is_not_fitted(self):
        del self.spec["parts"]["RP12"]["dnp"]
        with self.assertRaisesRegex(ValueError, "dnp"):
            topology.recognize(self.spec, self.lib)

    def test_missing_or_incorrect_pad(self):
        self.spec["parts"]["TP1"]["library"] = self.spec["parts"]["J1"]["library"]
        with self.assertRaisesRegex(ValueError, "模板能力"):
            schematic.capabilities(self.spec, self.lib)
        self.spec["parts"]["TP1"]["library"] = self.spec["parts"]["TP2"]["library"]
        self.spec["nets"]["DCDC1"].remove("TP1.1")
        with self.assertRaisesRegex(ValueError, "引脚覆盖"):
            topology.recognize(self.spec, self.lib)

    def test_missing_tp_or_charge_parts_violate_project_requirements(self):
        for ref in ("TP1", "RP11", "RP12", "SW1", "RP3"):
            with self.subTest(ref=ref):
                s = read(ROOT / "evals/drawing/linear.json")
                del s["parts"][ref]
                for pins in s["nets"].values():
                    pins[:] = [p for p in pins if not p.startswith(ref + ".")]
                with self.assertRaises(ValueError):
                    topology.recognize(s, self.lib)
