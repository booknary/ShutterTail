"""Full-folder local detection, unlimited confirmed batches and protected credentials."""
import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from PIL import Image
from desktop_backend import DesktopBackend
from desktop_app import Bridge
from bird_workflow import RecognitionRunner
from local_detection import detection_key
from tests.test_birds import FakeClient, FakeTool
from windows_credentials import WindowsCredentialStore, CredentialError, _Credential


class SimplifiedWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / 'nested').mkdir()
        for i in range(12):
            folder = self.root if i < 6 else self.root / 'nested'
            Image.new('RGB', (120, 100), (i * 19, 90, 70)).save(folder / f'{i:02}.jpg')
        self.network = patch('requests.Session.request', side_effect=AssertionError('No live API'))
        self.http = self.network.start()
        self.backend = DesktopBackend()
        with patch('desktop_backend.ExifTool', FakeTool):
            self.backend.set_folder(self.root)
            self.join()
        self.backend.open_birds()
        self.ids = [g['id'] for g in self.backend.store.active()]

    def tearDown(self):
        if self.backend.job['busy']:
            self.backend.pause.set()
            self.backend.worker.join(15)
        self.backend.close()
        self.http.assert_not_called()
        self.network.stop()
        self.temp.cleanup()

    def join(self):
        self.backend.worker.join(15)
        self.assertFalse(self.backend.job['busy'])
        self.assertFalse(self.backend.job['error'], self.backend.job['error'])

    def test_local_command_ignores_ui_subset_and_keeps_upload_checks(self):
        self.backend.checked(self.ids[:1], True)
        for group in self.backend.store.active():
            self.backend.store.save_cache(detection_key(group, 'fixture-model'), dict(detections=[]))
        with patch('local_detection.model_identity', return_value='fixture-model'), \
             patch('bird_detection.BirdDetector', side_effect=AssertionError('Cache expected')):
            self.assertTrue(Bridge(self.backend).call('detect', {'ids': self.ids[:1]})['ok'])
            self.join()
        self.assertEqual(self.backend.job['result'], dict(scanned=12, reused=12))
        self.assertEqual([g['id'] for g in self.backend.store.active() if g['checked']], self.ids[:1])
        self.assertTrue(all(g['detection'] == '未检出鸟' for g in self.backend.store.active()))

    def recognize(self, remaining):
        self.backend.checked(self.ids, True)
        self.backend.set_key('not-a-real-api-credential')
        self.backend.prepare()
        self.join()
        client = FakeClient(remaining=remaining)
        def runner(*args):
            return RecognitionRunner(*args, sleep=lambda _: None)
        with patch('desktop_backend.DongniaoClient', return_value=client), \
             patch('desktop_backend.RecognitionRunner', side_effect=runner):
            result = Bridge(self.backend).call('recognize', {'token': self.backend.preflight['token'], 'budget': 1})
            self.assertTrue(result['ok'], result)
            self.join()
        return client

    def test_confirmed_batch_over_ten_has_no_implicit_limit(self):
        client = self.recognize(50)
        self.assertEqual(len(client.submits), 12)
        self.assertEqual(self.backend.job['result']['completed'], 12)

    def test_platform_quota_still_stops_new_submissions(self):
        client = self.recognize(3)
        self.assertEqual(len(client.submits), 3)
        self.assertEqual(self.backend.job['result']['deferred'], 9)
        self.assertEqual(sum(j['status'] == 'queued' for j in self.backend.store.jobs()), 9)


class CredentialTests(unittest.TestCase):
    def test_failure_does_not_replace_existing_memory_key_or_leak_it(self):
        class Store:
            def load(self): return 'test-only-original'
            def save(self, value): raise CredentialError('模拟保存失败')
            def clear(self): raise CredentialError('模拟清除失败')
        backend = DesktopBackend(credentials=Store())
        try:
            with self.assertRaises(CredentialError): backend.set_key('test-only-replacement')
            with self.assertRaises(CredentialError): backend.set_key('')
            self.assertTrue(backend._key == 'test-only-original')
            self.assertTrue(backend.snapshot()['key_saved'])
            self.assertNotIn('test-only', json.dumps(backend.snapshot()))
        finally:
            backend.close()

    def test_unavailable_store_reports_error_without_blocking_offline_features(self):
        class Store:
            def load(self): raise CredentialError('无法读取凭据管理器')
        backend = DesktopBackend(credentials=Store())
        try:
            state = backend.snapshot()
            self.assertFalse(state['has_key'])
            self.assertEqual(state['key_error'], '无法读取凭据管理器')
            self.assertFalse(state['job']['error'])
        finally:
            backend.close()

    @unittest.skipUnless(os.name == 'nt', 'Windows credentials require Windows')
    def test_native_protected_key_survives_process_exit_and_clear_removes_it(self):
        target = 'ShutterTail/Verification/' + uuid4().hex
        store = WindowsCredentialStore(target)
        value = secrets.token_urlsafe(24)  # Random dummy value, never a service credential.
        first = DesktopBackend(credentials=store)
        try:
            self.assertFalse(first.snapshot()['has_key'])
            first.set_key(value)
            self.assertTrue(first.snapshot()['key_saved'])
            self.assertNotIn(value, json.dumps(first.snapshot()))
            self.assertTrue(first.close())
            self.assertFalse(first._key)
            script = ('import hashlib,sys; from windows_credentials import WindowsCredentialStore; '
                      'print(hashlib.sha256(WindowsCredentialStore(sys.argv[1]).load().encode()).hexdigest())')
            child = subprocess.run([sys.executable, '-c', script, target], capture_output=True, text=True, check=True)
            self.assertEqual(child.stdout.strip(), sha256(value.encode()).hexdigest())
            api = store._api()
            pointer = ctypes.POINTER(_Credential)()
            self.assertTrue(api.CredReadW(target, 1, 0, ctypes.byref(pointer)))
            try:
                self.assertEqual(pointer.contents.Persist, 2)
            finally:
                api.CredFree(pointer)
            reopened = DesktopBackend(credentials=store)
            try:
                self.assertTrue(reopened.snapshot()['has_key'])
                reopened.set_key('')
                self.assertFalse(reopened.snapshot()['key_saved'])
                self.assertFalse(store.load())
            finally:
                reopened.close()
        finally:
            first.close()
            store.clear()


if __name__ == '__main__':
    unittest.main()
