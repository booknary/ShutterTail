"""Organization, incremental scans and bounded queries; never submit cloud images."""
from copy import deepcopy
from contextlib import closing
import json
import os
from pathlib import Path
from shutil import copytree
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
from desktop_backend import DesktopBackend
from discovery_cache import DiscoveryCache
from library_catalog import LibraryCatalog
from photo_organizer import review_flags, review_signature
from tests.test_birds import FakeTool


class CountingTool(FakeTool):
    reads = []
    def read(self, paths):
        self.reads.append(len(paths))
        data = super().read(paths)
        for row in data.values(): row.update({'GPS:GPSLatitude':30.4, 'GPS:GPSLongitude':114.5})
        return data


class OrganizerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.photos=self.root/'photos';self.photos.mkdir()
        for n in range(4): Image.new('RGB',(90,60),(n*40,90,120)).save(self.photos/f'{n}.jpg')
        CountingTool.reads=[]
        self.exif=patch('desktop_backend.ExifTool',CountingTool);self.exif.start()
        self.network=patch('requests.Session.request',side_effect=AssertionError('No live API allowed'));self.network.start()
        self.backend=DesktopBackend(library_path=self.root/'libraries.sqlite3')
        self.backend.set_folder(self.photos);self.wait();self.backend.open_birds()

    def wait(self):
        if self.backend.worker:self.backend.worker.join(15)
        self.assertFalse(self.backend.job['busy']);self.assertFalse(self.backend.job['error'],self.backend.job['error'])

    def tearDown(self):
        self.backend.close();self.exif.stop();self.network.stop();self.temp.cleanup()

    def test_incremental_refresh_and_forced_metadata_read(self):
        self.assertEqual(CountingTool.reads,[4])
        self.backend.refresh_library();self.wait();self.assertEqual(CountingTool.reads,[4])
        Image.new('RGB',(90,60),'red').save(self.photos/'new.jpg')
        self.backend.refresh_library();self.wait();self.assertEqual(CountingTool.reads,[4,1])
        self.assertEqual(len(self.backend.snapshot()['groups']),5)
        self.backend.refresh_library(full=True);self.wait();self.assertEqual(CountingTool.reads,[4,1,5])

    def test_changed_source_read_and_cache_race_rejected(self):
        source=self.photos/'0.jpg';stat=source.stat();os.utime(source,ns=(stat.st_atime_ns,stat.st_mtime_ns+1000000))
        self.backend.refresh_library();self.wait();self.assertEqual(CountingTool.reads,[4,1])
        cache=DiscoveryCache()
        class Race(FakeTool):
            def read(_,paths):
                result=super().read(paths);paths[0].write_bytes(b'changed');return result
        try:
            with self.assertRaisesRegex(ValueError,'扫描期间'):cache.read([source],Race())
        finally:cache.close()

    def test_rating_favorite_saved_and_undo_without_api_or_picture_change(self):
        g=self.backend.store.active()[0];source=Path(g['source']);before=(source.read_bytes(),source.stat().st_mtime_ns)
        self.backend.organize([g['id']],rating=5,favorite=True)
        r=self.backend.library_query(dict(rating=4,favorite=True));self.assertEqual(r['total'],1)
        self.backend.refresh_library();self.wait()
        self.assertEqual(self.backend.store.get(g['id'])['rating'],5)
        self.backend.undo();self.assertEqual(self.backend.library_query(dict(favorite=True))['total'],0)
        self.assertEqual((source.read_bytes(),source.stat().st_mtime_ns),before)
        with self.assertRaises(ValueError):self.backend.organize([g['id']],rating=6)

    def test_review_disagreement_and_ack_changes_when_suggestions_change(self):
        g=self.backend.store.active()[0];g['targets']=[dict(id='target',manual=[],suggestions=[dict(candidates=[dict(name='白鹭')])])]
        self.assertEqual(review_flags(g),['unlabeled','pending'])
        g['targets'][0]['manual']=['苍鹭'];self.assertEqual(review_flags(g),['disagreement'])
        self.backend.store.save(g);self.backend.acknowledge_review(g['id'])
        g=self.backend.store.get(g['id']);self.assertEqual(review_flags(g),[])
        g['targets'][0]['suggestions'][0]['candidates'][0]['name']='大白鹭'
        self.assertEqual(review_flags(g),['disagreement'])
        g['bird_presence']='nonbird';self.assertEqual(review_flags(g),[])

    def test_albums_and_confirmed_only_report_persist(self):
        groups=self.backend.store.active();self.backend.annotate([g['id'] for g in groups[:2]],['白鹭','苍鹭'])
        g=groups[2];g['targets']=[dict(id='t',manual=[],suggestions=[dict(candidates=[dict(name='燕子')])])];self.backend.store.save(g);self.backend._index_library()
        album=self.backend.albums('save','白鹭',dict(query='白鹭',folder=str(self.photos)))
        self.assertEqual(self.backend.library_query(album[0]['filters'])['total'],2)
        report=self.backend.observation_summary({});self.assertEqual(report['species'],2)
        self.assertEqual({r['photos'] for r in report['rows']},{2})
        out=self.root/'summary.json';self.backend.export_observations({},out)
        self.assertNotIn('燕子',out.read_text(encoding='utf-8'))
        with self.assertRaises(FileExistsError):self.backend.export_observations({},out)
        self.backend.close();self.backend=DesktopBackend(library_path=self.root/'libraries.sqlite3')
        self.assertEqual(self.backend.albums()[0]['name'],'白鹭')

    def test_nonbird_excluded_from_summary_and_exports_until_undo(self):
        identity = self.backend.store.active()[0]['id']
        self.backend.annotate([identity], ['白鹭'])
        self.backend.presence([identity], 'nonbird')
        self.assertEqual(self.backend.observation_summary({})['rows'], [])
        self.assertEqual(self.backend.store.get(identity)['labels'], ['白鹭'])
        for extension in ('csv', 'json'):
            path = self.root / ('report.' + extension)
            result = self.backend.export_observations({}, path)
            self.assertEqual(result['rows'], 0)
            self.assertNotIn('白鹭', path.read_text(encoding='utf-8-sig'))
        self.backend.undo()
        row, = self.backend.observation_summary({})['rows']
        self.assertEqual((row['species'], row['photos']), ('白鹭', 1))

    def test_relink_rejects_partial_backup_and_preserves_old_index(self):
        backup = self.root / 'backup'
        copytree(self.photos, backup)
        Image.new('RGB', (80, 60)).save(self.photos / 'later.jpg')
        self.backend.refresh_library()
        self.wait()
        identity = next(g['id'] for g in self.backend.store.active() if g['name'] == 'later.jpg')
        self.backend.annotate([identity], ['白鹭'])
        self.backend.close()
        self.photos.rename(self.root / 'disconnected')
        self.backend = DesktopBackend(library_path=self.root / 'libraries.sqlite3')
        for confirm in (False, True):
            with self.assertRaisesRegex(ValueError, '缺少.*1 组'):
                self.backend.relink_library(str(self.photos), str(backup), confirm)
        self.assertEqual(self.backend.recent_folders, [str(self.photos)])
        self.assertEqual(self.backend.library_query({})['total'], 5)
        self.assertEqual(self.backend.library_query({'query': '白鹭'})['total'], 1)

    def test_safe_relink_moved_folder_keeps_manual_rating_tracks(self):
        g=self.backend.store.active()[0];self.backend.annotate([g['id']],['白鹭']);self.backend.organize([g['id']],5,True)
        route=self.photos/'route.gpx';route.write_text('<gpx/>')
        self.backend.libraries.configure(self.photos,[str(route)],dict(show=True,hidden=[]))
        self.backend.close();new=self.root/'moved';self.photos.rename(new)
        self.backend=DesktopBackend(library_path=self.root/'libraries.sqlite3')
        preview=self.backend.relink_library(str(self.photos),str(new));self.assertEqual(preview['groups'],4)
        self.backend.relink_library(str(self.photos),str(new),True);self.wait()
        self.assertEqual(self.backend.store.get(g['id'])['labels'],['白鹭'])
        self.assertEqual(self.backend.store.get(g['id'])['rating'],5)
        self.assertEqual(self.backend.config['gpx'],[str(new/'route.gpx')])
        self.assertNotIn(str(self.photos),self.backend.recent_folders)
        self.assertEqual(self.backend.library_query({})['total'],4)

    def test_relink_refuses_changed_file_and_unrelated_record(self):
        self.backend.close();new=self.root/'moved';self.photos.rename(new)
        self.backend=DesktopBackend(library_path=self.root/'libraries.sqlite3')
        (new/'0.jpg').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'照片已变化'):self.backend.relink_library(str(self.photos),str(new),True)
        self.assertIn(str(self.photos),self.backend.recent_folders)

    def test_relink_rechecks_active_records_before_committing_scan(self):
        from bird_images import discover
        from bird_store import RECORD_FILENAME

        new = self.root / 'moved'
        self.backend.close()
        self.photos.rename(new)
        self.backend = DesktopBackend(library_path=self.root / 'libraries.sqlite3')

        def scan_after_removal(folder, tool, cache):
            (folder / '0.jpg').unlink()
            return discover(folder, tool, cache)

        with patch('desktop_backend.discover', side_effect=scan_after_removal):
            self.backend.relink_library(str(self.photos), str(new), True)
            self.backend.worker.join(15)
        self.assertFalse(self.backend.job['busy'])
        self.assertIn('缺少原照片库', self.backend.job['error'])
        self.assertEqual(self.backend.recent_folders, [str(self.photos)])
        self.assertEqual(self.backend.library_query({})['total'], 4)
        with closing(sqlite3.connect((new / RECORD_FILENAME).as_uri() + '?mode=ro', uri=True)) as db:
            self.assertEqual(sum(json.loads(data)['active'] for data, in db.execute('SELECT data FROM groups')), 4)

    def test_lightroom_auto_requires_stable_manifest_and_deduplicates(self):
        g=self.backend.store.active()[0];exchange=self.photos/'.shuttertail-lightroom';exchange.mkdir()
        Image.new('RGB',(60,40),'red').save(exchange/'edit.jpg')
        manifest=exchange/'a.shuttertail.json'
        manifest.write_text(json.dumps(dict(schema=1,source=g['source'],jpeg='edit.jpg',photo_id='one')),encoding='utf-8')
        self.assertTrue(self.backend.poll_lightroom()['waiting'])
        self.assertTrue(self.backend.poll_lightroom()['changed']);self.wait()
        self.assertEqual(self.backend.lightroom_status()['versions'],1);self.assertTrue(self.backend.lightroom_status()['last'])
        self.assertFalse(self.backend.poll_lightroom()['changed'])
        self.backend.lightroom_status(False);manifest.write_text(manifest.read_text()+' ')
        self.assertFalse(self.backend.poll_lightroom()['changed'])


class CatalogPagingTests(unittest.TestCase):
    def test_large_index_paging_spatial_bounds_and_legacy_upgrade(self):
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory);path=folder/'index.sqlite3'
            group=dict(id='old',name='one.JPG',capture='2026:11:12 08:00:00',labels=['白鹭'],targets=[],files=[],active=True,
                       map_info=dict(mappable=True,gps=[30.,114.],date='2026-11-12'))
            with closing(sqlite3.connect(path)) as db, db:
                db.execute('CREATE TABLE photos(id TEXT PRIMARY KEY,folder TEXT NOT NULL,data TEXT NOT NULL)')
                db.execute('INSERT INTO photos VALUES(?,?,?)',('legacy',str(folder),json.dumps(dict(group,library_folder=str(folder)))))
            catalog=LibraryCatalog(path)
            try:
                self.assertEqual(catalog.query({})['total'],1)
                precise=dict(deepcopy(group), id='precise', map_info=dict(group['map_info'],gps=[30.11,114.1234567]))
                catalog.update(folder,[precise,dict(precise,id='copy')])
                exact=catalog.query(dict(map=True,zoom=18,cluster_radius=0))['markers']
                self.assertEqual([m['count'] for m in exact],[2])
                self.assertEqual(catalog.query(dict(focus=exact[0]['bounds']))['page_total'],2)
                groups=[dict(deepcopy(group),id=str(n),name=f'{n}.JPG',map_info=dict(group['map_info'],gps=[n%120-60,n%350-175])) for n in range(6000)]
                catalog.update(folder,groups)
                r=catalog.query(dict(map=True,zoom=16,limit=80));self.assertEqual(r['total'],6000);self.assertEqual(len(r['groups']),80);self.assertLessEqual(len(r['markers']),320)
                second=catalog.query(dict(offset=80,limit=80));self.assertFalse({g['id'] for g in r['groups']}&{g['id'] for g in second['groups']})
                area=catalog.query(dict(bounds=[-10,170,10,-170],map=True,limit=200));self.assertTrue(all(abs(g['map_info']['gps'][1])>=170 for g in area['groups']))
                self.assertEqual(catalog.query(dict(query='白鹭'))['total'],6000)
                before=catalog.db.total_changes;catalog.update(folder,groups);self.assertEqual(before,catalog.db.total_changes)
            finally:catalog.close()


if __name__=='__main__':unittest.main()
