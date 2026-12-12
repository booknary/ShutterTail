"""Original-file writes are exercised only on disposable photos."""
from datetime import datetime, timezone
from hashlib import sha256
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
from metadata import ExifTool, write_gps_in_place, verify_copy
from photo_workflow import Settings, create_preview, process_preview
from track import Position
from bird_store import BirdStore, RECORD_FILENAME
from bird_images import discover, load_image
from desktop_backend import DesktopBackend
from tests.test_birds import FakeTool


class OriginalWriteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = tempfile.TemporaryDirectory()
        cls.base = Path(cls.fixture.name) / "base.jpg"
        Image.new("RGB", (40, 30), (47, 90, 120)).save(cls.base)
        cls.tool = ExifTool()
        cls.tool._run(["-overwrite_original", "-DateTimeOriginal=2026:09:13 09:00:00"], [cls.base])

    @classmethod
    def tearDownClass(cls):
        cls.fixture.cleanup()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.photo = self.root / "photo.jpg"
        shutil.copy2(self.base, self.photo)
        self.original = self.photo.read_bytes()
        self.position = Position(datetime(2026, 9, 13, 1, tzinfo=timezone.utc), 30.1, 114.2, 12., 0., False)

    def tearDown(self):
        self.temp.cleanup()

    def test_original_gps_only_preserves_times_and_windows_streams(self):
        before = self.tool.read([self.photo], detailed=True)[self.photo]
        stream = Path(str(self.photo) + ":shuttertrail-test")
        if os.name == "nt":
            stream.write_bytes(b"preserved stream")
        # Creating the fixture's ADS itself updates NTFS last-write time.
        stat = self.photo.stat()
        write_gps_in_place(self.tool, self.photo, self.position)
        after = self.tool.read([self.photo], detailed=True)[self.photo]
        verify_copy(before, after, self.position)
        self.assertEqual(self.photo.stat().st_mtime_ns, stat.st_mtime_ns)
        if os.name == "nt":
            self.assertEqual(self.photo.stat().st_birthtime_ns, stat.st_birthtime_ns)
            self.assertEqual(stream.read_bytes(), b"preserved stream")
        self.assertEqual(list(self.root.iterdir()), [self.photo])
        written = self.photo.read_bytes()
        with self.assertRaisesRegex(ValueError, "已有 GPS"):
            write_gps_in_place(self.tool, self.photo, self.position)
        self.assertEqual(self.photo.read_bytes(), written)

    def test_history_restores_preview_skip_and_completed_write_separately(self):
        track = self.root / "route.gpx"
        track.write_text('<gpx><trk><trkseg><trkpt lat="30" lon="114"><ele>12</ele>'
                         '<time>2026-09-13T01:00:00Z</time></trkpt></trkseg></trk></gpx>', encoding="utf-8")
        Image.new("RGB",(40,30)).save(self.root / "undated.jpg")
        backend = DesktopBackend()
        def finish():
            backend.worker.join(30)
            self.assertFalse(backend.job["busy"])
            self.assertFalse(backend.job["error"], backend.job["error"])
        try:
            backend.set_folder(self.root); finish()
            backend.configure(dict(gpx=[str(track)]))
            backend.preview_gps(); finish()
            preview = backend.snapshot()["rows"]
            self.assertEqual(len(preview), 2)
            self.assertEqual(self.photo.read_bytes(), self.original)
            backend.set_folder(self.root); finish()
            state = backend.snapshot()
            self.assertTrue(state["rows_history"])
            self.assertEqual(state["rows"], preview)
            with self.assertRaisesRegex(ValueError, "先预览"):
                backend.write_gps()
            backend.preview_gps(); finish()
            backend.write_gps(); finish()
            complete = backend.snapshot()["rows"]
            self.assertEqual(complete[0]["status"], "完成")
            self.assertIn("跳过", complete[1]["status"])
            backend.set_folder(self.root); finish()
            self.assertEqual(backend.rows, complete)
            # Earlier releases only persisted gps_matches. Existing EXIF alone is insufficient.
            group = next(g for g in backend.store.active() if g["name"]=="photo.jpg")
            group.pop("match_rows")
            backend.store.save(group)
            backend.preview_gps(); finish()  # Existing GPS must retain its original provenance.
            backend.set_folder(self.root); finish()
            self.assertEqual(backend.rows[0]["source"], "route.gpx")
            self.assertEqual(backend.rows[0]["status"], "完成")
            self.assertFalse(backend.snapshot()["can_write"])
            self.photo.unlink()
            backend.set_folder(self.root); finish()
            self.assertEqual([r["name"] for r in backend.rows], ["undated.jpg"])
        finally:
            backend.close()

    def test_changed_capture_with_same_size_and_mtime_rejects_gps(self):
        track = self.root / "route.gpx"
        track.write_text('<gpx><trk><trkseg><trkpt lat="30" lon="114"><ele>12</ele>'
                         '<time>2026-09-13T01:00:00Z</time></trkpt></trkseg></trk></gpx>')
        plan = create_preview(Settings(self.root, track, self.root, in_place=True), self.tool)
        self.assertIsNotNone(plan.entries[0].position)
        stat = self.photo.stat()
        edited = self.original.replace(b'2026:09:13', b'2026:09:14')
        self.assertNotEqual(edited, self.original)
        self.photo.write_bytes(edited)
        os.utime(self.photo, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        messages = []
        outcome = process_preview(plan, self.tool, lambda i, total, entry, status: messages.append(status))
        self.assertEqual(outcome, (0, 0, 1))
        self.assertIn("拍摄时间自预览后已变化", messages[0])
        self.assertEqual(self.photo.read_bytes(), edited)

    def test_failed_validation_never_replaces_original(self):
        with patch("metadata.verify_copy", side_effect=RuntimeError("bad image")):
            with self.assertRaisesRegex(RuntimeError, "bad image"):
                write_gps_in_place(self.tool, self.photo, self.position)
        self.assertEqual(self.photo.read_bytes(), self.original)
        self.assertEqual(list(self.root.iterdir()), [self.photo])

    def test_failed_replace_keeps_original(self):
        with patch("metadata._replace_original", side_effect=PermissionError("locked")):
            with self.assertRaises(PermissionError):
                write_gps_in_place(self.tool, self.photo, self.position)
        self.assertEqual(self.photo.read_bytes(), self.original)
        self.assertEqual(list(self.root.iterdir()), [self.photo])

    def test_final_time_failure_restores_original(self):
        utime = os.utime
        def fail_final(path, *args, **kwargs):
            if Path(path) == self.photo:
                raise PermissionError("cannot set final timestamp")
            return utime(path, *args, **kwargs)
        with patch("metadata.os.utime", side_effect=fail_final):
            with self.assertRaisesRegex(RuntimeError, "已恢复原档"):
                write_gps_in_place(self.tool, self.photo, self.position)
        self.assertEqual(self.photo.read_bytes(), self.original)
        self.assertEqual(list(self.root.iterdir()), [self.photo])

    def test_external_edit_with_same_size_and_mtime_is_not_overwritten(self):
        write = self.tool.write_gps
        stat = self.photo.stat()
        external = self.original[:-4] + b"edit"
        def edit_during_write(path, position):
            write(path, position)
            self.photo.write_bytes(external)
            os.utime(self.photo, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        with patch.object(self.tool, "write_gps", side_effect=edit_during_write):
            with self.assertRaisesRegex(RuntimeError, "照片已变化"):
                write_gps_in_place(self.tool, self.photo, self.position)
        self.assertEqual(self.photo.read_bytes(), external)
        self.assertEqual(list(self.root.iterdir()), [self.photo])

    def test_gps_identity_survives_restart_and_changed_pixels_do_not(self):
        store = BirdStore.for_folder(self.root)
        try:
            groups = discover(self.root, self.tool)
            store.import_groups(groups)
            identity = groups[0]["id"]
            store.annotate([identity], ["白鹭"])
            store.target(identity, [.1, .1, .8, .8])
            write_gps_in_place(self.tool, self.photo, self.position, store.remember_picture)
        finally:
            store.close()
        store = BirdStore.for_folder(self.root)
        try:
            groups = discover(self.root, self.tool)
            store.import_groups(groups, self.tool)
            self.assertEqual(groups[0]["id"], identity)
            self.assertEqual(store.get(identity)["labels"], ["白鹭"])
            self.assertEqual(len(store.get(identity)["targets"]), 1)
            load_image(store.get(identity))
            Image.new("RGB", (80, 60), "red").save(self.photo)
            self.tool._run(["-overwrite_original", "-DateTimeOriginal=2026:09:13 09:00:00"], [self.photo])
            changed = discover(self.root, self.tool)
            store.import_groups(changed, self.tool)
            self.assertNotEqual(changed[0]["id"], identity)
            self.assertEqual(store.active()[0]["labels"], [])
            self.assertFalse(store.get(identity)["active"])
        finally:
            store.close()


class FolderRecordTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.photos = self.root / "photos"
        self.photos.mkdir()
        Image.new("RGB", (30, 20)).save(self.photos / "one.jpg")
        self.backend = DesktopBackend()
        self.http = patch("requests.Session.request", side_effect=AssertionError("Unexpected HTTP"))
        self.network = self.http.start()

    def tearDown(self):
        self.backend.close()
        self.http.stop()
        self.temp.cleanup()

    def load(self, folder):
        with patch("desktop_backend.ExifTool", FakeTool):
            self.backend.set_folder(str(folder))
            self.backend.worker.join(20)
        self.assertFalse(self.backend.job["busy"])
        self.assertFalse(self.backend.job["error"], self.backend.job["error"])

    def test_legacy_migrated_once_and_portable_file_autoloaded(self):
        legacy = self.photos.with_name("photos_bird_results") / "records.sqlite3"
        store = BirdStore(legacy)
        groups = discover(self.photos, FakeTool())
        store.import_groups(groups)
        identity = groups[0]["id"]
        store.annotate([identity], ["白鹭"])
        store.target(identity, [.1, .1, .5, .5])
        store.checked(identity, True)
        store.save_job(dict(id="pending", group=identity, status="pending", task="existing-task"))
        store.close()
        legacy_hash = sha256(legacy.read_bytes()).hexdigest()
        self.load(self.photos)
        self.assertEqual(self.backend.store.path, self.photos / RECORD_FILENAME)
        self.assertEqual(self.backend.store.get(identity)["labels"], ["白鹭"])
        self.assertTrue(self.backend.store.get(identity)["checked"])
        self.assertEqual(self.backend.store.jobs()[0]["task"], "existing-task")
        self.assertEqual(sha256(legacy.read_bytes()).hexdigest(), legacy_hash)
        self.assertEqual({p.name for p in self.photos.iterdir()}, {"one.jpg", RECORD_FILENAME})
        self.backend.annotate([identity], ["苍鹭"])
        self.backend.close()
        moved = self.root / "moved"
        shutil.copytree(self.photos, moved)
        self.load(moved)
        group = self.backend.store.get(identity)
        self.assertEqual(group["labels"], ["白鹭", "苍鹭"])
        self.assertEqual(len(group["targets"]), 1)
        self.assertEqual(Path(group["source"]), moved / "one.jpg")
        load_image(group)
        self.load(self.photos)
        self.assertEqual(self.backend.store.get(identity)["labels"], ["白鹭", "苍鹭"])
        self.network.assert_not_called()

    def test_hidden_temporary_photo_is_never_imported(self):
        shutil.copy2(self.photos / "one.jpg", self.photos / ".shuttertrail-test.tmp.jpg")
        self.load(self.photos)
        self.assertEqual(len(self.backend.groups), 1)
        self.assertIsNone(self.backend.store)


if __name__ == "__main__":
    unittest.main()
