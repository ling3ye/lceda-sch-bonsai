import io
import plistlib
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import eda


class StartupTests(unittest.TestCase):
    def setUp(self):
        for fn in (eda.preflight, eda.recommended):
            fn.cache_clear()
            self.addCleanup(fn.cache_clear)
        cli = patch.object(eda, "CLI", sys.executable)
        cli.start()
        self.addCleanup(cli.stop)

    def test_missing(self):
        with patch.object(eda, "CLI", "/missing/lceda-sch-bonsai/cli"), patch.object(eda, "_execute") as run:
            with self.assertRaisesRegex(ValueError, "未找到"):
                eda.preflight()
            run.assert_not_called()

    def test_cli_checks(self):
        for version, option, error in [
            ("4.1.99", "--headless", "低于推荐"),
            ("unknown", "--headless", "无法识别"),
            ("4.1.128", "--path", "无头"),
        ]:
            with self.subTest(version=version), patch.object(eda, "_execute", side_effect=[
                f"JLCEDA Pro {version}\nopen session invoke", option
            ]), self.assertRaisesRegex(ValueError, error):
                eda.preflight()

    def test_bundle_mismatch(self):
        with TemporaryDirectory() as tmp:
            binary = Path(tmp) / "Contents/MacOS/LCEDA-Pro"
            binary.parent.mkdir(parents=True)
            binary.touch(mode=0o755)
            (binary.parents[1] / "Info.plist").write_bytes(
                plistlib.dumps(dict(CFBundleShortVersionString="4.1.128")))
            with patch.object(eda, "CLI", str(binary)), patch.object(
                eda, "_execute", return_value="JLCEDA Pro 4.1.129"
            ), self.assertRaisesRegex(ValueError, "不一致"):
                eda.preflight()

    def test_new_release_blocks_open(self):
        page = b'data-url="/files/lceda-pro-mac-arm64-4.1.129.zip"'
        with patch.object(eda, "urlopen", return_value=io.BytesIO(page)), patch.object(
            eda, "_execute", side_effect=["JLCEDA Pro 4.1.128.eafc08c8\nopen session invoke", "--headless"]
        ) as run, self.assertRaisesRegex(ValueError, "4.1.129"):
            eda.query(["open", "--headless", "true"])
        self.assertEqual(run.call_count, 2)

    def test_unavailable_download_page(self):
        with patch.object(eda, "urlopen", side_effect=OSError()), patch("sys.stderr", new=io.StringIO()) as log:
            self.assertEqual(eda.recommended(), eda.BASELINE)
            self.assertIn("未核实", log.getvalue())

    def test_no_visible_open(self):
        for args in ([], ["activate"], ["open"], ["open", "--headless", "false"],
                     ["open", "--headless", "true", "--headless", "false"]):
            with patch.object(eda, "_execute") as run, self.assertRaises(ValueError):
                eda.query(args)
            run.assert_not_called()

    @patch.object(eda, "recommended", return_value=eda.BASELINE)
    @patch.object(eda, "preflight", return_value=eda.BASELINE)
    def test_session_before_write(self, *_):
        row = dict(sessionId="s", status="alive", origin="cli", headless=True)
        for fn in (eda.draw, eda.layout, eda.provision, eda.migration, eda.ports_probe):
            for change in (dict(headless=False), dict(headless="true"), dict(origin="user"), dict(status="closed")):
                with patch.object(eda, "query", return_value=[row | change]) as query, self.assertRaises(ValueError):
                    fn("s", {"action": {"op": "frame"}})
                query.assert_called_once_with(["session", "list"])
        with patch.object(eda, "query", side_effect=[[row], "ok"]):
            self.assertEqual(eda.provision("s", {"op": "create"}), "ok")


if __name__ == "__main__":
    unittest.main()
