"""Offline checks of index gating and process-tree measurement calculations."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from uuid import uuid4

from . import measure_resources as metrics


class ResourceMeasurement(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "Requires Windows named mutexes")
    def test_another_process_cannot_sample_until_cleanup(self):
        name = rf"Local\LiangSamplerTest-{uuid4()}"
        command = [sys.executable, "-c", "from scripts.measure_resources import sampler_mutex\n"
                   f"with sampler_mutex({name!r}): pass"]
        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            with metrics.sampler_mutex(name):
                child = subprocess.run(command, capture_output=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
                self.assertNotEqual(child.returncode, 0)
                self.assertIn(b"already running", child.stderr)
                raise RuntimeError("interrupted")
        subprocess.run(command, check=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)

    def soak_report(self):
        rows = [dict(webview=2, time=step * 5, cpu_seconds=step) for step in range(1441)]
        return dict(metrics.analyze_samples(rows, 8, 7200, 5, 600), exe_sha256="current", settle_seconds=60,
                    close={"main_ms": 50, "observed_tree_ms": 310}, temporary_directory_removed=True)

    def test_soak_requires_matching_build_schedule_shutdown_and_cleanup(self):
        report = self.soak_report()
        metrics.validate_soak_report(report, "current", 7200, 5, 600)
        for field, value in (("exe_sha256", "old"), ("sample_count", 1440), ("sample_interval_seconds", 10),
                             ("settle_seconds", 2), ("window_summaries", report["window_summaries"][:-1]),
                             ("largest_sampling_gap_seconds", 15.1), ("gaps_over_3x_interval", 1),
                             ("temporary_directory_removed", False), ("close", {}), ("idle", None),
                             ("idle", "invalid")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                metrics.validate_soak_report({**report, field: value}, "current", 7200, 5, 600)

    def test_rounding_at_window_boundaries_does_not_hide_sampling_interruptions(self):
        rows = [dict(webview=2, time=step * 5 + step * 0.000004, cpu_seconds=step) for step in range(1441)]
        report = {**self.soak_report(), **metrics.analyze_samples(rows, 8, 7200, 5, 600)}
        windows = report["window_summaries"]
        self.assertNotEqual(windows[1]["starts_after_seconds"] + windows[1]["seconds"],
                            windows[2]["starts_after_seconds"])
        metrics.validate_soak_report(report, "current", 7200, 5, 600)
        rows[-1]["time"] = rows[-2]["time"] + 15.0001
        report.update(metrics.analyze_samples(rows, 8, 7200, 5, 600))
        self.assertEqual(report["largest_sampling_gap_seconds"], 15.0)
        with self.assertRaisesRegex(ValueError, "Interrupted"):
            metrics.validate_soak_report(report, "current", 7200, 5, 600)

    def test_soak_requires_contiguous_windows_not_just_the_right_count(self):
        for field, value in (("starts_after_seconds", 0), ("seconds", 599), ("intervals", 118),
                             ("seconds", float("nan")), ("webview", {"first": 0, "last": 6})):
            report = self.soak_report()
            report["window_summaries"][5][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                metrics.validate_soak_report(report, "current", 7200, 5, 600)

    def test_index_must_include_every_completed_replay(self):
        with tempfile.TemporaryDirectory() as directory:
            index = Path(directory) / "index.json"
            self.assertFalse(metrics.index_complete(index, 2))
            index.write_text("{", encoding="utf-8")
            self.assertFalse(metrics.index_complete(index, 2))
            ready = {"events_checked": True, "error": "synthetic"}
            for cache in [{}, [ready, ready], {"a": ready}, {"a": ready, "b": None},
                          {"a": ready, "b": {"events_checked": False}}]:
                index.write_text(json.dumps(cache), encoding="utf-8")
                self.assertFalse(metrics.index_complete(index, 2))
            index.write_text(json.dumps({"a": ready, "b": ready}), encoding="utf-8")
            self.assertTrue(metrics.index_complete(index, 2))

    def test_normalizes_cpu_using_actual_interval_and_preserves_peak(self):
        rows = [dict(webview=3, time=4, cpu_seconds=5.0, private_resident=140),
                dict(webview=4, time=5, cpu_seconds=5.5, private_resident=170),
                dict(webview=4, time=8, cpu_seconds=6.0, private_resident=120)]
        result = metrics.summarize(rows, 8)
        self.assertEqual(result["intervals"], 2)
        self.assertEqual(result["seconds"], 4)
        self.assertEqual(result["cpu_one_core_pct"], 25.0)
        self.assertEqual(result["cpu_machine_pct"], 3.125)
        self.assertEqual(result["private_resident"], dict(first=140, median=140, last=120, peak=170))

    def test_scheduled_windows_share_the_boundary_without_a_spurious_tail(self):
        rows = [dict(webview=3, time=100 + tick * 5 + tick * 0.01,
                     cpu_seconds=tick, handles=tick + 20) for tick in range(1441)]
        report = metrics.analyze_samples(rows, 8, 7200, 5, 600)
        windows = report["window_summaries"]
        self.assertEqual(len(windows), 12)
        self.assertEqual(sum(window["intervals"] for window in windows), 1440)
        self.assertEqual(windows[1]["starts_after_seconds"], 601.2)
        self.assertEqual(windows[0]["handles"]["last"], windows[1]["handles"]["first"])
        self.assertEqual(windows[-1]["handles"]["last"], 1460)
        self.assertEqual(report["gaps_over_3x_interval"], 0)
        self.assertEqual(report["largest_sampling_gap_seconds"], 5.01)

    def test_incomplete_and_interrupted_runs_are_detected(self):
        rows = [dict(webview=3, time=tick, cpu_seconds=tick / 2) for tick in range(5)]
        for invalid in (rows[:-1], rows + rows[:1], [rows[0], rows[0], *rows[2:]],
                        [*rows[:2], dict(rows[2], cpu_seconds=0), *rows[3:]],
                        [*rows[:-1], dict(rows[-1], time=3.99)]):
            with self.assertRaises(ValueError):
                metrics.analyze_samples(invalid, 8, 4, 1, 2)
        rows[-1]["time"] = 10
        result = metrics.analyze_samples(rows, 8, 4, 1, 2)
        self.assertEqual(result["gaps_over_3x_interval"], 1)
        self.assertEqual(result["largest_sampling_gap_seconds"], 7)

    def test_sample_plan_requires_integral_windows_and_intervals(self):
        self.assertEqual(metrics.sample_plan(2, 1, 600), (2, 2))
        self.assertEqual(metrics.sample_plan(7200, 5, 600), (1440, 120))
        for plan in [(0, 1, 1), (1, 0, 1), (60, 70, 600), (60, 5, -1), (60, 4, 10), (60, 1, 7)]:
            with self.assertRaises(ValueError):
                metrics.sample_plan(*plan)

    def test_missing_children_and_invalid_counters_are_not_idle_results(self):
        first = dict(webview=3, time=10, cpu_seconds=3)
        last = dict(webview=3, time=12, cpu_seconds=4)
        for rows, processors in [([first], 8), ([first, {**last, "webview": 0}], 8),
                                ([first, {**last, "cpu_seconds": 2}], 8), ([first, first], 8),
                                ([first, last], 0)]:
            with self.assertRaises(ValueError):
                metrics.summarize(rows, processors)
