"""Offline diagnostics for the packaged application; never queries the cloud."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from PIL import Image
from bird_detection import BirdDetector
from bird_images import discover, load_image, overlapping_boxes, prepare_upload
from bird_store import BirdStore
from metadata import ExifTool, copy_with_gps
from photo_workflow import Settings, create_preview


def verify_box_controls(image, group):
    from ui import configure_theme
    from bird_ui import BirdWorkbench
    root = tk.Tk()
    root.withdraw()
    configure_theme(root)
    workspace = BirdWorkbench(root)
    workspace.window.withdraw()
    workspace.window.update_idletasks()
    report = {"workbench_minimum":workspace.window.minsize()}
    try:
        with tempfile.TemporaryDirectory(prefix="shuttertrail_boxes_") as temporary:
            workspace.store = BirdStore(Path(temporary)/"birds.sqlite3")
            try:
                workspace.store.import_groups([group])
                workspace.current = group["id"]
                workspace.store.merge_targets(group["id"])
                # Use an empty group to exercise deletion without inherited QA boxes.
                saved = workspace.store.get(group["id"])
                saved["targets"] = []
                workspace.store.save(saved)
                first = workspace.store.target(group["id"],[.1,.1,.4,.4])
                second = workspace.store.target(group["id"],[.6,.6,.9,.9])
                workspace.canvas.image = image
                workspace.canvas.fit()
                workspace.target_id = "removed-by-consolidation"
                workspace.show_targets()
                assert workspace.target_id is None, "Clear stale selection after consolidation"
                icons = sum(workspace.canvas.itemcget(item,"text")=="×"
                            for item in workspace.canvas.find_all() if workspace.canvas.type(item)=="text")
                assert icons==2, f"Expected two delete icons, found {icons}"
                assert workspace.canvas.bind("<Delete>") and workspace.targets.bind("<Delete>"), "Delete key bindings"
                workspace.canvas.deleted_callback(first)
                assert [t["id"] for t in workspace.store.get(group["id"])["targets"]]==[second], "Individual delete"
                workspace.select_target(second)
                workspace.canvas.delete_selected()
                assert workspace.store.get(group["id"])["targets"]==[], "Delete selected box"
                assert workspace.target_id is None, "Clear deleted selection"
                report["individual_delete_controls_verified"] = True
            finally:
                workspace.close()
    finally:
        if workspace.window.winfo_exists():
            workspace.close()
        root.destroy()
    return report


def verify_task_modules(group):
    from app import ShutterTrailApp
    root = tk.Tk()
    root.withdraw()
    application = ShutterTrailApp(root)
    application.photos_var.set("")
    application.gpx_paths = []
    try:
        assert set(application.shell.task_buttons)=={"gps","birds","combined"}
        assert application.shell.home_folder_button.winfo_manager()=="pack"
        assert application.shell.home_folder_button.cget("text")=="选择照片文件夹…"
        application.photos_var.set(str(Path(group["source"]).parent))
        assert application.shell.home_folder_entry.get()==application.photos_var.get()
        assert application.shell.home_folder_button.cget("text")=="更换照片文件夹…"
        application.photos_var.set("")
        application._route("gps")
        assert application.bird_workbench is None
        application._route("birds")
        birds = application.bird_workbench
        assert birds.embedded and birds.window.winfo_toplevel() is root
        assert birds.store is None and not birds.key.get()
        with tempfile.TemporaryDirectory(prefix="shuttertrail_task_ui_") as temporary:
            birds.store = BirdStore(Path(temporary)/"birds.sqlite3")
            try:
                birds.loaded_folder = ""
                birds.store.import_groups([group])
                birds.current = group["id"]
                birds.store.annotate([group["id"]],["模块切换测试"])
                birds.store.checked(group["id"],True)
                birds.render()
                before = birds.store.get(group["id"])
                for stage in ("gps","birds","output"):
                    application._route("combined",stage)
                    assert application.bird_workbench is birds
                    assert birds.store.get(group["id"])==before
                application._show_home()
                application._route("birds")
                assert birds.store.get(group["id"])==before
                birds.toggle_focus()
                assert len(birds.body.panes())==1
                birds.toggle_focus()
                assert len(birds.body.panes())==3
                birds.remove_label("模块切换测试")
                assert "模块切换测试" not in birds.store.get(group['id'])['labels']
                assert birds.store.get(group['id'])['checked']
                birds.undo_delete()
                assert "模块切换测试" in birds.store.get(group['id'])['labels']
                assert birds.store.get(group['id'])['checked']
            finally:
                birds.close()
        return {"home_folder_selector_verified":True,
                "three_task_entries_verified":True,"independent_modules_verified":True,
                "single_window_verified":True,"combined_state_preserved":True,
                "focus_view_and_label_undo_verified":True}
    finally:
        application._close()


def run(project: Path, report_path: Path):
    report = {"cloud_submissions": 0, "standalone": bool(getattr(sys, "frozen", False)), "passed": False}
    try:
        tool = ExifTool()
        report["exiftool_version"] = tool._run(["-ver"], []).strip()
        detector = BirdDetector()
        report["providers"] = detector.session.get_providers()
        assert report["providers"] == ["CPUExecutionProvider"]
        assert not detector.detect(Image.new("RGB", (800, 600), (120,120,120)))
        folder = project/"tests/fixtures/photos"
        groups = discover(folder,tool)
        report["photo_groups"] = len(groups)
        report["photo_files"] = sum(len(g["files"]) for g in groups)
        group = next(g for g in groups if g["name"]=="7C202628.JPG")
        before = [(p,Path(p).stat().st_mtime_ns,sha256(Path(p).read_bytes()).hexdigest()) for p in group["files"]]
        originals = [Path(p) for p in group["files"]]
        before_metadata = tool.read(originals,True)
        image = load_image(group)
        boxes = detector.detect(image)
        report["sample_detections"] = len(boxes)
        report["sample_detection_boxes"] = [b["box"] for b in boxes]
        assert all(not overlapping_boxes(a["box"],b["box"])
                   for index,a in enumerate(boxes) for b in boxes[index+1:])
        report["overlapping_detection_boxes_removed"] = True
        upload = prepare_upload(image)
        report["upload_bytes"] = len(upload.data)
        raw = next(p for p in originals if p.suffix.lower()==".arw")
        report["raw_preview_size"] = load_image(dict(group,source=str(raw))).size
        for source in (group['source'],str(raw)):
            thumb = load_image(dict(group,source=source),thumbnail_size=(48,40))
            assert thumb.width<=48 and thumb.height<=40 and not thumb.getexif()
        report['jpg_arw_thumbnails_verified'] = True
        icon = Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))/'assets'/'shuttertrail.ico'
        with Image.open(icon) as image_icon:
            report['icon_sizes'] = sorted(image_icon.ico.sizes())
            assert {(16,16),(32,32),(48,48),(256,256)}.issubset(image_icon.ico.sizes())
        with tempfile.TemporaryDirectory(prefix="shuttertrail_release_") as temporary:
            destination = Path(temporary)
            preview = create_preview(Settings(folder,project/"tests/fixtures/recording.gpx",destination,write_scope="both"),tool)
            report["gps_matches"] = sum(e.position is not None for e in preview.entries)
            assert report["gps_matches"]==158
            for path in originals:
                entry = next(e for e in preview.entries if e.source==path)
                copy_with_gps(tool,path,destination/path.name,entry.position)
            report["gps_jpg_arw_write_verified"] = True
            store = BirdStore(destination/"birds.sqlite3")
            store.import_groups([group])
            store.annotate([group["id"]],["免费手动标注测试"])
            csv_path,json_path=store.export(destination)
            assert "人工标注" in csv_path.read_text(encoding="utf-8-sig")
            assert "api_key" not in json_path.read_text(encoding="utf-8")
            store.close()
        after_metadata = tool.read(originals,True)
        for path in originals:
            assert {k:v for k,v in before_metadata[path].items() if k!="System:FileAccessDate"} == {
                k:v for k,v in after_metadata[path].items() if k!="System:FileAccessDate"}
        assert before == [(p,Path(p).stat().st_mtime_ns,sha256(Path(p).read_bytes()).hexdigest()) for p in group["files"]]
        report["original_content_metadata_mtime_unchanged"] = True
        report.update(verify_box_controls(image,group))
        report.update(verify_task_modules(group))
        report["passed"] = True
    except Exception as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
    report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    return report["passed"]
