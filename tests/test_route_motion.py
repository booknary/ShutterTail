from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from photo_map import track_geometry
from route_motion import motion_edges
from track import TrackPoint, read_gpx_files


def sequence(speeds):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    points = [TrackPoint(start, 0, 0, 12, 0)]
    for speed in speeds:
        p = points[-1]
        points.append(TrackPoint(p.time+timedelta(seconds=5), 0, p.longitude+5*speed/111195, 13, 0))
    return points


class RouteMotionTests(unittest.TestCase):
    def test_short_run_and_short_high_speed(self):
        speeds = [1]*10+[7]*4+[1]*8+[20]+[1]*5
        modes = motion_edges(sequence(speeds))
        self.assertEqual(modes[:22], ['walk']*22)
        self.assertEqual(modes[22],'fast')

    def test_bike_and_traffic_lights(self):
        speeds = [8]*12 + [1]*40 + [20]*8 + [0]*12 + [2]*8 + [20]*10 + [1]*8
        modes = motion_edges(sequence(speeds))
        self.assertEqual(modes[:12], ['cycle']*12)
        self.assertEqual(modes[12:52], ['walk']*40)
        self.assertEqual(modes[52:-8], ['drive']*38)
        self.assertEqual(modes[-8:], ['walk']*8)

    def test_long_stop_and_outlier(self):
        modes=motion_edges(sequence([20]*6+[1]*40+[20]*6+[60]+[1]*10))
        self.assertEqual(modes[6:46], ['walk']*40)
        self.assertEqual(modes[52], 'suspect')

    def test_display_is_independent_of_matching_speed(self):
        points=sequence([1]*4+[25]*10+[1]*4)
        with TemporaryDirectory() as folder:
            path=Path(folder)/'walk-taxi.gpx'
            path.write_text('<gpx><trk><trkseg>'+''.join(
                f'<trkpt lat="0" lon="{p.longitude}"><ele>{p.altitude}</ele><time>{p.time.isoformat()}</time></trkpt>'
                for p in points)+'</trkseg></trk></gpx>')
            walking=read_gpx_files((path,),5)
            self.assertLess(walking.point_count,len(points))
            shown=track_geometry(walking,timezone.utc)
            self.assertEqual(shown,track_geometry(read_gpx_files((path,),50),timezone.utc))
            self.assertEqual(shown[0]['points'],len(points))
            self.assertEqual(shown[0]['modes'],['walk','drive','walk'])
            self.assertEqual(shown[0]['segments'][0][-1],shown[0]['segments'][1][0])
            self.assertEqual(shown[0]['segments'][0][0][2],12)
