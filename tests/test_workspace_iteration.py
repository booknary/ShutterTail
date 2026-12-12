"""New workflows use disposable photos and no cloud calls."""
from copy import deepcopy
from datetime import datetime, timezone, timedelta
import json
import os
import shutil
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
from bird_images import discover, full_preview
from bird_store import BirdStore
from record_history import RecordHistory
from gps_history import GpsHistory
from library_catalog import LibraryCatalog
from lightroom_sync import import_renditions, version_group
from metadata import ExifTool, write_gps_in_place, _other_metadata, image_identity
from tests.test_birds import FakeTool
from track import Position, read_gpx_files
from match_review import review_boundary
from photo_libraries import PhotoLibraries


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        for name in ('one','two'):
            Image.new('RGB',(80,60),'#528886').save(self.root/(name+'.jpg'))
        self.store = BirdStore.for_folder(self.root)
        self.store.import_groups(discover(self.root,FakeTool()))
        self.history = RecordHistory(self.store)
        self.ids = [g['id'] for g in self.store.active()]

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def test_batch_undo_persists_and_preserves_ai(self):
        self.store.annotate(self.ids[:1],['白鹭'])
        with self.history.change(self.ids,'批量标注'):
            self.store.annotate(self.ids,['苍鹭'])
        self.store.close()
        self.store = BirdStore.for_folder(self.root)
        history = RecordHistory(self.store)
        history.undo()
        self.assertEqual(self.store.get(self.ids[0])['labels'],['白鹭'])
        self.assertEqual(self.store.get(self.ids[1])['labels'],[])
        self.assertIsNone(history.latest())

    def test_conflicting_undo_refuses(self):
        with self.history.change(self.ids,'标注'):
            self.store.annotate(self.ids,['白鹭'])
        self.store.annotate(self.ids[:1],['灰鹭'])
        with self.assertRaisesRegex(ValueError,'已变化'):
            self.history.undo()
        self.assertEqual(self.store.get(self.ids[0])['labels'],['白鹭','灰鹭'])

    def test_failed_batch_rolls_back_records_jobs_and_history(self):
        self.store.checked(self.ids[0],True)
        self.store.save_job(dict(id='queued',group=self.ids[0],status='queued'))
        before=deepcopy(self.store.active())
        with self.assertRaisesRegex(RuntimeError,'interrupted'):
            with self.history.change(self.ids,'批量标注'):
                self.store.annotate(self.ids,['白鹭'])
                raise RuntimeError('interrupted')
        self.assertEqual(self.store.active(),before)
        self.assertEqual(self.store.job('queued')['status'],'queued')
        self.assertIsNone(self.history.latest())

    def test_snapshots_restore_only_annotations_and_are_bounded(self):
        self.store.annotate(self.ids,['白鹭'])
        name=self.history.backup()
        self.store.annotate(self.ids,['苍鹭'])
        self.store.save_job(dict(id='cloud',status='pending',result_id='do-not-resubmit'))
        self.history.restore_annotations(name)
        self.assertEqual(self.store.get(self.ids[0])['labels'],['白鹭'])
        self.assertEqual(self.store.job('cloud')['status'],'pending')
        self.history.undo()
        self.assertEqual(self.store.get(self.ids[0])['labels'],['白鹭','苍鹭'])
        for _ in range(6):self.history.backup()
        self.assertEqual(len(self.history.snapshots()),5)

    def test_all_libraries_remain_separate_and_offline_records_readable(self):
        catalog=LibraryCatalog()
        try:
            groups=self.store.active()
            catalog.update(self.root,groups)
            second=self.root/'offline';second.mkdir()
            catalog.update(second,groups)
            second.rmdir()
            indexed=catalog.groups()
            self.assertEqual(len({g['id'] for g in indexed}),4)
            self.assertEqual(sum(g['offline'] for g in indexed),2)
            offline=next(g for g in indexed if g['offline'])
            with self.assertRaisesRegex(ValueError,'离线'):catalog.get(offline['id'])
        finally:catalog.close()

    def test_lightroom_crop_is_a_separate_version_and_not_imported_as_original(self):
        group=self.store.active()[0]
        self.store.annotate([group['id']],['白鹭'])
        self.store.target(group['id'],[.1,.1,.8,.8])
        exchange=self.root/'.shuttertail-lightroom';exchange.mkdir()
        image=exchange/'edited.jpg';Image.new('RGB',(40,30),'white').save(image)
        manifest=exchange/'test.shuttertail.json'
        manifest.write_text(json.dumps(dict(schema=1,source=group['source'],photo_id='stable',jpeg=image.name)),encoding='utf-8')
        result=import_renditions(self.root,self.store)
        self.assertEqual(result,dict(imported=1,errors=[]))
        self.assertEqual(len(discover(self.root,FakeTool())),2)
        updated=self.store.get(group['id'])
        derived=version_group(self.root,updated,'lr-stable')
        self.assertEqual(derived['labels'],['白鹭'])
        self.assertEqual(derived['targets'],[])
        self.assertEqual(len(updated['targets']),1)
        self.assertEqual(import_renditions(self.root,self.store)['imported'],0)
        Image.new('RGB',(20,30),'black').save(image)
        self.assertEqual(import_renditions(self.root,self.store)['imported'],1)
        self.assertEqual(len(self.store.get(group['id'])['versions']),1)

    def test_lightroom_identical_render_tracks_latest_file(self):
        group = self.store.active()[0]
        exchange = self.root / '.shuttertail-lightroom'
        exchange.mkdir()
        manifest = exchange / 'stable.shuttertail.json'
        first = exchange / 'render-0.jpg'
        Image.new('RGB', (40, 30), 'white').save(first)
        content = first.read_bytes()
        for number in range(3):
            latest = exchange / f'render-{number}.jpg'
            latest.write_bytes(content)
            manifest.write_text(json.dumps(dict(schema=1, source=group['source'],
                                                photo_id='stable', jpeg=latest.name)), encoding='utf-8')
            if number == 2:
                first.unlink()
            self.assertEqual(import_renditions(self.root, self.store), dict(imported=1, errors=[]))
        updated = self.store.get(group['id'])
        self.assertEqual(len(updated['versions']), 1)
        derived = version_group(self.root, updated, 'lr-stable')
        self.assertEqual(Path(derived['source']), latest)
        self.assertEqual(full_preview(derived)[0], content)
        self.assertEqual(import_renditions(self.root, self.store), dict(imported=0, errors=[]))

    def test_lightroom_bad_paths_are_reported(self):
        exchange=self.root/'.shuttertail-lightroom';exchange.mkdir()
        (exchange/'bad.shuttertail.json').write_text(json.dumps(dict(schema=1,source=self.store.active()[0]['source'],photo_id='bad',jpeg='../one.jpg')),encoding='utf-8')
        result=import_renditions(self.root,self.store)
        self.assertEqual(result['imported'],0)
        self.assertEqual(len(result['errors']),1)

    def test_export_lineage_and_options_survive_restart(self):
        path=self.root/'libraries.db';libraries=PhotoLibraries(path)
        libraries.option('export',dict(ratio='1',mapMarkSpecies=True))
        record=dict(path='export.jpg',version='Lightroom 编辑版',box=[0,0,.5,.5],size=[40,30])
        libraries.record_export(self.root,self.ids[0],record)
        libraries.db.close();libraries=PhotoLibraries(path)
        try:
            self.assertEqual(libraries.export_history(self.root,self.ids[0]),[record])
            self.assertEqual(libraries.option('export')['ratio'],'1')
            self.assertEqual(libraries.db.execute('PRAGMA user_version').fetchone()[0],1)
        finally:libraries.db.close()

    def test_match_review_marks_boundary_without_spatial_accuracy_claim(self):
        path=self.root/'route.gpx';start=datetime(2026,9,13,1,tzinfo=timezone.utc)
        points=''.join(f'<trkpt lat="30" lon="114"><ele>10</ele><time>{(start+timedelta(seconds=i*30)).isoformat()}</time></trkpt>' for i in range(12))
        path.write_text('<gpx><trk><trkseg>'+points+'</trkseg></trk></gpx>',encoding='utf-8')
        tracks=read_gpx_files((path,),5)
        point=lambda i:Position(start+timedelta(seconds=i*30),30,114,10,0,False,str(path))
        self.assertIn('起点或终点',review_boundary(tracks,point(0))[0])
        self.assertEqual(review_boundary(tracks,point(5)),[])


class GpsUndoTests(unittest.TestCase):
    def test_real_arw_undo_preserves_raw_metadata_times_and_stream(self):
        fixture=Path(__file__).parent/'fixtures/photos/7C202584.ARW'
        self.assertTrue(fixture.is_file(),'Real ARW fixture is required')
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);source=root/'sample.ARW'
            shutil.copy2(fixture,source)
            stream=Path(str(source)+':shuttertail-undo-test')
            if os.name=='nt':stream.write_bytes(b'preserved')
            stat=source.stat()
            tool=ExifTool();original=tool.read([source],detailed=True)[source]
            store=BirdStore.for_folder(root)
            try:
                history=GpsHistory(store);batch=history.begin()
                point=Position(datetime(2026,9,13,1,tzinfo=timezone.utc),30.1,114.2,12.,0.)
                with tool.batch():
                    write_gps_in_place(tool,source,point,history.prepare);history.complete(source)
                    self.assertEqual(history.undo(batch,tool,lambda _:None),1)
                    after=tool.read([source],detailed=True)[source]
                self.assertEqual(image_identity(original),image_identity(after))
                self.assertEqual(_other_metadata(original),_other_metadata(after))
                self.assertEqual(source.stat().st_mtime_ns,stat.st_mtime_ns)
                if os.name=='nt':
                    self.assertEqual(source.stat().st_birthtime_ns,stat.st_birthtime_ns)
                    self.assertEqual(stream.read_bytes(),b'preserved')
                self.assertFalse(any(k.startswith('GPS:') for k in after))
                self.assertFalse(list(root.glob('.shuttertrail-*.recovery')))
            finally:store.close()

    def test_real_jpeg_write_undo_and_external_change_refusal(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);source=root/'one.jpg'
            Image.new('RGB',(40,30),'#548785').save(source)
            tool=ExifTool()
            tool._run(['-overwrite_original','-DateTimeOriginal=2026:09:13 09:00:00'],[source])
            original=tool.read([source],detailed=True)[source]
            mtime=source.stat().st_mtime_ns
            store=BirdStore.for_folder(root)
            try:
                store.import_groups(discover(root,tool))
                history=GpsHistory(store);batch=history.begin()
                point=Position(datetime(2026,9,13,1,tzinfo=timezone.utc),30.1,114.2,12.,0.)
                write_gps_in_place(tool,source,point,history.prepare);history.complete(source)
                self.assertEqual(history.undo(batch,tool,lambda _:None),1)
                after=tool.read([source],detailed=True)[source]
                self.assertFalse(any(k.startswith('GPS:') for k in after))
                self.assertEqual(image_identity(original),image_identity(after))
                self.assertEqual(_other_metadata(original),_other_metadata(after))
                self.assertEqual(source.stat().st_mtime_ns,mtime)
                batch=history.begin();write_gps_in_place(tool,source,point,history.prepare);history.complete(source)
                tool._run(['-overwrite_original','-Artist=External edit'],[source])
                edited=source.read_bytes()
                with self.assertRaisesRegex(ValueError,'被修改'):history.undo(batch,tool,lambda _:None)
                self.assertEqual(source.read_bytes(),edited)
            finally:store.close()


if __name__=='__main__':unittest.main()
