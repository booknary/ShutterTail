"""Offline safety/protocol tests; all network calls use fake transports."""
from io import BytesIO
import json
from pathlib import Path
import tempfile
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import requests
import numpy as np
from PIL import Image
from bird_api import ApiError, DongniaoClient, SubmissionUncertain
from bird_canvas import BirdCanvas
from bird_detection import BirdDetector, suppress
from bird_images import discover, load_image, prepare_upload
from bird_store import BirdStore
from bird_workflow import plan_images, RecognitionRunner, summary


class FakeTool:
    def read(self, paths):
        return {p: {"ExifIFD:DateTimeOriginal": "2026:09:13 09:00:00"} for p in paths}


class FakeClient:
    def __init__(self, objects=None, remaining=50):
        self.objects = objects if objects is not None else [dict(box=[10,10,80,80], candidates=[
            dict(name="白鹭|Little Egret|Egretta garzetta",confidence=97.6,species_id=12,category="B")])]
        self.remaining = remaining
        self.submits = []
        self.queries = []
        self.on_submit = None
        self.pending = False

    def quota(self):
        return dict(remaining=self.remaining,total=50,used=50-self.remaining)

    def submit(self, jpeg):
        self.submits.append(jpeg)
        if self.on_submit:
            self.on_submit()
        return "test-id-"+str(len(self.submits))

    def poll(self, identity):
        self.queries.append(identity)
        return None if self.pending else self.objects


class BirdTests(unittest.TestCase):
    def test_box_drag_updates_live_targets_after_selection_refresh(self):
        for start, end, expected in (((40,40),(50,50),[.3,.3,.7,.7]),
                                     ((20,20),(10,10),[.1,.1,.6,.6])):
            with self.subTest(start=start):
                canvas = BirdCanvas.__new__(BirdCanvas)
                canvas.image = Image.new("RGB",(100,100))
                canvas.targets = [dict(id="bird",box=[.2,.2,.6,.6])]
                canvas.scale, canvas.left, canvas.top = 1.,0.,0.
                canvas.mode, canvas.editable = "选择 / 移动",True
                canvas.focus_set = lambda: None
                canvas.redraw = lambda: None
                canvas.selected_callback = lambda identity: setattr(canvas,"targets",[
                    dict(id="bird",box=[.2,.2,.6,.6])])
                changes = []
                canvas.changed = lambda identity, box: changes.append((identity,box))
                canvas.press(SimpleNamespace(x=start[0],y=start[1]))
                canvas.motion(SimpleNamespace(x=end[0],y=end[1]))
                np.testing.assert_allclose(canvas.targets[0]["box"],expected)
                canvas.release(SimpleNamespace(x=end[0],y=end[1]))
                np.testing.assert_allclose(changes[0][1],expected)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.photos = self.root / "photos"
        self.photos.mkdir()
        self.store = BirdStore(self.root / "records.sqlite3")

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def groups(self, number=1):
        for index in range(number):
            Image.new("RGB",(200,160),(index*7%255,110,80)).save(self.photos/f"{index}.jpg")
        groups = discover(self.photos,FakeTool())
        self.store.import_groups(groups)
        return groups

    def runner(self, client=None, pause=None):
        return RecognitionRunner(self.store,client,pause,sleep=lambda seconds: None)

    def test_new_defaults_and_manual_operations_have_zero_http(self):
        groups = self.groups(2)
        with patch("requests.Session.post",side_effect=AssertionError("unexpected network")):
            self.assertFalse(any(g["checked"] for g in self.store.active()))
            self.assertEqual(plan_images(self.store),[])
            ids = [g["id"] for g in groups]
            self.store.annotate(ids,["白鹭","苍鹭"])
            self.store.detection(ids[0],[])
            self.store.target(ids[0],[.1,.1,.5,.5])
            self.store.export(self.root)
        self.assertEqual(self.store.get(ids[0])["labels"],["白鹭","苍鹭"])

    def test_edited_local_box_survives_repeated_detection(self):
        group = self.groups()[0]
        self.store.detection(group["id"],[dict(box=[.1,.1,.5,.5],score=.8)])
        target = self.store.get(group["id"])["targets"][0]
        self.store.target(group["id"],[.2,.2,.6,.6],target["id"])
        self.store.detection(group["id"],[])
        saved = self.store.get(group["id"])["targets"]
        self.assertEqual(len(saved),1)
        self.assertEqual(saved[0]["box"],[.2,.2,.6,.6])
        self.assertEqual(saved[0]["origin"],"manual")

    def test_jpg_arw_group_only_when_capture_identical(self):
        self.groups()
        (self.photos/"0.arw").write_bytes(b"raw fixture")
        groups = discover(self.photos,FakeTool())
        self.assertEqual(len(groups),1)
        self.assertTrue(groups[0]["source"].endswith(".jpg"))
        class DifferentTime(FakeTool):
            def read(self,paths):
                rows = super().read(paths)
                rows[next(p for p in paths if p.suffix==".arw")]["ExifIFD:DateTimeOriginal"]="2026:09:13 10:00:00"
                return rows
        self.assertEqual(len(discover(self.photos,DifferentTime())),2)

    def test_missing_capture_does_not_merge(self):
        self.groups()
        (self.photos/"0.arw").write_bytes(b"raw")
        class MissingTime:
            def read(self,paths):
                return {p:{} for p in paths}
        self.assertEqual(len(discover(self.photos,MissingTime())),2)

    def test_only_checked_uploaded_and_bursts_remain_independent(self):
        groups = self.groups(3)
        for group in groups[1:]:
            self.store.checked(group["id"],True)
        plans = plan_images(self.store)
        client = FakeClient()
        self.runner(client).run(plans)
        self.assertEqual(len(client.submits),2)
        self.assertEqual({p.group for p in plans},{g["id"] for g in groups[1:]})

    def test_checked_survives_filter_and_reopen(self):
        groups = self.groups(2)
        self.store.checked(groups[1]["id"],True)
        from bird_ui import BirdWorkbench
        class Variable:
            def __init__(self,value): self.value=value
            def get(self): return self.value
        view = BirdWorkbench.__new__(BirdWorkbench)
        view.store = self.store
        view.filter = Variable("全部")
        view.search = Variable("0.jpg")
        self.assertEqual(len(view.filtered()),1)
        self.assertEqual(summary(plan_images(self.store))["groups"],1)
        self.store.close()
        self.store = BirdStore(self.root/"records.sqlite3")
        self.store.import_groups(discover(self.photos,FakeTool()))
        self.assertTrue(self.store.get(groups[1]["id"])["checked"])

    def test_batch_add_retains_target_and_labels_unchecks(self):
        groups = self.groups(2)
        identity=groups[0]["id"]
        target=self.store.target(identity,[.1,.1,.4,.4])
        self.store.annotate([identity],["苍鹭"],target)
        self.store.annotate([identity],["白鹭"])
        for group in groups: self.store.checked(group["id"],True)
        plans=plan_images(self.store)
        self.store.annotate([g["id"] for g in groups],["夜鹭"])
        result=self.store.get(identity)
        self.assertEqual(result["labels"],["白鹭","夜鹭"])
        self.assertEqual(result["targets"][0]["manual"],["苍鹭"])
        self.assertFalse(result["checked"])
        self.assertTrue(all(self.store.job(p.job["id"])["status"]=="cancelled" for p in plans))

    def test_target_manual_retains_check_ai_never_overwrites(self):
        group=self.groups()[0]
        self.store.checked(group["id"],True)
        target=self.store.target(group["id"],[.05,.0625,.4,.5])
        self.store.annotate([group["id"]],["人工确认"],target)
        self.runner(FakeClient()).run(plan_images(self.store))
        result=self.store.get(group["id"])
        self.assertTrue(result["checked"])
        self.assertEqual(result["targets"][0]["manual"],["人工确认"])
        self.assertTrue(result["targets"][0]["suggestions"])
        csv_path,json_path=self.store.export(self.root)
        self.assertIn("人工标注",csv_path.read_text(encoding="utf-8-sig"))
        self.assertNotIn("api_key",json_path.read_text(encoding="utf-8"))

    def test_cache_reused_without_key_or_http(self):
        group=self.groups()[0]
        self.store.checked(group["id"],True)
        plans=plan_images(self.store)
        self.runner(FakeClient()).run(plans)
        with patch("requests.Session.post",side_effect=AssertionError("network")):
            result=self.runner().run(plan_images(self.store))
        self.assertEqual(result["cached"],1)
        self.assertEqual(len(self.store.get(group["id"])["targets"]),1)

    def test_budget_and_platform_quota_stop(self):
        groups=self.groups(12)
        for group in groups: self.store.checked(group["id"],True)
        client=FakeClient(remaining=3)
        result=self.runner(client).run(plan_images(self.store),2)
        self.assertEqual(result["submitted"],2)
        self.assertEqual(result["deferred"],10)
        self.assertEqual(len(client.submits),2)

    def test_uncheck_cancels_not_submitted_keeps_accepted_queries(self):
        groups=self.groups(2)
        for group in groups: self.store.checked(group["id"],True)
        client=FakeClient()
        client.on_submit=lambda: [self.store.checked(g["id"],False) for g in groups]
        self.runner(client).run(plan_images(self.store))
        self.assertEqual(len(client.submits),1)
        self.assertEqual(len(client.queries),1)
        self.assertEqual({j["status"] for j in self.store.jobs()},{"done","cancelled"})

    def test_pause_stops_new_submissions(self):
        groups=self.groups(2)
        for group in groups: self.store.checked(group["id"],True)
        pause=Event()
        client=FakeClient()
        client.on_submit=pause.set
        result=self.runner(client,pause).run(plan_images(self.store))
        self.assertEqual(result["submitted"],1)
        self.assertEqual(result["deferred"],1)

    def test_poll_rate_limit_stops_new_posts_and_retains_id(self):
        groups=self.groups(2)
        for group in groups: self.store.checked(group["id"],True)
        client=FakeClient()
        def limit(identity):
            raise ApiError(1007,"limit")
        client.poll=limit
        self.runner(client).run(plan_images(self.store))
        self.assertEqual(len(client.submits),1)
        self.assertEqual(self.store.jobs()[0]["status"],"timeout")
        self.assertTrue(self.store.jobs()[0]["result_id"])

    def test_zero_quota_never_submits(self):
        group=self.groups()[0]
        self.store.checked(group["id"],True)
        client=FakeClient(remaining=0)
        result=self.runner(client).run(plan_images(self.store))
        self.assertEqual(result["submitted"],0)
        self.assertEqual(result["deferred"],1)

    def test_raw_preview_uses_raw_orientation_without_double_rotation(self):
        path=self.photos/"only.arw"
        path.write_bytes(b"fixture")
        group=discover(self.photos,FakeTool())[0]
        class RawTool:
            def embedded_jpeg(self,path):
                stream=BytesIO()
                Image.new("RGB",(200,100)).save(stream,format="JPEG")
                return stream.getvalue()
            def orientation(self,path): return 6
        self.assertEqual(load_image(group,RawTool()).size,(100,200))

    def test_extremely_thin_crop_rejected_before_upload(self):
        with self.assertRaises(ValueError):
            prepare_upload(Image.new("RGB",(16000,11)))

    def test_timeout_resume_keeps_id_without_resubmit(self):
        group=self.groups()[0]
        self.store.checked(group["id"],True)
        client=FakeClient()
        client.pending=True
        plans=plan_images(self.store)
        self.runner(client).run(plans)
        self.assertEqual(len(client.queries),5)
        self.assertEqual(self.store.jobs()[0]["status"],"timeout")
        self.store.checked(group["id"],False)
        client.pending=False
        self.runner(client).resume_queries()
        self.assertEqual(len(client.submits),1)
        self.assertEqual(self.store.jobs()[0]["status"],"done")

    def test_uncertain_post_never_retried_even_after_reopen(self):
        group=self.groups()[0]
        self.store.checked(group["id"],True)
        client=FakeClient()
        def uncertain(data):
            client.submits.append(data)
            raise SubmissionUncertain(-1,"uncertain")
        client.submit=uncertain
        self.runner(client).run(plan_images(self.store))
        self.store.close()
        self.store=BirdStore(self.root/"records.sqlite3")
        self.runner(client).run(plan_images(self.store))
        self.assertEqual(len(client.submits),1)

    def test_no_birds_empty_candidates_multiple_overlapping_objects(self):
        group=self.groups()[0]
        self.store.checked(group["id"],True)
        self.runner(FakeClient(objects=[])).run(plan_images(self.store))
        self.assertEqual(self.store.get(group["id"])["ai_status"],"未识别到鸟")
        objects=[dict(box=[10,10,80,80],candidates=[]),dict(box=[15,15,85,85],candidates=[])]
        plan=plan_images(self.store)[0]
        self.store.apply_result(plan.job,plan.upload,objects)
        targets=self.store.get(group["id"])["targets"]
        self.assertEqual(len(targets),1)
        self.assertEqual([s["object"] for s in targets[0]["suggestions"]],[0,1])

    def test_orientation_crop_mapping_and_no_metadata(self):
        path=self.photos/"rotated.jpg"
        exif=Image.Exif()
        exif[274]=6
        exif[36867]="2026:09:13 09:00:00"
        Image.new("RGB",(200,100),(90,120,160)).save(path,exif=exif)
        group=discover(self.photos,FakeTool())[0]
        image=load_image(group)
        self.assertEqual(image.size,(100,200))
        upload=prepare_upload(image,[.2,.1,.8,.9])
        self.assertEqual(upload.map_box([0,0,*upload.size]),[.2,.1,.8,.9])
        self.assertEqual(prepare_upload(image,upload.region).key,upload.key)
        with Image.open(BytesIO(upload.data)) as encoded:
            self.assertFalse(encoded.getexif())
            self.assertNotIn("icc_profile",encoded.info)
        self.assertLess(len(upload.data),1_900_000)

    def test_tiny_crop_rejected_changed_photo_invalidates_boxes(self):
        group=self.groups()[0]
        with self.assertRaises(ValueError): prepare_upload(load_image(group),[0,0,.01,.01])
        Image.new("RGB",(100,100)).save(group["source"])
        with self.assertRaises(ValueError): load_image(group)

    def test_local_nms_and_four_tiles_no_cloud_calls(self):
        detector=BirdDetector.__new__(BirdDetector)
        regions=[]
        def inference(image,region,threshold):
            regions.append(region)
            return [dict(box=[.1,.1,.5,.5],score=.8)]
        detector._infer=inference
        with patch("requests.Session.post",side_effect=AssertionError("network")):
            boxes=detector.detect(Image.new("RGB",(1000,500)))
        self.assertEqual(len(regions),5)
        self.assertEqual(len(boxes),1)
        self.assertEqual(len(suppress([dict(box=[0,0,.1,.1],score=.9),dict(box=[.8,.8,1,1],score=.8)])),2)


class ProtocolTests(unittest.TestCase):
    def client(self,payload):
        class Response:
            def json(self): return payload
        class Session:
            def post(self,*args,**kwargs): return Response()
        return DongniaoClient("offline-fixture",Session())

    def test_tuple_protocol_and_percent_candidates(self):
        client=self.client([1000,[{"box":[1,2,3,4],"list":[[.7,"鸟|Bird|Avis",9,"B"]]}]])
        self.assertEqual(client.poll("test")[0]["candidates"][0]["confidence"],.7)
        self.assertEqual(self.client([1000,"task"]).submit(b"jpeg"),"task")
        self.assertEqual(self.client([1000,{"image":{"total":50,"used":2,"remaining":48}}]).quota()["remaining"],48)

    def test_poll_processing_no_animals_limit_and_empty_candidates(self):
        self.assertIsNone(self.client([1001,"task"]).poll("task"))
        self.assertEqual(self.client([1010,"No animals"]).poll("task"),[])
        self.assertEqual(self.client([1000,[{"box":[1,2,3,4],"list":[]}]]).poll("task")[0]["candidates"],[])
        with self.assertRaises(ApiError): self.client([1007,"limit"]).submit(b"jpeg")
        with self.assertRaises(ApiError): self.client([1001,"URL download failed"]).poll("task")

    def test_network_errors_hide_credentials_and_never_retry(self):
        class Session:
            calls=0
            def post(self,*args,**kwargs):
                self.calls+=1
                raise requests.Timeout("sensitive request details")
        session=Session()
        client=DongniaoClient("offline-sensitive-fixture",session)
        with self.assertRaises(SubmissionUncertain) as error: client.submit(b"jpeg")
        self.assertNotIn("sensitive",str(error.exception))
        self.assertEqual(session.calls,1)


if __name__=="__main__":
    unittest.main()
