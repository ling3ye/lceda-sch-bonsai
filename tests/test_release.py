"""跨步骤回归，使用仓库脱敏样例，不调用客户端。"""

import sys
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from plan_cases import setUpModule, tearDownModule
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build
import check_net_names
import draw
import eda
import emit
import lint
from compare import compare
from groups import read
from measure import measure


def fixture(name):
    return read(ROOT / "evals" / (name + ".json"))


class Placement(unittest.TestCase):
    def setUp(self):
        self.raw, self.layout, self.design = [
            fixture("layout/" + n) for n in ("page", "module", "design")
        ]

    def test_keep_existing_frame(self):
        m = measure(self.raw, self.layout)["groups"][1]["measured"]
        self.assertEqual(m["frame"], self.raw["objects"]["p311"]["box"])
        self.assertEqual(m["content"], [522, 380, 800.5, 558])
        self.assertEqual(m["occupied"], m["frame"])

    def test_grid_sweep(self):
        for x in range(400, 601, 10):
            for y in range(560, 661, 10):
                p = dict(self.layout, origin=[x, y])
                report = lint.lint(measure(self.raw, p))
                self.assertFalse(report["issues"], (x, y, report))
                move = report["moves"][1]
                self.assertTrue(all(type(d) is int and d % 10 == 0 for d in move["delta"]))
                if any(move["delta"]):
                    emit.preview(self.raw, p, "indicator", "move", delta=move["delta"])

    def test_outside_obstacle_and_clearance(self):
        self.raw["objects"]["notice"] = dict(
            kind="Text", PrimitiveId="notice", box=[465, 610, 501, 650]
        )
        self.layout["outside"].append("notice")
        report = lint.preflight(self.raw, self.layout, self.design)
        self.assertFalse(report["issues"])
        self.assertFalse(lint.overlap(report["moves"][1]["to"], [465, 610, 501, 650], True))

    def test_noop(self):
        self.layout["origin"] = [501.5, 608.5]
        report = lint.preflight(self.raw, self.layout, self.design)
        self.assertEqual(report["moves"][1]["delta"], [0, 0])
        self.assertEqual(report["order"], [])

    def test_verify_before_move(self):
        report = lint.preflight(self.raw, self.layout, self.design)
        self.assertEqual(report["order"], ["indicator"])
        self.assertEqual(report["moves"][1]["delta"], [-20, 30])
        del self.design["parts"]["J1"]
        with self.assertRaises(ValueError):
            lint.preflight(self.raw, self.layout, self.design)

    def test_pin_names(self):
        v = emit.verified(self.raw, self.design)
        w = deepcopy(v)
        pin = next(p for p in w["parts"] if p["ref"] == "D2")["pins"]["1"]
        pin["name"] = "C"
        self.assertFalse(compare(v, w)["accept"])
        del pin["name"]
        self.assertEqual(compare(v, w)["status"], "未验证")


class Drawing(unittest.TestCase):
    def setUp(self):
        self.s, self.lib = [fixture("drawing/" + n) for n in ("single-widths", "library")]

    def test_accept_plan_and_reject_uncovered(self):
        p = draw.plan(self.s, self.lib)
        self.assertFalse(check_net_names.check(self.s, p, complete=True))
        p["design"]["nets"]["EXTRA"] = {"pins": ["J2.1"]}
        self.assertTrue(check_net_names.check(self.s, p, complete=True))

    def test_names_before_open(self):
        self.s["channels"][0]["mid"] = "I2C_SDA"
        for key in ("widths", "nets"):
            self.s[key]["I2C_SDA"] = self.s[key].pop("N17")
        with patch("build.eda") as cli, self.assertRaisesRegex(ValueError, "模块前缀"):
            build.build(self.s, self.lib, "unused", Path("unused"))
        cli.query.assert_not_called()

    def test_adapter_refuses_unchecked_drawing(self):
        planned = draw.plan(self.s, self.lib)
        del planned["owners"]
        with (
            patch("eda.require_hidden"),
            patch("eda.query") as write,
            self.assertRaisesRegex(ValueError, "网络归属"),
        ):
            eda.draw("s", {"action": {"plan": planned}})
        write.assert_not_called()

    def test_all_channel_counts(self):
        for n in range(1, 9):
            spec = fixture("drawing/eight-widths")
            spec["channels"] = spec["channels"][:n]
            for name in list(spec["nets"]):
                if name in ("VCC", "GND"):
                    spec["nets"][name] = spec["nets"][name][: n + 2]
                elif name not in {c["mid"] for c in spec["channels"]}:
                    del spec["nets"][name], spec["widths"][name]
            p = draw.plan(spec, self.lib)
            self.assertEqual(len(p["channels"]), n)
            self.assertEqual(p["appearance"]["frame"][1], p["flags"][-1][-1] - 40)

    def test_tall_resistors(self):
        spec = fixture("drawing/eight")
        self.lib[spec["library"]["resistor"]]["geometry"]["bodyBBox"].update(minY=-32, maxY=32)
        with self.assertRaisesRegex(ValueError, "重叠|空间|越界"):
            draw.plan(spec, self.lib)


class Readback(unittest.TestCase):
    def setUp(self):
        self.raw = fixture("drawing/eight-readback")
        self.o = self.raw["objects"]
        self.plan = draw.plan(fixture("drawing/eight-widths"), fixture("drawing/library"))

    def test_real_readback(self):
        result = draw.audit(self.raw, self.plan)
        self.assertEqual((result["parts"], result["pins"], result["nets"]), (18, 36, 10))
        self.assertEqual(
            result["appearance"]["visibleWireNames"], ["N" + str(i) for i in range(17, 25)]
        )

    def test_port_sharing_flag_net_has_no_second_name_attribute(self):
        import appearance
        from measure import parent
        self.o["peer"] = dict(PrimitiveId="peer", kind="Component", ComponentType="netport",
                              Net="VCC", X=620, Y=760, box=[615,755,625,765])
        appearance.audit(self.raw, self.plan)
        flag = next(k for k, row in self.o.items()
                    if row.get("ComponentType") == "netflag" and row["Net"] == "VCC")
        label = next(row for row in self.o.values() if row.get("Key") == "Name" and parent(row) == flag)
        label["ValueVisible"] = False
        with self.assertRaisesRegex(ValueError, "缺电源轨名 VCC"):
            appearance.audit(self.raw, self.plan)

    def test_obscured_designator(self):
        r = next(r for r in self.o.values() if r.get("Value") == "J1")
        r["box"] = [180, 695, 187.4, 703]
        with self.assertRaisesRegex(ValueError, "重叠"):
            draw.audit(self.raw, self.plan)
        r["ValueVisible"] = False
        with self.assertRaisesRegex(ValueError, "缺可见位号"):
            draw.audit(self.raw, self.plan)

    def test_title_missing(self):
        label = next(k for k, r in self.o.items() if r.get("Content") == "CH 02")
        del self.o[label]
        with self.assertRaisesRegex(ValueError, "通道标注"):
            draw.audit(self.raw, self.plan)

    def test_label_over_wire(self):
        label = next(r for r in self.o.values() if r.get("Content") == "CH 01")
        label["box"] = [340, 646, 395, 655]
        with self.assertRaisesRegex(ValueError, "文字压线"):
            draw.audit(self.raw, self.plan)

    def test_rail_label(self):
        wid = next(k for k, r in self.o.items() if r["kind"] == "Wire" and r["Net"] == "VCC")
        self.o["extra"] = dict(
            kind="Attribute",
            PrimitiveId="extra",
            ParentPrimitiveId=wid,
            Key="Name",
            Value="VCC",
            KeyVisible=False,
            ValueVisible=True,
            X=410,
            Y=650,
            box=[410, 650, 425, 658],
        )
        with self.assertRaisesRegex(ValueError, "重复网名"):
            draw.audit(self.raw, self.plan)

    def test_export_extra_net(self):
        self.raw["netlist"]["components"]["J1"]["pinInfoMap"]["3"] = {"net": "NEW"}
        with self.assertRaisesRegex(ValueError, "网络归属"):
            draw.audit(self.raw, self.plan)

    def test_changed_wire(self):
        next(o for o in self.o.values() if o["kind"] == "Wire")["LineWidth"] = 9
        with self.assertRaisesRegex(ValueError, "线宽回读"):
            draw.audit(self.raw, self.plan)

    def test_missing_visual_plan(self):
        del self.plan["appearance"]
        with self.assertRaisesRegex(ValueError, "功能框"):
            draw.audit(self.raw, self.plan)

    def test_svg(self):
        from xml.etree import ElementTree

        root = ElementTree.fromstring(draw.svg(self.plan))
        for value in ("CH 08", "N22", "2kΩ", "电源输入", "限流电阻", "指示灯"):
            self.assertIn(value, list(root.itertext()))


if __name__ == "__main__":
    unittest.main()
