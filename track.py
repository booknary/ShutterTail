"""Read timed GPX track points and match them to camera capture times."""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from math import isfinite, asin, cos, radians, sin, sqrt
from pathlib import Path
import re
import xml.etree.ElementTree as ET


UTC = timezone.utc
BAD_MIDNIGHT = re.compile(r"^(\d{4}-\d{2}-\d{2})T24:(\d{2}:\d{2}(?:\.\d+)?)(Z|[+-]\d{2}:\d{2})$")


@dataclass(frozen=True)
class TrackPoint:
    time: datetime
    latitude: float
    longitude: float
    altitude: float | None
    segment: int
    record_index: int | None = field(default=None, compare=False, repr=False)


@dataclass(frozen=True)
class Position:
    time: datetime
    latitude: float
    longitude: float
    altitude: float | None
    delta_seconds: float
    midpoint: bool = False
    source: str = ""
    stationary_distance_m: float | None = None


@dataclass(frozen=True)
class TrackSummary:
    original_count: int
    duplicate_count: int
    ambiguous_count: int
    midnight_fixed_count: int
    spike_count: int
    suspect_count: int
    missing_time_count: int


@dataclass(frozen=True)
class CleanTrack:
    points: tuple[TrackPoint, ...]
    blocked_intervals: tuple[tuple[datetime, datetime], ...]
    summary: TrackSummary


@dataclass(frozen=True)
class TrackSource:
    path: Path
    track: CleanTrack
    begin: datetime
    end: datetime
    recorded_length_m: float | None = None
    recorded_start: datetime | None = None
    display_points: tuple[TrackPoint, ...] = ()


@dataclass(frozen=True)
class TrackCollection:
    sources: tuple[TrackSource, ...]
    summary: TrackSummary

    @property
    def point_count(self) -> int:
        return sum(len(source.track.points) for source in self.sources)


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child_text(node: ET.Element, name: str) -> str | None:
    for child in node:
        if _local_name(child.tag) == name:
            return (child.text or "").strip() or None
    return None


def _parse_gpx_time(raw: str, previous: datetime | None, rollover_date: str | None) -> tuple[datetime, str | None, bool]:
    text = raw.strip()
    match = BAD_MIDNIGHT.fullmatch(text)
    corrected = False
    if match:
        date, clock, zone = match.groups()
        if rollover_date is None:
            if previous is None or previous.hour != 23 or date != (previous.date() + timedelta(days=1)).isoformat():
                raise ValueError(f"无法确认 GPX 的 24 点时间：{text}")
            candidate = datetime.fromisoformat(f"{date}T00:{clock}{'+00:00' if zone == 'Z' else zone}").astimezone(UTC)
            if not 0 < (candidate - previous).total_seconds() <= 300:
                raise ValueError(f"GPX 零点衔接不连续：{text}")
            rollover_date = date
        elif date != rollover_date:
            raise ValueError(f"GPX 的 24 点日期不连续：{text}")
        text = f"{date}T00:{clock}{zone}"
        corrected = True
    try:
        result = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"无效的 GPX 轨迹点时间：{raw}") from exc
    if result.tzinfo is None:
        raise ValueError(f"GPX 轨迹点时间缺少时区：{raw}")
    result = result.astimezone(UTC)
    if previous is not None and result < previous:
        raise ValueError(f"GPX 轨迹点时间倒退：{raw}")
    return result, rollover_date, corrected


def _gpx_root(path: Path) -> ET.Element:
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as exc:
        raise ValueError(f"无法读取 GPX：{path}：{exc}") from exc
    if _local_name(root.tag) != "gpx":
        raise ValueError("所选文件不是 GPX")
    return root


def read_gpx(path: Path) -> tuple[list[TrackPoint], TrackSummary]:
    return _track_points(_gpx_root(path))


def _track_points(root: ET.Element) -> tuple[list[TrackPoint], TrackSummary]:
    points: list[TrackPoint] = []
    originals = midnight_fixed = missing_time = 0
    sequence = 0
    segment_number = 0
    for track in root:
        if _local_name(track.tag) != "trk":
            continue
        for segment in track:
            if _local_name(segment.tag) != "trkseg":
                continue
            previous: datetime | None = None
            rollover_date: str | None = None
            for node in segment:
                if _local_name(node.tag) != "trkpt":
                    continue
                originals += 1
                raw_time = _child_text(node, "time")
                if not raw_time:
                    missing_time += 1
                    sequence += 1
                    continue
                time, rollover_date, fixed = _parse_gpx_time(raw_time, previous, rollover_date)
                if time != previous:
                    sequence += 1
                previous = time
                midnight_fixed += int(fixed)
                try:
                    latitude = float(node.attrib["lat"])
                    longitude = float(node.attrib["lon"])
                    raw_altitude = _child_text(node, "ele")
                    altitude = float(raw_altitude) if raw_altitude else None
                except (KeyError, ValueError) as exc:
                    raise ValueError(f"轨迹点坐标或海拔无效：{raw_time}") from exc
                if altitude is not None and not isfinite(altitude):
                    raise ValueError(f"轨迹点海拔无效：{raw_time}")
                if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
                    raise ValueError(f"轨迹点坐标超出范围：{raw_time}")
                points.append(TrackPoint(time, latitude, longitude, altitude, segment_number, sequence))
            segment_number += 1
    if not points:
        raise ValueError("GPX 没有带有效时间的 <trkpt> 轨迹点。请导出实走轨迹并保留逐点时间，不能只导出路线或标记点")

    # Repeated identical fixes are harmless. Different positions with the same
    # timestamp are ambiguous and are excluded from matching.
    by_time: dict[datetime, list[TrackPoint]] = {}
    for point in points:
        by_time.setdefault(point.time, []).append(point)
    unique: list[TrackPoint] = []
    duplicate_count = ambiguous_count = 0
    for group in by_time.values():
        first = group[0]
        if all((p.latitude, p.longitude) == (first.latitude, first.longitude) for p in group):
            elevations = {p.altitude for p in group if p.altitude is not None}
            unique.append(replace(first, altitude=elevations.pop() if len(elevations) == 1 else None))
            duplicate_count += len(group) - 1
        else:
            ambiguous_count += len(group)
    unique.sort(key=lambda p: p.time)
    summary = TrackSummary(originals, duplicate_count, ambiguous_count, midnight_fixed, 0, 0, missing_time)
    return unique, summary


def distance_m(a: TrackPoint, b: TrackPoint) -> float:
    lat_a, lat_b = radians(a.latitude), radians(b.latitude)
    delta_lat = lat_b - lat_a
    delta_lon = radians(b.longitude - a.longitude)
    h = sin(delta_lat / 2) ** 2 + cos(lat_a) * cos(lat_b) * sin(delta_lon / 2) ** 2
    return 2 * 6371000 * asin(min(1.0, sqrt(h)))


def _speed(a: TrackPoint, b: TrackPoint) -> float:
    seconds = (b.time - a.time).total_seconds()
    return distance_m(a, b) / seconds if seconds > 0 else float("inf")


def _vehicle_edges(points, walking_limit):
    """Three successive fast fixes with forward progress distinguish travel from a jump."""
    accepted = set()
    run = []
    for i, (a, b) in enumerate(zip(points, points[1:])):
        seconds = (b.time - a.time).total_seconds()
        distance = distance_m(a, b)
        if not (0 < seconds <= 30 and walking_limit * seconds < distance <= 50 * seconds):
            run.clear()
            continue
        run.append(distance)
        if len(run) >= 3 and distance_m(points[i-2], b) >= .65 * sum(run[-3:]):
            accepted.update((i-2, i-1, i))
    return accepted


def clean_track(points: list[TrackPoint], summary: TrackSummary, speed_limit: float, mixed_travel=False) -> CleanTrack:
    if speed_limit <= 0:
        raise ValueError("异常速度阈值必须大于 0")
    segments: dict[int, list[TrackPoint]] = {}
    for point in points:
        segments.setdefault(point.segment, []).append(point)
    retained: list[TrackPoint] = []
    blocked: list[tuple[datetime, datetime]] = []
    spike_count = suspect_count = 0
    for segment in segments.values():
        segment.sort(key=lambda p: p.time)
        # Remove one-point excursions only when the points on either side
        # connect at a plausible walking speed.
        changed = True
        while changed and len(segment) >= 3:
            changed = False
            for i in range(1, len(segment) - 1):
                left, middle, right = segment[i - 1:i + 2]
                if (_speed(left, middle) > speed_limit
                        and _speed(middle, right) > speed_limit
                        and _speed(left, right) <= speed_limit):
                    del segment[i]
                    spike_count += 1
                    changed = True
                    break
        suspect: set[int] = set()
        vehicle = _vehicle_edges(segment, speed_limit) if mixed_travel else set()
        for i in range(len(segment) - 1):
            if i not in vehicle and _speed(segment[i], segment[i + 1]) > speed_limit:
                suspect.update((i, i + 1))
                blocked.append((segment[i].time, segment[i + 1].time))
        suspect_count += len(suspect)
        retained.extend(p for i, p in enumerate(segment) if i not in suspect)
    retained.sort(key=lambda p: p.time)
    final = TrackSummary(summary.original_count, summary.duplicate_count,
                         summary.ambiguous_count, summary.midnight_fixed_count,
                         spike_count, suspect_count, summary.missing_time_count)
    return CleanTrack(tuple(retained), tuple(blocked), final)


def _stationary_pair(track, index, capture, radius):
    if radius <= 0 or not 0 < index < len(track.points):
        return None
    a, b = track.points[index-1:index+1]
    if not (a.time < capture < b.time) or a.segment != b.segment:
        return None
    if a.record_index is not None and b.record_index != a.record_index+1:
        return None
    if any(start < b.time and end > a.time for start, end in track.blocked_intervals):
        return None
    distance = distance_m(a, b)
    if distance > radius:
        return None
    nearest = min((a, b), key=lambda p: abs(p.time-capture))
    return nearest, distance


def _longitude_midpoint(a, b):
    midpoint = (a + b) / 2
    if abs(a - b) > 180:
        midpoint += -180 if midpoint > 0 else 180
    return midpoint


def _stopped_result(pair, capture, source=""):
    point, distance = pair
    return Position(point.time, point.latitude, point.longitude, point.altitude,
                    abs((point.time-capture).total_seconds()), source=source,
                    stationary_distance_m=distance), f"停留匹配 · 两端相距 {distance:.1f} 米"


def nearest_position(track: CleanTrack, capture_utc: datetime, max_delta_seconds: float, stationary_m=0) -> tuple[Position | None, str]:
    if capture_utc.tzinfo is None:
        raise ValueError("照片时间必须包含时区")
    if max_delta_seconds <= 0:
        raise ValueError("最大匹配时间差必须大于 0")
    capture_utc = capture_utc.astimezone(UTC)
    if any(begin <= capture_utc <= end for begin, end in track.blocked_intervals):
        return None, "拍摄时间处于异常位移区间"
    points = track.points
    if not points:
        return None, "过滤后没有正常轨迹点"
    times = [p.time for p in points]
    index = bisect_left(times, capture_utc)
    candidates = points[max(0, index - 1):min(len(points), index + 1)]
    minimum = min(abs((p.time - capture_utc).total_seconds()) for p in candidates)
    if minimum > max_delta_seconds:
        if pair := _stationary_pair(track, index, capture_utc, stationary_m):
            return _stopped_result(pair, capture_utc)
        return None, f"最近轨迹点相差 {minimum:.1f} 秒，超过上限"
    winners = [p for p in candidates if abs((p.time - capture_utc).total_seconds()) == minimum]
    if len(winners) == 2:
        a, b = winners
        if a.segment != b.segment:
            return None, "等距轨迹点属于不同轨迹段"
        return Position(a.time + (b.time - a.time) / 2,
                        (a.latitude + b.latitude) / 2,
                        _longitude_midpoint(a.longitude, b.longitude),
                        None if None in (a.altitude, b.altitude) else (a.altitude + b.altitude) / 2,
                        minimum, True), "两点中点"
    point = winners[0]
    return Position(point.time, point.latitude, point.longitude,
                    point.altitude, minimum), "匹配成功"


def _recording_details(root, first, last):
    tracks = [node for node in root if _local_name(node.tag) == "trk"]
    if len(tracks) != 1 or root.get("creator") != "GPS工具箱":
        return None, None
    description = _child_text(tracks[0], "desc") or ""
    match = re.search(r"长度\s*[:：]\s*(\d{1,12}(?:\.\d+)?)\s*m\b", description)
    length = float(match[1]) if match else None
    stamp = r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)"
    times = re.search(r"开始时间\s*[:：]\s*" + stamp + r"\s*[,，]\s*结束时间\s*[:：]\s*" + stamp, description)
    if times:
        try:
            begin, end = (datetime.fromisoformat(t) for t in times.groups())
        except ValueError:
            return length, None
        # This exporter writes local clocks without an offset. Anchor only when its
        # end clock agrees with the final UTC fix under a plausible timezone.
        offset = (end - last.replace(tzinfo=None)).total_seconds()
        candidate = last - (end - begin)
        if -12*3600 <= offset <= 14*3600 and offset % 900 == 0 and candidate <= first:
            return length, candidate
    return length, None


def read_gpx_files(paths: tuple[Path, ...], speed_limit: float, mixed_travel=False) -> TrackCollection:
    sources: list[TrackSource] = []
    for path in paths:
        try:
            root = _gpx_root(path)
            points, summary = _track_points(root)
            track = clean_track(points, summary, speed_limit, mixed_travel)
        except ValueError as exc:
            raise ValueError(f"{path.name}：{exc}") from exc
        if not points:
            raise ValueError(f"{path.name}：所有带时间的轨迹点均存在坐标冲突")
        first, last = points[0].time, points[-1].time
        length, recorded_start = _recording_details(root, first, last)
        sources.append(TrackSource(path.resolve(), track, first, last, length, recorded_start, tuple(points)))
    totals = [sum(getattr(source.track.summary, field) for source in sources)
              for field in TrackSummary.__dataclass_fields__]
    return TrackCollection(tuple(sources), TrackSummary(*totals))


def nearest_from_tracks(collection: TrackCollection, capture_utc: datetime,
                        max_delta_seconds: float, stationary_m=0) -> tuple[Position | None, str]:
    if capture_utc.tzinfo is None:
        raise ValueError("照片时间必须包含时区")
    if max_delta_seconds <= 0:
        raise ValueError("最大匹配时间差必须大于 0")
    capture_utc = capture_utc.astimezone(UTC)
    candidates: list[tuple[Path, TrackPoint]] = []
    blocked = False
    brackets = []
    for source in collection.sources:
        track = source.track
        if any(begin <= capture_utc <= end for begin, end in track.blocked_intervals):
            blocked = True
            continue
        index = bisect_left([point.time for point in track.points], capture_utc)
        if stationary_m > 0 and source.begin <= capture_utc <= source.end:
            brackets.append((source, index))
        candidates.extend((source.path, point) for point in
                          track.points[max(0, index - 1):index + 1])
    if not candidates:
        return None, "拍摄时间处于异常位移区间" if blocked else "过滤后没有正常轨迹点"
    minimum = min(abs((point.time - capture_utc).total_seconds()) for _, point in candidates)
    if minimum > max_delta_seconds:
        if brackets and not blocked:
            stops = []
            for source, index in brackets:
                pair = _stationary_pair(source.track, index, capture_utc, stationary_m)
                if not pair:
                    break
                stops.append((source.path, pair))
            else:
                path, pair = min(stops, key=lambda entry: abs(entry[1][0].time-capture_utc))
                point = pair[0]
                if any(distance_m(point, other) > stationary_m or (point.time == other.time and
                       (point.latitude, point.longitude) != (other.latitude, other.longitude))
                       for _, (other, _) in stops):
                    return None, "重叠轨迹的停留位置不一致，请核对"
                return _stopped_result(pair, capture_utc, str(path))
        return None, f"最近轨迹点相差 {minimum:.1f} 秒，超过上限"
    winners = [(path, point) for path, point in candidates
               if abs((point.time - capture_utc).total_seconds()) == minimum]
    observations = winners
    # Identical fixes in overlapping exports describe the same observation.
    unique: dict[tuple, tuple[Path, TrackPoint]] = {}
    for path, point in winners:
        key = (point.time, point.latitude, point.longitude)
        unique.setdefault(key, []).append((path, point))
    winners = []
    for fixes in unique.values():
        heights = {point.altitude for _, point in fixes if point.altitude is not None}
        if len(heights) == 1:
            winners.append(next(f for f in fixes if f[1].altitude is not None))
        else:
            path, point = fixes[0]
            winners.append((path, replace(point, altitude=None)))
    if len({point.time for _, point in winners}) < len(winners):
        return None, "重叠轨迹在同一时间记录了不同坐标，请检查轨迹"
    if len(winners) == 2:
        connected = None
        for source in collection.sources:
            endpoints = [point for path, point in observations if path == source.path]
            if len(endpoints) == 2 and endpoints[0].segment == endpoints[1].segment:
                connected = source.path, sorted(endpoints, key=lambda point: point.time)
                break
        if connected is None:
            return None, "等距点来自不同轨迹文件或轨迹段，无法确定中点"
        path_a, (a, b) = connected
        return Position(a.time + (b.time - a.time) / 2,
                        (a.latitude + b.latitude) / 2,
                        _longitude_midpoint(a.longitude, b.longitude),
                        None if None in (a.altitude, b.altitude) else (a.altitude + b.altitude) / 2,
                        minimum, True, str(path_a)), "两点中点"
    path, point = winners[0]
    return Position(point.time, point.latitude, point.longitude,
                    point.altitude, minimum, source=str(path)), "匹配成功"
