"""Page grouping, NC, cross-sheet interfaces, preview, and export identity."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from xml.etree import ElementTree
from zipfile import ZipFile

from plan_cases import setUpModule, tearDownModule
ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "evals/drawing"
sys.path.insert(0, str(ROOT / "scripts"))

import acceptance
import draw
import review
import schematic
import sheets
import topology
import sheet_build
from check_net_names import endpoints
from groups import read


class FunctionalPages(TestCase):
    def setUp(self):
        self.data = read(FIX / "eeprom-pins.json")
        self.lib = read(FIX / "eeprom-library.json")
        self.baseline = read(FIX / "eeprom-requirements.json")
        self.data.update(sheets=[dict(title="存储与去耦", members=["U7"]),
                                 dict(title="接口与测量", members=["J1", "TP1", "TP2"])],
                         portSources={"MEM_SDA": "BI", "MEM_SCL": "J1.4"})

    def spec(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "input"
            schematic.prepare(self.data, self.lib, path)
            return read(path / "design.json")

    def test_complete_sheet_locality_and_order(self):
        spec = self.spec()
        plan = draw.plan(spec, self.lib)
        self.assertEqual(endpoints(spec), endpoints(plan))
        self.assertEqual(review.evaluate(spec, self.lib, plan, self.baseline)[0]["status"], "passed")
        first, second = plan["pages"]
        self.assertEqual(set(first["design"]["parts"]), {"U7", "C1", "R1", "R2"})
        self.assertEqual(first["design"]["nets"]["MEM_SCL"]["pins"], ["R2.2", "U7.6"])
        self.assertEqual([p["direction"] for p in first["ports"]], ["IN", "BI"])
        self.assertEqual([p["direction"] for p in second["ports"]], ["OUT", "BI"])
        self.assertEqual(len(ElementTree.fromstring(draw.svg(plan)).findall("{*}svg")), 2)
        spec["parts"] = dict(reversed(list(spec["parts"].items())))
        spec["nets"] = dict(reversed(list(spec["nets"].items())))
        self.assertEqual(draw.plan(spec, self.lib), plan)
        with TemporaryDirectory() as tmp:
            sheets.artifacts(plan, Path(tmp))
            for i, page in enumerate(plan["pages"], 1):
                folder = Path(tmp) / f"P{i:02}"
                self.assertEqual((folder / "preview.svg").read_text(), draw.svg(page))
                self.assertTrue((folder / "net-class.md").is_file())

    def test_third_page_and_single_local_endpoint(self):
        self.data["sheets"][1]["members"] = ["J1"]
        self.data["sheets"].append(dict(title="总线测量", members=["TP1", "TP2"]))
        plan = draw.plan(self.spec(), self.lib)
        acceptance.ready(plan)
        third = plan["pages"][2]
        self.assertEqual(plan["pages"][0]["legend"], third["legend"])
        self.assertIn("供电", third["widthPlan"]["uses"][1])
        self.assertEqual(plan["links"]["MEM_SCL"]["pages"], [1, 2, 3])
        self.assertEqual(third["design"]["nets"]["MEM_SCL"]["pins"], ["TP2.1"])
        self.assertNotIn("GND", third["sheet"]["links"])

    def test_no_cross_page_split_of_local_bypass(self):
        self.data["sheets"][1]["members"].append("C1")
        with self.assertRaisesRegex(ValueError, "拆散"):
            draw.plan(self.spec(), self.lib)

    def test_connector_bias_and_explicit_bypass(self):
        parts = self.data["parts"]
        parts["J1"]["pins"]["3"] = "USB_CC1"
        parts["R3"] = dict(kind="resistor", library="C4190", pins={"1":"USB_CC1", "2":"GND"})
        parts["C2"] = deepcopy(parts["C1"])
        self.data["decoupling"] = {"C1": "U7.8", "C2": "J1.1"}
        plan = draw.plan(self.spec(), self.lib)
        acceptance.ready(plan)
        self.assertTrue({"C2", "R3"} <= plan["pages"][1]["design"]["parts"].keys())
        self.assertNotIn("USB_CC1", plan["links"])

    def test_explicit_nc_never_becomes_a_net_or_waiver(self):
        self.data["parts"]["U7"]["pins"]["1"] = None
        spec = self.spec()
        plan = draw.plan(spec, self.lib)
        self.assertNotIn("U7.1", endpoints(plan))
        self.assertEqual(plan["design"]["noConnect"], ["U7.1"])
        self.assertEqual(review.evaluate(spec, self.lib, plan, self.baseline)[0]["status"], "blocked")
        self.baseline["noConnect"] = ["U7.1"]
        del self.baseline["connections"]["U7.1"]
        self.assertEqual(review.evaluate(spec, self.lib, plan, self.baseline)[0]["status"], "passed")
        spec["nets"]["GND"].append("U7.1")
        with self.assertRaisesRegex(ValueError, "冲突"):
            draw.plan(spec, self.lib)

    def test_invalid_anchors_and_driver(self):
        for bad in ("U7", "J99"):
            self.data["sheets"][1]["members"].append(bad)
            with self.assertRaisesRegex(ValueError, "未知或重复"):
                draw.plan(self.spec(), self.lib)
            self.data["sheets"][1]["members"].pop()
        self.data["portSources"]["MEM_SCL"] = "J1.3"
        with self.assertRaisesRegex(ValueError, "驱动脚"):
            draw.plan(self.spec(), self.lib)

    def test_dense_ground_above_power_uses_named_wire(self):
        # Same 10-unit spacing as the legacy VBUS/GND case, on a different part.
        pins = self.lib["C48914"]["geometry"]["pins"]
        pins[6]["y"], pins[7]["y"] = pins[7]["y"], pins[6]["y"]
        spec = self.spec()
        plan = draw.plan(spec, self.lib)
        acceptance.ready(plan)
        first = plan["pages"][0]
        wire, = [w for w in first["wires"] if w["panel"] == "core-U7" and w["net"] == "VCC"]
        self.assertEqual(wire["role"], "power")
        self.assertEqual(wire["width"], spec["widths"]["levels"]["power"])
        self.assertIn("VCC", [n for n, *_ in first["appearance"]["names"]])
        self.assertEqual(endpoints(spec), endpoints(plan))

    def test_legacy_clock_and_matching_capacitors(self):
        parts = self.data["parts"]
        self.lib["clock"] = lib = deepcopy(self.lib["C492403"])
        lib["device"]["footprint"]["name"] = "CRYSTAL-SMD_4P"
        for pin, name, x, y in zip(lib["geometry"]["pins"], ["1","GND","3","GND"],
                                    [-30, 30, 30, -30], [-10, -10, 10, 10]):
            pin.update(pinName=name, x=x, y=y, side="left" if x < 0 else "right")
        parts["X1"] = dict(kind="ic", value="16 MHz", library="clock",
                           pins={"1":"OSC_A","2":"GND","3":"OSC_B","4":"GND"})
        for number, leg in [("1","OSC_A"), ("2","OSC_B")]:
            parts["U7"]["pins"][number] = leg
            parts["C1" + number] = dict(kind="capacitor", library="C14663",
                                          pins={"1":leg, "2":"GND"})
        self.data["sheets"] = "auto"
        spec = self.spec()
        plan = draw.plan(spec, self.lib)
        self.assertEqual(len(plan["pages"]), 2)
        page = plan["pages"][0]
        self.assertEqual({r["ref"] for r in page["parts"] if r["panel"] == "clock"},
                         {"X1", "C11", "C12"})
        self.assertEqual(spec["parts"]["X1"]["kind"], "ic")
        self.assertFalse({"OSC_A","OSC_B"} & plan["links"].keys())
        acceptance.ready(plan)
        spec["sheets"] = [dict(title="芯片", members=["U7"]), dict(title="接口", members=["X1","J1"])]
        with self.assertRaisesRegex(ValueError, "拆散"):
            draw.plan(spec, self.lib)

    def test_usb_direction_requires_two_complete_contact_paths(self):
        # Synthetic legacy symbol. The net names give no USB direction information.
        parts = self.data["parts"]
        del self.data["portSources"], self.data["interfaces"], parts["TP1"], parts["TP2"]
        self.data["sheets"][1]["members"] = ["J1", "R1", "R2"]
        for k, signal, wire, number in [("R1","PLUS","BUS_A","5"),("R2","MINUS","BUS_B","6")]:
            parts[k]["pins"] = {"1":signal, "2":wire}
            parts["U7"]["pins"][number] = wire
        pins = {"1":"GND","2":"VBUS","A5":"CC1","A6":"DP1","A7":"DN1",
                "B5":"CC2","B6":"DP2","B7":"DN2"}
        lib = self.lib["C492403"]
        lib["device"]["footprint"]["name"] = "USB-C-SMD"
        lib["geometry"]["bodyBBox"].update(minY=-45, maxY=45)
        lib["geometry"]["pins"] = [dict(lib["geometry"]["pins"][0], pinNumber=number,
                                            pinName=name, y=35-10*i, pinId=f"e{i}")
                                    for i, (number, name) in enumerate(pins.items())]
        parts["J1"].update(kind="ic", pins=dict(zip(pins,
            ["GND","VCC","A_BIAS","PLUS","MINUS","B_BIAS","PLUS","MINUS"])))
        for ref, n in [("R3","A_BIAS"),("R4","B_BIAS")]:
            parts[ref] = dict(kind="resistor",library="C4190",pins={"1":n,"2":"GND"})
        spec = self.spec()
        plan = draw.plan(spec, self.lib)
        acceptance.ready(plan)
        self.assertEqual(endpoints(spec), endpoints(plan))
        self.assertEqual(plan["pages"][1]["sheet"]["members"], ["J1","R1","R2","R3","R4"])
        self.assertEqual([p["direction"] for p in plan["pages"][0]["ports"]], ["BI", "BI"])
        self.assertIn("R1", plan["links"]["BUS_A"]["evidence"])
        lib["geometry"]["pins"][-1]["pinName"] = "OTHER"
        incomplete = draw.plan(spec, self.lib)
        self.assertIsNone(incomplete["links"]["BUS_A"]["source"])
        with self.assertRaisesRegex(ValueError, "方向"):
            acceptance.ready(incomplete)

    def test_missing_directions_are_preview_only(self):
        del self.data["portSources"]
        spec = self.spec()
        plan = draw.plan(spec, self.lib)
        record, _ = review.evaluate(spec, self.lib, plan, self.baseline)
        self.assertEqual([b["code"] for b in record["blockers"]], ["port-source"] * 2)
        with self.assertRaisesRegex(ValueError, "方向"):
            acceptance.ready(plan)

    def test_automatic_and_tampered_pages(self):
        self.data["sheets"] = "auto"
        plan = draw.plan(self.spec(), self.lib)
        acceptance.ready(plan)
        self.assertIn("C1", plan["pages"][0]["sheet"]["members"])
        for change in (lambda p: p["ports"].pop(), lambda p: p["sheet"]["members"].append("J1"),
                       lambda p: p["ports"][0].update(at=[25, 25]),
                       lambda p: p["ports"][0].update(direction="OUT"),
                       lambda p: p.update(legend=None)):
            bad = deepcopy(plan)
            change(bad["pages"][0])
            with self.assertRaises(ValueError):
                acceptance.ready(bad)

    def test_converter_lock(self):
        spec, lib = read(FIX / "linear.json"), read(FIX / "linear-library.json")
        orig = draw.plan(spec, lib)
        row = next(g for g in orig["topology"]["groups"] if g["id"] == "regulators")["rows"][0]
        spec["sheets"] = [dict(title="电源", members=["U1"]),
                          dict(title="接口", members=[row["coil"]])]
        with self.assertRaisesRegex(ValueError, "拆散"):
            draw.plan(spec, lib)

    def test_output_load_vs_local_consumer_bypass(self):
        spec, lib = read(FIX / "linear.json"), read(FIX / "linear-library.json")
        spec["parts"]["J3"] = deepcopy(spec["parts"]["J1"])
        spec["parts"]["C99"] = deepcopy(spec["parts"]["C6"])
        spec["decoupling"]["C99"] = "J3.1"
        spec["nets"]["DCDC1"].extend(["J3.1", "C99.1"])
        spec["nets"][spec["ground"]].extend(["J3.2", "C99.2"])
        topo = topology.recognize(spec, lib)
        rows = {g["id"]: g for g in topo["groups"]}
        self.assertIn("C6", rows["regulators"]["members"])
        self.assertNotIn("C99", rows["regulators"]["members"])
        self.assertIn("C99", rows["bypass"]["members"])
        self.assertIn(("C99", "J3"), sheets.units(spec, topo))

    def test_export_order_by_title_and_index(self):
        targets = [dict(name="P01 电源"), dict(name="P02 核心")]
        def archive(title):
            buf = BytesIO()
            with ZipFile(buf, "w") as z:
                z.writestr("SCH_X_2-" + title + "_2026-12-23.png", b"2")
                z.writestr("SCH_X_1-P01 电源_2026-12-23.png", b"1")
            return buf.getvalue()
        self.assertEqual(sheet_build.unpack(archive("P02 核心"), targets, "png"), [b"1", b"2"])
        with self.assertRaisesRegex(ValueError, "匹配"):
            sheet_build.unpack(archive("P02 电源"), targets, "png")

    def test_automatic_overflow_fallback(self):
        del self.data["sheets"]
        # Force a real packing overflow with independent chips and local bypasses.
        for i in range(8, 23):
            self.data["parts"][f"U{i}"] = deepcopy(self.data["parts"]["U7"])
        self.data["decoupling"] = {"C1": "U7.8"}
        plan = draw.plan(self.spec(), self.lib)
        self.assertGreater(len(plan["pages"]), 1)
        self.assertLess(len(plan["pages"]), 16)
        self.assertEqual(len(plan["links"]["MEM_SDA"]["pages"]), len(plan["pages"]))
        self.assertEqual(endpoints(plan), endpoints(self.spec()))
        acceptance.ready(plan)

    def test_port_readback_has_to_match_a_physical_wire(self):
        plan = {"ports": [dict(net="FOO", direction="OUT", at=[10, 20])]}
        raw = dict(objects={
            "P": dict(kind="Component", ComponentType="netport", X=10, Y=20,
                      Symbol={"name": "Netport-OUT"}, Name="FOO", Net="FOO",
                      pins=[dict(x=10, y=20, pinType="OUT", noConnected=False)]),
            "W": dict(kind="Wire", Net="FOO", Line=[0, 20, 10, 20])})
        sheet_build.audit_ports(raw, plan)
        raw["objects"]["W"]["Line"][2] = 9
        with self.assertRaisesRegex(ValueError, "实线"):
            sheet_build.audit_ports(raw, plan)

    def test_missing_or_duplicate_page_fails_before_netlist_check(self):
        plan = draw.plan(self.spec(), self.lib)
        raw = dict(schema="sheets-readback-v1", sheets=[{"target": {"page": "first"}}])
        with self.assertRaisesRegex(ValueError, "缺整图"):
            sheet_build.audit(raw, plan)
        raw["sheets"] *= 2
        with self.assertRaisesRegex(ValueError, "重复页"):
            sheet_build.audit(raw, plan)
