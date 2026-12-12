"""Infer map colours from sustained speed evidence within one continuous GPX leg."""
from matching_options import SPEED_PRESETS
from track import distance_m


def _confirmed_runs(seconds, speeds, threshold, minimum, wait):
    """Allow brief dips while gathering evidence, then bridge confirmed bouts."""
    spans = []
    start = last = None
    evidence = count = 0
    for i in range(len(speeds) + 1):
        if last is not None and (i == len(speeds) or seconds[i]-seconds[last+1] > 12):
            if count >= 3 and evidence >= minimum:
                if spans and seconds[start]-seconds[spans[-1][1]] <= wait:
                    spans[-1] = (spans[-1][0], last+1)
                else:
                    spans.append((start, last+1))
            start = last = None
            evidence = count = 0
        if i < len(speeds) and speeds[i] > threshold:
            if start is None:
                start = i
            last = i
            count += 1
            evidence += seconds[i+1]-seconds[i]
    return spans


def motion_edges(points):
    if len(points) < 2:
        return []
    walk, cycle, drive = (SPEED_PRESETS[k] for k in ("步行","骑行","驾车"))
    seconds = [(p.time-points[0].time).total_seconds() for p in points]
    lengths = [distance_m(a,b) for a,b in zip(points,points[1:])]
    speeds = [d / (b-a) for d,a,b in zip(lengths,seconds,seconds[1:])]
    bad = {i for i,s in enumerate(speeds) if s > drive}
    for i in range(1,len(speeds)):
        if (min(speeds[i-1:i+1]) > cycle and seconds[i+1]-seconds[i-1] <= 30
                and distance_m(points[i-1],points[i+1]) < .15*(lengths[i-1]+lengths[i])):
            bad.update((i-1,i))
    modes = ["fast" if s > cycle else "walk" for s in speeds]
    begin = 0
    for end in [*sorted(bad),len(speeds)]:
        ticks, values = seconds[begin:end+1], speeds[begin:end]
        for threshold, minimum, wait, mode in [(walk,45,75,"cycle"),(cycle,20,180,"drive")]:
            for a,b in _confirmed_runs(ticks,values,threshold,minimum,wait):
                if mode == "drive":
                    left,right = a,b
                    while a and ticks[left]-ticks[a-1] <= 25 and values[a-1] > walk:
                        a -= 1
                    while b < len(values) and ticks[b+1]-ticks[right] <= 25 and values[b] > walk:
                        b += 1
                modes[begin+a:begin+b] = [mode]*(b-a)
        if end < len(speeds):
            modes[end] = "suspect"
        begin = end+1
    return modes
