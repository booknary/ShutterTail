from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from track import TrackPoint, TrackSummary, clean_track, nearest_position, read_gpx
from photo_workflow import parse_capture_time


UTC = timezone.utc


class TrackTests(unittest.TestCase):
    def test_gpx_uses_trackpoints_and_repairs_confirmed_midnight_rollover(self):
        xml = """<gpx xmlns="http://www.topografix.com/GPX/1/1">
          <wpt lat="0" lon="0"><time>2026-09-12T23:59:58Z</time></wpt>
          <trk><trkseg>
            <trkpt lat="30" lon="114"><ele>10</ele><time>2026-09-12T23:59:57Z</time></trkpt>
            <trkpt lat="30.00001" lon="114"><ele>11</ele><time>2026-09-13T24:00:03Z</time></trkpt>
          </trkseg></trk></gpx>"""
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.gpx"
            path.write_text(xml, encoding="utf-8")
            points, summary = read_gpx(path)
        self.assertEqual(len(points), 2)
        self.assertEqual(summary.midnight_fixed_count, 1)
        self.assertEqual(points[-1].time, datetime(2026, 9, 13, 0, 0, 3, tzinfo=UTC))

    def test_unconfirmed_24_hour_time_fails(self):
        xml = """<gpx><trk><trkseg>
          <trkpt lat="30" lon="114"><ele>10</ele><time>2026-09-13T24:00:03Z</time></trkpt>
          </trkseg></trk></gpx>"""
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.gpx"
            path.write_text(xml, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "无法确认"):
                read_gpx(path)

    def test_duplicate_fix_is_collapsed_and_conflicting_fix_is_excluded(self):
        xml = """<gpx><trk><trkseg>
          <trkpt lat="30" lon="114"><ele>10</ele><time>2026-09-12T22:00:00Z</time></trkpt>
          <trkpt lat="30" lon="114"><ele>10</ele><time>2026-09-12T22:00:00Z</time></trkpt>
          <trkpt lat="30.1" lon="114"><ele>10</ele><time>2026-09-12T22:00:10Z</time></trkpt>
          <trkpt lat="30.2" lon="114"><ele>10</ele><time>2026-09-12T22:00:10Z</time></trkpt>
          </trkseg></trk></gpx>"""
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.gpx"
            path.write_text(xml, encoding="utf-8")
            points, summary = read_gpx(path)
        self.assertEqual(len(points), 1)
        self.assertEqual(summary.duplicate_count, 1)
        self.assertEqual(summary.ambiguous_count, 2)

    def test_isolated_spike_removed_and_suspicious_interval_blocked(self):
        base = datetime(2026, 9, 13, tzinfo=UTC)
        points = [
            TrackPoint(base, 30, 114, 10, 0),
            TrackPoint(base + timedelta(seconds=5), 31, 115, 11, 0),
            TrackPoint(base + timedelta(seconds=10), 30.00001, 114, 12, 0),
        ]
        summary = TrackSummary(3, 0, 0, 0, 0, 0, 0)
        clean = clean_track(points, summary, 5)
        self.assertEqual(clean.summary.spike_count, 1)
        self.assertEqual(len(clean.points), 2)
        self.assertFalse(clean.blocked_intervals)
        changed = clean_track(points[:2], summary, 5)
        self.assertEqual(changed.summary.suspect_count, 2)
        match, reason = nearest_position(changed, base + timedelta(seconds=3), 60)
        self.assertIsNone(match)
        self.assertIn("异常位移", reason)

    def test_equal_time_distance_uses_midpoint_and_individual_burst_times(self):
        base = datetime(2026, 9, 13, tzinfo=UTC)
        points = (TrackPoint(base, 30, 114, 10, 0),
                  TrackPoint(base + timedelta(seconds=10), 32, 116, 12, 0))
        clean = clean_track(list(points), TrackSummary(2, 0, 0, 0, 0, 0, 0), 1_000_000)
        match, _ = nearest_position(clean, base + timedelta(seconds=5), 60)
        self.assertTrue(match.midpoint)
        self.assertEqual((match.latitude, match.longitude, match.altitude), (31, 115, 11))
        self.assertEqual(match.time, base + timedelta(seconds=5))
        other, _ = nearest_position(clean, base + timedelta(seconds=5, microseconds=1), 60)
        self.assertFalse(other.midpoint)
        self.assertEqual(other.time, points[1].time)

    def test_time_gap_skips(self):
        base = datetime(2026, 9, 13, tzinfo=UTC)
        clean = clean_track([TrackPoint(base, 30, 114, 10, 0)],
                            TrackSummary(1, 0, 0, 0, 0, 0, 0), 5)
        match, reason = nearest_position(clean, base + timedelta(seconds=61), 60)
        self.assertIsNone(match)
        self.assertIn("超过上限", reason)


class CaptureTimeTests(unittest.TestCase):
    def test_capture_uses_exif_timezone_and_subseconds_not_file_time(self):
        row = {"ExifIFD:DateTimeOriginal": "2026:09:13 06:37:35",
               "ExifIFD:OffsetTimeOriginal": "+08:00",
               "Composite:SubSecDateTimeOriginal": "2026:09:13 06:37:35.960+08:00"}
        actual = parse_capture_time(row, "+00:00", 2)
        self.assertEqual(actual, datetime(2026, 9, 12, 22, 37, 33, 960000, UTC))

    def test_missing_capture_time_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "DateTimeOriginal"):
            parse_capture_time({}, "+08:00", 0)


if __name__ == "__main__":
    unittest.main()
