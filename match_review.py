"""Explain match boundaries without inventing spatial accuracy estimates."""
from bisect import bisect_left


def review_boundary(collection, position):
    source = next((s for s in collection.sources if str(s.path) == position.source), None)
    if not source:
        return []
    points = source.track.points
    if not points:
        return []
    index = min(bisect_left([p.time for p in points], position.time), len(points)-1)
    for i in range(max(0, index-1), min(len(points), index+2)):
        if abs((points[i].time-position.time).total_seconds()) > 60:
            continue
        if i in {0, len(points)-1}:
            return ["靠近轨迹起点或终点，请核对"]
        if (points[i].segment != points[i-1].segment or points[i+1].segment != points[i].segment
                or (points[i].time-points[i-1].time).total_seconds() > 60
                or (points[i+1].time-points[i].time).total_seconds() > 60):
            return ["靠近轨迹分段或记录间隔，请核对"]
    if any(min(abs((position.time-a).total_seconds()), abs((position.time-b).total_seconds())) < 60
           for a, b in source.track.blocked_intervals):
        return ["靠近已排除的异常区间，请核对"]
    return []
