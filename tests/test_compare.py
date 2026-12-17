import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT)]
from compare import compare
from evals.snapshots import base, cases


class Comparison(unittest.TestCase):
    def setUp(self):
        self.a, self.b = base(), base()

    def test_six(self):
        for name, data in cases():
            with self.subTest(name=name):
                result = compare(self.a, data)
                expected = "未验证" if name == "f" else "有差异" if name in "bcde" else "一致"
                self.assertEqual(result["status"], expected)
                self.assertEqual(result["accept"], expected == "一致")
                if expected == "有差异":
                    self.assertIn("R7[A].2", str(result["changes"]))

    def test_empty(self):
        self.assertFalse(compare({}, {})["accept"])
        self.a["parts"] = []
        self.assertEqual(compare(self.a, self.a)["status"], "未验证")

    def test_declared_gaps(self):
        self.a["missing"] = ["U1.2 未读到"]
        self.assertEqual(compare(self.a, self.a)["status"], "未验证")

    def test_hidden(self):
        self.b["coverage"]["hidden"] = False
        self.assertEqual(compare(self.a, self.b)["status"], "未验证")

    def test_scopes(self):
        self.b["nets"]["N18"].update(name="N17", scope="isolated")
        self.assertTrue(compare(self.b, self.b)["accept"])
        self.assertEqual(compare(self.a, self.b)["status"], "有差异")
        self.b["nets"]["N18"]["scope"] = "board"
        self.assertEqual(compare(self.b, self.b)["status"], "未验证")

    def test_properties(self):
        for key in ("footprint", "device", "value"):
            b = base()
            b["parts"][0][key] = "new"
            self.assertIn(key, str(compare(self.a, b)["changes"]))

    def test_auto(self):
        for data in (self.a, self.b):
            data["nets"]["N17"]["kind"] = "auto"
        self.b["nets"]["N17"]["name"] = "new-auto-id"
        self.assertTrue(compare(self.a, self.b)["accept"])
        self.b["nets"]["N17"]["kind"] = "unknown"
        self.assertEqual(compare(self.a, self.b)["status"], "未验证")

    def test_nc(self):
        for data, state in [(self.a, "nc"), (self.b, "open")]:
            data["parts"][0]["pins"]["3"] = {"state": state}
        self.assertEqual(compare(self.a, self.b)["status"], "有差异")
        self.b["parts"][0]["pins"]["3"]["state"] = "unknown"
        self.assertEqual(compare(self.a, self.b)["status"], "未验证")

    def test_multi_unit(self):
        for data in (self.a, self.b):
            data["parts"][3].update(ref="R7", unit="B")
        self.assertTrue(compare(self.a, self.b)["accept"])
        self.b["parts"][3]["unit"] = "A"
        self.assertEqual(compare(self.a, self.b)["status"], "未验证")

    def test_endpoint_removed(self):
        del self.b["parts"][1]["pins"]["2"]
        self.assertIn("R7[A].2", str(compare(self.a, self.b)["changes"]))

    def test_ports(self):
        self.b["ports"].append(dict(name="port", page="P2", net="N18"))
        self.assertEqual(compare(self.a, self.b)["status"], "有差异")


if __name__ == "__main__":
    unittest.main()
