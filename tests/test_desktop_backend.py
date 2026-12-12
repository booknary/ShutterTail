"""Offline contract tests for the WebView bridge and desktop session."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
from desktop_backend import DesktopBackend
from desktop_app import Bridge, frontend_html
from tests.test_birds import FakeClient, FakeTool


class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.photos = self.root / "photos"
        self.photos.mkdir()
        for name in ("one", "two"):
            Image.new("RGB", (200, 160), (40, 90, 130)).save(self.photos / (name + ".jpg"))
        self.backend = DesktopBackend()
        self.http = patch("requests.Session.request", side_effect=AssertionError("No live HTTP in desktop tests"))
        self.network = self.http.start()
        with patch("desktop_backend.ExifTool", FakeTool):
            self.backend.set_folder(str(self.photos))
            self.join()

    def tearDown(self):
        self.backend.close()
        self.http.stop()
        self.temp.cleanup()

    def join(self):
        self.backend.worker.join(20)
        self.assertFalse(self.backend.job["busy"])
        self.assertFalse(self.backend.job["error"], self.backend.job["error"])

    def birds(self):
        self.backend.open_birds()
        return [g["id"] for g in self.backend.snapshot()["groups"]]

    def test_appearance_persists_between_sessions_and_rejects_unknown_values(self):
        path = self.root / "appearance.db"
        backend = DesktopBackend(library_path=path)
        try:
            self.assertEqual(backend.snapshot()["appearance"], "lake")
            backend.set_appearance("night")
            with self.assertRaises(ValueError):
                backend.set_appearance("unknown")
        finally:
            backend.close()
        reopened = DesktopBackend(library_path=path)
        try:
            self.assertEqual(reopened.snapshot()["appearance"], "night")
        finally:
            reopened.close()

    def test_home_load_does_not_create_bird_database_or_modify_images(self):
        self.assertFalse(self.photos.with_name("photos_bird_results").exists())
        self.assertIsNone(self.backend.store)
        self.assertEqual(len(self.backend.snapshot()["groups"]), 2)
        self.assertFalse(any(g["checked"] for g in self.backend.groups))
        self.assertTrue(self.backend.image(self.backend.groups[0]["id"], "thumb")["url"].startswith("data:image/jpeg;base64,"))
        self.network.assert_not_called()

    def test_manual_boxes_merge_delete_undo_and_zero_api(self):
        first, second = self.birds()
        self.backend.checked([first, second], True)
        small = self.backend.box(first, [.2, .2, .4, .4])
        big = self.backend.box(first, [.1, .1, .5, .5])
        self.assertEqual(len(self.backend.store.get(first)["targets"]), 1)
        self.backend.annotate([first], ["白鹭"], big)
        self.backend.annotate([first], ["苍鹭"], big)
        self.assertTrue(self.backend.store.get(first)["checked"])
        self.assertEqual(self.backend.store.get(first)["targets"][0]["manual"], ["白鹭", "苍鹭"])
        self.backend.annotate([first, second], ["黑水鸡"])
        self.assertFalse(any(g["checked"] for g in self.backend.store.active()))
        self.backend.remove(first, big)
        self.assertEqual(self.backend.store.get(first)["targets"], [])
        self.backend.undo()
        self.assertEqual(self.backend.store.get(first)["targets"][0]["manual"], ["白鹭", "苍鹭"])
        self.network.assert_not_called()

    def test_preflight_invalidation_and_unchecked_exclusion(self):
        first, second = self.birds()
        self.backend.checked([first], True)
        self.backend.prepare()
        self.join()
        token = self.backend.preflight["token"]
        self.assertEqual(self.backend.preflight["groups"], 1)
        self.backend.checked([first], False)
        with self.assertRaisesRegex(ValueError, "清单已变化"):
            self.backend.recognize(token)
        self.assertTrue(all(job["status"] == "cancelled" for job in self.backend.store.jobs()))
        self.network.assert_not_called()

    def test_bulk_upload_inversion_and_settings_preserve_review_without_http(self):
        first, second = self.birds()
        self.backend.checked([first], True)
        self.backend.checked([first, second], "invert")
        self.assertFalse(self.backend.store.get(first)["checked"])
        self.assertTrue(self.backend.store.get(second)["checked"])
        self.backend.checked([first], "invert")
        self.assertTrue(self.backend.store.get(first)["checked"])
        self.assertTrue(self.backend.store.get(second)["checked"])
        self.backend.prepare()
        self.join()
        token = self.backend.preflight["token"]
        self.backend.set_key("test-only-not-a-real-key")
        self.assertEqual(self.backend.preflight["token"], token)
        self.backend.set_key("")
        self.assertEqual(self.backend.preflight["token"], token)
        self.backend.checked([first], "invert")
        self.assertIsNone(self.backend.preflight)
        self.assertTrue(self.backend.store.get(second)["checked"])
        with self.assertRaises(ValueError):
            self.backend.checked([second], "unexpected")
        self.network.assert_not_called()

    def test_budget_cache_and_key_not_serialized(self):
        ids = self.birds()
        self.backend.checked(ids, True)
        self.backend.set_key("dummy-test-credential")
        self.backend.prepare()
        self.join()
        # Distinct fixture contents would be distinct submissions; identical pixels share cache.
        client = FakeClient()
        with patch("desktop_backend.DongniaoClient", return_value=client), patch("bird_workflow.time.sleep"):
            self.backend.recognize(self.backend.preflight["token"], 1)
            self.join()
        self.assertEqual(len(client.submits), 1)
        state = self.backend.snapshot()
        self.assertNotIn("dummy-test-credential", json.dumps(state))
        files = self.backend.export(self.root / "export")
        for filename in files:
            self.assertNotIn("dummy-test-credential", Path(filename).read_text(encoding="utf-8-sig"))
        self.network.assert_not_called()

    def test_stale_group_and_unsafe_bridge_commands_rejected(self):
        first, _ = self.birds()
        self.backend.configure({"gpx": []})
        bridge = Bridge(self.backend)
        self.assertFalse(bridge.call("__dict__")["ok"])
        self.assertFalse(bridge.call("image", {"id": "C:/arbitrary/file"})["ok"])
        self.backend.set_key("dummy-test-credential")
        self.assertNotIn("dummy-test-credential", self.backend.safe_error("oops dummy-test-credential"))
        other = self.root / "empty"
        other.mkdir()
        with patch("desktop_backend.ExifTool", FakeTool):
            self.backend.set_folder(str(other))
            self.join()
        self.assertIsNone(self.backend.store)
        with self.assertRaises(ValueError):
            self.backend.image(first)

    def test_packaged_html_is_self_contained(self):
        html = frontend_html()
        self.assertNotIn('<script src=', html)
        self.assertNotIn('href="styles.css"', html)
        self.assertNotIn('href="glass.css"', html)
        self.assertIn('color-scheme:light', html)
        self.assertIn("data:image/x-icon;base64,", html)
        self.assertNotIn("localStorage", html)

    def test_window_resize_respects_readable_minimum(self):
        from unittest.mock import Mock
        bridge = Bridge(self.backend)
        bridge._window = Mock()
        bridge._window.native.WindowState = "Maximized"
        self.assertTrue(bridge.call("resize", {"width": 700, "height": 500})["ok"])
        bridge._window.restore.assert_called_once()
        bridge._window.resize.assert_called_once_with(1100, 680)
        bridge._window.native.WindowState = "Normal"
        bridge.call("window", {"command": "maximize"})
        bridge._window.maximize.assert_called_once()


if __name__ == "__main__":
    unittest.main()
