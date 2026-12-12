"""Optimization contracts: unchanged data, bounded caching and exact photo results."""
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image, ImageOps

from bird_images import discover, load_image, validate_sources
from desktop_backend import DesktopBackend
from local_detection import detection_key
from metadata import ExifTool
from preview_resources import PreviewResources
from tests.test_birds import FakeTool


class PerformanceTests(unittest.TestCase):
    def test_unchanged_state_reads_no_database_and_delta_excludes_unmodified_groups(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)
            Image.new('RGB',(32,24)).save(path/'a.jpg')
            backend=DesktopBackend()
            try:
                with patch('desktop_backend.ExifTool',FakeTool):
                    backend.set_folder(path);backend.worker.join(20)
                backend.open_birds()
                first=backend.snapshot()
                with patch.object(backend.store,'active',side_effect=AssertionError('No idle SELECT')):
                    self.assertTrue(backend.snapshot(first['revision'])['unchanged'])
                backend._message('progress')
                progress=backend.snapshot(first['revision'])
                self.assertTrue(progress['delta']);self.assertNotIn('group_changes',progress)
                backend.annotate([first['groups'][0]['id']],['白鹭'])
                update=backend.snapshot(progress['revision'])
                self.assertEqual(update['group_changes'][0]['labels'],['白鹭'])
                self.assertNotIn('rows',update)
            finally:
                backend.close()

    def test_resource_paths_are_opaque_bounded_and_removed_on_close(self):
        cache=PreviewResources()
        folder=cache.directory
        try:
            with patch.object(cache,'limits',{'view':(2,6)}):
                first=cache.put(('private/photo.jpg','view'),b'1234',10,10)
                second=cache.put(('other','view'),b'5678',10,10)
                self.assertIsNone(cache.get(('private/photo.jpg','view')))
                self.assertEqual(second['transport'],'local')
                self.assertNotIn('private',first['url'])
                self.assertEqual(len(list(folder.iterdir())),1)
                cache.clear();self.assertEqual(list(folder.iterdir()),[])
        finally:
            cache.close()
        self.assertFalse(folder.exists())

    def test_local_and_compatible_image_transports_have_identical_jpeg_bytes(self):
        import base64
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)
            Image.new('RGB',(300,200),(25,86,127)).save(path/'a.jpg')
            backend=DesktopBackend()
            try:
                with patch('desktop_backend.ExifTool',FakeTool):
                    backend.set_folder(path);backend.worker.join(20)
                identity=backend.groups[0]['id']
                encoded=backend.image(identity,'view')['url'].split(',',1)[1]
                backend.image_resources=PreviewResources()
                local=backend.image(identity,'view')
                payload=(backend.image_resources.directory/local['url'].split('/')[-1]).read_bytes()
                self.assertEqual(payload,base64.b64decode(encoded))
                self.assertLess(len(json.dumps(local)),400)
            finally:
                backend.close()

    def test_oriented_pixels_and_stripped_metadata_are_identical_to_previous_loader(self):
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory)
            image=Image.new('RGB',(23,17))
            image.putdata([(i%256,(i*7)%256,(i*13)%256) for i in range(23*17)])
            for orientation in range(1,9):
                path=folder/f'{orientation}.jpg'
                exif=Image.Exif();exif[274]=orientation;exif[315]='private author'
                image.save(path,exif=exif,icc_profile=b'fixture-profile')
            for group in discover(folder,FakeTool()):
                with Image.open(group['source']) as source:
                    expected=ImageOps.exif_transpose(source).convert('RGB')
                with load_image(group) as actual:
                    self.assertEqual(actual.size,expected.size)
                    self.assertEqual(actual.tobytes(),expected.tobytes())
                    self.assertFalse(actual.info);self.assertFalse(actual.getexif())
                expected.close()

    def test_inflight_picture_cannot_repopulate_cache_after_folder_change(self):
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory)
            Image.new('RGB',(32,24)).save(folder/'a.jpg')
            backend=DesktopBackend()
            try:
                with patch('desktop_backend.ExifTool',FakeTool):
                    backend.set_folder(folder);backend.worker.join(20)
                def changed_folder(*args,**kwargs):
                    backend._image_epoch += 1
                    return Image.new('RGB',(32,24))
                with patch('desktop_backend.load_image',side_effect=changed_folder):
                    with self.assertRaisesRegex(ValueError,'照片库已变化'):
                        backend.image(backend.groups[0]['id'])
                self.assertFalse(backend._images)
            finally:
                backend.close()

    def test_local_cache_checks_contents_model_and_external_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory)
            Image.new('RGB',(30,30)).save(folder/'a.jpg')
            group=discover(folder,FakeTool())[0]
            original=detection_key(group,'model-a')
            self.assertEqual(original,detection_key(group,'model-a'))
            self.assertNotEqual(original,detection_key(group,'model-b'))
            with (folder/'a.jpg').open('ab') as photo:
                photo.write(b'changed')
            with self.assertRaisesRegex(ValueError,'照片已变化'):
                detection_key(group,'model-a')

    def test_exif_session_matches_one_shot_and_recovers_after_invalid_file(self):
        with tempfile.TemporaryDirectory(prefix='shuttertrail_中文_') as directory:
            path=Path(directory)/'照片.jpg'
            Image.new('RGB',(32,24),(23,40,50)).save(path)
            tool=ExifTool()
            expected=tool.read([path])
            binary=tool._run_bytes(['-b','-FileName'],[path])
            with tool.batch():
                process=tool._session.process
                self.assertEqual(tool.read([path]),expected)
                self.assertEqual(tool._run_bytes(['-b','-FileName'],[path]),binary)
                with self.assertRaisesRegex(RuntimeError,'ExifTool'):
                    tool.read([Path(directory)/'missing.jpg'])
                self.assertEqual(tool.read([path]),expected)
                self.assertIsNone(process.poll())
            self.assertIsNotNone(process.poll())
            self.assertIsNone(tool._session)

    def test_cached_detection_preserves_reviews_and_deleted_boxes_without_inference(self):
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory)
            Image.new('RGB',(32,24)).save(folder/'a.jpg')
            backend=DesktopBackend()
            try:
                with patch('desktop_backend.ExifTool',FakeTool):
                    backend.set_folder(folder);backend.worker.join(20)
                backend.open_birds()
                group=backend.groups[0];identity=group['id']
                found=[dict(box=[.1,.1,.3,.3],score=.9),dict(box=[.6,.6,.9,.9],score=.8)]
                backend.store.save_cache(detection_key(group,'fixture-model'),dict(detections=found))
                backend.store.detection(identity,found)
                targets=backend.store.get(identity)['targets']
                backend.store.delete_target(identity,targets[0]['id'])
                backend.annotate([identity],['白鹭'],targets[1]['id'])
                with patch('local_detection.model_identity',return_value='fixture-model'), \
                     patch('bird_detection.BirdDetector',side_effect=AssertionError('No model should initialize')), \
                     patch('requests.Session.request',side_effect=AssertionError('No network should be used')):
                    backend.detect([identity]);backend.worker.join(20)
                self.assertFalse(backend.job['busy']);self.assertFalse(backend.job['error'])
                self.assertEqual(backend.job['result'],dict(scanned=1,reused=1))
                final=backend.store.get(identity)['targets']
                self.assertEqual(len(final),1)
                self.assertEqual(final[0]['manual'],['白鹭'])
                self.assertEqual(final[0]['box'],targets[1]['box'])
            finally:
                backend.close()


if __name__=='__main__':unittest.main()
