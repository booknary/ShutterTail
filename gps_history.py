"""Undo only GPS added by this app, with content conflict checks and verified replacement."""
from datetime import datetime, timezone
import json
import os
import re
from pathlib import Path
import shutil
from uuid import uuid4

from metadata import (_file_hash, _other_metadata, _replace_original, image_identity,
                      gps_fields, has_existing_gps, preserve_preview_args, verify_raw_preview)


class GpsHistory:
    def __init__(self, store):
        self.store = store
        with store.db:
            store.db.execute("CREATE TABLE IF NOT EXISTS gps_undo (id TEXT PRIMARY KEY, data TEXT NOT NULL)")

    def begin(self):
        self.batch = uuid4().hex
        self.time = datetime.now(timezone.utc).isoformat()
        return self.batch

    def prepare(self, source, before):
        if has_existing_gps(before):
            raise ValueError("已有定位不能加入撤销记录")
        key = self.batch + ":" + source.relative_to(self.store.path.parent).as_posix()
        data = dict(batch=self.batch, time=self.time, name=source.relative_to(self.store.path.parent).as_posix(),
                    image=image_identity(before), original_gps=gps_fields(before), status="prepared")
        with self.store.lock, self.store.db:
            self.store.db.execute("INSERT INTO gps_undo VALUES (?,?)", (key, json.dumps(data)))

    def complete(self, source):
        key = self.batch + ":" + source.relative_to(self.store.path.parent).as_posix()
        with self.store.lock, self.store.db:
            row = self.store.db.execute("SELECT data FROM gps_undo WHERE id=?", (key,)).fetchone()
            if not row:
                raise ValueError("定位恢复记录缺失")
            data = json.loads(row[0])
            data.update(status="written", digest=_file_hash(source), mtime=source.stat().st_mtime_ns)
            self.store.db.execute("UPDATE gps_undo SET data=? WHERE id=?", (json.dumps(data), key))

    def batches(self):
        items = {}
        with self.store.lock:
            rows = self.store.db.execute("SELECT data FROM gps_undo").fetchall()
        for row in rows:
            item = json.loads(row[0])
            if item["status"] == "written":
                batch = items.setdefault(item["batch"], dict(id=item["batch"], time=item["time"], files=0))
                batch["files"] += 1
        return sorted(items.values(), key=lambda item: item["time"], reverse=True)

    def undo(self, batch, tool, progress):
        with self.store.lock:
            entries = [(key, json.loads(data)) for key, data in self.store.db.execute("SELECT id,data FROM gps_undo")]
        entries = [(key, data) for key, data in entries if data["batch"] == batch and data["status"] == "written"]
        if not entries:
            raise ValueError("该批次没有可撤销的定位")
        root = self.store.path.parent.resolve()
        paths = []
        for key, data in entries:
            candidate = root / data["name"]
            source = candidate.resolve()
            if not source.is_relative_to(root) or candidate.is_symlink() or not source.is_file():
                raise ValueError("原照片缺失或路径已变化：" + data["name"])
            if source.stat().st_mtime_ns != data["mtime"] or _file_hash(source) != data["digest"]:
                raise ValueError("照片在定位后被修改，整批撤销尚未开始：" + data["name"])
            paths.append(source)
        for (key, data), source in zip(entries, paths):
            remove_added_gps(tool, source, data)
            data["status"] = "undone"
            with self.store.lock, self.store.db:
                self.store.db.execute("UPDATE gps_undo SET data=? WHERE id=?", (json.dumps(data), key))
                for group in self.store.active():
                    if str(source) not in group["files"]:
                        continue
                    group.get("gps_matches", {}).pop(source.name, None)
                    row = group.get("match_rows", {}).get(source.name)
                    if row:
                        row.update(status="已撤销定位", latitude=None, longitude=None, altitude=None)
                    self.store.db.execute("UPDATE groups SET data=? WHERE id=?", (json.dumps(group, ensure_ascii=False), group["id"]))
            progress("已撤销定位 · " + source.name)
        return len(entries)


def remove_added_gps(tool, source, record):
    original = source.stat()
    if original.st_nlink > 1 or _file_hash(source) != record["digest"]:
        raise ValueError("照片已变化或有多个硬链接，停止撤销：" + source.name)
    temporary = source.with_name(f".shuttertrail-{uuid4().hex}.tmp{source.suffix}")
    recovery = source.with_name(f".shuttertrail-{uuid4().hex}.recovery")
    try:
        before = tool.read([source], detailed=True)[source]
        if image_identity(before) != record["image"]:
            raise ValueError("照片画面已变化，停止撤销")
        shutil.copy2(source, temporary)
        original_gps = record.get("original_gps", {})
        # Keep camera-supplied empty fields. No tag names from the database
        # are passed as ExifTool arguments.
        delete = ["-GPS:all="]
        if original_gps:
            delete = ["-GPS:" + tag + "=" for tag in (
                "GPSLatitude", "GPSLatitudeRef", "GPSLongitude", "GPSLongitudeRef",
                "GPSAltitude", "GPSDateStamp", "GPSTimeStamp")]
            version = original_gps.get("GPS:GPSVersionID")
            if not isinstance(version, str) or not re.fullmatch(r"[0-9]{1,3}( [0-9]{1,3}){3}", version):
                raise ValueError("原 GPS 版本字段无法确认，停止撤销")
            delete.append("-GPS:GPSVersionID#=" + version)
            delete.append("-GPS:GPSAltitudeRef#=0" if "GPS:GPSAltitudeRef" in original_gps
                          else "-GPS:GPSAltitudeRef=")
        tool._run(["-P", "-overwrite_original", *preserve_preview_args(source), *delete], [temporary])
        after = tool.read([temporary], detailed=True)[temporary]
        if image_identity(before) != image_identity(after) or _other_metadata(before) != _other_metadata(after):
            raise ValueError("撤销校验失败，原照片未替换")
        verify_raw_preview(tool, source, temporary)
        if gps_fields(after) != original_gps:
            raise ValueError("定位字段未完全清除，原照片未替换")
        os.utime(temporary, ns=(original.st_atime_ns, original.st_mtime_ns))
        with temporary.open("r+b") as stream:
            os.fsync(stream.fileno())
        if _file_hash(source) != record["digest"] or source.stat().st_mtime_ns != original.st_mtime_ns:
            raise ValueError("撤销期间原照片发生变化")
        _replace_original(source, temporary, recovery)
        try:
            os.utime(source, ns=(original.st_atime_ns, original.st_mtime_ns))
            final = source.stat()
            if final.st_mtime_ns != original.st_mtime_ns:
                raise ValueError("撤销后文件时间校验失败")
            if os.name == "nt" and final.st_birthtime_ns != original.st_birthtime_ns:
                raise ValueError("撤销后文件创建时间校验失败")
        except Exception:
            rejected = source.with_name(f".shuttertrail-{uuid4().hex}.rejected")
            _replace_original(source, recovery, rejected)
            rejected.unlink(missing_ok=True)
            raise
        recovery.unlink()
    finally:
        temporary.unlink(missing_ok=True)
