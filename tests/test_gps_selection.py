"""WebView write targets and library-specific GPS state, using disposable local photos."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from PIL import Image

from desktop_app import Bridge
from desktop_backend import DesktopBackend
from metadata import ExifTool, has_existing_gps


class GpsSelectionTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / "photos"
        self.folder.mkdir()
        self.track = self.root / "walk.gpx"
        self.track.write_text(
            '<gpx><trk><trkseg><trkpt lat="30" lon="114"><ele>12</ele>'
            '<time>2026-05-16T01:00:00Z</time></trkpt></trkseg></trk></gpx>', encoding="utf-8")
        self.photos = [self.folder / name for name in ("a.jpg", "b.jpg", "no-time.jpg")]
        for n, photo in enumerate(self.photos):
            Image.new("RGB", (96, 64), (n * 64, 100, 110)).save(photo)
        ExifTool()._run(["-overwrite_original", "-DateTimeOriginal=2026:05:16 09:00:00"], self.photos[:2])
        self.backend = DesktopBackend(library_path=self.root / "libraries.sqlite3")
        self.addCleanup(self.backend.close)
        self.bridge = Bridge(self.backend)
        self.backend.set_folder(self.folder, [str(self.track)])
        self.finish()

    def finish(self):
        self.backend.worker.join(30)
        self.assertFalse(self.backend.job["busy"])
        self.assertFalse(self.backend.job["error"], self.backend.job["error"])

    def preview(self):
        self.backend.preview_gps()
        self.finish()
        snapshot = self.backend.snapshot()
        self.assertTrue(snapshot["preview_id"])
        return snapshot

    def test_switching_folder_resets_clock_and_matching_but_refresh_keeps_calibration(self):
        config = dict(offset=90, timezone="Asia/Tokyo", delta=15, speed=15, mixed_travel=True,
                      stationary_m=45, write_scope="both")
        self.backend.configure(config)
        self.backend.set_folder(self.folder)
        self.finish()
        self.assertEqual(self.backend.config["offset"], 90)
        self.assertEqual(self.backend.config["write_scope"], "jpeg")
        other = self.root / "other"
        other.mkdir()
        Image.new("RGB", (96, 64)).save(other / "one.jpg")
        self.backend.set_folder(other)
        self.finish()
        self.assertEqual(self.backend.config, dict(offset=0, timezone="Asia/Shanghai", delta=60,
                         speed=5, mixed_travel=False, stationary_m=20, write_scope="jpeg",
                         output=str(other.resolve()), gpx=[]))
        self.backend.set_folder(self.folder)
        self.finish()
        self.assertEqual(self.backend.config["gpx"], [str(self.track.resolve())])
        self.assertEqual(self.backend.config["offset"], 0)

    def test_review_is_bound_to_preview_and_only_writes_confirmed_file(self):
        original = [p.read_bytes() for p in self.photos]
        old = self.preview()
        state = self.preview()
        self.assertEqual([r["latitude"] for r in state["rows"]], [30, 30, None], state["rows"])
        request = dict(preview_id=state["preview_id"], indices=[1], write_scope="jpeg")
        for changes in [dict(preview_id=old["preview_id"]), dict(write_scope="raw"),
                        *[dict(indices=ids) for ids in ([], None, [1, 1], [False], [2], [-1], [3], ["a.jpg"])]]:
            rejected = self.bridge.call("write", {**request, **changes})
            self.assertFalse(rejected["ok"], changes)
            self.assertFalse(self.backend.job["busy"])
        self.assertFalse(self.bridge.call("write", {})["ok"])
        self.assertEqual([p.read_bytes() for p in self.photos], original)
        self.assertTrue(self.bridge.call("write", request)["ok"])
        self.finish()
        self.assertEqual(self.backend.job["result"]["written"], 1)
        self.assertEqual(self.backend.rows[1]["status"], "完成")
        self.assertEqual(self.backend.rows[0], state["rows"][0])
        self.assertEqual(self.backend.rows[2], state["rows"][2])
        self.assertFalse(self.bridge.call("write", request)["ok"])
        for i in (0, 2):
            self.assertEqual(self.photos[i].read_bytes(), original[i])
        meta = ExifTool().read(self.photos)
        self.assertEqual([has_existing_gps(meta[p.resolve()]) for p in self.photos], [False, True, False])
        batch, = self.backend.record_tools()["gps"]
        self.assertEqual(batch["files"], 1)
        self.backend.undo_gps(batch["id"])
        self.finish()
        self.assertEqual(self.backend.job["result"]["undone"], 1)

    def test_changed_file_keeps_failure_visible_for_review(self):
        state = self.preview()
        self.photos[1].write_bytes(self.photos[1].read_bytes() + b"changed")
        changed = self.photos[1].read_bytes()
        reply = self.bridge.call("write", dict(preview_id=state["preview_id"], indices=[1]))
        self.assertTrue(reply["ok"], reply)
        self.finish()
        self.assertEqual(self.photos[1].read_bytes(), changed)
        self.assertEqual(self.backend.job["result"]["failed"], 1)
        row = self.backend.rows[1]
        self.assertIsNotNone(row["latitude"])
        self.assertTrue(row["status"].startswith("失败"))
        self.assertIn(row["status"], row["review"])
        self.assertEqual(self.backend.rows[0], state["rows"][0])

    def test_first_valid_match_for_group_is_indexed_once_and_history_never_overrides(self):
        class CountedRows(list):
            visits = 0

            def __iter__(self):
                self.visits += 1
                return super().__iter__()

        a, b = self.backend.groups[:2]
        b["location"] = "existing"
        rows = CountedRows(dict(group=a["id"], latitude=lat, longitude=4) for lat in (None, 0, 10))
        rows.append(dict(group=b["id"], latitude=5, longitude=6))
        self.backend.rows = rows
        first = self.backend.snapshot()["groups"]
        self.assertIn("0.000000, 4.000000", first[0]["location"])
        self.assertEqual(first[1]["location"], "existing")
        self.assertLessEqual(rows.visits, 2)  # One index pass plus serialization.
        self.backend.rows_history = True
        self.assertNotIn("轨迹预览", self.backend.snapshot()["groups"][0].get("location", ""))
