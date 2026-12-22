import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from lint import lint, svg
from measure import read, measure


class Layout(unittest.TestCase):
    def setUp(self):
        self.raw, self.plan = [
            read(ROOT / "evals/layout" / (s + ".json")) for s in ("objects", "groups")
        ]

    def test_edges(self):
        m = measure(self.raw, self.plan)["groups"][2]["measured"]
        self.assertEqual(m["content"], [900, 350, 1028.38916015625, 538])
        self.assertEqual(m["frame"], [880, 330, 1048.38916015625, 588])
        note = m["edges"]["right"][0]
        self.raw["objects"][note]["box"][2] = 923.3583984375
        self.assertEqual(measure(self.raw, self.plan)["groups"][2]["measured"]["content"][2], 1010)

    def test_missing(self):
        for r in self.raw["objects"].values():
            if r.get("Key") == "Designator" and r["Rotation"] == 90:
                r.pop("box")
        with self.assertRaisesRegex(ValueError, "Designator"):
            measure(self.raw, self.plan)

    def test_ownership(self):
        self.plan["groups"][0]["include"].pop()
        with self.assertRaisesRegex(ValueError, "未归属"):
            measure(self.raw, self.plan)

    def test_duplicate(self):
        self.plan["groups"][1]["members"].append("C3")
        with self.assertRaisesRegex(ValueError, "共享"):
            measure(self.raw, self.plan)

    def test_bands(self):
        raw, plan = [read(ROOT / "evals/layout" / (s + ".json")) for s in ("mock", "bands")]
        p = measure(raw, plan)
        a = lint(p)
        self.assertEqual(a, lint(p))
        self.assertFalse(a["issues"])
        i, f, _, u = a["moves"]
        # Fractional body edges differ by two units even at the closest legal grid offsets.
        self.assertEqual(abs(i["to"][0] - f["to"][0]), 2)
        self.assertTrue(all(v % 10 == 0 for m in a["moves"] for v in m["delta"]))
        self.assertEqual(i["to"][1] - f["to"][3], 30)
        self.assertEqual(u["delta"], [0, 0])
        p["area"][2] = p["area"][0] + max(g["measured"]["w"] for g in p["groups"]) - 12
        self.assertIn(["indicator", "超宽", 12], lint(p)["issues"])

    def test_limits(self):
        p = measure(self.raw, self.plan)
        p.update(origin=[200, 500], reserved=[[200, 300, 400, 500]], area=[60, 300, 1110, 420])
        issues = {i[1] for i in lint(p)["issues"]}
        self.assertTrue({"锁区重叠", "标题栏", "超高"} <= issues)

    def test_escape(self):
        self.plan["groups"][0]["id"] = "<a>"
        self.assertIn("&lt;a&gt;", svg(lint(measure(self.raw, self.plan))))


if __name__ == "__main__":
    unittest.main()
