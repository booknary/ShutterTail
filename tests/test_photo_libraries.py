from contextlib import closing
from hashlib import sha256
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from bird_store import BirdStore
from desktop_backend import DesktopBackend
from session_log import SessionLog


class LibraryTests(unittest.TestCase):
    def test_drop_switch_reopen_and_removed_binding(self):
        with tempfile.TemporaryDirectory() as tmp, patch("desktop_backend.discover", return_value=[]):
            root = Path(tmp)
            a, b = root / "A", root / "B"
            a.mkdir()
            b.mkdir()
            x, y = root / "first.gpx", root / "第二条.GPX"
            x.touch()
            y.touch()
            index = root / "index.sqlite3"
            backend = DesktopBackend(library_path=index)
            def settle():
                backend.worker.join(10)
                self.assertFalse(backend.job["busy"])
                self.assertFalse(backend.job["error"], backend.job["error"])
            try:
                backend.import_paths([a, x, x])
                settle()
                self.assertEqual(backend.config["gpx"], [str(x)])
                backend.set_track_view(str(a), False, [str(x)+"|2026-11-03"])
                backend.import_paths([b])
                settle()
                self.assertEqual(backend.config["gpx"], [])
                self.assertEqual(backend.track_view, dict(show=True,hidden=[]))
                backend.import_paths([y])
                with self.assertRaises(ValueError):
                    backend.import_paths([a, b])
                self.assertEqual(backend.folder, str(b))
                backend.close()
                backend = DesktopBackend(library_path=index)
                self.assertEqual(backend.snapshot()["recent_folders"], [str(b), str(a)])
                backend.set_folder(a)
                settle()
                self.assertEqual(backend.config["gpx"], [str(x)])
                self.assertFalse(backend.track_view["show"])
                self.assertEqual(backend.track_view["hidden"], [str(x)+"|2026-11-03"])
                backend.configure({"gpx":[]})
                backend.set_folder(b)
                settle()
                self.assertEqual(backend.config["gpx"], [str(y)])
                backend.set_folder(a)
                settle()
                self.assertEqual(backend.config["gpx"], [])
            finally:
                backend.close()

    def test_old_records_and_unknown_versions(self):
        original = Path(__file__).parent / "fixtures/photos/ShutterTrail.birds.sqlite3"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / original.name
            shutil.copy2(original, path)
            with closing(sqlite3.connect(path)) as db:
                old = {t:list(db.execute(f"SELECT id,data FROM {t} ORDER BY id"))
                       for t in ("groups","jobs","cache")}
                self.assertTrue(old["groups"])
            store = BirdStore(path)
            self.assertEqual(len(store.groups()),len(old["groups"]))
            store.close()
            with closing(sqlite3.connect(path)) as db:
                for table, rows in old.items():
                    self.assertEqual(rows,list(db.execute(f"SELECT id,data FROM {table} ORDER BY id")))
                db.execute("PRAGMA user_version=99")
            before = sha256(path.read_bytes()).digest()
            with self.assertRaisesRegex(ValueError, "v99"):
                BirdStore(path)
            self.assertEqual(sha256(path.read_bytes()).digest(),before)

    def test_log_rotates_and_redacts_credentials(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = SessionLog(Path(tmp))
            log.handler.maxBytes = 120
            secret = "example-private-value"
            log.write("导入完成")
            log.write("sample "+secret+" Authorization: Bearer other-sample", key=secret, error=True)
            log.close()
            text = "".join(p.read_text(encoding="utf-8") for p in Path(tmp).iterdir())
            self.assertNotIn(secret,text)
            self.assertNotIn("other-sample",text)
            self.assertIn("ERROR",text)
            self.assertTrue(log.path.with_suffix(".log.1").exists())
