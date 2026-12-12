"""Compatibility and failure paths, without photographer data or HTTP."""
from datetime import timedelta
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bird_images import discover
from bird_store import BirdStore
import detector_model
from metadata import (ExifTool, RAW_SUFFIXES, _orf_image_hash, _other_metadata,
                      has_existing_gps, verify_raw_preview)
from photo_workflow import Settings, create_preview
from track import read_gpx_files, nearest_from_tracks


class Reader:
    def read(self, paths):
        return {p: {"ExifIFD:DateTimeOriginal": "2026:01:01 08:00:00"} for p in paths}


class CompatibilityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.track = self.root / "walk.gpx"
        self.write_track()

    def write_track(self, version="1.1", elevation=" ", lon="179.99999"):
        self.track.write_text(f"""<gpx xmlns="http://www.topografix.com/GPX/{version.replace('.', '/')}"
          version="{version}" xmlns:x="urn:example"><trk><trkseg>
          <trkpt lat="0" lon="{lon}"><ele>{elevation}</ele><time>2026-01-01T08:00:00.000+08:00</time>
          <extensions><x:speed>3</x:speed></extensions></trkpt>
          <trkpt lat="0" lon="-179.99999"><time>2026-01-01T00:00:10Z</time></trkpt>
          <trkpt lat="0" lon="10"><time>  </time></trkpt></trkseg></trk></gpx>""", encoding="utf-8-sig")

    def test_gpx_timezones_no_height_and_dateline(self):
        for version in ("1.0", "1.1"):
            self.write_track(version)
            tracks = read_gpx_files((self.track,), 5)
            self.assertEqual(tracks.point_count, 2)
            point, _ = nearest_from_tracks(tracks, tracks.sources[0].begin + timedelta(seconds=5), 60)
            self.assertAlmostEqual(abs(point.longitude), 180)
            self.assertIsNone(point.altitude)

    def test_gpx_no_guessing(self):
        for bad in ("<rte><rtept/></rte>", "<wpt/>", "<trk><trkseg><trkpt/></trkseg></trk>"):
            self.track.write_text("<gpx>" + bad + "</gpx>")
            with self.assertRaisesRegex(ValueError, "轨迹点"):
                read_gpx_files((self.track,), 5)
        self.write_track(elevation="NaN")
        with self.assertRaisesRegex(ValueError, "海拔"):
            read_gpx_files((self.track,), 5)
        self.write_track()
        self.track.write_text(self.track.read_text(encoding="utf-8-sig").replace("+08:00", ""))
        with self.assertRaisesRegex(ValueError, "缺少时区"):
            read_gpx_files((self.track,), 5)

    def test_scopes_and_default(self):
        for ext in RAW_SUFFIXES | {".jpeg", ".jpg", ".dng"}:
            (self.root / ("frame" + ext.upper())).touch()
        for scope, count in (({}, 2), ({"write_scope": "raw"}, 7), ({"write_scope": "both"}, 9)):
            settings = Settings(self.root, self.track, self.root, in_place=True, **scope)
            plan = create_preview(settings, Reader())
            self.assertEqual(len(plan.entries), 9)
            self.assertEqual(sum(e.position is not None for e in plan.entries), count)
        with self.assertRaisesRegex(ValueError, "写入范围"):
            create_preview(Settings(self.root, self.track, self.root, in_place=True, write_scope="bad"), Reader())

    def test_upgrade_keeps_jpeg_labels_only_for_unchanged_primary(self):
        image = self.root / "frame.JPG"
        image.write_bytes(b"existing")
        store = BirdStore.for_folder(self.root)
        self.addCleanup(store.close)
        store.import_groups(discover(self.root, Reader()))
        original = store.active()[0]
        original["labels"] = ["bird"]
        store.save(original)
        (self.root / "frame.NEF").touch()
        store.import_groups(discover(self.root, Reader()))
        paired = store.active()[0]
        self.assertEqual((paired["id"], paired["labels"]), (original["id"], ["bird"]))
        self.assertEqual(len(paired["files"]), 2)
        image.write_bytes(b"new")
        store.import_groups(discover(self.root, Reader()))
        self.assertFalse(store.active()[0]["labels"])

    def test_gps_protection(self):
        self.assertFalse(has_existing_gps({"GPS:GPSVersionID": "2 3 0 0"}))
        for row in ({"GPS:GPSVersionID": 2}, {"GPS:GPSLatitude": 0}, {"GPS:GPSLongitude": ""},
                    {"GPS:GPSTimeStamp": "00:00:00"}, {"XMP-exif:GPSLatitude": 0}):
            self.assertTrue(has_existing_gps(row))
        self.assertIn("ExifIFD:FocalLength", _other_metadata({"ExifIFD:FocalLength": 300}))

    def test_bad_raw_does_not_block_jpeg(self):
        tool = ExifTool.__new__(ExifTool)
        good, bad = self.root/"a.jpg", self.root/"b.cr3"
        bad.write_bytes(b"invalid")
        import json
        def read(args, paths, timeout):
            if bad in paths:
                raise RuntimeError("ExifTool 失败")
            return json.dumps([{"SourceFile": str(good)}])
        tool._run = read
        rows = tool.read([good, bad])
        self.assertIn("ReadError", rows[bad])
        self.assertNotIn("ReadError", rows[good])
        with self.assertRaises(RuntimeError):
            tool.read([bad], detailed=True)

    def test_raw_bounds_and_preview_change(self):
        src = self.root / "a.orf"
        src.write_bytes(b"x" * 20)
        for offset, count in ((8, 15), (0, 10), (-1, 1), (8, 0), ("8 9", "1 1")):
            with self.assertRaises(ValueError):
                _orf_image_hash(src, {"IFD0:StripOffsets": offset, "IFD0:StripByteCounts": count})
        with patch.object(ExifTool, "embedded_jpeg", side_effect=[b"abc", b"xyz"]):
            with self.assertRaisesRegex(RuntimeError, "内嵌预览"):
                verify_raw_preview(ExifTool.__new__(ExifTool), src, src)

    def test_download_cancel_and_invalid_hash(self):
        dest = self.root / "model.onnx"
        class Response(BytesIO):
            def geturl(self):
                return detector_model.URL
        with patch.object(detector_model, "cache_path", return_value=dest), patch.object(
                detector_model, "urlopen", side_effect=lambda *a, **k: Response(b"invalid")):
            self.assertFalse(detector_model.download_model(lambda: True))
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                detector_model.download_model()
            self.assertEqual(list(self.root.iterdir()), [self.track])
