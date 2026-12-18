import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import edit_session as edit


class SessionTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name).resolve() / "board.eprj3"
        self.path.touch()
        self.target = dict(project="p", page="a", schematic="s")
        self.live = dict(path=str(self.path), status="alive", sessionId="user",
                         headless=False, origin="user")
        self.rows = [self.live]
        self.events = []
        for name in ("check_ready", "query", "invoke", "provision"):
            mock = patch.object(edit.eda, name)
            self.addCleanup(mock.stop)
            setattr(self, name, mock.start())
        self.provision.return_value = dict(project="p", pages=["a"])
        self.invoke.return_value = self.target
        self.query.side_effect = self.cli

    def cli(self, args):
        if args == ["session", "list"]:
            return self.rows
        self.events.append(args)
        if args[0] == "open":
            row = dict(self.live, sessionId="new", headless=True, origin="cli")
            self.rows.append(row)
            return row

    def test_live(self):
        alias = self.path.with_name("alias.eprj3")
        alias.symlink_to(self.path)
        with edit.edit_session(alias, self.target) as binding:
            self.assertEqual((binding.mode, binding.session), ("live", "user"))
        self.assertFalse(self.events)
        self.provision.assert_not_called()

    def test_same_name_elsewhere_and_cleanup_on_error(self):
        self.rows = [dict(self.live, path=str(self.path.parent / "other" / self.path.name))]
        with self.assertRaises(RuntimeError):
            with edit.edit_session(self.path, self.target) as binding:
                self.assertEqual(binding.mode, "headless")
                raise RuntimeError()
        self.assertEqual(self.events, [["open", "--path", str(self.path), "--headless", "true"],
                                       ["session", "close", "--session", "new", "--destroy"]])

    def test_conflicts(self):
        for rows in ([self.live, dict(self.live, sessionId="other")],
                     [dict(self.live, headless=True)], [dict(self.live, headless=None)]):
            self.rows = rows
            with self.assertRaises(ValueError), edit.edit_session(self.path):
                self.fail()
        self.assertFalse(self.events)

    def test_switched_page_blocks_layout(self):
        with edit.edit_session(self.path, self.target) as binding:
            self.invoke.return_value = dict(self.target, page="b")
            with self.assertRaises(ValueError):
                edit.eda.layout("user", dict(target=self.target, action={"op": "move"}), binding=binding)
        self.assertFalse(self.events)

    def test_never_close_replaced_session(self):
        self.rows = []
        with self.assertRaises(ValueError):
            with edit.edit_session(self.path, self.target):
                self.rows = [self.live]
        self.assertEqual(len(self.events), 1)

    @patch("edit_session.time.sleep")
    def test_wait_for_initialization(self, sleep):
        self.rows = []
        self.provision.side_effect = [{}, dict(project="p", pages=["a"]), self.target]
        with edit.edit_session(self.path, self.target):
            sleep.assert_called_once_with(0.5)
        self.assertEqual(self.events[-1][1], "close")
