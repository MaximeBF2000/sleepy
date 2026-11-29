import unittest

from sleepy.timer import Countdown, format_remaining, parse_minutes


class CountdownTests(unittest.TestCase):
    def setUp(self):
        self.now = 1_000.0
        self.timer = Countdown(clock=lambda: self.now)

    def test_deadline_and_rounding(self):
        self.timer.start(2)
        self.now += 0.2
        self.assertEqual(self.timer.remaining, 120)
        self.now += 60
        self.assertEqual(self.timer.remaining, 60)

    def test_add_preserves_elapsed_time(self):
        self.timer.start(1)
        self.now += 30
        self.timer.add(5)
        self.assertEqual(self.timer.remaining, 330)

    def test_cancel_cannot_expire(self):
        self.timer.start(1)
        self.timer.cancel()
        self.now += 100
        self.assertFalse(self.timer.active)
        self.assertFalse(self.timer.take_expired())

    def test_expiration_is_consumed_once_including_after_wake(self):
        self.timer.start(1)
        self.now += 3_600
        self.assertTrue(self.timer.take_expired())
        self.assertFalse(self.timer.take_expired())

    def test_restart_replaces_deadline(self):
        self.timer.start(1)
        self.now += 10
        self.timer.start(2)
        self.assertEqual(self.timer.remaining, 120)

    def test_cannot_add_without_timer(self):
        with self.assertRaises(ValueError):
            self.timer.add(5)

    def test_input_bounds_and_non_integer_values(self):
        for value in ("", "abc", "1.5", "0", "-2", "1441"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_minutes(value)
        self.assertEqual(parse_minutes(" 30 "), 30)
        self.assertEqual(parse_minutes("1440"), 1440)

    def test_display_formats(self):
        for seconds, expected in ((0, "00:00"), (61, "01:01"), (3600, "1:00:00"), (-1, "00:00")):
            self.assertEqual(format_remaining(seconds), expected)


if __name__ == "__main__":
    unittest.main()
