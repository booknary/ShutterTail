from datetime import datetime, timezone
import unittest

from photo_workflow import parse_capture_time


UTC = timezone.utc


class CityTimezoneTests(unittest.TestCase):
    def test_beijing_default_matches_fixed_offset(self):
        row = {"ExifIFD:DateTimeOriginal": "2026:09:13 06:37:35"}
        self.assertEqual(parse_capture_time(row, "Asia/Shanghai", 0),
                         parse_capture_time(row, "+08:00", 0))

    def test_new_york_uses_capture_date_for_summer_and_winter(self):
        for month, utc_hour in ((1, 17), (7, 16)):
            with self.subTest(month=month):
                row = {"ExifIFD:DateTimeOriginal": f"2026:{month:02d}:15 12:00:00"}
                self.assertEqual(parse_capture_time(row, "America/New_York", 0),
                                 datetime(2026, month, 15, utc_hour, tzinfo=UTC))

    def test_southern_hemisphere_summer_is_in_january(self):
        for month, utc_hour in ((1, 1), (7, 2)):
            with self.subTest(month=month):
                row = {"ExifIFD:DateTimeOriginal": f"2026:{month:02d}:15 12:00:00"}
                self.assertEqual(parse_capture_time(row, "Australia/Sydney", 0),
                                 datetime(2026, month, 15, utc_hour, tzinfo=UTC))

    def test_half_hour_and_quarter_hour_offsets(self):
        row = {"ExifIFD:DateTimeOriginal": "2026:09:13 12:00:00"}
        for city, minute in (("Asia/Kolkata", 30), ("Asia/Kathmandu", 15)):
            with self.subTest(city=city):
                self.assertEqual(parse_capture_time(row, city, 0),
                                 datetime(2026, 9, 13, 6, minute, tzinfo=UTC))

    def test_nonexistent_spring_time_is_rejected(self):
        row = {"ExifIFD:DateTimeOriginal": "2026:03:08 02:30:00"}
        with self.assertRaisesRegex(ValueError, "夏令时跳过"):
            parse_capture_time(row, "America/New_York", 0)

    def test_ambiguous_autumn_time_is_rejected(self):
        row = {"ExifIFD:DateTimeOriginal": "2026:11:01 01:30:00"}
        with self.assertRaisesRegex(ValueError, "回拨重复"):
            parse_capture_time(row, "America/New_York", 0)

    def test_exif_offset_resolves_ambiguous_time_and_overrides_city(self):
        row = {"ExifIFD:DateTimeOriginal": "2026:11:01 01:30:00"}
        for offset, hour in (("-04:00", 5), ("-05:00", 6)):
            with self.subTest(offset=offset):
                row["ExifIFD:OffsetTimeOriginal"] = offset
                self.assertEqual(parse_capture_time(row, "America/New_York", 0),
                                 datetime(2026, 11, 1, hour, 30, tzinfo=UTC))
                self.assertEqual(parse_capture_time(row, "Asia/Shanghai", 0),
                                 datetime(2026, 11, 1, hour, 30, tzinfo=UTC))

    def test_camera_offset_uses_elapsed_seconds_across_dst_transition(self):
        row = {"ExifIFD:DateTimeOriginal": "2026:03:08 03:00:01"}
        self.assertEqual(parse_capture_time(row, "America/New_York", 2),
                         datetime(2026, 3, 8, 6, 59, 59, tzinfo=UTC))


if __name__ == "__main__":
    unittest.main()
