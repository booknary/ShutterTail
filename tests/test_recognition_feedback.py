"""Slow preparation, visible task transitions, unchanged uploads and full-detail viewing."""
import base64
from io import BytesIO
import os
from pathlib import Path
import tempfile
from threading import Event
import time
import unittest
from unittest.mock import patch, Mock

from PIL import Image, ImageOps
from bird_images import discover, full_preview, prepare_upload
from bird_store import BirdStore
from bird_workflow import plan_images, RecognitionRunner
from desktop_backend import DesktopBackend
from map_tiles import TileCache
from tests.test_birds import FakeClient, FakeTool


class RecognitionFeedbackTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        for i in range(10):
            Image.new('RGB', (400, 280), (i * 20, 90, 70)).save(self.folder / f'{i}.jpg')
        self.backend = DesktopBackend()
        self.network = patch('requests.Session.request', side_effect=AssertionError('No real HTTP'))
        self.http = self.network.start()
        with patch('desktop_backend.ExifTool', FakeTool):
            self.backend.set_folder(self.folder)
            self.join()
        self.backend.open_birds()
        self.store = self.backend.store
        self.backend.checked([g['id'] for g in self.store.active()], True)

    def tearDown(self):
        self.backend.close()
        self.http.assert_not_called()
        self.network.stop()
        self.temp.cleanup()

    def join(self):
        self.backend.worker.join(15)
        self.assertFalse(self.backend.job['busy'])
        self.assertFalse(self.backend.job['error'], self.backend.job['error'])

    def test_confirmation_exists_before_slow_encoding_finishes(self):
        entered, release = Event(), Event()
        def encode(*args):
            entered.set()
            if not release.wait(10):
                raise RuntimeError('Test preparation gate timed out')
            return prepare_upload(*args)
        with patch('bird_workflow.prepare_upload', side_effect=encode):
            try:
                begin = time.perf_counter()
                self.backend.prepare()
                self.assertLess(time.perf_counter() - begin, 1)
                self.assertTrue(entered.wait(5))
                state = self.backend.snapshot()
                self.assertEqual(len(state['preflight']['items']), 10)
                self.assertFalse(state['preflight']['ready'])
                self.assertTrue(state['job']['busy'])
            finally:
                release.set()
                self.join()
        self.assertTrue(self.backend.preflight['ready'])
        self.assertEqual(self.backend.preflight['prepared'], 10)
        token = self.backend.preflight['token']
        with patch('desktop_backend.plan_images', side_effect=AssertionError('Unchanged review was rebuilt')):
            self.backend.prepare()
        self.assertEqual(self.backend.preflight['token'], token)

    def test_ten_uploads_reuse_prepared_bytes_and_publish_each_transition(self):
        plans = plan_images(self.store)
        client = FakeClient()
        stages = []
        def notify(message):
            stages.append((message, [j['status'] for j in self.store.jobs()]))
        with patch('bird_workflow.prepare_upload', side_effect=AssertionError('Redundant encoding')):
            result = RecognitionRunner(self.store, client, notify=notify, sleep=lambda _: None).run(plans)
        self.assertEqual(result['completed'], 10)
        self.assertEqual(client.submits, [p.upload.data for p in plans])
        self.assertTrue(any('submitting' in states for _, states in stages))
        self.assertTrue(any('pending' in states for _, states in stages))
        self.assertEqual(sum('平台已受理' in message for message, _ in stages), 10)

    def test_content_changed_with_same_size_and_mtime_is_never_submitted(self):
        plans = plan_images(self.store)
        path = Path(self.store.get(plans[0].group)['source'])
        stat = path.stat()
        contents = bytearray(path.read_bytes())
        contents[-1] ^= 1
        path.write_bytes(contents)
        os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        client = FakeClient()
        with self.assertRaisesRegex(ValueError, '照片已变化'):
            RecognitionRunner(self.store, client, sleep=lambda _: None).run(plans)
        self.assertEqual(client.submits, [])

    def test_full_jpeg_retains_original_bytes_and_exif_orientation(self):
        path = self.folder / 'rotated.jpg'
        exif = Image.Exif(); exif[274] = 6
        Image.new('RGB', (240, 160), (140, 20, 80)).save(path, exif=exif, quality=97)
        group = next(g for g in discover(self.folder, FakeTool()) if g['source'] == str(path))
        data, mime, width, height, label = full_preview(group)
        self.assertEqual(data, path.read_bytes())
        self.assertEqual((mime, width, height, label), ('image/jpeg', 160, 240, '原始 JPEG'))
        self.store.import_groups([group])
        response = self.backend.image(group['id'], 'full')
        self.assertEqual(base64.b64decode(response['url'].split(',')[1]), data)
        self.assertEqual(response['encoded_width'], width)

    def test_raw_fallback_orientation_is_lossless(self):
        group = self.store.active()[0].copy()
        group['source'] = str(self.folder / 'raw.arw')
        image = Image.new('RGB', (100, 60), (15, 75, 90))
        image.putpixel((0, 0), (255, 0, 0))
        stream = BytesIO(); image.save(stream, 'JPEG', quality=95)
        tool = Mock(); tool.embedded_jpeg.return_value=stream.getvalue(); tool.orientation.return_value=6
        data, mime, w, h, label = full_preview(group, tool)
        self.assertEqual((mime, w, h, label), ('image/png', 60, 100, 'ARW 内嵌预览'))
        with Image.open(BytesIO(stream.getvalue())) as original, Image.open(BytesIO(data)) as actual:
            expected = original.convert('RGB').transpose(Image.Transpose.ROTATE_270)
            self.assertEqual(actual.tobytes(), expected.tobytes())

    def test_satellite_and_street_have_separate_cache_and_correct_mime(self):
        stream = BytesIO(); Image.new('RGB', (256,256)).save(stream, 'JPEG')
        jpeg = stream.getvalue()
        calls = []
        def fetch(url, **kwargs):
            calls.append((url, kwargs))
            response = Mock(status_code=200, content=jpeg, headers={'Cache-Control':'max-age=120'})
            return response
        cache = TileCache(self.folder / 'tiles', fetch)
        satellite = cache.get(3, 2, 4, 'satellite')
        self.assertTrue(satellite['url'].startswith('data:image/jpeg;'))
        self.assertTrue(cache.get(3, 2, 4, 'satellite')['cached'])
        cache.get(3, 2, 4)
        self.assertEqual(len(calls), 2)
        self.assertTrue(calls[0][0].endswith('/tile/3/4/2'))
        self.assertEqual(calls[1][0], 'https://tile.openstreetmap.org/3/2/4.png')
        with self.assertRaises(ValueError):
            cache.get(3, 2, 4, 'https://unexpected.example')


if __name__ == '__main__':
    unittest.main()
