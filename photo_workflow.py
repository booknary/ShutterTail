"""Preview GPS matches and apply verified writes, in place or to legacy copies."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone, tzinfo
from functools import lru_cache
from importlib.resources import files as resource_files
from pathlib import Path
import re
import shutil
from math import isfinite
from typing import Callable
from zoneinfo import ZoneInfo

import tzdata

from matching_options import CITY_TIMEZONES
from metadata import (ExifTool, PHOTO_SUFFIXES, RAW_SUFFIXES, WRITE_SCOPES, copy_with_gps,
                      has_existing_gps, write_gps_in_place)
from track import Position, TrackCollection, nearest_from_tracks, read_gpx_files


OFFSET_PATTERN = re.compile(r"^([+-])(\d{2}):(\d{2})$")
COMPOSITE_PATTERN = re.compile(
    r"^(\d{4}:\d{2}:\d{2} \d{2}:\d{2}:\d{2})(?:\.(\d+))?([+-]\d{2}:\d{2})?$"
)


@dataclass(frozen=True)
class Settings:
    photos: Path
    gpx: Path | tuple[Path, ...]
    output: Path
    default_timezone: str = "+08:00"
    camera_ahead_seconds: float = 0.0
    speed_limit_mps: float = 5.0
    max_delta_seconds: float = 60.0
    in_place: bool = False
    stationary_m: float = 0
    mixed_travel: bool = False
    write_scope: str = "jpeg"

    @property
    def gpx_files(self) -> tuple[Path, ...]:
        paths = (self.gpx,) if isinstance(self.gpx, Path) else self.gpx
        return tuple(dict.fromkeys(path.resolve() for path in paths))


@dataclass(frozen=True)
class PhotoMatch:
    source: Path
    relative: Path
    capture_utc: datetime | None
    position: Position | None
    status: str
    size: int
    mtime_ns: int
    file_id: tuple[int, int] | None = None


@dataclass(frozen=True)
class Preview:
    settings: Settings
    track: TrackCollection
    entries: tuple[PhotoMatch, ...]
    gpx_snapshots: tuple[tuple[Path, int, int], ...]


def parse_offset(value: str) -> timezone:
    match = OFFSET_PATTERN.fullmatch(value.strip())
    if not match:
        raise ValueError("照片时区须为 ±HH:MM，例如 +08:00")
    sign, hours, minutes = match.groups()
    h, m = int(hours), int(minutes)
    if h > 14 or m > 59 or (h == 14 and m != 0):
        raise ValueError("照片时区超出有效范围")
    delta = timedelta(hours=h, minutes=m)
    return timezone(delta if sign == "+" else -delta)


@lru_cache(maxsize=64)
def parse_timezone(value: str) -> tzinfo:
    if value.startswith(("+", "-")):
        return parse_offset(value)
    if value not in CITY_TIMEZONES.values():
        raise ValueError(f"不支持的城市时区：{value}")
    try:
        # Always use the packaged database, including on the build computer.
        path = resource_files(tzdata).joinpath("zoneinfo", *value.split("/"))
        with path.open("rb") as stream:
            return ZoneInfo.from_file(stream, key=value)
    except (OSError, ValueError) as exc:
        raise ValueError(f"无法读取城市时区：{value}：{exc}") from exc


def _capture_utc(local: datetime, zone: tzinfo) -> datetime:
    if not isinstance(zone, ZoneInfo):
        return local.replace(tzinfo=zone).astimezone(timezone.utc)
    candidates = set()
    for fold in (0, 1):
        utc = local.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc)
        if utc.astimezone(zone).replace(tzinfo=None) == local:
            candidates.add(utc)
    if not candidates:
        raise ValueError("拍摄时间处于夏令时跳过时段，请检查相机时间或照片时区")
    if len(candidates) > 1:
        raise ValueError("拍摄时间处于夏令时回拨重复时段，照片需提供明确的 UTC 偏移")
    return candidates.pop()


def parse_capture_time(row: dict, fallback_timezone: str, camera_ahead_seconds: float) -> datetime:
    original = row.get("ExifIFD:DateTimeOriginal")
    if not original:
        raise ValueError("缺少 EXIF DateTimeOriginal")
    try:
        base = datetime.strptime(str(original), "%Y:%m:%d %H:%M:%S")
    except ValueError as exc:
        raise ValueError(f"无效的拍摄时间：{original}") from exc
    offset = row.get("ExifIFD:OffsetTimeOriginal") or fallback_timezone
    if str(offset).strip() in {"", ":"}:
        offset = fallback_timezone
    fractional = ""
    composite = row.get("Composite:SubSecDateTimeOriginal")
    if composite:
        match = COMPOSITE_PATTERN.fullmatch(str(composite))
        if match and match.group(1) == str(original):
            fractional = match.group(2) or ""
    if not fractional and row.get("ExifIFD:SubSecTimeOriginal") is not None:
        fractional = str(row["ExifIFD:SubSecTimeOriginal"])
    if fractional:
        if not fractional.isdigit():
            raise ValueError("无效的拍摄时间毫秒字段")
        base = base.replace(microsecond=int((fractional + "000000")[:6]))
    return (_capture_utc(base, parse_timezone(str(offset)))
            - timedelta(seconds=camera_ahead_seconds))


def validate_settings(settings: Settings) -> None:
    if settings.write_scope not in WRITE_SCOPES:
        raise ValueError("请选择有效的 GPS 写入范围")
    if not settings.photos.is_dir():
        raise ValueError(f"照片文件夹不存在：{settings.photos}")
    if not settings.gpx_files:
        raise ValueError("请添加至少一条 GPX 轨迹")
    for path in settings.gpx_files:
        if not path.is_file():
            raise ValueError(f"GPX 文件不存在：{path}")
    parse_timezone(settings.default_timezone)
    if not all(isfinite(value) for value in (settings.camera_ahead_seconds,
                                            settings.speed_limit_mps, settings.max_delta_seconds, settings.stationary_m)):
        raise ValueError("匹配设置必须填写有限数值")
    if settings.speed_limit_mps <= 0 or settings.max_delta_seconds <= 0:
        raise ValueError("异常速度阈值和最大匹配时间差必须大于 0")
    if settings.stationary_m < 0:
        raise ValueError("停留半径不能为负数")
    photos, output = settings.photos.resolve(), settings.output.resolve()
    if not settings.in_place and (output == photos or photos in output.parents):
        raise ValueError("输出文件夹不能位于照片文件夹内部")


def create_preview(settings: Settings, tool: ExifTool,
                   progress: Callable[[str], None] | None = None) -> Preview:
    validate_settings(settings)
    photos = settings.photos.resolve()
    output = settings.output.resolve()
    snapshots = tuple((path, path.stat().st_size, path.stat().st_mtime_ns)
                      for path in settings.gpx_files)
    files = sorted((path for path in photos.rglob("*")
                    if path.is_file() and not path.is_symlink()
                    and not path.name.startswith(".shuttertrail-")
                    and ".shuttertail-lightroom" not in path.parts
                    and path.suffix.lower() in PHOTO_SUFFIXES), key=lambda p: str(p).casefold())
    if not files:
        raise ValueError("照片文件夹内没有支持的 JPEG 或 RAW 文件")
    if progress:
        progress(f"读取 {len(settings.gpx_files)} 条 GPX 和 {len(files)} 张照片的拍摄时间…")
    track = read_gpx_files(settings.gpx_files, settings.speed_limit_mps, settings.mixed_travel)
    if not track.point_count:
        raise ValueError("异常点过滤后没有可用的轨迹点")
    def file_signature(path):
        stat = path.stat()
        return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns

    signatures = {file: file_signature(file) for file in files}
    metadata = tool.read(files)
    entries: list[PhotoMatch] = []
    for file in files:
        relative = file.relative_to(photos)
        if file_signature(file) != signatures[file]:
            raise RuntimeError(f"读取拍摄时间期间照片已变化，请重新预览：{relative}")
        _, _, size, mtime_ns = signatures[file]
        row = metadata[file.resolve()]
        capture: datetime | None = None
        position: Position | None = None
        if file.suffix.lower() not in WRITE_SCOPES[settings.write_scope]:
            kind = "RAW" if file.suffix.lower() in RAW_SUFFIXES else "JPEG"
            status = f"未选择写入 {kind}"
        elif row.get("ReadError"):
            status = "无法读取照片：" + row["ReadError"]
        elif has_existing_gps(row):
            status = "已有 GPS 元数据，跳过以免覆盖"
        elif not settings.in_place and (output / relative).exists():
            status = "输出文件已存在，不覆盖"
        else:
            try:
                capture = parse_capture_time(row, settings.default_timezone,
                                             settings.camera_ahead_seconds)
                position, status = nearest_from_tracks(track, capture, settings.max_delta_seconds, settings.stationary_m)
            except ValueError as exc:
                status = str(exc)
        entries.append(PhotoMatch(file, relative, capture, position, status,
                                  size, mtime_ns, signatures[file][:2]))
    for path, size, mtime in snapshots:
        stat = path.stat()
        if (stat.st_size, stat.st_mtime_ns) != (size, mtime):
            raise RuntimeError(f"读取期间 GPX 已变化，请重新预览：{path.name}")
    return Preview(settings, track, tuple(entries), snapshots)


def process_preview(preview: Preview, tool: ExifTool,
                    progress: Callable[[int, int, PhotoMatch, str], None],
                    before_replace=None) -> tuple[int, int, int]:
    validate_settings(preview.settings)
    for path, size, mtime in preview.gpx_snapshots:
        stat = path.stat()
        if (stat.st_size, stat.st_mtime_ns) != (size, mtime):
            raise RuntimeError(f"GPX 自预览后已变化，请重新预览：{path.name}")
    planned = [entry for entry in preview.entries if entry.position is not None]
    if any(e.source.suffix.lower() not in WRITE_SCOPES[preview.settings.write_scope] for e in planned):
        raise ValueError("预览与写入范围不一致，请重新预览")
    largest = max((entry.size for entry in planned), default=0)
    required = (2 * largest + 1024 * 1024 if preview.settings.in_place
                else sum(entry.size for entry in planned) + largest)
    ancestor = (preview.settings.photos if preview.settings.in_place else preview.settings.output).resolve()
    while not ancestor.exists():
        ancestor = ancestor.parent
    if shutil.disk_usage(ancestor).free < required:
        raise RuntimeError(f"目标磁盘空间不足；预计至少需要 {required / (1024 ** 3):.2f} GiB")
    written = skipped = failed = 0
    total = len(preview.entries)
    for index, entry in enumerate(preview.entries, 1):
        if entry.position is None:
            skipped += 1
            progress(index, total, entry, "跳过：" + entry.status)
            continue
        destination = preview.settings.output.resolve() / entry.relative
        try:
            current = entry.source.stat()
            if (not entry.source.resolve().is_relative_to(preview.settings.photos.resolve())
                    or (entry.file_id and entry.file_id != (current.st_dev, current.st_ino))
                    or (current.st_size, current.st_mtime_ns) != (entry.size, entry.mtime_ns)):
                raise RuntimeError("源照片自预览后已变化")
            if preview.settings.in_place:
                def verify_capture(source, metadata):
                    capture = parse_capture_time(metadata, preview.settings.default_timezone,
                                                 preview.settings.camera_ahead_seconds)
                    if capture != entry.capture_utc:
                        raise RuntimeError("拍摄时间自预览后已变化，请重新预览")
                    if before_replace:
                        before_replace(source, metadata)

                write_gps_in_place(tool, entry.source, entry.position, verify_capture)
            else:
                copy_with_gps(tool, entry.source, destination, entry.position)
        except Exception as exc:
            failed += 1
            progress(index, total, entry, "失败：" + str(exc))
        else:
            written += 1
            progress(index, total, entry, "完成")
    return written, skipped, failed
