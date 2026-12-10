import io
import unittest

from scripts.analyze_priority_inversion import parse_log


def make_complete_log():
    lines = [
        "META,platform,Wokwi ESP32 DevKit v1",
        "META,arduino_esp32,3.3.12",
        "META,esp_idf,5.5.5",
        "DATA,mode,repeat,low_lock_us,low_unlock_us,medium_start_us,"
        "medium_finish_us,high_attempt_us,high_acquired_us,high_wait_us,low_hold_us",
    ]
    order = [
        ("mutex", 0),
        ("binary", 0),
        ("binary", 1),
        ("mutex", 1),
        ("mutex", 2),
        ("binary", 2),
        ("binary", 3),
        ("mutex", 3),
    ]
    for index, (mode, repeat) in enumerate(order):
        low_lock = index * 1000
        low_unlock = low_lock + (200 if mode == "binary" else 50)
        high_attempt = low_lock + 20
        high_acquired = low_unlock + 5
        medium_start = low_lock + 5
        medium_finish = medium_start + 100
        high_wait = high_acquired - high_attempt
        low_hold = low_unlock - low_lock
        medium_wall = medium_finish - medium_start
        lines.extend(
            [
                "DATA,{},{},{},{},{},{},{},{},{},{}".format(
                    mode,
                    repeat,
                    low_lock,
                    low_unlock,
                    medium_start,
                    medium_finish,
                    high_attempt,
                    high_acquired,
                    high_wait,
                    low_hold,
                ),
                "SUMMARY,{},{},high_wait_us,{},low_hold_us,{},medium_wall_us,{}".format(
                    mode, repeat, high_wait, low_hold, medium_wall
                ),
            ]
        )
    lines.append("END,complete")
    return "\n".join(lines)


class AnalyzePriorityInversionTests(unittest.TestCase):
    def test_parses_all_ordered_scenarios_and_versions(self):
        capture = parse_log(io.StringIO(make_complete_log()))

        self.assertEqual(len(capture.samples), 8)
        self.assertEqual(capture.arduino_esp32, "3.3.12")
        self.assertEqual(capture.samples[1].high_wait_us, 185)

    def test_rejects_truncated_capture(self):
        log = make_complete_log().replace("END,complete", "")
        with self.assertRaisesRegex(ValueError, "END,complete"):
            parse_log(io.StringIO(log))

    def test_rejects_timestamp_summary_mismatch(self):
        log = make_complete_log().replace(
            "SUMMARY,mutex,0,high_wait_us,35",
            "SUMMARY,mutex,0,high_wait_us,36",
        )
        with self.assertRaisesRegex(ValueError, "SUMMARY values disagree"):
            parse_log(io.StringIO(log))

    def test_rejects_missing_repetition(self):
        log = make_complete_log().replace(
            "DATA,binary,3,6000,6200,6005,6105,6020,6205,185,200\n"
            "SUMMARY,binary,3,high_wait_us,185,low_hold_us,200,medium_wall_us,100\n",
            "",
        )
        with self.assertRaisesRegex(ValueError, "all eight repetitions"):
            parse_log(io.StringIO(log))


if __name__ == "__main__":
    unittest.main()
