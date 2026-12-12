"""Task independence, shared state, and contextual controls without cloud calls."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import tkinter as tk
import unittest
from unittest.mock import patch
from PIL import Image
from app import ShutterTrailApp
from bird_images import discover, location_text, load_image
from bird_labels import source_caption
from bird_store import BirdStore


class TaskUITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.network = patch("requests.Session.request",side_effect=AssertionError("unexpected HTTP"))
        self.network.start()
        self.root = tk.Tk()
        self.root.withdraw()
        with patch("app.suggested_paths",return_value=("",[],"")):
            self.app = ShutterTrailApp(self.root)

    def tearDown(self):
        self.app._close()
        self.network.stop()
        self.temp.cleanup()

    def load_fixture(self,number=2):
        self.app._route("birds")
        view = self.app.bird_workbench
        for index in range(number):
            Image.new("RGB",(200,160)).save(self.folder/f"{index}.jpg")
        tool = SimpleNamespace(read=lambda paths:{p:{"ExifIFD:DateTimeOriginal":"2026:10:22 08:00:00"} for p in paths})
        view.store = BirdStore(self.folder/"birds.sqlite3")
        groups = discover(self.folder,tool)
        view.store.import_groups(groups)
        view.loaded_folder = str(self.folder)
        self.app.photos_var.set(str(self.folder))
        view.current = None
        view.render()
        view.table.selection_set(groups[0]['id'])
        view.table.focus(groups[0]['id'])
        view.browse()
        return view,groups

    def test_home_has_three_tasks_and_gps_does_not_create_bird_module(self):
        self.assertEqual(set(self.app.shell.task_buttons),{"gps","birds","combined"})
        self.assertEqual(self.app.shell.home.winfo_manager(),"pack")
        self.app._route("gps")
        self.assertEqual(self.app.shell.stage,"gps")
        self.assertIsNone(self.app.bird_workbench)
        self.assertEqual(self.app.ui.next_button.winfo_manager(),"")
        self.assertFalse(self.app.ui.advanced_button.cget("text").endswith("▾"))

    def test_birds_only_needs_no_track_and_creates_no_secondary_window(self):
        self.app._route("birds")
        view = self.app.bird_workbench
        self.assertTrue(view.embedded)
        self.assertIs(view.window.winfo_toplevel(),self.root)
        self.assertEqual(self.app.gpx_paths,[])
        self.assertEqual(self.app.shell.hosts["gps"].winfo_manager(),"")
        self.assertEqual(view.next_button.winfo_manager(),"")
        self.assertFalse(view.key.get())

    def test_home_folder_picker_shares_selection_with_both_modules(self):
        shell = self.app.shell
        self.assertEqual(shell.home_folder_button.cget("text"),"选择照片文件夹…")
        with patch("app.filedialog.askdirectory",return_value=str(self.folder)) as choose:
            shell.home_folder_button.invoke()
        choose.assert_called_once()
        self.assertIsNone(shell.stage)
        self.assertIsNone(self.app.bird_workbench)
        self.assertEqual(self.app.photos_var.get(),str(self.folder))
        self.assertEqual(shell.home_folder_entry.get(),str(self.folder))
        self.assertEqual(shell.home_folder_button.cget("text"),"更换照片文件夹…")
        self.assertTrue(Path(self.app.output_var.get()).name.startswith(self.folder.name+"_geotagged_"))
        self.app._route("gps")
        self.assertEqual(shell.folder_caption.get(),self.folder.name)
        self.app._show_home()
        with patch("bird_ui.BirdWorkbench.ensure_loaded") as load:
            self.app._route("birds")
        load.assert_called_once()
        self.assertIs(self.app.bird_workbench.folder,self.app.photos_var)
        self.assertEqual(self.app.bird_workbench.folder.get(),str(self.folder))

    def test_home_folder_cancel_keeps_selection_and_busy_disables_picker(self):
        shell = self.app.shell
        self.app.photos_var.set(str(self.folder))
        output = self.app.output_var.get()
        with patch("app.filedialog.askdirectory",return_value="") as choose:
            shell.home_folder_button.invoke()
            choose.assert_called_once()
            self.assertEqual(self.app.photos_var.get(),str(self.folder))
            self.assertEqual(shell.home_folder.get(),str(self.folder))
            self.assertEqual(self.app.output_var.get(),output)
            choose.reset_mock()
            shell.set_busy(True)
            self.assertEqual(str(shell.home_folder_button.cget("state")),"disabled")
            shell.home_folder_button.invoke()
            choose.assert_not_called()
            shell.set_busy(False)
            self.assertEqual(str(shell.home_folder_button.cget("state")),"normal")

    def test_combined_navigation_retains_boxes_annotations_checks_and_shared_folder(self):
        view,groups = self.load_fixture()
        identity = groups[0]["id"]
        target = view.store.target(identity,[.1,.1,.4,.4])
        view.store.annotate([identity],["人工鸟种"],target)
        view.store.checked(identity,True)
        view.render()
        view.select_target(target)
        before = view.store.get(identity)
        self.app._route("combined","gps")
        self.assertEqual(self.app.ui.next_button.winfo_manager(),"pack")
        self.app._route("combined","birds")
        self.assertIs(view,self.app.bird_workbench)
        self.assertIs(view.folder,self.app.photos_var)
        self.assertEqual(view.store.get(identity),before)
        self.assertEqual(view.target_id,target)
        self.app._route("combined","output")
        self.assertIn("2 组照片",self.app.shell.bird_summary.get())
        self.app._show_home()
        self.app._route("birds")
        self.assertEqual(view.store.get(identity),before)

    def test_combined_shares_preview_location_and_keeps_unmatched_photos(self):
        view,groups = self.load_fixture()
        position = SimpleNamespace(latitude=25.1,longitude=110.2)
        self.app.preview = SimpleNamespace(entries=(
            SimpleNamespace(source=Path(groups[0]["source"]),position=position),
            SimpleNamespace(source=Path(groups[1]["source"]),position=None)))
        self.app._route("combined","birds")
        view.show_targets()
        self.assertIn("轨迹预览",view.location_text.get())
        self.assertEqual(len(view.store.active()),2)
        self.app._route("combined","output")
        self.assertIn("可定位 1",self.app.shell.gps_summary.get())
        self.assertEqual(str(self.app.shell.output_process_button.cget("state")),"normal")

    def test_annotation_context_and_multiselect_do_not_check_cloud_upload(self):
        view,groups = self.load_fixture()
        identities = [g["id"] for g in groups]
        view.table.selection_set(identities)
        view.update_context()
        self.assertIn("2 张",view.annotate_button.cget("text"))
        view.species.set("白鹭，苍鹭")
        view.annotate_context()
        for identity in identities:
            self.assertEqual(view.store.get(identity)["labels"],["白鹭","苍鹭"])
            self.assertFalse(view.store.get(identity)["checked"])
        target = view.store.target(identities[0],[.1,.1,.4,.4])
        view.select_target(target)
        self.assertEqual(len(view.table.selection()),1)
        self.assertIn("这个框",view.annotate_button.cget("text"))
        view.species.set("夜鹭")
        view.annotate_context()
        self.assertEqual(view.store.get(identities[0])["targets"][0]["manual"],["夜鹭"])

    def test_cloud_settings_are_on_demand_and_pausing_is_contextual(self):
        self.app._route("birds")
        view = self.app.bird_workbench
        self.assertEqual(view.pause_button.winfo_manager(),"")
        self.assertEqual(view.resume_button.winfo_manager(),"")
        self.assertFalse(getattr(view,"settings_window",None))
        view.settings()
        self.assertTrue(view.settings_window.winfo_exists())
        self.assertFalse(view.key.get())
        view.settings_window.destroy()
        view.busy = True
        view._sync_controls()
        self.assertEqual(view.pause_button.winfo_manager(),"pack")
        view.busy = False
        view._sync_controls()
        self.assertEqual(view.pause_button.winfo_manager(),"")

    def test_folder_change_does_not_leave_old_photos_available_for_upload(self):
        view,groups = self.load_fixture()
        view.store.checked(groups[0]["id"],True)
        view.render()
        old_path = view.store.path
        old_record = view.store.get(groups[0]["id"])
        new_folder = self.folder/"another_folder"
        new_folder.mkdir()
        self.app.photos_var.set(str(new_folder))
        with patch.object(view,"work") as work:
            view.import_photos()
        self.assertTrue(work.called)
        self.assertIsNone(view.store)
        self.assertIsNone(view.current)
        self.assertEqual(view.table.get_children(),())
        self.assertIsNone(view.canvas.image)
        old_store = BirdStore(old_path)
        try:
            self.assertEqual(old_store.get(groups[0]["id"]),old_record)
        finally:
            old_store.close()

    def test_single_modules_hide_step_bar_and_resume_keeps_current_stage(self):
        self.app._route('gps')
        self.assertEqual(self.app.shell.nav.winfo_manager(),'')
        self.app._route('combined','output')
        self.assertEqual(self.app.shell.nav.winfo_manager(),'pack')
        self.app._show_home()
        self.app.shell.resume()
        self.assertEqual((self.app.shell.mode,self.app.shell.stage),('combined','output'))

    def test_remove_and_undo_labels_preserve_other_names_ai_and_check(self):
        view,groups = self.load_fixture()
        identity = groups[0]['id']
        view.store.annotate([identity],['白鹭','苍鹭'])
        target = view.store.target(identity,[.1,.1,.4,.4])
        view.store.annotate([identity],['夜鹭','白鹭'],target)
        group = view.store.get(identity)
        group['targets'][0]['suggestions'] = [dict(task='cached',object=0,candidates=[])]
        group['checked'] = True
        view.store.save(group)
        view.remove_label('白鹭')
        saved = view.store.get(identity)
        self.assertEqual(saved['labels'],['苍鹭'])
        self.assertTrue(saved['checked'])
        self.assertEqual(saved['targets'],group['targets'])
        view.undo_delete()
        self.assertEqual(set(view.store.get(identity)['labels']),{'白鹭','苍鹭'})
        view.select_target(target)
        view.remove_label('白鹭')
        self.assertEqual(view.store.get(identity)['targets'][0]['manual'],['夜鹭'])
        view.undo_delete()
        self.assertEqual(set(view.store.get(identity)['targets'][0]['manual']),{'夜鹭','白鹭'})
        self.assertTrue(view.store.get(identity)['checked'])

    def test_box_undo_restores_candidates_and_removes_only_its_exclusion(self):
        view,groups = self.load_fixture()
        identity = groups[0]['id']
        first = view.store.target(identity,[.1,.1,.3,.3])
        second = view.store.target(identity,[.6,.6,.9,.9])
        view.store.annotate([identity],['苍鹭'],first)
        before = view.store.get(identity)['targets'][0]
        view.delete_box(first)
        view.delete_box(second)
        view.undo_delete()
        self.assertEqual([t['id'] for t in view.store.get(identity)['targets']],[second])
        self.assertEqual(view.store.get(identity)['excluded_boxes'],[before['box']])
        view.undo_delete()
        restored = view.store.get(identity)
        self.assertIn(before,restored['targets'])
        self.assertEqual(restored['excluded_boxes'],[])

    def test_focus_navigation_and_actual_size_leave_data_unchanged(self):
        view,groups = self.load_fixture()
        before = view.store.active()
        view.toggle_focus()
        self.assertEqual(len(view.body.panes()),1)
        view.navigate_photo(1)
        self.assertEqual(view.current,groups[1]['id'])
        view.canvas.actual_size()
        self.assertEqual(view.canvas.scale,1.)
        view.toggle_focus()
        self.assertEqual(len(view.body.panes()),3)
        self.assertEqual(view.store.active(),before)

    def test_fit_tracks_viewport_resize_but_actual_size_is_retained(self):
        view,_ = self.load_fixture()
        canvas = view.canvas
        self.assertIsNotNone(canvas.image)
        with patch.object(canvas,'winfo_width',return_value=400),patch.object(canvas,'winfo_height',return_value=300):
            canvas.fit()
            previous = canvas.scale
        with patch.object(canvas,'winfo_width',return_value=800),patch.object(canvas,'winfo_height',return_value=600):
            canvas.resized()
            self.assertGreater(canvas.scale,previous)
            self.assertAlmostEqual(canvas.left+canvas.image.width*canvas.scale/2,400)
            canvas.actual_size()
            canvas.resized()
            self.assertEqual(canvas.scale,1.)

    def test_adding_target_label_preserves_existing_and_empty_input_does_not_readd_removed(self):
        view,groups = self.load_fixture()
        identity = groups[0]['id']
        target = view.store.target(identity,[.1,.1,.4,.4])
        view.store.annotate([identity],['白鹭'],target)
        view.select_target(target)
        self.assertEqual(view.species.get(),'')
        view.species.set('苍鹭')
        view.annotate_context()
        self.assertEqual(view.store.get(identity)['targets'][0]['manual'],['白鹭','苍鹭'])
        view.remove_label('白鹭')
        self.assertEqual(view.species.get(),'')
        self.assertEqual(view.store.get(identity)['targets'][0]['manual'],['苍鹭'])


class PresentationTests(unittest.TestCase):
    def test_thumbnail_orientation_size_and_original_are_preserved(self):
        from hashlib import sha256
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'rotated.jpg'
            exif = Image.Exif()
            exif[274] = 6
            Image.new('RGB',(800,400),(80,120,160)).save(path,exif=exif)
            before = sha256(path.read_bytes()).hexdigest(),path.stat().st_mtime_ns
            group = dict(source=str(path),signatures=[(str(path),path.stat().st_size,path.stat().st_mtime_ns)])
            thumbnail = load_image(group,thumbnail_size=(48,40))
            self.assertEqual(thumbnail.size,(20,40))
            self.assertEqual(thumbnail.getexif(),{})
            self.assertEqual(before,(sha256(path.read_bytes()).hexdigest(),path.stat().st_mtime_ns))

    def test_location_requires_valid_both_coordinates_and_respects_hemispheres(self):
        self.assertEqual(location_text({}),"")
        self.assertEqual(location_text({"GPS:GPSLatitude":float("nan"),"GPS:GPSLongitude":110}),"")
        self.assertEqual(location_text({"GPS:GPSLatitude":91,"GPS:GPSLongitude":110}),"")
        self.assertIn("-25.000000, -110.000000",location_text({"GPS:GPSLatitude":25,"GPS:GPSLongitude":110,
                                                           "GPS:GPSLatitudeRef":"S","GPS:GPSLongitudeRef":"W"}))

    def test_source_labels_keep_mixed_provenance(self):
        self.assertEqual(source_caption({"origin":"local","score":.8}),"本地")
        self.assertEqual(source_caption({"origin":"manual","score":.8,"suggestions":[{}]}),"本地＋懂鸟＋手动")
        self.assertEqual(source_caption({}),"历史框")


if __name__=="__main__":
    unittest.main()
