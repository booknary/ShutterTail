"""Release verification for the WebView2 edition; never submits photos."""
from datetime import datetime
from dataclasses import asdict
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import traceback

from desktop_backend import DesktopBackend
from metadata import ExifTool, verify_copy
from bird_images import discover
from bird_store import RECORD_FILENAME
from photo_workflow import Settings, create_preview


def run(photos, gpx, report_path, *, download=False):
    import requests
    def blocked(*args, **kwargs):
        raise AssertionError("Live HTTP is disabled in release verification")
    requests.Session.request = blocked
    photos, gpx, report_path = Path(photos), Path(gpx), Path(report_path)
    report = dict(passed=False, frozen=bool(getattr(sys, "frozen", False)), live_submissions=0)
    backend = DesktopBackend(library_path=report_path.parent / "verify-libraries.sqlite3")

    def finish():
        backend.worker.join()
        if backend.job["error"]:
            raise RuntimeError(backend.job["error"])

    try:
        # Never open or migrate the user's actual bird records during verification.
        groups = discover(photos, ExifTool())
        report["groups"] = len(groups)
        report["files"] = sum(len(g["files"]) for g in groups)
        originals = {p: (Path(p).stat().st_size, Path(p).stat().st_mtime_ns)
                     for g in groups for p in g["files"]}
        full_preview = create_preview(Settings(photos, gpx, photos, in_place=True), ExifTool())
        report["matched"] = sum(e.position is not None for e in full_preview.entries)
        report["tracks"] = [dict(name=s.path.name, points=len(s.track.points), summary=asdict(s.track.summary))
                            for s in full_preview.track.sources]
        assert report["matched"] > 0
        pair = next(g for g in groups if any(p.lower().endswith(".arw") for p in g["files"])
                    and any(p.lower().endswith(".jpg") for p in g["files"]))
        sample = report_path.parent / ("modern_release_" + datetime.now().strftime("%Y%m%d_%H%M%S")) / "photos"
        sample.mkdir(parents=True)
        hashes = {}
        for filename in pair["files"]:
            source = Path(filename)
            hashes[filename] = sha256(source.read_bytes()).hexdigest()
            shutil.copy2(source, sample / source.name)
        bird = next((g for g in groups if Path(g["source"]).name == "7C202628.JPG"), pair)
        if not (sample / Path(bird["source"]).name).exists():
            shutil.copy2(bird["source"], sample / Path(bird["source"]).name)
        backend.set_folder(str(sample))
        finish()
        backend.configure({"gpx": [str(gpx)], "write_scope": "both"})
        backend.preview_gps()
        finish()
        entries = backend.preview.entries
        tool = ExifTool()
        raw = next(e.source for e in entries if e.source.suffix.lower() == '.arw')
        embedded = tool.embedded_jpeg(raw)
        with tool.batch():
            assert tool.embedded_jpeg(raw) == embedded
        report['arw_batch_binary_identical'] = True
        before = tool.read([e.source for e in entries], detailed=True)
        sample_stats = {e.source: e.source.stat() for e in entries}
        backend.open_birds()
        marked_id = backend.groups[0]["id"]
        backend.box(marked_id, [.1, .1, .4, .4])
        backend.annotate([marked_id], ["原档写入前标注"])
        backend.write_gps("both")
        finish()
        report["write"] = backend.job["result"]
        assert report["write"]["failed"] == 0 and report["write"]["written"] >= 2
        assert report["write"]["in_place"] and Path(report["write"]["output"]) == sample.resolve()
        after = tool.read([e.source for e in entries], detailed=True)
        for entry in entries:
            verify_copy(before[entry.source], after[entry.source], entry.position)
            assert entry.source.stat().st_mtime_ns == sample_stats[entry.source].st_mtime_ns
            if sys.platform == "win32":
                assert entry.source.stat().st_birthtime_ns == sample_stats[entry.source].st_birthtime_ns
        assert "原档写入前标注" in backend.store.get(marked_id)["labels"]
        assert len(backend.store.get(marked_id)["targets"]) == 1
        assert set(p.name for p in sample.iterdir()) == {e.source.name for e in entries} | {RECORD_FILENAME, backend.history.directory.name}
        snapshots = backend.history.snapshots()
        assert len(snapshots) == 1
        with closing(sqlite3.connect(backend.history.directory / snapshots[0]["id"])) as snapshot:
            assert snapshot.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        assert sum(batch["files"] for batch in backend.gps_history.batches()) == report["write"]["written"]
        report["gps_undo_records_and_snapshot"] = True
        report["in_place_verified"] = True
        mapped = backend.snapshot()["groups"]
        assert all(g["map_info"]["mappable"] and g["gps_provenance"] for g in mapped)
        assert all(g["map_info"]["aperture"] and g["map_info"]["exposure"] and g["map_info"]["iso"] for g in mapped)
        report["map_metadata_and_provenance"] = True
        assert any(all(g["map_info"].get(k) for k in ("camera", "lens", "focal_length")) for g in mapped)
        report["map_details_equipment"] = True
        backend.load_map_tracks()
        finish()
        assert backend.map_tracks and all(t["segments"] for t in backend.map_tracks)
        report["map_track_segments"] = sum(len(t["segments"]) for t in backend.map_tracks)
        backend.close()
        relocated = sample.with_name("relocated_photos")
        shutil.copytree(sample, relocated)
        backend.set_folder(str(relocated))
        finish()
        assert backend.store is not None
        assert "原档写入前标注" in backend.store.get(marked_id)["labels"]
        assert all(Path(g["source"]).parent == relocated.resolve() for g in backend.store.active())
        report["portable_records_autoloaded"] = True
        assert all(g["gps_provenance"] for g in backend.snapshot()["groups"])
        state = backend.snapshot()
        assert state["rows_history"] and not state["can_write"]
        assert {r["name"] for r in state["rows"] if r["status"] == "完成"} == {str(e.relative) for e in entries}
        report["relocated_match_history_files"] = len(state["rows"])
        from photo_export import render_photo, save_jpeg
        from PIL import Image
        pair = next(g for g in state["groups"] if any(Path(p).suffix.lower()==".arw" for p in g["files"]))
        pair = backend.export_photo_group(str(relocated.resolve()), pair["id"])
        report["crop_exports"] = {}
        for source in pair["files"]:
            with render_photo(dict(pair, source=source), [.1,.15,.8,.85], True, True) as crop:
                destination = sample.parent / (Path(source).suffix[1:]+"-crop.jpg")
                save_jpeg(crop, destination)
                with Image.open(destination) as saved:
                    assert not saved.getexif() and saved.size == crop.size
                    report["crop_exports"][Path(source).suffix] = list(saved.size)
        backend.presence([marked_id], "nonbird")
        assert next(g for g in backend.snapshot()["groups"] if g["id"] == marked_id)["map_category"] == "nonbird"
        backend.presence([marked_id], "unknown")
        report["map_manual_classification"] = True
        report["records_file"] = str(backend.store.path)
        identity = next((g["id"] for g in backend.groups if Path(g["source"]).name == "7C202628.JPG"), backend.groups[0]["id"])
        assert not any(g["checked"] for g in backend.store.active())
        report["thumbnail"] = backend.image(identity, "thumb")["width"]
        report["preview_size"] = [backend.image(identity)[k] for k in ("width", "height")]
        import detector_model
        if download:
            assert not detector_model.available()
        backend.detect([identity], download=download)
        finish()
        assert detector_model.available()
        report["model_download_verified"] = download
        report["detections"] = len(backend.store.get(identity)["targets"])
        backend.detect([identity])
        finish()
        assert backend.job['result']['reused'] == 1
        report["local_detection_cache_reused"] = True
        backend.annotate([identity], ["离线验证标注"])
        backend.export(sample.parent / "export")
        backend.organize([identity], rating=5, favorite=True)
        indexed = backend.library_query(dict(favorite=True, rating=5, limit=1, map=True))
        assert indexed['total'] == 1 and len(indexed['groups']) == 1
        assert indexed['groups'][0]['origin_id'] == identity
        assert backend.observation_summary(dict(query='离线验证标注'))['species'] >= 1
        assert backend.albums('save', '离线收藏', dict(favorite=True))[0]['name'] == '离线收藏'
        backend.refresh_library()
        finish()
        assert backend.store.get(identity)['rating'] == 5
        assert backend.job['result']['scan']['read'] == 0
        report['indexed_organization_and_incremental_refresh'] = True
        assert all(sha256(Path(p).read_bytes()).hexdigest() == digest for p, digest in hashes.items())
        assert all((Path(p).stat().st_size, Path(p).stat().st_mtime_ns) == signature for p, signature in originals.items())
        report["originals_unchanged"] = True
        from desktop_app import frontend_html
        html = frontend_html()
        assert '<script src=' not in html and 'PhotoViewer' in html
        report["frontend_embedded"] = True
        report["passed"] = True
    except Exception as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
        report["traceback"] = traceback.format_exc()
    finally:
        backend.close()
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report["passed"]

