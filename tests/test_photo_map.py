"""Map correctness, local classifications and zero recognition requests."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from PIL import Image
from bird_store import BirdStore
from desktop_app import Bridge, frontend_html
from desktop_backend import DesktopBackend
from map_tiles import TileCache
from photo_map import bird_category, coordinates, photo_information, matching_provenance, track_geometry
from photo_workflow import PhotoMatch
from track import CleanTrack, Position, TrackCollection, TrackPoint, TrackSource, TrackSummary
from tests.test_birds import FakeTool


class MapMetadataTests(unittest.TestCase):
    def test_signed_coordinates_valid_zero_and_invalid_values(self):
        row = {"GPS:GPSLatitude": 30.5, "GPS:GPSLongitude": 120.25,
               "GPS:GPSLatitudeRef": "S", "GPS:GPSLongitudeRef": "W"}
        self.assertEqual(coordinates(row), [-30.5, -120.25])
        self.assertEqual(coordinates({"GPS:GPSLatitude": 0, "GPS:GPSLongitude": 0}), [0, 0])
        for value in (None, "invalid", "nan", "inf", 91):
            self.assertIsNone(coordinates({"GPS:GPSLatitude": value, "GPS:GPSLongitude": 1}))

    def test_capture_exposure_pair_fallback_conflict_and_datum(self):
        jpg, raw = Path("a.jpg"), Path("a.arw")
        rows = {jpg: {"ExifIFD:DateTimeOriginal": "2026:09:13 06:59:14", "ExifIFD:SubSecTimeOriginal": "457",
                      "ExifIFD:FNumber": 5.6, "ExifIFD:ExposureTime": "1/800", "ExifIFD:ISO": 640,
                      "File:FileModifyDate": "2030:01:01 00:00:00"},
                raw: {"GPS:GPSLatitude": 30, "GPS:GPSLongitude": 120, "GPS:GPSAltitude": 3,
                      "GPS:GPSAltitudeRef": 1}}
        info = photo_information(rows, jpg, [raw, jpg])
        self.assertEqual(info["gps"], [30, 120]);self.assertEqual(info["altitude"], -3)
        self.assertEqual(info["capture"], "2026-09-13 06:59:14.457")
        self.assertEqual(info["exposure"], 1/800);self.assertTrue(info["mappable"])
        rows[jpg].update({"GPS:GPSLatitude": 31, "GPS:GPSLongitude": 121, "GPS:GPSMapDatum": "Unknown datum"})
        info = photo_information(rows, jpg, [raw, jpg])
        self.assertEqual(info["gps"], [31, 121]);self.assertTrue(info["coordinate_conflict"])
        self.assertFalse(info["mappable"])
        self.assertIn("坐标系", info["reason"])

    def test_different_segments_gaps_blocked_intervals_and_days_are_not_joined(self):
        start = datetime(2026, 1, 1, 23, 59, 55, tzinfo=timezone.utc)
        points = tuple(TrackPoint(start+timedelta(seconds=t), 30, 120+t*.000001, 0, segment)
                       for t, segment in [(0,0),(3,0),(8,0),(10,1),(12,1),(90,1),(93,1),(96,1)])
        summary = TrackSummary(8,0,0,0,0,0,0)
        clean = CleanTrack(points, ((points[-2].time, points[-1].time),), summary)
        collection = TrackCollection((TrackSource(Path('test.gpx'), clean, points[0].time, points[-1].time),), summary)
        layers = track_geometry(collection, timezone.utc)
        self.assertEqual([layer['date'] for layer in layers], ['2026-01-01','2026-01-02'])
        self.assertEqual([len(part) for layer in layers for part in layer['segments']], [2,1,2,2,1])
        self.assertEqual([layer['start'] for layer in layers], ['23:59:55','00:00:03'])
        self.assertAlmostEqual(layers[0]['length_m'], .289, places=2)
        self.assertAlmostEqual(layers[1]['length_m'], .482, places=2)
        self.assertFalse(layers[0]['length_recorded'])

    def test_regular_sparse_track_draws_lines_without_bridging_a_pause(self):
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        times = [0, 120, 240, 360, 840, 960]
        points = tuple(TrackPoint(start+timedelta(seconds=t), 30, 120+t*.000001, 0, 0) for t in times)
        summary = TrackSummary(len(points),0,0,0,0,0,0)
        source = TrackSource(Path('slow.gpx'), CleanTrack(points, (), summary), points[0].time, points[-1].time)
        layers = track_geometry(TrackCollection((source,), summary), timezone.utc)
        self.assertEqual([len(p) for p in layers[0]['segments']], [4,2])


class MapLocalWorkflowTests(unittest.TestCase):
    def test_manual_classification_reopens_and_never_calls_cloud(self):
        with tempfile.TemporaryDirectory() as directory, patch('requests.Session.request', side_effect=AssertionError('No cloud')) as network:
            folder = Path(directory)
            for name in ('a.jpg','b.jpg'):
                Image.new('RGB',(30,30)).save(folder/name)
            backend = DesktopBackend()
            with patch('desktop_backend.ExifTool', FakeTool):
                backend.set_folder(folder);backend.worker.join(20)
            self.assertFalse(backend.job['error'])
            self.assertIsNone(backend.store)
            first, second = [g['id'] for g in backend.groups]
            self.assertEqual(backend.snapshot()['groups'][0]['map_category'],'unknown')
            backend.presence([first,second],'nonbird')
            backend.box(first,[.1,.1,.5,.5])
            self.assertEqual(bird_category(backend.store.get(first)),'nonbird')
            backend.annotate([first],['白鹭'])
            self.assertEqual(bird_category(backend.store.get(first)),'bird')
            backend.presence([second],'unknown')
            self.assertEqual(bird_category(backend.store.get(second)),'unknown')
            saved = backend.store.active();backend.close()
            with patch('desktop_backend.ExifTool', FakeTool):
                backend.set_folder(folder);backend.worker.join(20)
            self.assertEqual(backend.store.active(),saved)
            self.assertFalse(any(g['checked'] for g in saved))
            self.assertFalse(backend.store.jobs());network.assert_not_called();backend.close()

    def test_provenance_is_retained_but_not_fabricated_or_reused_for_changed_gps(self):
        with tempfile.TemporaryDirectory() as directory:
            source=Path(directory)/'a.jpg';source.write_bytes(b'fixture')
            store=BirdStore.for_folder(Path(directory))
            group=dict(id='group',files=[str(source)],active=True)
            store.save(group)
            moment=datetime(2026,9,12,22,50,38,tzinfo=timezone.utc)
            position=Position(moment,30,120,20,56.457,False,'track.gpx')
            store.record_gps_match(PhotoMatch(source,Path('a.jpg'),moment,position,'完成',7,0))
            group=store.get('group')
            group['map_info']=dict(gps=[30,120],gps_file='a.jpg',gps_date='2026:09:12',gps_time='22:50:38')
            self.assertEqual(matching_provenance(group)['delta'],56.457)
            group['map_info']['gps_time']='22:50:39'
            self.assertIsNone(matching_provenance(group))
            self.assertIsNone(matching_provenance({'map_info':{'gps':[30,120]}}))
            store.close()

    def test_self_contained_map_assets_and_bridge_rejects_arbitrary_tiles(self):
        html=frontend_html()
        self.assertNotIn('<script src=',html)
        self.assertIn('id="mapPage"',html)
        self.assertIn('id="mapExpand"',html)
        self.assertNotIn('https://unpkg.com',html)
        backend=DesktopBackend()
        self.assertFalse(Bridge(backend).call('map_tile',{'z':2,'x':'../../secret','y':0})['ok'])
        backend.close()


class MapTileTests(unittest.TestCase):
    def test_vector_label_anchor_and_independent_cache(self):
        def field(key, payload):
            return bytes([key << 3 | 2, len(payload)]) + payload
        feature = field(2, b'\x00\x00') + b'\x18\x01' + field(4, bytes([9, 20, 40]))
        layer = (field(1, b'place_labels') + field(2, feature) + field(3, b'name')
                 + field(4, field(1, '小河'.encode())) + b'\x28\x80\x02\x78\x02')
        fetch = Mock(return_value=Mock(status_code=200, content=field(3, layer), headers={}))
        with tempfile.TemporaryDirectory() as directory:
            cache = TileCache(directory, fetch)
            self.assertEqual(cache.get(14, 1, 2, 'labels')['labels'], [[0, '小河', 10/256, 20/256]])
            self.assertTrue(cache.get(14, 1, 2, 'labels')['cached'])
            fetch.assert_called_once()
            self.assertIn('shortbread_v1/14/1/2.mvt', fetch.call_args.args[0])
            with self.assertRaises(ValueError):
                cache.get(15, 1, 2, 'labels')

    def test_tiles_cached_and_requests_contain_no_photo_data(self):
        response=Mock(status_code=200,content=b'\x89PNG\r\n\x1a\nfixture',headers={'Cache-Control':'max-age=604800','ETag':'test'})
        fetch=Mock(return_value=response)
        with tempfile.TemporaryDirectory() as directory:
            cache=TileCache(directory,fetch)
            first=cache.get(2,1,1);second=cache.get(2,1,1)
            self.assertEqual(first['url'],second['url']);self.assertTrue(second['cached'])
            fetch.assert_called_once()
            args,kwargs=fetch.call_args
            self.assertEqual(args,('https://tile.openstreetmap.org/2/1/1.png',))
            self.assertEqual(set(kwargs),{'headers','timeout','allow_redirects'})
            self.assertIn('ShutterTail',kwargs['headers']['User-Agent'])
            self.assertFalse(kwargs['allow_redirects'])
            response.headers['Cache-Control']='max-age=0'
            original=cache.get(2,2,1)
            fetch.return_value=Mock(status_code=304,headers={'Cache-Control':'max-age=60'})
            renewed=cache.get(2,2,1)
            self.assertEqual(original['url'],renewed['url']);self.assertTrue(renewed['cached'])
            self.assertEqual(fetch.call_args.kwargs['headers']['If-None-Match'],'test')
            count=fetch.call_count
            cache.get(2,2,1)
            self.assertEqual(fetch.call_count,count)
            response.headers['Cache-Control']='no-store'
            fetch.return_value=response
            cache.get(2,0,0)
            self.assertFalse((Path(directory)/'2_0_0.png').exists())
            for values in [(20,0,0),(1,-1,0),(1,2,0),(True,0,0)]:
                with self.assertRaises(ValueError):cache.get(*values)

    def test_missing_tile_does_not_put_adjacent_tile_on_cooldown(self):
        import requests
        missing = requests.Response()
        missing.status_code = 404
        valid = Mock(status_code=200, content=b'\x89PNG\r\n\x1a\nfixture', headers={})
        fetch = Mock(side_effect=[missing, valid])
        with tempfile.TemporaryDirectory() as directory:
            cache = TileCache(directory, fetch)
            self.assertIsNone(cache.get(2, 1, 1, 'satellite')['url'])
            self.assertTrue(cache.get(2, 2, 1, 'satellite')['url'])
            self.assertEqual(fetch.call_count, 2)

    def test_connection_failure_has_cooldown_and_keeps_local_view_usable(self):
        import requests
        fetch=Mock(side_effect=requests.ConnectionError('offline'))
        with tempfile.TemporaryDirectory() as directory:
            cache=TileCache(directory,fetch)
            self.assertIsNone(cache.get(2,1,1)['url'])
            self.assertIsNone(cache.get(2,1,2)['url'])
            self.assertEqual(fetch.call_count,1)


if __name__=='__main__':unittest.main()
