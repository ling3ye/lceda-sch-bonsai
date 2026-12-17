"""用独立 Python 进程验证分析目录中的分组、纠正和失败路径。"""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "evals/groups"


class CommandTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.work = Path(directory.name)
        for name in ("source.json", "draft.json"):
            (self.work / name).write_bytes((DATA / name).read_bytes())

    def command(self, script, *args, ok=True):
        proc = subprocess.run(
            [sys.executable, ROOT / "scripts" / script, "source.json", "draft.json", *args],
            cwd=self.work, capture_output=True, text=True, timeout=10,
        )
        if ok:
            self.assertEqual(proc.returncode, 0, proc.stderr)
            return json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertEqual(proc.stdout, "")
        self.assertNotIn("Traceback", proc.stderr)
        return proc.stderr

    def test_round_trip(self):
        initial = self.command("groups.py")
        args = ("corrections.py", "override.json")
        moved = self.command(*args, "--move", "C3", "interface", "--lock")
        self.assertEqual(moved["override"]["locked_members"], ["J1", "C3"])
        self.assertEqual(self.command(*args), moved)
        self.assertEqual(self.command(*args, "--undo")["analysis"], initial)
        self.assertEqual(self.command(*args)["analysis"], initial)
        for name in ("source.json", "draft.json"):
            self.assertEqual((self.work / name).read_bytes(), (DATA / name).read_bytes())

    def test_deleted_part_with_dangling_pins(self):
        args = ("corrections.py", "override.json")
        self.command(*args, "--move", "C3", "interface", "--lock")
        path = self.work / "source.json"
        source = json.loads(path.read_text())
        del source["parts"]["C3"]
        path.write_text(json.dumps(source))
        self.assertRegex(self.command(*args, ok=False), "失效.*C3")

    def test_duplicate_member(self):
        path = self.work / "draft.json"
        draft = json.loads(path.read_text())
        draft["groups"][0]["members"].append("D3")
        path.write_text(json.dumps(draft))
        self.assertRegex(self.command("groups.py", ok=False), "D3.*interface.*indicators")

    def test_protect_source(self):
        error = self.command("corrections.py", "source.json", "--move", "C3",
                             "interface", ok=False)
        self.assertIn("必须与输入分开", error)
        self.assertEqual((self.work / "source.json").read_bytes(),
                         (DATA / "source.json").read_bytes())


if __name__ == "__main__":
    unittest.main()
