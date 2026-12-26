"""UI-independent desktop session, with explicit uploads and unchanged photo engines."""
from __future__ import annotations

import base64
import sqlite3
from collections import OrderedDict
from contextlib import ExitStack
from copy import deepcopy
from dataclasses import asdict, replace
from io import BytesIO
from pathlib import Path
from threading import Event, RLock, Thread
from uuid import uuid4
from datetime import datetime

from runtime_dependencies import enable_project_dependencies
enable_project_dependencies()

from bird_api import DongniaoClient
from bird_images import discover, load_image, validate_sources, full_preview
from bird_store import BirdStore
from bird_workflow import RecognitionRunner, plan_images, summary
from matching_options import CITY_TIMEZONES, SPEED_PRESETS
from metadata import ExifTool, RAW_SUFFIXES, WRITE_SCOPES
from map_tiles import TileCache
from photo_map import bird_category, matching_provenance, track_geometry
from photo_libraries import PhotoLibraries
from library_catalog import LibraryCatalog
from library_workflows import LibraryWorkflows
from photo_organizer import public_group
from record_history import RecordHistory
from gps_history import GpsHistory
from lightroom_sync import import_renditions, version_group, EXCHANGE
from track import read_gpx_files
from windows_credentials import CredentialError
from photo_workflow import Settings, create_preview, parse_timezone, process_preview


def _gps_defaults():
    return dict(gpx=[], output="", timezone="Asia/Shanghai", offset=0, speed=5, delta=60,
                stationary_m=20, mixed_travel=False, write_scope="jpeg")


class DesktopBackend(LibraryWorkflows):
    def __init__(self, credentials=None, library_path=None, session_log=None):
        self.lock = RLock()
        self.pause = Event()
        self.worker = None
        self.revision = 0
        self.changed = Event()
        self.stopping = Event()
        self._snapshots = OrderedDict()
        self.image_resources = None
        self.folder = ""
        self.library_path = library_path
        self.libraries = PhotoLibraries(library_path)
        self.catalog = LibraryCatalog(Path(library_path).with_name("photo_index.sqlite3") if library_path else None)
        self.history = self.gps_history = None
        self.recent_folders = self.libraries.recent()
        self.track_view = dict(show=True, hidden=[])
        self.session_log = session_log
        self.groups = []
        self.store = None
        self.preview = None
        self._preview_id = None
        self.rows = []
        self.rows_history = False
        self.tracks = []
        self.map_tracks = []
        self._tiles = TileCache()
        self.config = _gps_defaults()
        self.job = dict(busy=False, kind="", message="准备就绪", error="", result=None)
        self.logs = []
        self._key = ""
        self._credentials = credentials
        self.key_saved = False
        self.key_error = ""
        if credentials is not None:
            try:
                self._key = credentials.load()
                self.key_saved = bool(self._key)
            except CredentialError as exc:
                self.key_error = str(exc)
        self.quota = None
        self._plans = []
        self.preflight = None
        self.recognition = None
        self._images = OrderedDict()
        self._image_epoch = 0
        self._undo = []
        self._init_library_workflows()

    def _touch(self):
        with self.lock:
            self.revision += 1
            self.changed.set()

    def _invalidate_plans(self):
        self._plans = []
        self.preflight = None

    def _idle(self):
        if self.job["busy"]:
            raise ValueError("当前任务尚未结束，请等待完成或暂停后再操作")

    def _require_store(self):
        if self.store is None:
            raise ValueError("请先打开鸟种识别工作台")
        return self.store

    def _group(self, identity):
        group = self.store.get(identity) if self.store else next((g for g in self.groups if g["id"] == identity), None)
        if group is None or not group.get("active"):
            raise ValueError("照片已不在当前文件夹中，请重新选择")
        return group

    def _ids(self, identities):
        identities = list(dict.fromkeys(identities))
        for identity in identities:
            self._group(identity)
        return identities

    def _message(self, message):
        with self.lock:
            message = self.safe_error(message)
            self.job["message"] = message
            self.logs = (self.logs + [message])[-300:]
            self.diagnostic(message)
            self._touch()

    def safe_error(self, error):
        message = str(error)
        return message.replace(self._key, "[密钥已隐藏]") if self._key else message

    def diagnostic(self, message, error=False):
        if self.session_log:
            self.session_log.write(message, key=self._key, error=error)

    def _start(self, kind, work):
        self._idle()
        self.pause.clear()
        self.job = dict(busy=True, kind=kind, message="正在准备…", error="", result=None)
        self.diagnostic("开始 " + kind)
        self._touch()

        def run():
            try:
                result = work()
                with self.lock:
                    self.job["result"] = result
                    self.job["message"] = "已暂停，未提交项目可稍后继续" if self.pause.is_set() else "处理完成"
                    if kind == "导入照片" and result.get("unreadable"):
                        self.job["message"] = f"导入结束 · {result['unreadable']} 个 RAW 无法读取，请检查文件"
                    if kind == "原档写入定位":
                        self.job["message"] = "已写入 {written} · 跳过 {skipped} · 失败 {failed}".format(**result)
                    self.diagnostic(kind + " · " + self.job["message"])
                    if kind in {"懂鸟识别", "继续查询已提交任务"} and self.recognition:
                        self.recognition.update(phase="paused" if self.pause.is_set() else "finished", result=result)
            except Exception as exc:
                # The worker is an exception boundary; preserve context for the UI.
                with self.lock:
                    self.job["error"] = f"{kind} / {type(exc).__name__}: {self.safe_error(exc)}"
                    self.job["message"] = "任务未完成"
                    self.logs = (self.logs + [self.job["error"]])[-300:]
                    self.diagnostic(self.job["error"], error=True)
                    if kind in {"懂鸟识别", "继续查询已提交任务"} and self.recognition:
                        self.recognition.update(phase="error", error=self.job["error"])
                    if kind == "准备识别清单":
                        self._invalidate_plans()
            finally:
                with self.lock:
                    self.job["busy"] = False
                    if self.folder:
                        try:
                            self._index_library()
                        except (OSError, ValueError, sqlite3.Error) as exc:
                            self.job["error"] = self.job["error"] or "照片库索引更新失败 · " + self.safe_error(exc)
                            self.diagnostic(self.job["error"], error=True)
                    self._touch()

        self.worker = Thread(target=run, name="ShutterTrail-task", daemon=False)
        self.worker.start()

    def snapshot(self, since=None):
        with self.lock:
            if since == self.revision:
                return dict(revision=self.revision, unchanged=True)
            groups = [public_group(g) for g in (self.store.active() if self.store else self.groups)]
            # A JPEG and its RAW may share a group. Preserve the first usable preview in file order.
            first_match = {}
            if not self.rows_history:
                for row in self.rows:
                    if row["latitude"] is not None:
                        first_match.setdefault(row["group"], row)
            for group in groups:
                group["map_category"] = bird_category(group)
                group["gps_provenance"] = matching_provenance(group)
                for key in ("signatures", "excluded_boxes", "local_detection_cache"):
                    group.pop(key, None)
                if not self.rows_history and not group.get("location"):
                    match = first_match.get(group["id"])
                    if match:
                        group["location"] = f"轨迹预览：{match['latitude']:.6f}, {match['longitude']:.6f}"
            result = dict(revision=self.revision, folder=self.folder, config=deepcopy(self.config),
                        groups=groups, birds_ready=self.store is not None, rows=deepcopy(self.rows), rows_history=self.rows_history,
                        records_file=str(self.store.path) if self.store else "", can_write=self.preview is not None,
                        preview_id=self._preview_id if self.preview is not None else None,
                        tracks=deepcopy(self.tracks), job=deepcopy(self.job), logs=self.logs[:],
                        map_tracks=deepcopy(self.map_tracks), track_view=deepcopy(self.track_view),
                        recent_folders=self.recent_folders[:], log_file=str(self.session_log.path) if self.session_log else "",
                        has_key=bool(self._key), quota=self.quota, preflight=deepcopy(self.preflight),
                        key_saved=self.key_saved, key_error=self.key_error,
                        recognition=deepcopy(self.recognition),
                        appearance=(self.libraries.option("appearance") if self.libraries else None) or "lake",
                        export_options=self.libraries.option("export") if self.libraries else {},
                        history=self.store.history() if self.store else [], undo=bool(self.history and self.history.latest()),
                        undo_label=self.history.latest()[1]["label"] if self.history and self.history.latest() else "",
                        jobs=self.store.jobs() if self.store else [],
                        cities=CITY_TIMEZONES, speeds=SPEED_PRESETS)
            previous = self._snapshots.get(since)
            self._snapshots[self.revision] = result
            while len(self._snapshots) > 3:
                self._snapshots.popitem(last=False)
            if previous is None or previous["folder"] != result["folder"]:
                return deepcopy(result)
            delta = {k: v for k, v in result.items() if k != "groups" and v != previous.get(k)}
            if result["groups"] != previous["groups"]:
                old = {g["id"]: g for g in previous["groups"]}
                delta["group_changes"] = [g for g in groups if old.get(g["id"]) != g]
                delta["group_order"] = [g["id"] for g in groups]
            return dict(delta=True, base=since, **deepcopy(delta))

    def set_folder(self, value, additional_tracks=(), *, relink_from=None, required_ids=frozenset()):
        with self.lock:
            self._idle()
            folder = Path(value).resolve()
            if not folder.is_dir():
                raise ValueError("请选择存在的照片文件夹")
            if self.libraries is None:
                self.libraries = PhotoLibraries(self.library_path)
            if self.catalog is None:
                self.catalog = LibraryCatalog(Path(self.library_path).with_name("photo_index.sqlite3") if self.library_path else None)
            if self.scan_cache is None:
                self._init_library_workflows()

            def load():
                self._message(f"正在导入 {folder} · 读取照片及拍摄时间…")
                groups = discover(folder, ExifTool(), self.scan_cache)
                store = None
                if BirdStore.exists_for_folder(folder):
                    store = BirdStore.for_folder(folder)
                try:
                    if relink_from and store is None:
                        raise ValueError("新位置的原照片记录已缺失，未进行关联")
                    if store:
                        store.import_groups(groups, required_ids=required_ids)
                    # A refresh of the same folder can keep calibration. Never inherit a different camera's clock.
                    config = self.config.copy() if self.folder == str(folder) else _gps_defaults()
                    rows = store.match_history(parse_timezone(config["timezone"])) if store else []
                    with self.lock:
                        saved, view = self.libraries.preferences(folder)
                        paths = list(dict.fromkeys([*saved, *additional_tracks]))
                        self.libraries.opened(folder, paths if additional_tracks else None)
                        self.recent_folders = self.libraries.recent()
                        if self.store:
                            self.store.close()
                        self.folder, self.groups, self.store = str(folder), groups, store
                        self._open_history()
                        self.config = dict(config, gpx=paths, output=str(folder), write_scope="jpeg")
                        self.track_view = view
                        if relink_from:
                            self.libraries.relink(relink_from, str(folder))
                            self.catalog.remove_folder(relink_from)
                            self.recent_folders = self.libraries.recent()
                            self.config['gpx'], self.track_view = self.libraries.preferences(folder)
                        self._lr_signature = self._lr_pending = None
                        self._lr_directories = {Path(p).parent / EXCHANGE for g in groups for p in g['files']}
                        self.rows, self.tracks, self.map_tracks, self._undo = rows, [], [], []
                        self.rows_history = bool(rows)
                        self.preview = self.recognition = None
                        self._invalidate_plans()
                        self._images.clear()
                        self._image_epoch += 1
                        if self.image_resources:
                            self.image_resources.clear()
                        self.diagnostic(f"已打开 {folder} · {len(groups)} 组照片 · {len(paths)} 条 GPX")
                except Exception:
                    if store is not None and self.store is not store:
                        store.close()
                    raise
                return dict(groups=len(groups), files=sum(len(g["files"]) for g in groups),
                            unreadable=sum(g["detection"] == "无法读取" for g in groups), scan=self.scan_cache.last_stats)

            self._start("导入照片", load)

    def import_paths(self, values):
        with self.lock:
            self._idle()
            paths = list(dict.fromkeys(Path(p).resolve() for p in values if p))
            folders = [p for p in paths if p.is_dir()]
            tracks = [str(p) for p in paths if p.is_file() and p.suffix.lower() == ".gpx"]
            if not paths or len(folders) > 1 or len(paths) != len(folders) + len(tracks):
                raise ValueError("一次可拖入一个照片文件夹，以及一条或多条 GPX 文件")
            if folders:
                self.set_folder(folders[0], tracks)
            elif self.folder:
                self.configure({"gpx": self.config["gpx"] + tracks})
            else:
                raise ValueError("请先选择照片文件夹，或将文件夹和 GPX 一起拖入")

    def set_track_view(self, folder, show, hidden):
        with self.lock:
            if not self.folder or folder != self.folder:
                raise ValueError("照片库已切换，请重新选择轨迹")
            view = dict(show=bool(show), hidden=list(dict.fromkeys(hidden)))
            self.libraries.configure(folder, self.config["gpx"], view)
            self.track_view = view
            self._touch()

    def open_birds(self):
        with self.lock:
            self._idle()
            self._ensure_store()

    def _ensure_store(self):
        if not self.folder:
            raise ValueError("请先在首页选择照片文件夹")
        if self.store is None:
            store = BirdStore.for_folder(Path(self.folder))
            try:
                store.import_groups(self.groups)
            except Exception:
                store.close()
                raise
            self.store = store
            self._open_history()
            self._touch()

    def _open_history(self):
        self.history = RecordHistory(self.store) if self.store else None
        self.gps_history = GpsHistory(self.store) if self.store else None

    def _index_library(self):
        self.catalog.update(self.folder, self.store.active() if self.store else self.groups)

    def library_groups(self):
        with self.lock:
            for error in self.catalog.load_known_records(self.recent_folders):
                self.diagnostic("照片库索引 · " + error, error=True)
            groups = self.catalog.groups()
            for group in groups:
                group["map_category"] = bird_category(group)
                group["gps_provenance"] = matching_provenance(group)
            return groups

    def sync_lightroom(self):
        with self.lock:
            self._idle()
            self._ensure_store()
            def work():
                result = import_renditions(self.folder, self.store)
                with self.lock:
                    self._clear_images()
                for error in result["errors"]:
                    self._message("Lightroom · " + error)
                self._message(f"Lightroom：更新 {result['imported']} 个编辑版本，{len(result['errors'])} 项未导入")
                return result
            self._start("刷新 Lightroom 编辑版", work)

    def _display_group(self, identity):
        identity, separator, version = identity.partition("::version::")
        group = self.catalog.get(identity) if identity.startswith("library:") else self._group(identity)
        if separator:
            return version_group(group.get("library_folder", self.folder), group, version)
        return group

    def record_tools(self, operation="list", name=None):
        with self.lock:
            self._idle()
            self._ensure_store()
            if operation == "backup":
                self.history.backup()
            elif operation == "restore":
                self.history.restore_annotations(name)
                self._index_library()
                self._invalidate_plans()
                self._touch()
            elif operation != "list":
                raise ValueError("未知记录操作")
            return dict(snapshots=self.history.snapshots(), gps=self.gps_history.batches())

    def undo_gps(self, batch):
        with self.lock:
            self._idle()
            self._ensure_store()
            self.history.backup("撤销定位前")
            def work():
                tool = ExifTool()
                try:
                    with tool.batch():
                        count = self.gps_history.undo(batch, tool, self._message)
                finally:
                    self.scan_cache.invalidate(self.folder)
                    groups = discover(Path(self.folder), tool)
                    self.store.import_groups(groups, tool)
                    with self.lock:
                        self.groups = groups
                        self.rows = self.store.match_history(parse_timezone(self.config["timezone"]))
                        self.rows_history = bool(self.rows)
                        self.preview = None
                        self._clear_images()
                        self._invalidate_plans()
                return dict(undone=count)
            self._start("撤销原档定位", work)

    def _clear_images(self):
        self._images.clear()
        self._image_epoch += 1
        if self.image_resources:
            self.image_resources.clear()

    def cache_tools(self, clear=False):
        with self.lock:
            self._idle()
            if clear:
                self._clear_images()
                self._touch()
            if self.image_resources:
                items = list(self.image_resources.items.values())
                return dict(files=len(items), bytes=sum(item[1]["encoded_bytes"] for item in items))
            return dict(files=len(self._images), bytes=sum(item["encoded_bytes"] for item in self._images.values()))

    def calibrate(self, identity, reference):
        from photo_workflow import parse_capture_time
        with self.lock:
            self._idle()
            source = Path(self._group(identity)["source"])
            row = ExifTool().read([source])[source]
            camera = parse_capture_time(row, self.config["timezone"], 0)
            actual = datetime.fromisoformat(reference)
            if actual.tzinfo is None:
                raise ValueError("参考时间必须带明确时区，如 +08:00")
            return dict(offset=round((camera-actual).total_seconds(), 3))

    def set_appearance(self, value):
        if value not in ("lake", "night", "paper", "glass"):
            raise ValueError("未知的界面风格")
        with self.lock:
            self.libraries.option("appearance", value)
            self._touch()

    def export_options(self, value):
        with self.lock:
            if set(value) - {"ratio", "mapMarkLocation", "mapMarkSpecies"}:
                raise ValueError("未知导出设置")
            if value.get("ratio", "free") not in {"free", "original", "1", "1.5", "0.6666667", "1.7777778"}:
                raise ValueError("无效裁切比例")
            self.libraries.option("export", value)
            self._touch()

    def export_history(self, identity):
        with self.lock:
            group = self._display_group(identity)
            return self.libraries.export_history(group.get("library_folder",self.folder),group.get("origin_id",group["id"]))

    def record_photo_export(self, identity, path, options, size):
        from metadata import _file_hash
        with self.lock:
            group = self._display_group(identity)
            record = dict(path=str(Path(path).resolve()), time=datetime.now().astimezone().isoformat(),
                          version=group.get("display_version","原始照片"), source=group["source"],
                          source_signatures=group["signatures"], sha256=_file_hash(Path(path)),
                          box=options.get("box"), species=options.get("species") is True,
                          location=options.get("location") is True, size=list(size))
            self.libraries.record_export(group.get("library_folder",self.folder),group.get("origin_id",group["id"]),record)
            self._touch()

    def configure(self, values):
        with self.lock:
            self._idle()
            unknown = set(values) - set(self.config)
            if unknown:
                raise ValueError("未知的匹配设置")
            config = {**self.config, **values}
            if config["write_scope"] not in WRITE_SCOPES:
                raise ValueError("请选择有效的 GPS 写入范围")
            if not 0 <= float(config["stationary_m"]) < float("inf"):
                raise ValueError("停留距离必须为非负有限数值，0 表示关闭")
            if config["timezone"] not in CITY_TIMEZONES.values():
                raise ValueError("请选择列表中的城市时区")
            config["gpx"] = list(dict.fromkeys(str(Path(p).resolve()) for p in config["gpx"]))
            if config != self.config:
                if config["gpx"] != self.config["gpx"] and self.folder:
                    paths = set(config["gpx"])
                    view = dict(show=self.track_view["show"], hidden=[
                        h for h in self.track_view["hidden"] if h.rpartition("|")[0] in paths])
                    self.libraries.configure(self.folder, config["gpx"], view)
                    self.track_view = view
                    self.diagnostic(f"更新 GPX · {self.folder} · {', '.join(config['gpx']) or '已清空'}")
                self.config = config
                self.preview, self.tracks = None, []
                self.rows = self.store.match_history(parse_timezone(config["timezone"])) if self.store else []
                self.rows_history = bool(self.rows)
                self.map_tracks = []
                self._touch()

    def load_map_tracks(self):
        with self.lock:
            self._idle()
            paths = tuple(Path(p) for p in self.config["gpx"])
            speed, zone = float(self.config["speed"]), parse_timezone(self.config["timezone"])
            mixed = self.config["mixed_travel"]

            def work():
                collection = read_gpx_files(paths, speed, mixed) if paths else None
                layers = track_geometry(collection, zone) if collection else []
                with self.lock:
                    self.map_tracks = layers
                    self.tracks = self._track_details(collection, zone) if collection else []
                return dict(tracks=len(layers))

            self._start("读取地图轨迹", work)

    @staticmethod
    def _track_details(collection, zone):
        def local(dt):
            return dt.astimezone(zone).strftime("%Y-%m-%d %H:%M:%S") if dt else "—"
        return [dict(path=str(s.path), name=s.path.name, points=len(s.track.points),
                     begin=local(s.begin), end=local(s.end), summary=asdict(s.track.summary))
                for s in collection.sources]

    def map_tile(self, zoom, x, y, provider='street'):
        return self._tiles.get(zoom, x, y, provider)

    def presence(self, identities, value):
        with self.lock:
            self._idle()
            self.open_birds()
            identities = self._ids(identities)
            with self.history.change(identities, "修改照片分类"):
                self.store.set_presence(identities, value)
            self._index_library()
            self._invalidate_plans()
            self._touch()

    def preview_gps(self):
        with self.lock:
            self._idle()
            if not self.folder:
                raise ValueError("请先选择照片文件夹")
            c = self.config
            settings = Settings(Path(self.folder), tuple(Path(p) for p in c["gpx"]), Path(c["output"]),
                                c["timezone"], float(c["offset"]), float(c["speed"]), float(c["delta"]), in_place=True,
                                stationary_m=float(c["stationary_m"]), mixed_travel=c["mixed_travel"],
                                write_scope=c["write_scope"])
            self.preview = None

            def work():
                tool = ExifTool()
                preview = create_preview(settings, tool, self._message)
                zone = parse_timezone(settings.default_timezone)
                known = {tuple(sig) for g in self.groups for sig in g["signatures"]}
                scanned = {(str(e.source), e.size, e.mtime_ns) for e in preview.entries}
                fresh = discover(settings.photos, tool) if known != scanned else None
                with self.lock:
                    self._ensure_store()
                    if fresh is not None:
                        self.store.import_groups(fresh, tool)
                        self.groups = fresh
                        self._images.clear()
                        self._image_epoch += 1
                        if self.image_resources:
                            self.image_resources.clear()
                        self._invalidate_plans()
                group_ids = {p: g["id"] for g in self.groups for p in g["files"]}
                rows = []
                for i, entry in enumerate(preview.entries):
                    point = entry.position
                    review = []
                    if point:
                        if point.altitude is None:
                            review.append("轨迹点缺少海拔，仅写入经纬度和时间")
                            entry_status = entry.status + " · 无海拔"
                        else:
                            entry_status = entry.status
                        if point.delta_seconds > 30:
                            review.append("最近轨迹点相差超过 30 秒")
                        from match_review import review_boundary
                        review.extend(review_boundary(preview.track, point))
                    elif "GPS" not in entry.status and not entry.status.startswith("未选择写入"):
                        review.append(entry.status)
                    local = lambda dt: dt.astimezone(zone).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3] if dt else "—"
                    rows.append(dict(index=i, name=str(entry.relative), group=group_ids.get(str(entry.source)),
                                     capture=local(entry.capture_utc), time=local(point.time) if point else "—",
                                     delta=point.delta_seconds if point else None,
                                     latitude=point.latitude if point else None, longitude=point.longitude if point else None,
                                     altitude=point.altitude if point else None, source=point.source if point else "",
                                     status=entry_status if point else entry.status, midpoint=point.midpoint if point else False, review=review))
                tracks = self._track_details(preview.track, zone)
                with self.lock:
                    self.store.save_match_rows(rows)
                    self.rows_history = False
                    self.preview, self.rows, self.tracks = preview, rows, tracks
                    self._preview_id = uuid4().hex
                    self.map_tracks = track_geometry(preview.track, zone)
                return dict(files=len(rows), matched=sum(e.position is not None for e in preview.entries))

            self._start("轨迹匹配", work)

    def write_gps(self, confirmed_scope="jpeg", *, selection=None):
        with self.lock:
            self._idle()
            if self.preview is None:
                raise ValueError("请先预览当前设置的匹配结果")
            preview = self.preview
            if confirmed_scope != preview.settings.write_scope or confirmed_scope != self.config["write_scope"]:
                raise ValueError("写入范围尚未确认，请重新预览")
            # The UI can only narrow a specific preview. Never accept paths or group IDs as write targets.
            indices = range(len(preview.entries))
            if selection is not None:
                if not self._preview_id or selection.get("preview_id") != self._preview_id:
                    raise ValueError("预览结果已更新，请重新核对写入清单")
                selected = selection.get("indices")
                if not isinstance(selected, list) or not selected:
                    raise ValueError("当前筛选没有可写入的匹配文件")
                if (len(selected) > len(preview.entries)
                        or any(type(i) is not int or not 0 <= i < len(preview.entries)
                               or preview.entries[i].position is None for i in selected)
                        or len(set(selected)) != len(selected)):
                    raise ValueError("写入清单与预览不一致，请重新预览")
                if len(selected) != sum(e.position is not None for e in preview.entries):
                    indices = sorted(selected)
                    preview = replace(preview, entries=tuple(preview.entries[i] for i in indices))
            self.open_birds()
            self.gps_history.begin()
            self.history.backup("定位写入前")

            def progress(index, total, entry, status):
                with self.lock:
                    row = self.rows[indices[index - 1]]
                    row["status"] = status
                    if status == "完成":
                        if entry.position.stationary_distance_m is not None:
                            row["status"] = "完成 · " + entry.status
                        self.gps_history.complete(entry.source)
                        self.store.record_gps_match(entry, row)
                    else:
                        if status.startswith("失败"):
                            row["review"] = [status, *row.get("review", [])]
                        self.store.save_match_rows([row])
                self._message(f"{index}/{total} · {entry.relative} · {status}")

            def work():
                tool = ExifTool()
                self.scan_cache.invalidate(self.folder)
                def before_replace(source, before):
                    self.store.remember_picture(source, before)
                    self.gps_history.prepare(source, before)
                with tool.batch():
                    written, skipped, failed = process_preview(
                        preview, tool, progress, before_replace)
                    self._message("照片写入结束，正在校验并重新载入记录…")
                    groups = discover(Path(self.folder), tool)
                    if self.store:
                        self.store.import_groups(groups, tool)
                with self.lock:
                    self.groups = groups
                    self.preview = None
                    self._images.clear()
                    self._image_epoch += 1
                    if self.image_resources:
                        self.image_resources.clear()
                    self._invalidate_plans()
                return dict(written=written, skipped=skipped, failed=failed, output=self.folder, in_place=True)

            self.preview = None
            self._start("原档写入定位", work)

    def export_photo_group(self, folder, identity):
        with self.lock:
            if identity.startswith("library:"):
                return self._display_group(identity)
            if not self.folder or folder != self.folder:
                raise ValueError("照片库已切换，请重新打开大图")
            return deepcopy(self._display_group(identity))

    def image(self, identity, kind="view"):
        if kind not in {"thumb", "view", "full"}:
            raise ValueError("未知预览尺寸")
        with self.lock:
            group = self._display_group(identity)
            epoch = self._image_epoch
            key = (identity, kind)
            if self.image_resources:
                cached = self.image_resources.get(key)
                if cached:
                    return cached
            if self.image_resources is None and key in self._images:
                self._images.move_to_end(key)
                return self._images[key]
        mime, detail = "image/jpeg", "适屏预览"
        if kind == "full":
            data, mime, width, height, detail = full_preview(group)
            encoded_width = width
        else:
            with load_image(group, thumbnail_size=(256, 256) if kind == "thumb" else None) as picture:
                width, height = picture.size
                if kind == "view":
                    picture.thumbnail((2400, 2400))
                encoded_width = picture.width
                with BytesIO() as buffer:
                    picture.save(buffer, "JPEG", quality=88)
                    data = buffer.getvalue()
        details = dict(kind=kind, encoded_width=encoded_width, detail=detail)
        with self.lock:
            if epoch != self._image_epoch:
                raise ValueError("照片库已变化，请重新打开预览")
            if self.image_resources:
                return self.image_resources.put(key, data, width, height, mime, **details)
            result = dict(width=width, height=height, encoded_bytes=len(data),
                          url=f"data:{mime};base64," + base64.b64encode(data).decode("ascii"), **details)
            self._images[key] = result
            limits = {"thumb": 160, "view": 3, "full": 1}
            budgets = {"thumb": 16*1024*1024, "view": 32*1024*1024, "full": 64*1024*1024}
            siblings = [k for k in self._images if k[1] == kind]
            total = sum(len(self._images[k]["url"]) for k in siblings)
            while len(siblings) > 1 and (len(siblings) > limits[kind] or total > budgets[kind]):
                total -= len(self._images.pop(siblings.pop(0))["url"])
        return result

    def checked(self, identities, value):
        with self.lock:
            store = self._require_store()
            if value is not True and value is not False and value != "invert":
                raise ValueError("无效的上传勾选操作")
            if self.job["busy"] and self.job["kind"] != "懂鸟识别":
                self._idle()
            if self.job["busy"] and value:
                raise ValueError("本批处理中只能取消尚未提交的勾选；新增勾选请等待本批结束")
            for identity in self._ids(identities):
                checked = not store.get(identity)["checked"] if value == "invert" else value
                store.checked(identity, checked)
            if not self.job["busy"]:
                self._invalidate_plans()
            self._touch()

    def annotate(self, identities, names, target=None):
        with self.lock:
            self._idle()
            store = self._require_store()
            identities = self._ids(identities)
            if target:
                if len(identities) != 1:
                    raise ValueError("逐鸟标注只能用于当前照片")
                frame = next(t for t in self._group(identities[0])["targets"] if t["id"] == target)
                names = frame["manual"] + names
            with self.history.change(identities, "添加鸟种标注"):
                store.annotate(identities, names, target)
            self._index_library()
            self._invalidate_plans()
            self._touch()

    def box(self, identity, box, target=None):
        with self.lock:
            self._idle()
            self._group(identity)
            with self.history.change([identity], "调整鸟框"):
                identity = self._require_store().target(identity, box, target)
            self._index_library()
            self._invalidate_plans()
            self._touch()
            return identity

    def remove(self, identity, target=None, name=None):
        with self.lock:
            self._idle()
            group = self._group(identity)
            store = self._require_store()
            with self.history.change([identity], "删除标注或鸟框"):
                if name is not None:
                    store.change_label(identity, name, target, remove=True)
                else:
                    store.delete_target(identity, target)
            self._index_library()
            self._invalidate_plans()
            self._touch()

    def undo(self):
        with self.lock:
            self._idle()
            self._require_store()
            self.history.undo()
            self._index_library()
            self._invalidate_plans()
            self._touch()

    def detect(self, identities=None, *, download=False):
        with self.lock:
            self._idle()
            store = self._require_store()
            groups = store.active() if identities is None else [self._group(i) for i in self._ids(identities)]
            if not groups:
                raise ValueError("当前照片文件夹没有可识别的照片")
            self._invalidate_plans()

            def work():
                from local_detection import detection_key, model_identity
                if download:
                    from detector_model import download_model
                    self._message("正在从 YOLOX 官方下载模型并校验…")
                    if not download_model(self.pause.is_set):
                        return dict(scanned=0, reused=0)
                model = model_identity()
                detector = raw_tool = None
                done = reused = 0
                with ExitStack() as stack:
                    for i, group in enumerate(groups):
                        if self.pause.is_set():
                            break
                        key = detection_key(group, model)
                        cached = store.cache(key)
                        self._message(f"{'复用本地识别' if cached is not None else '本地识别'} {i + 1}/{len(groups)} · {group['name']}")
                        if cached is not None:
                            found = cached["detections"]
                            reused += 1
                        else:
                            if detector is None:
                                from bird_detection import BirdDetector
                                detector = BirdDetector()
                            if raw_tool is None and Path(group["source"]).suffix.lower() in RAW_SUFFIXES:
                                raw_tool = stack.enter_context(ExifTool().batch())
                            with load_image(group, raw_tool) as picture:
                                found = detector.detect(picture)
                            validate_sources(group)
                            store.save_cache(key, dict(detections=found))
                        store.detection(group["id"], found)
                        self._touch()
                        done += 1
                return dict(scanned=done, reused=reused)

            self._start("本地识别", work)

    def set_key(self, value):
        with self.lock:
            self._idle()
            value = value.strip()
            if self._credentials is not None:
                if value:
                    self._credentials.save(value)
                else:
                    self._credentials.clear()
            self._key = value
            self.key_saved = bool(value) and self._credentials is not None
            self.key_error = ""
            self.quota = None
            self._touch()

    def query_quota(self):
        with self.lock:
            self._idle()
            client = DongniaoClient(self._key)

            def work():
                quota = client.quota()
                with self.lock:
                    self.quota = quota
                return quota

            self._start("查询额度", work)

    def prepare(self, identity=None, target=None):
        with self.lock:
            self._idle()
            store = self._require_store()
            if self.preflight and self.preflight.get('ready') and self.preflight.get('scope') == [identity, target]:
                self._touch()
                return
            crops = None
            if target:
                group = self._group(identity)
                if not group["checked"]:
                    raise ValueError("框选补识别也需要先勾选当前照片")
                frame = next(t for t in group["targets"] if t["id"] == target)
                crops = {identity: [frame["box"]]}
            self._invalidate_plans()

            chosen = [g for g in store.active() if g['checked'] and (crops is None or g['id'] in crops)]
            if not chosen:
                raise ValueError("请先勾选需要识别的照片")
            waiting = [dict(name=g['name'], crop=crops is not None, cached=False, status='preparing', size=[])
                       for g in chosen]
            self.preflight = dict(token=uuid4().hex, scope=[identity, target], ready=False, prepared=0, total=len(waiting),
                                  groups=len(chosen), crops=len(waiting) if crops else 0,
                                  cached=0, new=0, pending=0, uncertain=0, items=waiting)

            def prepared(plans):
                with self.lock:
                    items = [dict(name=p.name, crop=p.crop, cached=p.cached, status=p.job['status'], size=p.upload.size)
                             for p in plans]
                    counts = summary(plans)
                    counts['groups'] = len(chosen)
                    self.preflight.update(counts, prepared=len(plans),
                                          items=items + waiting[len(plans):])
                    self._touch()

            def work():
                plans = plan_images(store, crops, self._message, prepared, self.pause)
                with self.lock:
                    if self.pause.is_set():
                        self._invalidate_plans()
                        return dict(cancelled=True)
                    self._plans = plans
                    self.preflight['ready'] = True
                return dict(preflight=True)

            self._start("准备识别清单", work)

    def recognize(self, token, budget=None):
        with self.lock:
            self._idle()
            if not self.preflight or not self.preflight.get('ready') or token != self.preflight["token"]:
                raise ValueError("识别清单已变化，请重新预览")
            if budget is not None and (type(budget) is not int or budget < 1):
                raise ValueError("新增提交预算须为正整数")
            plans = self._plans[:]
            client = DongniaoClient(self._key) if self._key else None
            if client is None and (self.preflight["new"] or self.preflight["pending"]):
                raise ValueError("请先在识别设置中填写 API key")
            runner = RecognitionRunner(self._require_store(), client, self.pause, self._message)
            self.recognition = dict(phase='running', ids=[p.job['id'] for p in plans])
            self._invalidate_plans()
            self._start("懂鸟识别", lambda: runner.run(plans, budget))

    def resume(self):
        with self.lock:
            self._idle()
            runner = RecognitionRunner(self._require_store(), DongniaoClient(self._key), self.pause, self._message)
            self.recognition = dict(phase='running', ids=[j['id'] for j in self.store.jobs()
                                    if j['status'] in {'pending', 'timeout'} and j.get('result_id')])
            self._start("继续查询已提交任务", runner.resume_queries)

    def export(self, folder):
        with self.lock:
            self._idle()
            paths = self._require_store().export(Path(folder))
            self._message("已导出 CSV 与 JSON：" + str(folder))
            return [str(p) for p in paths]

    def close(self):
        with self.lock:
            if self.job["busy"]:
                return False
            self._key = ""
            self.stopping.set()
            self.changed.set()
            self._images.clear()
            self._image_epoch += 1
            self._snapshots.clear()
            self._invalidate_plans()
            if self.image_resources:
                self.image_resources.close()
                self.image_resources = None
            if self.store:
                self.store.close()
                self.store = None
            if self.libraries:
                self.libraries.db.close()
                self.libraries = None
            if self.catalog:
                self.catalog.close()
                self.catalog = None
            if self.scan_cache:
                self.scan_cache.close()
                self.scan_cache = None
            if self.session_log:
                self.session_log.close()
                self.session_log = None
            return True
