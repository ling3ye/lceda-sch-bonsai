"""Offline coverage of workspace-local project creation and refusal to overwrite."""
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import project
import schematic


class WorkspaceProject(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "示例 LED"
        self.log = self.root / ".bonsai" / "build"

    def test_cli_directory_default_and_explicit(self):
        args = ["build", "design", "lib", "--review", "review", "--journal", "job"]
        with patch("schematic.run", return_value={}) as run, patch("builtins.print"):
            schematic.main(args)
            ns = run.call_args.args[0]
            self.assertEqual((ns.project_dir, ns.name), (Path.cwd(), None))
            schematic.main(args + ["--project-dir", str(self.root), "--name", "board-v1"])
            ns = run.call_args.args[0]
            self.assertEqual((ns.project_dir, ns.name), (self.root, "board-v1"))

    @patch("guard.authorized")
    def test_existing_docs_and_exclusive_creation(self, _):
        doc = self.root / "docs" / "source.txt"
        doc.parent.mkdir(parents=True)
        doc.write_text("unchanged")
        path = project.destination(self.root, None, self.log)
        self.assertEqual(path, self.root / "示例 LED.eprj3")
        project.initialize(path)
        data = path.read_bytes()
        self.assertEqual(json.loads(data)["profile"]["sheets"], {})
        with self.assertRaisesRegex(ValueError, "禁止覆盖"):
            project.initialize(path.with_name("other.eprj3"))
        self.assertEqual(path.read_bytes(), data)
        self.assertEqual(doc.read_text(), "unchanged")
        self.assertEqual(set(self.root.iterdir()), {doc.parent, path})

    def test_invalid_names_and_occupied_project(self):
        self.root.mkdir()
        for name in ("", "..", "../x", "/tmp/board", "foo.eprj3", "a\\b", "a:b"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                project.destination(self.root, name, self.log)
        for name in ("old.EPRJ3", "other.eprj2", "sch", "PCB", "panel", "P1.esch2"):
            item = self.root / name
            item.touch()
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "禁止覆盖"):
                project.destination(self.root, "board", self.log)
            item.unlink()

    def test_links_and_reserved_journal(self):
        self.root.symlink_to(self.base)
        with self.assertRaises(ValueError):
            project.destination(self.root, None, self.log)
        self.root.unlink()
        self.root.mkdir()
        (self.root / ".bonsai").symlink_to(self.base)
        for log in (self.log, self.root, self.root / "sch" / "job"):
            with self.subTest(log=log), self.assertRaises(ValueError):
                project.destination(self.root, None, log)
        (self.root / "sch").symlink_to(self.base / "missing")
        with self.assertRaises(ValueError):
            project.destination(self.root, None, self.base / "job")
        with self.assertRaises(ValueError):
            project.destination(ROOT, "board", self.base / "job")

    @patch("guard.authorized")
    def test_index_must_match_client(self, _):
        path = project.destination(self.root, "board", self.base / "job")
        project.initialize(path)
        data = json.loads(path.read_text())
        data["profile"].update(schematics={"s": {}}, sheets={"p": {"schematic_uuid": "s"}})
        path.write_text(json.dumps(data))
        project.verify_index(path, dict(schematic="s", page="p"))
        with self.assertRaisesRegex(ValueError, "身份不符"):
            project.verify_index(path, dict(schematic="s", page="wrong"))

    @patch("guard.authorized")
    def test_concurrent_names_only_create_one_index(self, _):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        paths = [project.destination(self.root, name, self.log) for name in ("board1", "board2")]
        ready = Barrier(2)

        def attempt(path):
            ready.wait(5)
            try:
                project.initialize(path)
                return True
            except (ValueError, FileExistsError):
                return False

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(attempt, paths), [True, False])
        self.assertEqual(len(list(self.root.glob("*.eprj3"))), 1)
        self.assertFalse((self.root / ".bonsai-create.lock").exists())
