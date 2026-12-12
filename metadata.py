"""ExifTool access and guarded GPS-only copying for JPEG and supported RAW files."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any
from uuid import uuid4
from contextlib import contextmanager

from track import Position


JPEG_SUFFIXES = frozenset({".jpg", ".jpeg"})
RAW_SUFFIXES = frozenset({".arw", ".nef", ".nrw", ".cr2", ".cr3", ".rw2", ".orf"})
PHOTO_SUFFIXES = JPEG_SUFFIXES | RAW_SUFFIXES
WRITE_SCOPES = {"jpeg": JPEG_SUFFIXES, "raw": RAW_SUFFIXES, "both": PHOTO_SUFFIXES}


def gps_fields(row):
    return {k: v for k, v in row.items() if k.startswith("GPS:")}


def has_existing_gps(row):
    # Cameras may initialize the GPS directory before a fix exists. Only
    # accept the known empty forms. Even a partial coordinate blocks writing.
    fields = gps_fields(row)
    if any(k.endswith((":GPSLatitude", ":GPSLongitude", ":GPSCoordinates")) for k in row):
        return True
    if not fields:
        return False
    if set(fields) == {"GPS:GPSVersionID"}:
        return not re.fullmatch(r"[0-9]{1,3}( [0-9]{1,3}){3}", str(fields["GPS:GPSVersionID"]))
    return not (row.get("File:FileType") == "CR3" and fields == {
        "GPS:GPSVersionID": "2 3 0 0", "GPS:GPSAltitudeRef": 0,
        "GPS:GPSSatellites": "", "GPS:GPSStatus": "", "GPS:GPSMeasureMode": ""})


def _orf_image_hash(path, row):
    # ExifTool does not expose ImageDataHash for some ORFs. Accept only
    # a single, bounded IFD0 raw strip and hash every byte of that strip.
    offset, size = row.get("IFD0:StripOffsets"), row.get("IFD0:StripByteCounts")
    if (type(offset) is not int or type(size) is not int or offset < 8
            or size <= 0 or offset + size > path.stat().st_size):
        raise ValueError("ORF 原始数据范围无法确认，停止写入")
    digest = sha256()
    with path.open("rb") as stream:
        stream.seek(offset)
        while size:
            block = stream.read(min(size, 1024 * 1024))
            if not block:
                raise ValueError("ORF 原始数据不完整")
            digest.update(block)
            size -= len(block)
    return digest.hexdigest()


def _check_source(path, row):
    suffix = path.suffix.lower()
    expected = "JPEG" if suffix in JPEG_SUFFIXES else suffix[1:].upper()
    if suffix not in PHOTO_SUFFIXES or row.get("File:FileType") != expected:
        raise ValueError("照片格式与扩展名不符，停止写入")
    if has_existing_gps(row):
        raise ValueError("照片已有 GPS，跳过以免覆盖")
    image_identity(row)


def preserve_preview_args(path):
    # Otherwise ExifTool also rewrites metadata inside Panasonic's JPEG.
    return ["-tagsFromFile", "@", "-IFD0:JpgFromRaw"] if path.suffix.lower() == ".rw2" else []


def verify_raw_preview(tool, source, temporary):
    if source.suffix.lower() in RAW_SUFFIXES and tool.embedded_jpeg(source) != tool.embedded_jpeg(temporary):
        raise RuntimeError("RAW 内嵌预览发生变化，原照片未替换")


def exiftool_path() -> Path:
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    path = root / "exiftool" / "ExifTool.exe"
    if not path.is_file() and not hasattr(sys, "_MEIPASS"):
        path = root / "vendor" / "exiftool" / "ExifTool.exe"
    if not path.is_file():
        raise FileNotFoundError(f"未找到随程序打包的 ExifTool：{path}")
    return path


class ExifTool:
    def __init__(self, executable: Path | None = None) -> None:
        self.executable = (executable or exiftool_path()).resolve()
        if not self.executable.is_file():
            raise FileNotFoundError(f"ExifTool 不存在：{self.executable}")
        self._session = None

    @staticmethod
    def _environment():
        environment = os.environ.copy()
        for name in ("LANG", "LC_ALL", "LC_CTYPE"):
            environment.pop(name, None)
        return environment

    @contextmanager
    def batch(self):
        from exif_session import ExifSession
        if self._session is not None:
            yield self
            return
        self._session = ExifSession(self.executable, self._environment())
        try:
            yield self
        finally:
            self._session.close()
            self._session = None

    def _run_bytes(self, arguments: list[str], paths: list[Path], timeout: int = 180) -> bytes:
        entries = arguments + [str(path.resolve()) for path in paths]
        if any("\n" in value or "\r" in value for value in entries):
            raise ValueError("路径或参数包含换行符，无法安全传给 ExifTool")
        if self._session is not None:
            result = self._session.run(entries, timeout)
            return self._checked_result(result)
        # ExifTool's Windows command line does not reliably preserve Chinese
        # paths. A UTF-8 argfile with filename charset specified does.
        with tempfile.TemporaryDirectory(prefix="shuttertrail_args_") as folder:
            argfile = Path(folder) / "args.txt"
            argfile.write_text("\n".join(entries) + "\n", encoding="utf-8")
            environment = self._environment()
            try:
                result = subprocess.run(
                    [str(self.executable), "-charset", "filename=utf8", "-@", str(argfile)],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    env=environment,
                    timeout=timeout,
                    check=False,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError(f"ExifTool 处理超时：{paths[0] if paths else '元数据'}") from exc
        return self._checked_result(result)

    @staticmethod
    def _checked_result(result):
        output = result.stdout.decode("utf-8", errors="replace")
        messages = result.stderr.decode("utf-8", errors="replace").strip()
        errors = "\n".join(line for line in messages.splitlines()
                           if not re.fullmatch(r"\s*\d+ image files? (?:read|updated|unchanged)\s*", line))
        if result.returncode != 0:
            raise RuntimeError(f"ExifTool 失败（退出码 {result.returncode}）：{errors or output[:500]}")
        if errors:
            raise RuntimeError(f"ExifTool 报告错误或警告：{errors}")
        return result.stdout

    def _run(self, arguments: list[str], paths: list[Path], timeout: int = 180) -> str:
        return self._run_bytes(arguments, paths, timeout).decode("utf-8", errors="replace")

    def embedded_jpeg(self, path: Path) -> bytes:
        for tag in ("JpgFromRaw", "PreviewImage", "ThumbnailImage"):
            data = self._run_bytes(["-b", "-" + tag], [path])
            if data.startswith(b"\xff\xd8"):
                return data
        raise ValueError(f"RAW 中没有可读取的内嵌 JPEG：{path.name}")

    def orientation(self, path: Path) -> int:
        value = self._run(["-n", "-s3", "-Orientation"], [path]).strip()
        return int(value) if value else 1

    def read(self, paths: list[Path], detailed: bool = False) -> dict[Path, dict[str, Any]]:
        if not paths:
            return {}
        arguments = ["-j", "-G1", "-s"]
        if detailed:
            arguments += ["-a", "-u", "-n", "-api", "ImageHashType=SHA256",
                          "-all", "-ImageDataHash"]
        else:
            arguments += ["-n", "-DateTimeOriginal", "-OffsetTimeOriginal", "-SubSecTimeOriginal",
                          "-SubSecDateTimeOriginal", "-FileType", "-GPS:all", "-GPSLatitude", "-GPSLongitude", "-GPSCoordinates", "-FNumber", "-ExposureTime", "-ISO",
                          "-FocalLength", "-Model", "-LensModel", "-ExifImageWidth", "-ExifImageHeight",
                          "-ImageWidth", "-ImageHeight"]
        try:
            output = self._run(arguments, paths, timeout=max(180, len(paths) * 5))
        except RuntimeError as exc:
            # A damaged RAW must not block other files. Detailed reads that
            # authorize replacement always propagate the error.
            if detailed or "ExifTool" not in str(exc):
                raise
            if len(paths) == 1:
                if paths[0].suffix.lower() not in RAW_SUFFIXES or not paths[0].is_file():
                    raise
                return {paths[0].resolve(): {"ReadError": str(exc)}}
            middle = len(paths) // 2
            return self.read(paths[:middle]) | self.read(paths[middle:])
        try:
            rows = json.loads(output)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"ExifTool 返回了无效的 JSON：{exc}") from exc
        if not isinstance(rows, list):
            raise RuntimeError("ExifTool 没有返回文件列表")
        result: dict[Path, dict[str, Any]] = {}
        for row in rows:
            source = row.get("SourceFile")
            if not source:
                raise RuntimeError("ExifTool 输出缺少 SourceFile")
            path = Path(source).resolve()
            if detailed and row.get("File:FileType") == "ORF" and not row.get("File:ImageDataHash"):
                row["File:ImageDataHash"] = _orf_image_hash(path, row)
            result[path] = row
        if len(result) != len(paths):
            raise RuntimeError(f"ExifTool 读取数量不符：请求 {len(paths)}，返回 {len(result)}")
        return result

    def write_gps(self, path: Path, position: Position) -> None:
        moment = position.time.astimezone(timezone.utc)
        date = moment.strftime("%Y:%m:%d")
        clock = moment.strftime("%H:%M:%S")
        if moment.microsecond:
            clock += f".{moment.microsecond:06d}".rstrip("0")
        arguments = [
            "-P", "-overwrite_original", *preserve_preview_args(path),
            f"-EXIF:GPSLatitude={abs(position.latitude):.9f}",
            f"-EXIF:GPSLatitudeRef={'N' if position.latitude >= 0 else 'S'}",
            f"-EXIF:GPSLongitude={abs(position.longitude):.9f}",
            f"-EXIF:GPSLongitudeRef={'E' if position.longitude >= 0 else 'W'}",
            f"-EXIF:GPSDateStamp={date}",
            f"-EXIF:GPSTimeStamp={clock}",
        ]
        if position.altitude is not None:
            arguments += [f"-EXIF:GPSAltitude={abs(position.altitude):.3f}",
                          f"-EXIF:GPSAltitudeRef#={0 if position.altitude >= 0 else 1}"]
        self._run(arguments, [path])


_INTERNAL_TAG = re.compile(r"(?:Offsets?|Pointer|Start|Length|ByteCounts?|ImageDataHash)$", re.IGNORECASE)


def _other_metadata(row: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in row.items():
        if key == "SourceFile" or ":" not in key:
            continue
        group, tag = key.split(":", 1)
        if group in {"File", "System", "ExifTool", "Composite", "GPS"} or tag == "GPSInfo":
            continue
        if _INTERNAL_TAG.search(tag) and "FocalLength" not in tag:
            continue
        result[key] = value
    return result


def _gps_number(row: dict[str, Any], tag: str) -> float:
    value = row.get(f"GPS:{tag}")
    if value is None:
        raise RuntimeError(f"写入后缺少 GPS 字段：{tag}")
    return float(value)


def verify_copy(before: dict[str, Any], after: dict[str, Any], position: Position) -> None:
    if before.get("File:FileType") != after.get("File:FileType"):
        raise RuntimeError("照片格式发生变化")
    for key, value in gps_fields(before).items():
        if key != "GPS:GPSAltitudeRef" and after.get(key) != value:
            raise RuntimeError("相机原有的 GPS 字段发生变化")
    original_hash = before.get("File:ImageDataHash")
    new_hash = after.get("File:ImageDataHash")
    if not original_hash or not new_hash or original_hash != new_hash:
        raise RuntimeError("图像数据哈希不一致或无法读取，副本已放弃")
    old_metadata, new_metadata = _other_metadata(before), _other_metadata(after)
    if old_metadata != new_metadata:
        changed = sorted(set(old_metadata) ^ set(new_metadata) |
                         {key for key in old_metadata.keys() & new_metadata.keys()
                          if old_metadata[key] != new_metadata[key]})
        raise RuntimeError("非定位元数据发生变化：" + ", ".join(changed[:8]))
    latitude = _gps_number(after, "GPSLatitude")
    longitude = _gps_number(after, "GPSLongitude")
    if position.altitude is None and ("GPS:GPSAltitude" in after or
            after.get("GPS:GPSAltitudeRef") != before.get("GPS:GPSAltitudeRef")):
        raise RuntimeError("轨迹没有海拔，不能新增海拔字段")
    if (abs(abs(latitude) - abs(position.latitude)) > 0.000002
            or abs(abs(longitude) - abs(position.longitude)) > 0.000002
            or (position.altitude is not None and abs(_gps_number(after, "GPSAltitude") - abs(position.altitude)) > 0.02)):
        raise RuntimeError("写入后的 GPS 坐标或海拔与预览不符")
    if str(after.get("GPS:GPSLatitudeRef", "")).upper() not in ({"N", "0"} if position.latitude >= 0 else {"S", "1"}):
        raise RuntimeError("写入后的南北纬方向不符")
    if str(after.get("GPS:GPSLongitudeRef", "")).upper() not in ({"E", "0"} if position.longitude >= 0 else {"W", "1"}):
        raise RuntimeError("写入后的东西经方向不符")
    if position.altitude is not None and int(_gps_number(after, "GPSAltitudeRef")) != (0 if position.altitude >= 0 else 1):
        raise RuntimeError("写入后的海拔方向不符")
    expected = position.time.astimezone(timezone.utc)
    if after.get("GPS:GPSDateStamp") != expected.strftime("%Y:%m:%d"):
        raise RuntimeError("写入后的 GPS 日期不符")
    raw_clock = str(after.get("GPS:GPSTimeStamp", ""))
    try:
        parts = raw_clock.split(":")
        seconds = int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    except (ValueError, IndexError) as exc:
        raise RuntimeError(f"写入后的 GPS 时间无效：{raw_clock}") from exc
    wanted = expected.hour * 3600 + expected.minute * 60 + expected.second + expected.microsecond / 1_000_000
    if abs(seconds - wanted) > 0.02:
        raise RuntimeError("写入后的 GPS 时间与匹配点不符")


def copy_with_gps(tool: ExifTool, source: Path, destination: Path, position: Position) -> None:
    if destination.exists():
        raise FileExistsError(f"输出文件已存在：{destination}")
    original_stat = source.stat()
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.stem}.{uuid4().hex}.tmp{destination.suffix}")
    try:
        before = tool.read([source], detailed=True)[source.resolve()]
        _check_source(source, before)
        shutil.copy2(source, temporary)
        tool.write_gps(temporary, position)
        os.utime(temporary, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
        after = tool.read([temporary], detailed=True)[temporary.resolve()]
        verify_copy(before, after, position)
        verify_raw_preview(tool, source, temporary)
        if temporary.stat().st_mtime_ns != original_stat.st_mtime_ns:
            raise RuntimeError("输出文件修改时间未能保留")
        # On Windows os.rename refuses to replace an existing destination.
        os.rename(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def image_identity(row):
    """The encoded picture and its orientation, independent of GPS layout."""
    digest = row.get("File:ImageDataHash")
    if not digest:
        raise RuntimeError("无法读取画面哈希，不能确认照片关联")
    return dict(hash=digest, orientation=row.get("IFD0:Orientation", 1))


def _file_hash(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def _replace_original(source, temporary, backup):
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        replace = ctypes.WinDLL("kernel32", use_last_error=True).ReplaceFileW
        replace.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR,
                            wintypes.DWORD, wintypes.LPVOID, wintypes.LPVOID]
        replace.restype = wintypes.BOOL
        # Keep Windows creation time, ACLs and alternate streams. No ignore-error flags.
        if not replace(str(source), str(temporary), str(backup), 0, None, None):
            error = ctypes.WinError(ctypes.get_last_error())
            if backup.exists() and not source.exists():
                os.rename(backup, source)
            raise OSError(f"替换原档失败：{source.name}；恢复文件（如存在）：{backup}；{error}")
    else:
        os.link(source, backup)
        os.replace(temporary, source)


def write_gps_in_place(tool, source, position, before_replace=None):
    """Validate on the same volume before replacing one original; no lasting copy."""
    if source.is_symlink():
        raise ValueError("不修改符号链接照片")
    source = source.resolve()
    original = source.stat()
    if original.st_nlink > 1:
        raise ValueError("照片有多个硬链接，无法安全原档写入")
    token = uuid4().hex
    temporary = source.with_name(f".shuttertrail-{token}.tmp{source.suffix}")
    backup = source.with_name(f".shuttertrail-{token}.recovery")
    signature = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
    try:
        digest = _file_hash(source)
        before = tool.read([source], detailed=True)[source]
        _check_source(source, before)
        shutil.copy2(source, temporary)
        if _file_hash(temporary) != digest:
            raise RuntimeError("复制期间照片已变化，原档未替换")
        tool.write_gps(temporary, position)
        os.utime(temporary, ns=(original.st_atime_ns, original.st_mtime_ns))
        after = tool.read([temporary], detailed=True)[temporary]
        verify_copy(before, after, position)
        verify_raw_preview(tool, source, temporary)
        if temporary.stat().st_mtime_ns != original.st_mtime_ns:
            raise RuntimeError("修改时间无法保留，原档未替换")
        with temporary.open("r+b") as stream:
            os.fsync(stream.fileno())
        if signature(source.stat()) != signature(original) or _file_hash(source) != digest:
            raise RuntimeError("验证期间照片已变化，原档未替换")
        if before_replace:
            before_replace(source, before)
        if signature(source.stat()) != signature(original):
            raise RuntimeError("提交前照片已变化，原档未替换")
        _replace_original(source, temporary, backup)
        try:
            # Merging Windows alternate streams can update the final last-write time.
            os.utime(source, ns=(original.st_atime_ns, original.st_mtime_ns))
            final = source.stat()
            if final.st_mtime_ns != original.st_mtime_ns:
                raise RuntimeError("最终文件修改时间未能保留")
            if os.name == "nt" and final.st_birthtime_ns != original.st_birthtime_ns:
                raise RuntimeError("最终文件创建时间未能保留")
        except Exception as exc:
            rejected = source.with_name(f".shuttertrail-{token}.rejected")
            try:
                _replace_original(source, backup, rejected)
            except OSError as recovery_error:
                raise OSError(f"提交后检查失败且自动恢复失败，请保留恢复文件 {backup}；"
                              f"检查错误：{exc}；恢复错误：{recovery_error}") from recovery_error
            rejected.unlink(missing_ok=True)
            raise RuntimeError(f"提交后检查失败，已恢复原档：{exc}") from exc
        try:
            backup.unlink()
        except OSError as exc:
            raise OSError(f"GPS 已写入，但恢复文件未能清理：{backup}；{exc}") from exc
    finally:
        # On a replacement error a recovery file is deliberately retained.
        temporary.unlink(missing_ok=True)
