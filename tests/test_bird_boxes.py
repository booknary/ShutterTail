"""Offline regression tests for overlap consolidation and individual deletion."""
from copy import deepcopy
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from PIL import Image
from bird_canvas import BirdCanvas
from bird_detection import suppress
from bird_images import discover, iou, overlapping_boxes, prepare_upload
from bird_store import BirdStore
from bird_ui import BirdWorkbench


class BoxTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = BirdStore(self.root/"records.sqlite3")
        Image.new("RGB",(200,160)).save(self.root/"bird.jpg")
        tool = SimpleNamespace(read=lambda paths: {p:{"ExifIFD:DateTimeOriginal":"2026:10:11 12:00:00"}
                                                  for p in paths})
        self.group = discover(self.root,tool)[0]
        self.store.import_groups([self.group])
        # Every test fails if any local operation starts a real HTTP request.
        self.network = patch("requests.Session.request",side_effect=AssertionError("unexpected HTTP"))
        self.network.start()
        self.addCleanup(self.network.stop)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def test_contained_box_keeps_larger_despite_lower_score(self):
        big = dict(box=[.1,.1,.7,.7],score=.25)
        small = dict(box=[.2,.2,.3,.3],score=.95)
        self.assertLess(iou(big["box"],small["box"]),.45)
        self.assertEqual(suppress([small,big]),[big])
        self.assertEqual(suppress([big,small]),[big])

    def test_partial_overlap_coverage_and_distinct_birds(self):
        big = dict(box=[0,0,.6,.6],score=.3)
        overlapping = dict(box=[.1,.1,.65,.65],score=.9)
        self.assertEqual(suppress([overlapping,big]),[big])
        # Small boxes partly outside a large box use intersection / smaller area.
        self.assertTrue(overlapping_boxes([0,0,1,.5],[.2,.44,.4,.51]))
        self.assertFalse(overlapping_boxes([0,0,1,.5],[.2,.45,.4,.51]))
        separate = dict(box=[.5,.5,.9,.9],score=.8)
        self.assertEqual(len(suppress([big,separate])),2)
        self.assertFalse(overlapping_boxes([0,0,.5,.5],[.5,0,1,.5]))
        self.assertFalse(overlapping_boxes([0,0,0,0],[0,0,1,1]))
        equal = dict(box=big["box"],score=.8)
        self.assertEqual(suppress([big,equal]),[equal])

    def test_import_old_boxes_preserves_annotations_candidates_and_check(self):
        group = deepcopy(self.group)
        group["checked"],group["labels"] = True,["照片级鸟种"]
        group["targets"] = [
            dict(id="small",box=[.2,.2,.3,.3],manual=["白鹭"],origin="manual",score=None,
                 suggestions=[dict(task="old-task",object=0,candidates=[dict(name="候选 A")])]),
            dict(id="big",box=[.1,.1,.7,.7],manual=["苍鹭"],origin="local",score=.3,
                 suggestions=[dict(task="old-task",object=1,candidates=[dict(name="候选 B")])])]
        self.store.save(group)
        self.store.import_groups([self.group])
        saved = self.store.get(group["id"])
        self.assertTrue(saved["checked"])
        self.assertEqual(saved["labels"],group["labels"])
        self.assertEqual(saved["files"],group["files"])
        self.assertEqual(len(saved["targets"]),1)
        target = saved["targets"][0]
        self.assertEqual(target["id"],"big")
        self.assertEqual(target["manual"],["苍鹭","白鹭"])
        self.assertEqual(target["origin"],"manual")
        self.assertEqual({s["object"] for s in target["suggestions"]},{0,1})
        self.assertEqual({s["candidates"][0]["name"] for s in target["suggestions"]},{"候选 A","候选 B"})

    def test_add_and_adjust_return_surviving_target_id(self):
        identity = self.group["id"]
        small = self.store.target(identity,[.2,.2,.3,.3])
        self.store.annotate([identity],["人工鸟种"],small)
        big = self.store.target(identity,[.1,.1,.7,.7])
        self.assertNotEqual(big,small)
        self.assertEqual(self.store.get(identity)["targets"][0]["manual"],["人工鸟种"])
        nested = self.store.target(identity,[.4,.4,.5,.5])
        self.assertEqual(nested,big)
        second = self.store.target(identity,[.8,.8,1,1])
        survivor = self.store.target(identity,[.2,.2,.6,.6],second)
        self.assertEqual(survivor,big)
        self.assertEqual(len(self.store.get(identity)["targets"]),1)

    def test_cloud_objects_merge_without_losing_candidates_on_cache_reapply(self):
        upload = prepare_upload(Image.new("RGB",(200,160)))
        job = dict(id="cached-job",group=self.group["id"],crop=None)
        objects = [dict(box=[40,32,60,48],candidates=[dict(name="人工仍优先",confidence=80,species_id=1)]),
                   dict(box=[20,16,140,112],candidates=[dict(name="第二建议",confidence=60,species_id=2)])]
        self.store.apply_result(job,upload,objects)
        self.store.apply_result(job,upload,objects)
        targets = self.store.get(self.group["id"])["targets"]
        self.assertEqual(len(targets),1)
        self.assertEqual(targets[0]["box"],[.1,.1,.7,.7])
        self.assertEqual(len(targets[0]["suggestions"]),2)
        self.assertEqual({s["object"] for s in targets[0]["suggestions"]},{0,1})
        self.assertEqual(targets[0]["suggestions"][0]["box"],[.2,.2,.3,.3])

    def test_delete_only_one_persists_across_detection_cache_and_reopen(self):
        identity = self.group["id"]
        first = self.store.target(identity,[.1,.1,.4,.4])
        second = self.store.target(identity,[.6,.6,.9,.9])
        self.store.annotate([identity],["照片级鸟种"])
        self.store.checked(identity,True)
        job = dict(id="existing-job",group=identity,crop=None,status="done")
        self.store.save_job(job)
        self.store.save_cache("cache",{"objects":[]})
        self.store.delete_target(identity,first)
        self.store.close()
        self.store = BirdStore(self.root/"records.sqlite3")
        self.store.import_groups([self.group])
        self.store.detection(identity,[dict(box=[.1,.1,.4,.4],score=.8)])
        upload = prepare_upload(Image.new("RGB",(200,160)))
        self.store.apply_result(job,upload,[dict(box=[20,16,80,64],candidates=[])])
        saved = self.store.get(identity)
        self.assertEqual([t["id"] for t in saved["targets"]],[second])
        self.assertEqual(saved["labels"],["照片级鸟种"])
        self.assertTrue(saved["checked"])
        self.assertEqual(self.store.job("existing-job"),job)
        self.assertEqual(self.store.cache("cache"),{"objects":[]})
        # Deliberately drawing a replacement clears the local exclusion.
        self.store.target(identity,[.1,.1,.4,.4])
        self.assertEqual(len(self.store.get(identity)["targets"]),2)
        self.assertFalse(self.store.get(identity)["excluded_boxes"])

    def test_canvas_delete_icon_and_key_address_individual_targets(self):
        canvas = BirdCanvas.__new__(BirdCanvas)
        canvas.image = Image.new("RGB",(200,160))
        canvas.scale,canvas.left,canvas.top = 1.,0.,0.
        canvas.mode,canvas.editable,canvas.gesture = "选择 / 移动",True,None
        canvas.focus_set = lambda: None
        canvas.winfo_width,canvas.winfo_height = lambda: 200,lambda: 160
        canvas.targets = [dict(id="one",box=[.1,.2,.4,.5]),dict(id="two",box=[.6,.6,.9,.9])]
        deleted = []
        canvas.deleted_callback = deleted.append
        bounds = canvas.delete_bounds(canvas.targets[1])
        canvas.press(SimpleNamespace(x=bounds[0]+9,y=bounds[1]+9))
        self.assertEqual(deleted,["two"])
        self.assertIsNone(canvas.gesture)
        canvas.selected_id = "one"
        self.assertEqual(canvas.delete_selected(),"break")
        self.assertEqual(deleted,["two","one"])
        canvas.editable = False
        canvas.press(SimpleNamespace(x=bounds[0]+9,y=bounds[1]+9))
        canvas.delete_selected()
        self.assertEqual(deleted,["two","one"])
        self.assertEqual(canvas.gesture["kind"],"pan")
        canvas.editable = True
        canvas.press(SimpleNamespace(x=bounds[0]+9,y=bounds[1]+9),pan=True)
        self.assertEqual(deleted,["two","one"])
        self.assertEqual(canvas.gesture["kind"],"pan")

    def test_workbench_delete_by_icon_keeps_other_selected_target_and_busy_guard(self):
        identity = self.group["id"]
        first = self.store.target(identity,[.1,.1,.4,.4])
        second = self.store.target(identity,[.6,.6,.9,.9])
        view = BirdWorkbench.__new__(BirdWorkbench)
        view.store,view.current,view.target_id,view.busy = self.store,identity,second,True
        view.status = SimpleNamespace(set=lambda value: None)
        renders = []
        view.show_targets = lambda: renders.append(True)
        view.delete_box(first)
        self.assertEqual(len(self.store.get(identity)["targets"]),2)
        view.busy = False
        view.delete_box(first)
        self.assertEqual(view.target_id,second)
        view.delete_box()
        self.assertIsNone(view.target_id)
        self.assertEqual(self.store.get(identity)["targets"],[])
        self.assertEqual(len(renders),2)

    def test_real_tk_delete_icons_callbacks_and_bindings(self):
        from release_verification import verify_box_controls
        result = verify_box_controls(Image.new("RGB",(200,160)),self.group)
        self.assertTrue(result["individual_delete_controls_verified"])
        self.assertEqual(result["workbench_minimum"],(1180,720))


if __name__ == "__main__":
    unittest.main()
