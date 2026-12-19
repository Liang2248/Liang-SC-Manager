"""Offline checks of index gating and process-tree measurement calculations."""

import json
from pathlib import Path
import tempfile
import unittest

from . import measure_resources as metrics


class ResourceMeasurement(unittest.TestCase):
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

    def test_missing_children_and_invalid_counters_are_not_idle_results(self):
        first = dict(webview=3, time=10, cpu_seconds=3)
        last = dict(webview=3, time=12, cpu_seconds=4)
        for rows, processors in [([first], 8), ([first, {**last, "webview": 0}], 8),
                                ([first, {**last, "cpu_seconds": 2}], 8), ([first, first], 8),
                                ([first, last], 0)]:
            with self.assertRaises(ValueError):
                metrics.summarize(rows, processors)
