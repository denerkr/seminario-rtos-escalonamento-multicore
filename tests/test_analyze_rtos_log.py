import io
import unittest

from scripts.analyze_rtos_log import parse_log, summarize


def make_complete_log():
    lines = [
        "META,platform,Wokwi ESP32 DevKit v1",
        "DATA,placement,repeat,task,sequence,period_ticks,release_tick,"
        "start_tick,finish_tick,start_us,finish_us,core",
    ]
    periods = {"control": 20, "sensor": 25, "comms": 40}
    for placement in ("unpinned", "pinned"):
        for repeat in range(2):
            for task_index, (task, period) in enumerate(periods.items()):
                for sequence in range(12):
                    release_tick = sequence * period
                    start_tick = release_tick
                    finish_tick = start_tick + 1
                    start_us = start_tick * 1000
                    finish_us = start_us + 300
                    core = task_index % 2 if placement == "pinned" else sequence % 2
                    lines.append(
                        "DATA,{},{},{},{},{},{},{},{},{},{},{}".format(
                            placement,
                            repeat,
                            task,
                            sequence,
                            period,
                            release_tick,
                            start_tick,
                            finish_tick,
                            start_us,
                            finish_us,
                            core,
                        )
                    )
    lines.append("END,complete")
    return "\n".join(lines)


class AnalyzeRtosLogTests(unittest.TestCase):
    def test_summarizes_complete_log_and_preserves_placement(self):
        samples = parse_log(io.StringIO(make_complete_log()))
        summaries = summarize(samples)

        self.assertEqual(len(samples), 144)
        self.assertEqual(len(summaries), 6)
        pinned_control = next(
            row
            for row in summaries
            if row["placement"] == "pinned" and row["task"] == "control"
        )
        self.assertEqual(pinned_control["deadline_misses"], 0)
        self.assertEqual(pinned_control["cores_observed"], "0")
        self.assertEqual(pinned_control["p95_elapsed_us"], 300)
        self.assertEqual(pinned_control["max_elapsed_us"], 300)
        self.assertNotIn("p95_execution_us", pinned_control)

    def test_rejects_truncated_run(self):
        log = make_complete_log().replace("END,complete", "")
        with self.assertRaisesRegex(ValueError, "END,complete"):
            parse_log(io.StringIO(log))

    def test_rejects_missing_samples(self):
        log = make_complete_log().replace(
            "DATA,unpinned,0,control,0,20,0,0,1,0,300,0\n", ""
        )
        samples = parse_log(io.StringIO(log))
        with self.assertRaisesRegex(ValueError, "incomplete or duplicate"):
            summarize(samples)


if __name__ == "__main__":
    unittest.main()
