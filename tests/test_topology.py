"""Offline contract for reusable topology recognition and real AXP2101 readback."""

import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

from plan_cases import setUpModule, tearDownModule
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import acceptance
import build
import draw
import topology
from groups import read
from templates import array


def fixture(name):
    return read(ROOT / "evals/drawing" / (name + ".json"))


class Topology(unittest.TestCase):
    def setUp(self):
        self.s = fixture("axp2101")
        self.lib = fixture("axp-library")

    def recognize(self):
        return topology.recognize(self.s, self.lib)

    def plan(self):
        return draw.plan(self.s, self.lib)

    def test_components_and_pin_references(self):
        result = self.recognize()
        self.assertEqual(result["pending"], [])
        groups = result["groups"]
        self.assertCountEqual([r for g in groups for r in g["members"]], list(self.s["parts"]))
        self.assertEqual(
            {k for g in groups for k in g["templates"]},
            {"fanout", "connector", "series", "array", "rail", "divider"},
        )
        dc = next(g for g in groups if g["id"] == "regulators")
        self.assertEqual(
            [row["feedback"]["pin"] for row in dc["rows"]], ["U1.21", "U1.26", "U1.4", "U1.9", "U1.32"]
        )
        self.assertEqual(dc["rows"][-1]["divider"], ["R1", "R2"])
        self.assertIn("AXP_LX2", dc["cross_nets"])
        self.assertNotIn("U1", dc["members"])

    def test_reorder_and_rename(self):
        p = self.plan()
        self.s["parts"] = dict(reversed(list(self.s["parts"].items())))
        self.s["nets"] = {n: ps[::-1] for n, ps in reversed(list(self.s["nets"].items()))}
        self.assertEqual(self.plan(), p)
        self.s = json.loads(
            json.dumps(self.s).replace('"U1', '"U7').replace('"L2', '"L9').replace("AXP_DC1", "CORE_A")
        )
        q = self.plan()
        self.assertEqual(q["channels"][0]["feedback"]["net"], "CORE_A")
        self.assertEqual(q["channels"][1]["feedback"]["peer"], "L9.2")
        self.assertEqual(q["channels"][0]["feedback"]["pin"], "U7.21")

    def test_shared_supply_is_not_evidence(self):
        del self.s["decoupling"]["C2"]
        result = self.recognize()
        self.assertIn("多脚共网", result["pending_reasons"]["C2"])
        self.assertIn("L2", result["pending"])
        with patch("build.eda") as client, self.assertRaisesRegex(ValueError, "未确定分组"):
            build.build(self.s, self.lib, "x", Path("unused"))
        client.query.assert_not_called()

    def test_mux_needs_binding(self):
        self.s["channels"] = []
        self.assertIn("L5", self.recognize()["pending"])
        self.s["channels"] = fixture("axp2101")["channels"]
        self.s["channels"][0]["label"] = "FB1"
        with self.assertRaisesRegex(ValueError, "通道引脚"):
            self.plan()

    def test_wrong_feedback(self):
        for key in ["AXP_DC1", "AXP_DC2"]:
            self.s["nets"][key].remove("U1.21" if key.endswith("1") else "U1.26")
            self.s["nets"][key].append("U1.26" if key.endswith("1") else "U1.21")
        self.assertTrue({"L1", "L2"} <= set(self.recognize()["pending"]))

    def test_rc_leg_and_series_sense(self):
        s = self.s
        del s["parts"]["R2"]
        s["nets"]["AXP_FB5"].remove("R2.1")
        s["nets"]["GND"].remove("R2.2")
        s["parts"]["R8"] = dict(s["parts"]["R3"])
        s["parts"]["C80"] = dict(s["parts"]["C11"])
        s["nets"]["AXP_LX1"].append("R8.1")
        s["nets"]["SN1"] = ["R8.2", "C80.1"]
        s["nets"]["GND"].append("C80.2")
        rows = next(g for g in self.plan()["topology"]["groups"] if g["id"] == "regulators")["rows"]
        self.assertEqual(rows[0]["snubber"], ["R8", "C80"])
        self.assertEqual(rows[-1]["link"], ["R1"])
        self.assertNotEqual(rows[-1]["feedback"]["net"], rows[-1]["output"])
        s["nets"]["GND"].remove("C80.2")
        s["nets"]["AXP_DC1"].append("C80.2")
        self.assertIn("L1", self.recognize()["pending"])

    def test_ambiguous_and_incomplete(self):
        with self.assertRaisesRegex(ValueError, "去耦归属"):
            self.s["decoupling"]["C2"] = "U1.21"
            self.plan()
        self.s = fixture("axp2101")
        self.s["nets"]["GND"].append("C2.1")
        with self.assertRaisesRegex(ValueError, "重复"):
            self.plan()

    def test_width_gate(self):
        self.s["widths"]["levels"]["sense"] = 3
        with self.assertRaisesRegex(ValueError, "反馈采样"):
            self.plan()
        del self.s["widths"]["levels"]["sense"]
        self.assertIsNone(self.plan()["widthPlan"])
        with patch("build.eda") as client, self.assertRaisesRegex(ValueError, "禁止新绘"):
            build.build(self.s, self.lib, "x", Path("unused"))
        client.query.assert_not_called()

    def test_space_and_preview(self):
        p = self.plan()
        self.assertTrue(all(x % 10 == 0 for item in p["parts"] for x in item["at"]))
        self.assertEqual(len({x["at"][0] for x in p["parts"] if x["role"] == "inductor"}), 1)
        ElementTree.fromstring(draw.svg(p))
        self.s["nets"]["TOO_LONG_FOR_A_DENSE_CHIP_SYMBOL_01234567890"] = self.s["nets"].pop("AXP_LEDK")
        with self.assertRaisesRegex(ValueError, "预计"):
            self.plan()

    def test_single_stage_uses_other_pin_numbers_and_shrinks_frames(self):
        # Tiny offline library with scrambled pin numbers; no AXP ids or bindings.
        ic = deepcopy(self.lib["AXP2101"])
        ic["geometry"] = dict(
            uuid="small",
            bodyBBox=dict(minX=-30, minY=-25, maxX=30, maxY=25),
            pins=[
                dict(pinNumber=n, pinName=name, x=x, y=y)
                for n, name, x, y in [
                    ("8", "VIN7", -40, 10),
                    ("3", "GND", -40, -10),
                    ("2", "SW7", 40, 10),
                    ("5", "FB7", 40, -10),
                ]
            ],
        )
        ic["device"].update(name="REG", symbol=dict(name="REG", uuid="small"))
        self.lib["reg"] = ic
        s = dict(
            schema="topology-v1",
            project="compact",
            confirmed=True,
            ground="ZERO",
            power=["RAW"],
            parts=dict(
                U9=dict(kind="ic", library="reg", value="REG"),
                L6=self.s["parts"]["L1"],
                C44=self.s["parts"]["C1"],
                C45=self.s["parts"]["C6"],
            ),
            nets=dict(
                ZERO=["U9.3", "C44.2", "C45.2"],
                RAW=["U9.8", "C44.1"],
                PHASE=["U9.2", "L6.1"],
                REGULATED=["L6.2", "C45.1", "U9.5"],
            ),
            widths=self.s["widths"],
        )
        q = draw.plan(s, self.lib)
        self.assertEqual(q["channels"][0]["feedback"]["pin"], "U9.5")
        self.assertEqual(q["channels"][0]["input"]["peer"], "C44.1")
        self.assertEqual(set(q["appearance"]["frames"]), {"core-U9", "regulators"})
        self.assertGreater(q["appearance"]["frames"]["core-U9"][1], 600)
        self.assertGreater(q["appearance"]["frames"]["regulators"][1], 600)
        acceptance.ready(q)

    def test_missing_width_is_preview_only_and_long_input_is_rejected(self):
        del self.s["widths"]
        ElementTree.fromstring(draw.svg(self.plan()))
        self.s["parts"]["U1"]["value"] = "X" * 160
        with self.assertRaisesRegex(ValueError, "预计"):
            self.plan()

    def test_reverse_polarity_and_wrong_mapping(self):
        self.s["nets"]["LED_A"].remove("D1.1")
        self.s["nets"]["LED_A"].append("D1.2")
        self.s["nets"]["AXP_LEDK"].remove("D1.2")
        self.s["nets"]["AXP_LEDK"].append("D1.1")
        self.assertTrue({"D1", "R3"} <= set(self.recognize()["pending"]))
        self.s["parts"]["R1"]["value"] = "0Ω"
        with self.assertRaisesRegex(ValueError, "标称值"):
            self.plan()

    def test_geometry_and_coverage(self):
        p = self.plan()
        for key in ["channels", "flags"]:
            q = deepcopy(p)
            q[key].pop()
            with self.assertRaises(ValueError):
                acceptance.ready(q)
        q = deepcopy(p)
        q["appearance"]["names"].pop()
        with self.assertRaises(ValueError):
            acceptance.ready(q)
        with self.assertRaisesRegex(ValueError, "拆页"):
            array(list(range(10)), 10, 80, 20, 30, lambda *_: None)


class RealReadback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = draw.plan(fixture("axp2101"), fixture("axp-library"))

    def test_real_reopen(self):
        result = draw.audit(fixture("axp-readback"), self.plan)
        self.assertEqual((result["parts"], result["pins"], result["nets"]), (40, 119, 36))
        self.assertGreaterEqual(result["appearance"]["checkedTexts"], 200)

    def test_width_and_identity(self):
        raw = fixture("axp-readback")
        next(w for w in raw["rendered"] if w["net"] == "AXP_DC1" and w["level"] == 1)["level"] = 3
        with self.assertRaisesRegex(ValueError, "逐段线宽"):
            draw.audit(raw, self.plan)
        raw = fixture("axp-readback")
        raw["pads"] = raw["pads"].replace("U1.32", "U1.222")
        with self.assertRaises(ValueError):
            draw.audit(raw, self.plan)

    def test_duplicate_and_hidden_names(self):
        for duplicate in (True, False):
            raw = fixture("axp-readback")
            objs = raw["objects"]
            row = next(
                r for r in objs.values() if r.get("Key") == "Name" and r.get("Value") == "AXP_FB5"
            )
            if duplicate:
                objs["copy"] = dict(row, PrimitiveId="copy")
            else:
                row["ValueVisible"] = False
            with self.assertRaises(ValueError):
                draw.audit(raw, self.plan)

    def test_feedback_note_and_overlap(self):
        raw = fixture("axp-readback")
        note = next(r for r in raw["objects"].values() if "FB1" in r.get("Content", ""))
        note["Content"] = note["Content"].replace("FB1", "FB3")
        with self.assertRaisesRegex(ValueError, "反馈"):
            draw.audit(raw, self.plan)
        raw = fixture("axp-readback")
        body = next(r for r in raw["objects"].values() if r.get("Designator") == "L2")
        next(r for r in raw["objects"].values() if r.get("Value") == "L2")["box"] = body["box"]
        with self.assertRaisesRegex(ValueError, "重叠"):
            draw.audit(raw, self.plan)
