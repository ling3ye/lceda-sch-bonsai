"""Cross-family and topology invariance tests. All chip data stays in the test fixtures."""
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from plan_cases import setUpModule, tearDownModule
ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "evals/drawing"
sys.path.insert(0, str(ROOT / "scripts"))

import acceptance
import draw
import eda
import schematic
import topology
from check_net_names import endpoints
from groups import read


class Generic(TestCase):
    def setUp(self):
        self.data = read(FIX / "eeprom-pins.json")
        self.lib = read(FIX / "eeprom-library.json")

    def prepare(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "input"
            schematic.prepare(self.data, self.lib, path)
            spec = read(path / "design.json")
            self.assertFalse(spec["confirmed"])
            self.assertEqual(set(read(path / "library.json")),
                             {item["library"] for item in self.data["parts"].values()})
            spec["confirmed"] = True
            return spec

    def plan(self):
        spec = self.prepare()
        result = draw.plan(spec, self.lib)
        self.assertEqual(endpoints(spec), endpoints(result["design"]))
        acceptance.ready(result)
        return result

    def test_real_memory_symbol_with_four_pin_header(self):
        plan = self.plan()
        self.assertEqual(len(endpoints(plan["design"])), 20)
        self.assertEqual(plan["channels"], [])
        self.assertEqual(set(plan["appearance"]["frames"]), {"core-U7", "controls", "banks", "ports"})
        self.assertEqual(plan["design"]["parts"]["R2"]["value"], "2.2kΩ")

    def test_more_headers_chips_and_shared_bus(self):
        parts = self.data["parts"]
        for i in range(2, 7):
            parts["J" + str(i)] = deepcopy(parts["J1"])
        parts["U8"] = deepcopy(parts["U7"])
        self.data["decoupling"] = {"C1": "U7.8"}
        plan = self.plan()
        self.assertIn("core-U8", plan["appearance"]["frames"])
        bias = next(g for g in plan["topology"]["groups"] if g["id"] == "bias")
        self.assertEqual(len(bias["members"]), 2)
        self.assertEqual(len(bias["pins"]), 4)

    def test_nonstandard_roles_and_signal_links(self):
        self.data["parts"]["J1"]["pins"]["4"] = "IO_CLK"
        self.data["parts"]["R3"] = dict(kind="resistor", library="C4190",
                                         pins={"1":"IO_CLK", "2":"MEM_SCL"})
        for pin in self.lib["C48914"]["geometry"]["pins"]:
            pin["pinName"] = "PAD" + pin["pinNumber"]
        p = self.plan()
        self.assertIn("links", {g["id"] for g in p["topology"]["groups"]})

    def test_series_cap_and_full_header_name(self):
        self.data["parts"]["J1"].pop("value")
        self.data["parts"]["J1"]["pins"]["4"] = "EXT_IN"
        self.data["parts"]["C3"] = dict(kind="capacitor", library="C14663",
                                        pins={"1": "EXT_IN", "2": "MEM_SCL"})
        self.plan()

    def test_pin_directions(self):
        pins = self.lib["C48914"]["geometry"]["pins"]
        pins[4].update(side="bottom", x=0, y=-35)
        pins[6].update(side="top", x=-10, y=35)
        pins[7].update(side="top", x=10, y=35)
        self.plan()

    def test_three_keys_and_mixed_rails(self):
        self.lib.update(read(FIX / "linear-library.json"))
        parts = self.data["parts"]
        self.data["rails"] = ["AUX"]
        parts["R2"]["pins"]["1"] = "AUX"
        parts["J1"]["pins"]["1"] = "AUX"
        for i in range(1, 4):
            n = "INPUT" + str(i)
            parts["U7"]["pins"][str(i)] = n
            parts["K" + str(i)] = dict(kind="switch", library="TS-1088-TZ25HBM",
                                       value="KEY", pins={"1":n, "2":"GND"})
        p = self.plan()
        groups = {g["id"]: g for g in p["topology"]["groups"]}
        self.assertEqual(len(groups["buttons"]["members"]), 3)
        self.assertEqual({r["rail"] for r in groups["bias"]["rows"]}, {"VCC", "AUX"})

    def test_regulator_with_no_standard_pin_names_and_probe_on_feedback(self):
        spec = read(FIX / "linear.json")
        lib = read(FIX / "linear-library.json")
        spec["confirmed"] = True
        rows = next(g["rows"] for g in topology.recognize(spec, lib)["groups"] if g["id"] == "regulators")
        spec["channels"] = [dict(index=r["index"], switch=r["switch"], input=r["input"]["pin"],
                                 feedback=r["feedback"]["pin"], label="MON" + r["feedback"]["pin"].split(".")[1])
                            for r in rows]
        for pin in lib["AXP2101"]["geometry"]["pins"]:
            pin["pinName"] = "MON" + pin["pinNumber"]
        spec["parts"]["U1"].update(library="different", value="CHIP-X")
        lib["different"] = lib.pop("AXP2101")
        plan = draw.plan(spec, lib)
        self.assertEqual(len(plan["channels"]), 5)
        spec["parts"]["TP30"] = dict(spec["parts"]["TP1"])
        spec["nets"]["AXP_FB5"].append("TP30.1")
        self.assertFalse(topology.recognize(spec, lib)["pending"])
        spec["channels"][0]["label"] = "WRONG"
        with self.assertRaisesRegex(ValueError, "通道引脚"):
            topology.recognize(spec, lib)

    def test_missing_pin_and_bad_rail(self):
        spec = self.prepare()
        spec["rails"] = ["TYPO"]
        with self.assertRaisesRegex(ValueError, "rails"):
            topology.recognize(spec, self.lib)
        self.data["parts"]["U7"]["pins"].pop("8")
        with self.assertRaisesRegex(ValueError, "真实脚号"):
            self.prepare()

    def test_probes_alone_are_not_a_valid_net(self):
        self.data["parts"]["TP2"]["pins"]["1"] = "ORPHAN"
        self.data["parts"]["TP1"]["pins"]["1"] = "ORPHAN"
        with self.assertRaisesRegex(ValueError, "测试点未接入"):
            topology.recognize(self.prepare(), self.lib)

    def test_library_requires_exact_id_and_own_session(self):
        with patch("eda.query") as query, patch("eda._bundled") as bundled:
            with self.assertRaises(ValueError):
                eda.library(["model name"])
            query.assert_not_called()
            query.side_effect = [[dict(sessionId="old")], dict(sessionId="old", headless=True)]
            with self.assertRaisesRegex(ValueError, "独立后台"):
                eda.library(["C48914"])
            self.assertEqual(query.call_count, 2)
            bundled.assert_not_called()

    def test_legacy_profile_is_never_silently_applied(self):
        spec = self.prepare()
        spec["profile"] = "axp2101-linear"
        with self.assertRaisesRegex(ValueError, "requirements"):
            topology.recognize(spec, self.lib)

    def test_probe_bank_reflows_with_larger_symbols_and_thick_rails(self):
        pad = self.lib["C238131"]["geometry"]
        pad["bodyBBox"].update(minX=-5, maxX=15, minY=-10, maxY=10)
        pad["pins"][0].update(x=-15, y=0, side="left")
        self.data["widths"]["levels"].update(power=6, ground=6)
        for i in range(3, 24):
            item = deepcopy(self.data["parts"]["TP1"])
            item["pins"]["1"] = "GND" if i % 2 else "VCC"
            self.data["parts"]["TP" + str(i)] = item
        plan = self.plan()
        self.assertIn("ports-extra", plan["appearance"]["frames"])
        self.assertEqual(sum(p["role"] == "testpoint" for p in plan["parts"]), 23)
        for anchor, display in zip(plan["appearance"]["anchors"], plan["appearance"]["names"]):
            self.assertEqual(anchor[0], display[0])
            if anchor[0] in ("GND", "VCC"):
                self.assertNotEqual(anchor, display)
