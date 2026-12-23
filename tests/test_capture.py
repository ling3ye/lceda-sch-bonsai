import os
import subprocess
from tempfile import TemporaryDirectory
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import capture
import eda
from groups import index_source, read


class CaptureTests(unittest.TestCase):
    def test_noise(self):
        with patch("eda._run", return_value='noise {} {bad}\n{"ok":true,"value":[1]}\nend'):
            self.assertEqual(eda.query([]), [1])

    def test_ambiguous_response(self):
        with self.assertRaises(ValueError):
            eda._first_json('{"ok":true}{"ok":false}')

    def test_business_failure(self):
        with patch("eda._run", return_value='{"ok":false,"error":{"ok":true}}'):
            with self.assertRaises(ValueError):
                eda.query([])

    def test_nonzero(self):
        with patch("eda.subprocess.run", return_value=subprocess.CompletedProcess(
                [], 3, '{"ok":true,"value":1}', 'failure')):
            with self.assertRaisesRegex(ValueError, "退出 3"):
                eda._execute(["--help"], 1)

    def test_timeout(self):
        with patch("eda.subprocess.run", side_effect=subprocess.TimeoutExpired("cli", 1)):
            with self.assertRaises(subprocess.TimeoutExpired):
                eda._execute(["--help"], 1)

    def test_selection(self):
        rows = [{"session": "a"}, {"session": "b"}]
        for options, key in [([], None), (rows, None), (rows[:1], "b")]:
            with self.assertRaises(ValueError):
                capture.select(options, key)
        self.assertEqual(capture.select(rows, "b"), rows[1])

    def test_wrong_project(self):
        with patch("eda.sessions", return_value=[{"session": "s"}]), patch("capture.check_api"), \
                patch("eda.invoke", return_value=dict(project="a", schematic="x", page="p")) as invoke:
            with self.assertRaisesRegex(ValueError, "不匹配"):
                capture.read_target("s", {"project": "b"})
            self.assertEqual(invoke.call_count, 1)

    def test_duplicate_mapping_is_unknown(self):
        row = dict(designator="U1", pins=[dict(pinNumber="1", net="A"), dict(pinNumber="1", net="B")])
        self.assertIsNone(capture.net_index({"components": [row]})["U1", "1"])

    def test_cli_projection(self):
        root = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as folder:
            snap, source = Path(folder) / "snap.json", Path(folder) / "source.json"
            subprocess.run([sys.executable, root / "scripts/capture.py", "read", "--session",
                            "fixture", "--project", "virtual-project", "--schematic", "sheet",
                            "--page", "page-1", "--out", snap, "--source", source],
                           env=dict(os.environ, LCEDA_CLI=str(root / "evals/mock_client.py")),
                           capture_output=True, check=True, timeout=30)
            self.assertEqual(index_source(read(source)), {
                "J1.1": "VCC", "R7.1": "VCC", "J1.2": "GND", "D2.2": "GND",
                "R7.2": "N17", "D2.1": "N17"})
            self.assertTrue(read(snap)["limitations"])
            self.assertFalse(read(snap)["coverage"])
            self.assertFalse(read(snap)["geometry"]["complete"])

    def test_geometry_evidence(self):
        raw = dict(wires=[dict(Net="N", Line=[[0, 1, 3, 1], [5, 1, 7, 1]])],
                   attrs=[dict(X=3, Y=1, Value="N")])
        geo = capture.geometry_for_page(raw, "P", [], [])
        self.assertEqual(geo["wires"][1]["points"], [[5, 1], [7, 1]])
        self.assertFalse(geo["complete"])
        self.assertIsNone(geo["labels"])

    def test_client_v2_netlist(self):
        row = {"props": {"Designator": "D2"}, "pinInfoMap": {
            "1": {"number": "1", "name": "A", "net": "N17"},
            "2": {"number": "2", "name": "C", "net": "GND"}}}
        data = {"version": "2.0.0", "components": {"gge3": row}}
        self.assertEqual(capture.net_index(data), {("D2", "1"): "N17", ("D2", "2"): "GND"})
        row["pinInfoMap"]["1"]["number"] = "2"
        self.assertIsNone(capture.net_index(data)["D2", "1"])

    def test_wrong_netlist_identity(self):
        with self.assertRaisesRegex(ValueError, "网表工程身份"):
            capture.normalize(dict(target=dict(page="p", project="a"), netlist={"projectId":"b"}))

    def test_flat_segments_and_labels(self):
        raw = dict(wires=[dict(PrimitiveId="wire", Net="N", Line=[
            5, 0, 0, 0, 5, 0, 10, 0, 5, 0, 5, 5])],
            attrs=[dict(ParentPrimitiveId="wire", Key="Name", Value="N",
                        ValueVisible=True, X=3, Y=0)])
        geo = capture.geometry_for_page(raw, "P", [], [])
        self.assertEqual(len(geo["wires"]), 3)
        self.assertEqual(geo["junctions"], [dict(page="P", net="N", xy=[5, 0])])
        self.assertEqual(geo["labels"][0]["xy"], [3, 0])
        raw["attrs"][0]["Y"] = 8
        anchors = {("N", 3, 8):[3, 0]}
        self.assertEqual(capture.geometry_for_page(raw, "P", [], [], anchors)["labels"][0]["xy"], [3, 0])
        anchors["N", 3, 8] = [13, 0]
        self.assertIsNone(capture.geometry_for_page(raw, "P", [], [], anchors)["labels"])
        issues = []
        geo = capture.geometry_for_page(raw, "P", [], issues)
        self.assertIsNone(geo["labels"])
        self.assertTrue(issues)

    def test_partial(self):
        pins = [dict(pinNumber=str(n), pinName="P", x=n, y=0) for n in range(1, 5)]
        pins[1]["noConnected"] = True
        pins[2].update(noConnected=False, connected=False)
        comp = dict(ComponentType="part", Designator="U1", pins=pins,
                    OtherProperty={"Value": "demo"})
        data = capture.normalize(dict(target=dict(project="a", page="p"), pages=["p"],
            components=[comp, {"ComponentType": "netport"}], wires=[], attrs=[],
            netlist={"components": [{"designator": "U1", "pins": {"1": "A"}}]}))
        self.assertEqual([p["state"] for p in data["parts"][0]["pins"].values()],
                         ["connected", "nc", "open", "unknown"])
        self.assertEqual(len(data["ports"]), 1)
        self.assertEqual(index_source(capture.local_source(data)), {"U1.1": "A"})
        self.assertFalse(data["coverage"])


if __name__ == "__main__":
    unittest.main()
