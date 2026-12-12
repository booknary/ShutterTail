from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from photo_workflow import Settings, create_preview, process_preview
from track import nearest_from_tracks, read_gpx_files


UTC = timezone.utc


def write_track(path, points):
    nodes = [f'<trkpt lat="{lat}" lon="{lon}"><ele>10</ele>'
             f'<time>{time.isoformat()}</time></trkpt>' for time, lat, lon in points]
    path.write_text('<gpx><trk><trkseg>' + ''.join(nodes) + '</trkseg></trk></gpx>', encoding='utf-8')
    return path


class MultipleTrackTests(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.base = datetime(2026, 9, 13, 0, 0, tzinfo=UTC)

    def test_multiple_days_and_reversed_input_order(self):
        first = write_track(self.root / 'day1.gpx', [(self.base, 30, 114)])
        second = write_track(self.root / 'day2.gpx', [(self.base + timedelta(days=1), 35, 120)])
        collection = read_gpx_files((second, first), 5)
        self.assertEqual(collection.point_count, 2)
        for path, date, lat in ((first, self.base, 30), (second, self.base + timedelta(days=1), 35)):
            match, _ = nearest_from_tracks(collection, date + timedelta(seconds=2), 60)
            self.assertEqual(match.latitude, lat)
            self.assertEqual(Path(match.source), path)
        match, reason = nearest_from_tracks(collection, self.base + timedelta(hours=12), 60)
        self.assertIsNone(match)
        self.assertIn('超过上限', reason)

    def test_speed_filter_does_not_connect_separate_files(self):
        first = write_track(self.root / 'a.gpx', [(self.base, 30, 114)])
        second = write_track(self.root / 'b.gpx', [(self.base + timedelta(seconds=10), 35, 120)])
        collection = read_gpx_files((first, second), 5)
        self.assertEqual(collection.summary.suspect_count, 0)
        match, _ = nearest_from_tracks(collection, self.base + timedelta(seconds=9), 60)
        self.assertEqual(Path(match.source), second)

    def test_identical_overlapping_exports_are_accepted(self):
        fixes = [(self.base, 30, 114), (self.base + timedelta(seconds=10), 30.00001, 114)]
        first = write_track(self.root / 'a.gpx', fixes)
        second = write_track(self.root / 'b.gpx', fixes)
        collection = read_gpx_files((first, second), 5)
        match, reason = nearest_from_tracks(collection, self.base + timedelta(seconds=5), 60)
        self.assertTrue(match.midpoint)
        self.assertEqual(reason, '两点中点')
        self.assertEqual(Path(match.source), first)

    def test_conflicting_overlapping_coordinates_are_skipped(self):
        first = write_track(self.root / 'a.gpx', [(self.base, 30, 114)])
        second = write_track(self.root / 'b.gpx', [(self.base, 31, 115)])
        collection = read_gpx_files((first, second), 5)
        match, reason = nearest_from_tracks(collection, self.base, 60)
        self.assertIsNone(match)
        self.assertIn('重叠轨迹', reason)

    def test_partial_overlap_keeps_a_proven_continuous_midpoint(self):
        first = write_track(self.root / 'a.gpx', [(self.base, 30, 114)])
        second = write_track(self.root / 'b.gpx', [(self.base, 30, 114),
                      (self.base + timedelta(seconds=10), 30.00001, 114)])
        collection = read_gpx_files((first, second), 5)
        match, _ = nearest_from_tracks(collection, self.base + timedelta(seconds=5), 60)
        self.assertTrue(match.midpoint)
        self.assertEqual(Path(match.source), second)

    def test_equal_distance_does_not_bridge_a_recording_break(self):
        first = write_track(self.root / 'a.gpx', [(self.base, 30, 114)])
        second = write_track(self.root / 'b.gpx', [(self.base + timedelta(seconds=10), 30.00001, 114)])
        collection = read_gpx_files((first, second), 5)
        match, reason = nearest_from_tracks(collection, self.base + timedelta(seconds=5), 60)
        self.assertIsNone(match)
        self.assertIn('不同轨迹文件或轨迹段', reason)

    def test_stationary_fallback_uses_nearest_observed_endpoint(self):
        end = self.base + timedelta(minutes=18)
        file = write_track(self.root/'tripod.gpx', [(self.base,30,114),(self.base,30,114),(end,30.00005,114)])
        c = read_gpx_files((file,), 5)
        for minutes, expected in [(8,self.base),(9,self.base),(10,end)]:
            capture = self.base + timedelta(minutes=minutes)
            match, reason = nearest_from_tracks(c, capture, 60, 10)
            self.assertIn('停留匹配', reason)
            self.assertEqual(match.time, expected)
            self.assertAlmostEqual(match.stationary_distance_m,5.56,places=2)
            self.assertFalse(match.midpoint)
            self.assertIsNone(nearest_from_tracks(c, capture, 60, 5)[0])
            self.assertIsNone(nearest_from_tracks(c, capture, 60, 0)[0])
        self.assertIsNone(nearest_from_tracks(c, end+timedelta(minutes=2), 60, 10)[0])

    def test_stationary_fallback_respects_breaks_and_conflicts(self):
        end = self.base+timedelta(minutes=18)
        photo = self.base+timedelta(minutes=10)
        file = write_track(self.root/'tripod.gpx', [(self.base,30,114),(end,30.00005,114)])
        other = write_track(self.root/'other.gpx', [(self.base,31,114),(end,31.00005,114)])
        self.assertIsNone(nearest_from_tracks(read_gpx_files((file, other),5),photo,60,10)[0])
        file.write_text(file.read_text().replace('</trkpt><trkpt','</trkpt></trkseg><trkseg><trkpt'),encoding='utf-8')
        self.assertIsNone(nearest_from_tracks(read_gpx_files((file,),5),photo,60,10)[0])
        write_track(file, [(self.base,30,114),(end,30.00005,114)])
        file.write_text(file.read_text().replace('</trkpt><trkpt','</trkpt><trkpt lat="30" lon="114"/><trkpt'),encoding='utf-8')
        self.assertIsNone(nearest_from_tracks(read_gpx_files((file,),5),photo,60,10)[0])

    def test_mixed_travel_preserves_a_run_but_not_an_isolated_jump(self):
        rows = [(self.base+timedelta(seconds=i*5),30,114+x)
                for i,x in enumerate([0,.00002,.0007,.0014,.0021,.0028,.00281,.02,.00282])]
        path = write_track(self.root/'walk-and-ride.gpx',rows)
        walk = read_gpx_files((path,),5)
        mixed = read_gpx_files((path,),5,True)
        self.assertGreater(walk.summary.suspect_count,0)
        self.assertEqual(mixed.summary.spike_count,1)
        self.assertEqual(mixed.summary.suspect_count,0)
        self.assertEqual(mixed.point_count,8)

    def test_anomaly_in_one_recording_does_not_block_another(self):
        first = write_track(self.root / 'bad.gpx', [(self.base, 30, 114),
                                                   (self.base + timedelta(seconds=10), 31, 115)])
        second = write_track(self.root / 'good.gpx', [(self.base + timedelta(seconds=5), 30, 114)])
        collection = read_gpx_files((first, second), 5)
        match, _ = nearest_from_tracks(collection, self.base + timedelta(seconds=5), 60)
        self.assertEqual(Path(match.source), second)

    def test_preview_rejects_photo_changed_during_metadata_read(self):
        track = write_track(self.root / 'day.gpx', [(self.base, 30, 114)])
        photo = self.root / 'camera.jpg'
        photo.write_bytes(b'original')

        class ChangingReader:
            def read(self, paths):
                metadata = {path: {'ExifIFD:DateTimeOriginal': '2026:09:13 08:00:00'} for path in paths}
                photo.write_bytes(b'replacement')
                return metadata

        with self.assertRaisesRegex(RuntimeError, '重新预览.*camera.jpg'):
            create_preview(Settings(self.root, track, self.root, in_place=True), ChangingReader())

    def test_preview_selects_each_day_and_rechecks_every_gpx(self):
        first = write_track(self.root / 'day1.gpx', [(self.base, 30, 114)])
        second = write_track(self.root / 'day2.gpx', [(self.base + timedelta(days=1), 35, 120)])
        photos = self.root / 'photos'
        photos.mkdir()
        for name in ('day1.JPG', 'day2.ARW'):
            (photos / name).write_bytes(b'test metadata reader input')

        class MetadataReader:
            def read(self, paths):
                return {path.resolve(): {'ExifIFD:DateTimeOriginal':
                        '2026:09:13 08:00:00' if path.stem == 'day1' else '2026:09:14 08:00:00'}
                        for path in paths}

        settings = Settings(photos, (second, first, second), self.root / 'output', write_scope='both')
        preview = create_preview(settings, MetadataReader())
        self.assertEqual(len(preview.gpx_snapshots), 2)
        self.assertEqual([Path(entry.position.source) for entry in preview.entries], [first, second])
        second.write_text(second.read_text(encoding='utf-8') + '\n', encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, 'day2.gpx'):
            process_preview(preview, MetadataReader(), lambda *_: None)


if __name__ == '__main__':
    unittest.main()
