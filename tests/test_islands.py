import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT)]
from compare import compare
from islands import check
from evals.snapshots import base, cases


class Islands(unittest.TestCase):
    def setUp(self):
        self.a = base()
        self.b = dict(cases())["labels"]
        self.groups = dict(project="demo", groups=[
            dict(id="interface", members=["J1"]), dict(id="led", members=["R7", "D2", "R8", "D3"])])

    def test_two_versions(self):
        self.assertTrue(compare(self.a, self.b)["accept"])
        self.assertEqual(check(self.a, self.groups)["findings"], [])
        result = check(self.b, self.groups)
        self.assertEqual(result["checked"], 2)
        self.assertEqual(result["findings"][0]["clusters"], [["R7[A].2"], ["D2[A].1"]])

    def test_crossing(self):
        geo = self.b["geometry"]
        geo["wires"][1]["points"] = [[10, 0], [35, 0]]
        geo["wires"][2]["points"] = [[40, 0], [40, 10], [30, 10], [30, -5]]
        geo["labels"][1]["xy"] = [40, 10]
        self.assertEqual(len(check(self.b, self.groups)["findings"]), 1)
        geo["junctions"].append(dict(xy=[30, 0], net="N17", page="P1"))
        self.assertEqual(check(self.b, self.groups)["status"], "无提示")

    def test_short(self):
        self.a["geometry"]["wires"][0]["points"][-1] = [11, 0]
        self.a["parts"][2]["pins"]["1"]["xy"] = [11, 0]
        self.assertEqual(check(self.a, self.groups)["status"], "无提示")

    def test_fanout(self):
        self.a["parts"][2]["pins"]["3"] = dict(state="connected", net="N17", xy=[20, 10])
        self.a["geometry"]["wires"].append(dict(net="N17", page="P1", points=[[20, 0], [20, 10]]))
        self.a["geometry"]["junctions"].append(dict(net="N17", page="P1", xy=[20, 0]))
        self.assertEqual(check(self.a, self.groups)["status"], "无提示")

    def test_cross_group(self):
        self.groups["groups"][0]["members"].append("D2")
        self.groups["groups"][1]["members"].remove("D2")
        self.assertFalse(check(self.b, self.groups)["findings"])

    def test_cross_page(self):
        self.b["parts"][2]["page"] = "P2"
        self.assertFalse(check(self.b, self.groups)["findings"])

    def test_power(self):
        self.b["nets"]["N17"]["role"] = "power"
        self.assertFalse(check(self.b, self.groups)["findings"])

    def test_port(self):
        self.b["ports"].append(dict(net="N17", page="P1", name="BUS"))
        self.assertFalse(check(self.b, self.groups)["findings"])

    def test_missing_evidence(self):
        for key in ("labels", "junctions", "wires", "complete"):
            snap = dict(cases())["labels"]
            del snap["geometry"][key]
            self.assertEqual(check(snap, self.groups)["status"], "未验证")
        self.b["geometry"]["labels"].pop()
        self.assertEqual(check(self.b, self.groups)["status"], "未验证")
        del self.a["parts"][2]["pins"]["1"]["xy"]
        self.assertEqual(check(self.a, self.groups)["status"], "未验证")


if __name__ == "__main__":
    unittest.main()
