"""Local photo-map metadata and track geometry. Never writes photo files."""
from datetime import datetime
from fractions import Fraction
import math
from pathlib import Path
from statistics import median
from track import distance_m
from route_motion import motion_edges


def number(value):
    try:
        result = float(Fraction(str(value)))
    except (ValueError, TypeError, ZeroDivisionError):
        return None
    return result if math.isfinite(result) else None


def coordinates(row):
    latitude, longitude = number(row.get("GPS:GPSLatitude")), number(row.get("GPS:GPSLongitude"))
    if latitude is None or longitude is None or abs(latitude) > 90 or abs(longitude) > 180:
        return None
    if str(row.get("GPS:GPSLatitudeRef", "")).upper() in {"S", "1"}:
        latitude = -abs(latitude)
    if str(row.get("GPS:GPSLongitudeRef", "")).upper() in {"W", "1"}:
        longitude = -abs(longitude)
    return [latitude, longitude]


def photo_information(rows, source, paths):
    row = rows[source]
    ordered = list(dict.fromkeys([source] + list(paths)))
    located = [(path, coordinates(rows[path])) for path in ordered if coordinates(rows[path]) is not None]
    gps_source, gps = located[0] if located else (source, None)
    gps_row = rows[gps_source]
    datum = str(gps_row.get("GPS:GPSMapDatum", "WGS-84"))
    reason = "" if gps else "照片未记录有效 GPS"
    if gps and datum.upper().replace("-", "").replace(" ", "") != "WGS84":
        reason = f"尚不支持照片坐标系 {datum}，未投放到地图"
    elif gps and abs(gps[0]) > 85.05112878:
        reason = "坐标超出当前底图的极地显示范围"
    altitude = number(gps_row.get("GPS:GPSAltitude"))
    if altitude is not None and str(gps_row.get("GPS:GPSAltitudeRef", "0")) in {"1", "Below Sea Level"}:
        altitude = -abs(altitude)
    capture = str(row.get("ExifIFD:DateTimeOriginal", ""))
    date = ""
    try:
        date = datetime.strptime(capture[:10], "%Y:%m:%d").date().isoformat()
    except ValueError:
        pass  # Missing/unparseable capture date remains explicitly unknown.
    subsecond = str(row.get("ExifIFD:SubSecTimeOriginal", ""))
    shown = (capture[:10].replace(":", "-") + capture[10:]) if date else capture
    if subsecond.isdigit() and shown:
        shown += "." + subsecond
    return dict(gps=gps, mappable=bool(gps and not reason), reason=reason, datum=datum,
                gps_file=Path(gps_source).name, altitude=altitude,
                gps_date=gps_row.get("GPS:GPSDateStamp"), gps_time=gps_row.get("GPS:GPSTimeStamp"),
                coordinate_conflict=any(any(abs(a-b) > .000001 for a, b in zip(gps, point)) for _, point in located[1:]),
                capture=shown, date=date, timezone=row.get("ExifIFD:OffsetTimeOriginal", ""),
                aperture=number(row.get("ExifIFD:FNumber")), exposure=number(row.get("ExifIFD:ExposureTime")),
                iso=number(row.get("ExifIFD:ISO")), focal_length=number(row.get("ExifIFD:FocalLength")),
                camera=str(row.get("IFD0:Model", "")), lens=str(row.get("ExifIFD:LensModel", "")),
                width=number(row.get("ExifIFD:ExifImageWidth", row.get("File:ImageWidth"))),
                height=number(row.get("ExifIFD:ExifImageHeight", row.get("File:ImageHeight"))))


def bird_category(group):
    presence = group.get("bird_presence")
    if presence in {"bird", "nonbird"}:
        return presence
    if group.get("labels") or any(t.get("manual") for t in group.get("targets", [])):
        return "bird"
    if group.get("targets"):
        return "candidate"
    return "unknown"


def matching_provenance(group):
    info = group.get("map_info", {})
    gps = info.get("gps")
    if not gps:
        return None
    saved = group.get("gps_matches", {}).get(info.get("gps_file", ""))
    if not saved or any(abs(a-b) > .000001 for a, b in zip(gps, saved["gps"])):
        return None
    # A newer GPS date/time means the old matching explanation no longer applies.
    if info.get("gps_date") != saved["gps_date"] or info.get("gps_time") != saved["gps_time"]:
        return None
    return saved


def _segment_gap_limits(points):
    """Recognize regular low-frequency logging without bridging pauses or short fragments."""
    intervals, previous = {}, {}
    for point in points:
        before = previous.get(point.segment)
        previous[point.segment] = point.time
        if before is not None:
            seconds = (point.time - before).total_seconds()
            if seconds > 0:
                intervals.setdefault(point.segment, []).append(seconds)
    limits = {}
    for segment, steps in intervals.items():
        cadence = median(steps)
        if 60 < cadence <= 300 and sum(.8*cadence <= s <= 1.2*cadence for s in steps) >= max(3, len(steps)*.6):
            limits[segment] = min(300, 1.5*cadence)
    return limits


def _display_legs(source, zone, limits):
    leg = []
    previous = None
    for point in sorted(source.display_points or source.track.points, key=lambda p:(p.segment,p.time)):
        day = point.time.astimezone(zone).date().isoformat()
        if previous:
            gap = (point.time-previous.time).total_seconds()
            limit = limits.get(point.segment,60)
            if (previous.segment != point.segment or day != previous_day or gap <= 0
                    or abs(point.longitude-previous.longitude)>180
                    or (point.record_index is not None and point.record_index != previous.record_index+1)
                    or (gap>limit and (gap>180 or distance_m(previous,point)>20))
                    or (not source.display_points and any(a < point.time and b > previous.time
                                                         for a,b in source.track.blocked_intervals))):
                yield previous_day, leg
                leg = []
        leg.append(point)
        previous, previous_day = point, day
    if leg:
        yield previous_day, leg


def track_geometry(collection, zone):
    """Draw the recorded route independently of the photo-matching speed filter."""
    layers = []
    for source in collection.sources:
        limits = _segment_gap_limits(source.display_points or source.track.points)
        days = {}
        for day, leg in _display_legs(source, zone, limits):
            row = days.setdefault(day,dict(segments=[],modes=[],points=0,length_m=None,start=leg[0].time,finish=leg[-1].time))
            row["start"] = min(row["start"],leg[0].time)
            row["finish"] = max(row["finish"],leg[-1].time)
            row["points"] += len(leg)
            coords = [[p.latitude,p.longitude,p.altitude if p.altitude is not None and math.isfinite(p.altitude) else None] for p in leg]
            segment = [coords[0]]
            row["segments"].append(segment)
            row["modes"].append("walk")
            for i,mode in enumerate(motion_edges(leg)):
                a,b = leg[i:i+2]
                if (b.time-a.time).total_seconds() > limits.get(b.segment,60):
                    segment = [coords[i+1]]
                    row["segments"].append(segment)
                    row["modes"].append("walk")
                    continue
                if len(segment)>1 and row["modes"][-1] != mode:
                    segment = [coords[i]]
                    row["segments"].append(segment)
                    row["modes"].append(mode)
                row["modes"][-1] = mode
                segment.append(coords[i+1])
                if mode != "suspect":
                    row["length_m"] = (row["length_m"] or 0) + distance_m(a,b)
        for day,row in days.items():
            start, finish = row["start"],row["finish"]
            first, last = source.begin.astimezone(zone), source.end.astimezone(zone)
            if first.date().isoformat() == day:
                start = first
                if source.recorded_start and source.recorded_start.astimezone(zone).date() == first.date():
                    start = source.recorded_start
            if last.date().isoformat() == day:
                finish = last
            recorded = first.date() == last.date() and source.recorded_length_m is not None
            layers.append(dict(id=str(source.path) + "|" + day, name=source.path.name, date=day,
                               start=start.astimezone(zone).strftime("%H:%M:%S"),
                               finish=finish.astimezone(zone).strftime("%H:%M:%S"),
                               length_m=source.recorded_length_m if recorded else row["length_m"],
                               length_recorded=recorded,
                               segments=row["segments"], modes=row["modes"], points=row["points"]))
    return layers
