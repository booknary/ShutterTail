"""Transactional local bird records. Credentials are deliberately absent."""
from __future__ import annotations
from contextlib import contextmanager
import csv
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
from threading import RLock
from uuid import uuid4
from bird_images import box_area, iou, overlapping_boxes, valid_box
from bird_labels import target_sources
from metadata import ExifTool, image_identity, JPEG_SUFFIXES, RAW_SUFFIXES

RECORD_FILENAME = "ShutterTrail.birds.sqlite3"
SCHEMA_VERSION = 1
RECORD_TABLES = ("groups", "jobs", "cache")


def _check_schema(db):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version not in (0, SCHEMA_VERSION):
        raise ValueError(f"鸟种数据库格式为 v{version}，当前支持 v{SCHEMA_VERSION}。请用支持该格式的羽迹打开。")
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if version == 0 and not tables:
        return version
    if not set(RECORD_TABLES).issubset(tables):
        raise ValueError("鸟种数据库缺少必要的数据表，请核对文件或从备份恢复")
    for table in RECORD_TABLES:
        columns = {r[1]: r for r in db.execute(f"PRAGMA table_info({table})")}
        if not {"id", "data"} <= columns.keys() or not columns["id"][5]:
            raise ValueError(f"鸟种数据库的 {table} 表结构不兼容")
    return version


def _relative_names(group):
    return group.get("relative_files") or [
        (Path(group["name"]).parent / Path(p).name).as_posix() for p in group["files"]]


def _relative_signatures(group):
    return {name.replace("\\", "/").casefold(): (Path(sig[0]), sig[1], sig[2])
            for name, sig in zip(_relative_names(group), group["signatures"])}


def _match_values(row):
    return {key: value for key, value in row.items() if key not in ("index", "group", "name")}


def _same_picture_group(saved, fresh, tool):
    if saved["capture"] != fresh["capture"]:
        return False
    old, new = _relative_signatures(saved), _relative_signatures(fresh)
    if not old or old.keys() != new.keys():
        return False
    for name, (path, size, mtime) in new.items():
        if old[name][1:] == (size, mtime):
            continue
        known = saved.get("image_identities", {}).get(name)
        if not known or image_identity((tool or ExifTool()).read([path], detailed=True)[path.resolve()]) != known:
            return False
    return True


def merge_overlapping_targets(group):
    kept, aliases = [], {}
    for target in sorted(group["targets"], key=lambda t: box_area(t["box"]), reverse=True):
        match = next((t for t in kept if overlapping_boxes(t["box"],target["box"])),None)
        if match is None:
            kept.append(target)
            continue
        aliases[target["id"]] = match["id"]
        match["sources"] = list(dict.fromkeys(target_sources(match)+target_sources(target)))
        match["manual"] = list(dict.fromkeys(match["manual"]+target["manual"]))
        existing = {(s["task"],s["object"]) for s in match["suggestions"]}
        match["suggestions"].extend(s for s in target["suggestions"] if (s["task"],s["object"]) not in existing)
        if target["origin"] == "manual":
            match["origin"] = "manual"
    # Keep the original display order of surviving boxes.
    survivors = {t["id"] for t in kept}
    group["targets"] = [t for t in group["targets"] if t["id"] in survivors]
    return aliases


class BirdStore:
    @staticmethod
    def exists_for_folder(folder):
        return ((folder / RECORD_FILENAME).is_file() or
                (folder.with_name(folder.name + "_bird_results") / "records.sqlite3").is_file())

    @classmethod
    def for_folder(cls, folder):
        folder = folder.resolve()
        path = folder / RECORD_FILENAME
        legacy = folder.with_name(folder.name + "_bird_results") / "records.sqlite3"
        if not path.exists() and legacy.is_file():
            temporary = folder / f".shuttertrail-{uuid4().hex}.records.tmp"
            try:
                source = sqlite3.connect(legacy.as_uri() + "?mode=ro", uri=True)
                destination = sqlite3.connect(temporary)
                try:
                    source.backup(destination)
                    _check_schema(destination)
                    destination.execute("PRAGMA journal_mode=DELETE")
                    if destination.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                        raise ValueError("旧鸟种记录校验失败，未迁移")
                finally:
                    destination.close()
                    source.close()
                # Windows rename refuses to overwrite a concurrent migration.
                os.rename(temporary, path)
            finally:
                temporary.unlink(missing_ok=True)
        return cls(path)

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.lock = RLock()
        self._transaction_depth = 0
        self.db = sqlite3.connect(path, check_same_thread=False)
        # A single persistent file can travel with the photos. Journals are transient.
        try:
            version = _check_schema(self.db)
            self.db.execute("PRAGMA journal_mode=DELETE")
            if version == 0:
                with self.db:
                    self.db.execute("BEGIN IMMEDIATE")
                    for table in RECORD_TABLES:
                        self.db.execute(f"CREATE TABLE IF NOT EXISTS {table} (id TEXT PRIMARY KEY, data TEXT NOT NULL)")
                    self.db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        except Exception:
            self.db.close()
            raise
        # A process exit during POST cannot establish whether the server accepted it.
        for job in self.jobs():
            if job["status"] == "submitting":
                job["status"] = "uncertain"
                self.save_job(job)

    @contextmanager
    def transaction(self):
        """Nest record updates without committing the surrounding user action early."""
        with self.lock:
            outer = self._transaction_depth == 0
            if outer:
                self.db.execute("BEGIN IMMEDIATE")
            self._transaction_depth += 1
            try:
                yield
                if outer:
                    self.db.commit()
            except Exception:
                if outer:
                    self.db.rollback()
                raise
            finally:
                self._transaction_depth -= 1

    def _put(self, table, identity, value):
        with self.transaction():
            self.db.execute(f"INSERT INTO {table}(id,data) VALUES (?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",
                            (identity, json.dumps(value, ensure_ascii=False)))

    def _get(self, table, identity):
        with self.lock:
            row = self.db.execute(f"SELECT data FROM {table} WHERE id=?", (identity,)).fetchone()
        return json.loads(row[0]) if row else None

    def _list(self, table):
        with self.lock:
            return [json.loads(r[0]) for r in self.db.execute(f"SELECT data FROM {table} ORDER BY rowid")]

    def import_groups(self, groups, tool=None, *, required_ids=frozenset()):
        with self.lock:
            previous = self.groups()
            updates = {g["id"]: g for g in previous}
            by_path = {}
            for old in previous:
                key = (old["capture"], tuple(sorted(_relative_signatures(old))))
                by_path.setdefault(key, []).append(old)
                old["active"] = False
            for group in groups:
                saved = updates.get(group["id"])
                if not saved:
                    key = (group["capture"], tuple(sorted(_relative_signatures(group))))
                    matches = [old for old in by_path.get(key, []) if _same_picture_group(old, group, tool)]
                    # An upgrade may discover a RAW companion for a JPEG
                    # that was already labelled. Preserve only an exact,
                    # unique match for the unchanged primary image.
                    source = Path(group["source"])
                    if (not matches and source.suffix.lower() in JPEG_SUFFIXES and len(group["files"]) > 1
                            and all(Path(p) == source or Path(p).suffix.lower() in RAW_SUFFIXES
                                    for p in group["files"])):
                        primary = group["name"].replace("\\", "/").casefold()
                        signature = _relative_signatures(group)[primary][1:]
                        matches = [old for old in by_path.get((group["capture"], (primary,)), [])
                                   if _relative_signatures(old)[primary][1:] == signature]
                    saved = matches[0] if len(matches) == 1 else None
                if saved:
                    group["id"] = saved["id"]
                    for key in ("source", "files", "relative_files", "signatures", "name", "capture", "location", "map_info"):
                        if key in group:
                            saved[key] = group[key]
                    saved["active"] = True
                    merge_overlapping_targets(saved)
                    updates[saved["id"]] = saved
                else:
                    updates[group["id"]] = group
            if required_ids and not required_ids.issubset(g["id"] for g in groups):
                raise ValueError("扫描结果缺少原照片库的活动记录，未进行关联")
            # Reconciliation either commits completely or preserves all old records.
            with self.db:
                self.db.executemany(
                    "INSERT INTO groups(id,data) VALUES (?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",
                    [(g["id"], json.dumps(g, ensure_ascii=False)) for g in updates.values()])

    def remember_picture(self, source, metadata):
        """Persist a verified identity before GPS replacement, including crash recovery."""
        with self.lock:
            for group in self.active():
                for name, (path, size, mtime) in _relative_signatures(group).items():
                    if path.resolve() == source.resolve():
                        stat = path.stat()
                        if (stat.st_size, stat.st_mtime_ns) == (size, mtime):
                            group.setdefault("image_identities", {})[name] = image_identity(metadata)
                            self.save(group)

    def groups(self):
        return self._list("groups")

    def set_presence(self, identities, value):
        if value not in {"bird", "nonbird", "unknown"}:
            raise ValueError("未知的照片分类")
        with self.transaction():
            groups = [self.get(identity) for identity in identities]
            if any(group is None for group in groups):
                raise ValueError("照片不在当前记录中")
            for group in groups:
                group["bird_presence"] = value
                if value == "nonbird":
                    group["checked"] = False
                self.db.execute("UPDATE groups SET data=? WHERE id=?",
                                (json.dumps(group, ensure_ascii=False), group["id"]))
        if value == "nonbird":
            for identity in identities:
                self.checked(identity, False)

    def save_match_rows(self, rows):
        """Save the latest preview per file on its existing photo group."""
        with self.lock, self.db:
            changed = {}
            for row in rows:
                identity = row["group"]
                group = changed.get(identity) or self.get(identity)
                if not group or not group.get("active"):
                    raise ValueError(f"照片库记录已变化，请重新导入：{row['name']}")
                name = Path(row["name"]).name
                if name in group.get("gps_matches", {}) and any(
                        reason in row["status"] for reason in ("已有 GPS", "未选择写入")):
                    continue  # Preserve the successful match when a later pass skips existing GPS.
                group.setdefault("match_rows", {})[name] = _match_values(row)
                changed[identity] = group
            self.db.executemany("UPDATE groups SET data=? WHERE id=?",
                                [(json.dumps(g, ensure_ascii=False), k) for k, g in changed.items()])

    def match_history(self, zone):
        rows = []
        for group in self.active():
            for relative in _relative_names(group):
                name = Path(relative).name
                saved = group.get("match_rows", {}).get(name)
                if saved is None:
                    # Releases through 2026.11.04 only stored completed writes.
                    match = group.get("gps_matches", {}).get(name)
                    if match is None:
                        continue
                    info = group.get("map_info", {})
                    capture = info.get("capture") or group["capture"]
                    moment = datetime.fromisoformat(match["time"]).astimezone(zone)
                    saved = dict(capture=capture, time=moment.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
                                 delta=match["delta"], latitude=match["gps"][0], longitude=match["gps"][1],
                                 altitude=match.get("altitude"), source=match["track"],
                                 status="完成", midpoint=match["midpoint"])
                rows.append(dict(saved, name=str(Path(relative)), group=group["id"]))
        rows.sort(key=lambda r: r["name"].casefold())
        return [dict(row, index=i) for i, row in enumerate(rows)]

    def record_gps_match(self, entry, row=None):
        point = entry.position
        moment = point.time.astimezone(timezone.utc)
        with self.lock:
            for group in ([self.get(row["group"])] if row else self.active()):
                if group and str(entry.source) in group["files"]:
                    group.setdefault("gps_matches", {})[entry.source.name] = dict(
                        gps=[point.latitude, point.longitude], track=Path(point.source).name,
                        time=moment.isoformat(), delta=point.delta_seconds, midpoint=point.midpoint,
                        stationary_distance_m=point.stationary_distance_m,
                        altitude=point.altitude,
                        gps_date=moment.strftime("%Y:%m:%d"), gps_time=moment.strftime("%H:%M:%S"))
                    if row is not None:
                        group.setdefault("match_rows", {})[entry.source.name] = _match_values(row)
                    self.save(group)
                    break

    def active(self):
        return [g for g in self.groups() if g.get("active")]

    def get(self, identity):
        return self._get("groups", identity)

    def save(self, group):
        self._put("groups", group["id"], group)

    def checked(self, identity, value):
        with self.lock:
            group = self.get(identity)
            group["checked"] = bool(value)
            self.save(group)
            if not value:
                for job in self.jobs():
                    if job["group"] == identity and job["status"] == "queued":
                        job["status"] = "cancelled"
                        self.save_job(job)

    def annotate(self, identities, names, target_id=None):
        names = list(dict.fromkeys(str(n).strip() for n in names if str(n).strip()))
        if not names:
            raise ValueError("请填写至少一个鸟种名称")
        with self.lock:
            for identity in identities:
                group = self.get(identity)
                if target_id:
                    target = next(t for t in group["targets"] if t["id"] == target_id)
                    target["manual"] = names
                else:
                    group["labels"] = list(dict.fromkeys(group["labels"] + names))
                group["bird_presence"] = "bird"
                self.save(group)
                if not target_id:
                    self.checked(identity, False)

    def history(self):
        return sorted({name for g in self.groups() for name in
                       (g["labels"] + [n for t in g["targets"] for n in t.get("manual", [])])})

    def change_label(self,identity,name,target_id=None,*,remove=False):
        """Change one manual label without altering AI suggestions or upload selection."""
        with self.lock:
            group = self.get(identity)
            names = next(t for t in group['targets'] if t['id']==target_id)['manual'] if target_id else group['labels']
            if remove:
                names[:] = [n for n in names if n!=name]
            elif name not in names:
                names.append(name)
            self.save(group)

    def restore_target(self,identity,target):
        with self.lock:
            group = self.get(identity)
            if not any(t['id']==target['id'] for t in group['targets']):
                group['targets'].append(target)
            group['excluded_boxes'] = [b for b in group.get('excluded_boxes',[]) if b!=target['box']]
            aliases = merge_overlapping_targets(group)
            self.save(group)
            return aliases.get(target['id'],target['id'])

    def target(self, identity, box, target_id=None, score=None):
        with self.lock:
            group = self.get(identity)
            target = next((t for t in group["targets"] if t["id"] == target_id), None)
            if target is None:
                target = dict(id=uuid4().hex, box=valid_box(box), manual=[], suggestions=[],
                              origin="local" if score is not None else "manual", score=score)
                group["targets"].append(target)
                if score is None:
                    group["excluded_boxes"] = [b for b in group.get("excluded_boxes",[])
                                               if not overlapping_boxes(b,target["box"])]
            else:
                target["sources"] = list(dict.fromkeys(target_sources(target)+["manual"]))
                target["box"] = valid_box(box)
                if score is None:
                    target["origin"] = "manual"
            aliases = merge_overlapping_targets(group)
            self.save(group)
            return aliases.get(target["id"],target["id"])

    def delete_target(self, identity, target_id):
        with self.lock:
            group = self.get(identity)
            target = next((t for t in group["targets"] if t["id"] == target_id),None)
            if target is not None:
                group.setdefault("excluded_boxes",[]).append(target["box"])
            group["targets"] = [t for t in group["targets"] if t["id"] != target_id]
            self.save(group)

    def merge_targets(self, identity):
        with self.lock:
            group = self.get(identity)
            aliases = merge_overlapping_targets(group)
            self.save(group)
            return aliases

    def detection(self, identity, detections):
        with self.lock:
            group = self.get(identity)
            # Preserve reviewed or cloud-associated boxes on repeated local scans.
            group["targets"] = [t for t in group["targets"] if t["origin"] != "local"
                                or t["manual"] or t["suggestions"]]
            for found in detections:
                if not any(overlapping_boxes(found["box"],b) for b in group.get("excluded_boxes",[])):
                    group["targets"].append(dict(id=uuid4().hex, box=found["box"], manual=[],
                                                 suggestions=[], origin="local", score=found["score"]))
            group["detection"] = "检出鸟" if detections else "未检出鸟"
            merge_overlapping_targets(group)
            self.save(group)

    def jobs(self):
        return self._list("jobs")

    def job(self, identity):
        return self._get("jobs", identity)

    def save_job(self, job):
        self._put("jobs", job["id"], job)

    def cache(self, key):
        return self._get("cache", key)

    def save_cache(self, key, value):
        self._put("cache", key, value)

    def apply_result(self, job, upload, objects):
        with self.lock:
            group = self.get(job["group"])
            for index, obj in enumerate(objects):
                box = upload.map_box(obj["box"])
                if any(overlapping_boxes(box,b) for b in group.get("excluded_boxes",[])):
                    continue
                matches = [t for t in group["targets"] if overlapping_boxes(t["box"],box)]
                target = max(matches, key=lambda t: iou(t["box"], box)) if matches else None
                if target is None:
                    target = dict(id=uuid4().hex, box=box, manual=[], suggestions=[], origin="api", score=None)
                    group["targets"].append(target)
                elif box_area(box) > box_area(target["box"]):
                    target["box"] = box
                target["sources"] = list(dict.fromkeys(target_sources(target)+["api"]))
                entry = dict(task=job["id"], object=index, box=box, candidates=obj["candidates"])
                target["suggestions"] = [s for s in target["suggestions"]
                                         if (s["task"],s["object"]) != (job["id"],index)] + [entry]
            if not job["crop"]:
                group["ai_status"] = "AI建议" if objects else "未识别到鸟"
            merge_overlapping_targets(group)
            self.save(group)

    def export(self, folder: Path):
        from photo_map import bird_category
        folder.mkdir(parents=True, exist_ok=True)
        name = "birds_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        data = dict(schema=1, groups=self.active(), jobs=self.jobs())
        json_path, csv_path = folder / (name + ".json"), folder / (name + ".csv")
        with json_path.open("x", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
        def safe(value):
            text = str(value) if value is not None else ""
            return "'"+text if text.lstrip().startswith(("=", "+", "-", "@")) else text
        with csv_path.open("x", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["照片组", "文件", "拍摄时间", "标注层级", "目标ID", "框(方向校正后归一化)",
                             "来源", "鸟种", "置信度(%)", "物种ID", "任务ID", "照片分类"])
            for group in self.active():
                base = [group["id"], " | ".join(group["files"]), group["capture"]]
                category = {"bird": "已确认有鸟", "nonbird": "已确认非鸟类",
                            "candidate": "疑似有鸟", "unknown": "待判断"}[bird_category(group)]
                for name in group["labels"]:
                    writer.writerow(map(safe, base + ["照片级", "", "", "人工标注", name, "", "", "", category]))
                for target in group["targets"]:
                    prefix = base + ["逐鸟", target["id"], json.dumps(target["box"])]
                    for name in target["manual"]:
                        writer.writerow(map(safe, prefix + ["人工标注", name, "", "", "", category]))
                    for suggestion in target["suggestions"]:
                        for candidate in suggestion["candidates"]:
                            writer.writerow(map(safe, prefix + ["AI建议", candidate["name"], candidate["confidence"],
                                                               candidate["species_id"], suggestion["task"], category]))
                    if not target["manual"] and not target["suggestions"]:
                        writer.writerow(map(safe, prefix + ["待标注", "", "", "", "", category]))
                if not group["labels"] and not group["targets"]:
                    writer.writerow(map(safe, base + ["照片级", "", "", group["detection"], "", "", "", "", category]))
        return csv_path, json_path

    def close(self):
        with self.lock:
            self.db.close()
