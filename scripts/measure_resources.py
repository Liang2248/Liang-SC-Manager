"""Sample the verified offline desktop and its own WebView2 children on synthetic files."""

import argparse
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
from datetime import datetime
import json
from math import isfinite
import os
from pathlib import Path
from statistics import median
import subprocess
import tempfile
from itertools import pairwise
from time import perf_counter, sleep

from . import package_windows as packaging, smoke_windows, verify_windows


def index_complete(path, expected):
    try:
        cache = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, PermissionError, json.JSONDecodeError):
        return False
    return (isinstance(cache, dict) and len(cache) == expected > 0 and
            all(isinstance(row, dict) and row.get("events_checked") is True for row in cache.values()))


class AppWindow:
    def __init__(self, process):
        self.process = process
        self.api = ctypes.WinDLL("user32", use_last_error=True)
        self.callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        self.api.EnumWindows.argtypes = [self.callback, wintypes.LPARAM]
        self.api.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        self.api.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        self.api.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        self.api.IsWindowVisible.argtypes = [wintypes.HWND]
        self.api.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        self.handle = None

    def owned(self, handle):
        owner = wintypes.DWORD()
        self.api.GetWindowThreadProcessId(handle, ctypes.byref(owner))
        if self.process.poll() is not None or owner.value != self.process.pid:
            return False
        title = ctypes.create_unicode_buffer(128)
        self.api.GetWindowTextW(handle, title, len(title))
        return title.value == "Liang SC Manager"

    def hide(self):
        @self.callback
        def locate(handle, unused):
            if self.owned(handle):
                self.handle = handle
                return False
            return True

        if not self.handle:
            self.api.EnumWindows(locate, 0)
        if not self.handle or not self.owned(self.handle):
            return False
        if self.api.IsWindowVisible(self.handle):
            self.api.ShowWindow(self.handle, 0)
        return not self.api.IsWindowVisible(self.handle)

    def close(self):
        if not self.handle or not self.owned(self.handle):
            raise RuntimeError("Cannot identify the test desktop's own top-level window.")
        if not self.api.PostMessageW(self.handle, 0x0010, 0, 0):
            raise ctypes.WinError(ctypes.get_last_error())


class Tree:
    def __init__(self, process):
        import psutil
        self.psutil = psutil
        self.root = psutil.Process(process.pid)
        self.observed = set()
        self.cpu = {}

    def sample(self):
        processes = [self.root, *self.root.children(recursive=True)]
        self.observed.update(processes)
        totals = dict(processes=0, webview=0, private_resident=0, private_commit=0,
                      working_set=0, handles=0, threads=0)
        for process in processes:
            try:
                with process.oneshot():
                    name = process.name().lower()
                    memory = process.memory_full_info()
                    handles = process.num_handles()
                    threads = process.num_threads()
                    times = process.cpu_times()
            except self.psutil.NoSuchProcess:
                if process == self.root:
                    raise RuntimeError("Desktop exited while sampling.")
                continue
            self.cpu[process] = times.user + times.system
            totals["processes"] += 1
            totals["webview"] += int(name == "msedgewebview2.exe")
            totals["private_resident"] += memory.uss
            totals["private_commit"] += memory.private
            totals["working_set"] += memory.wset
            totals["handles"] += handles
            totals["threads"] += threads
        return {**totals, "cpu_seconds": sum(self.cpu.values()), "time": perf_counter()}

    def wait_closed(self, process, window):
        self.observed.update(self.root.children(recursive=True))
        start = perf_counter()
        window.close()
        if process.wait(timeout=15) != 0:
            raise RuntimeError("Desktop did not exit normally.")
        elapsed = perf_counter() - start
        while any(child.is_running() for child in self.observed if child != self.root):
            if perf_counter() - start > 15:
                raise RuntimeError("An observed WebView2 helper remained running.")
            sleep(0.01)
        return {"main_ms": round(elapsed * 1000), "observed_tree_ms": round((perf_counter() - start) * 1000)}


def summarize(samples, processors):
    if len(samples) < 2 or min(sample["webview"] for sample in samples) < 1:
        raise ValueError("An idle interval with live WebView2 children is required.")
    first, last = samples[0], samples[-1]
    duration = last["time"] - first["time"]
    cpu = last["cpu_seconds"] - first["cpu_seconds"]
    if duration <= 0 or cpu < 0 or processors < 1:
        raise ValueError("Invalid resource counters.")
    output = {"seconds": round(duration, 3), "intervals": len(samples) - 1,
              "cpu_one_core_pct": round(100 * cpu / duration, 4),
              "cpu_machine_pct": round(100 * cpu / duration / processors, 4)}
    for field in first.keys() - {"time", "cpu_seconds"}:
        values = [sample[field] for sample in samples]
        output[field] = dict(first=values[0], median=median(values), last=values[-1], peak=max(values))
    return output


def sample_plan(seconds, interval_seconds, window_seconds):
    if min(seconds, window_seconds, interval_seconds) < 1:
        raise ValueError("Sampling durations and intervals must be positive.")
    window = min(seconds, window_seconds)
    if seconds % window or window % interval_seconds:
        raise ValueError("Use whole windows per run and whole sample intervals per window.")
    return seconds // interval_seconds, window // interval_seconds


@contextmanager
def sampler_mutex(name=r"Local\LiangSCManagerResourceSampler"):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    ctypes.set_last_error(0)
    handle = kernel.CreateMutexW(None, False, name)
    status = ctypes.get_last_error()
    if not handle:
        raise ctypes.WinError(status)
    try:
        if status == 183:
            raise SystemExit("A process-tree resource measurement is already running in this session.")
        yield
    finally:
        kernel.CloseHandle(handle)


def validate_soak_report(report, executable_hash, seconds, interval_seconds, window_seconds):
    intervals, stride = sample_plan(seconds, interval_seconds, window_seconds)
    if not isinstance(report, dict) or report.get("exe_sha256") != executable_hash:
        raise ValueError("Measured executable does not match the verified artifact.")
    if (report.get("requested_sample_seconds") != seconds or report.get("sample_interval_seconds") != interval_seconds
            or report.get("sample_count") != intervals + 1 or report.get("settle_seconds") != 60):
        raise ValueError("Wrong sampling schedule or sample count.")
    try:
        idle = report["idle"]
        windows = report["window_summaries"]
        gap = report["largest_sampling_gap_seconds"]
        if (not isfinite(idle["seconds"]) or idle["seconds"] < seconds or idle["intervals"] != intervals
                or report["gaps_over_3x_interval"] != 0 or not 0 < gap <= 3 * interval_seconds):
            raise ValueError("Interrupted or incomplete sampling.")
        if not isinstance(windows, list) or len(windows) != intervals // stride:
            raise ValueError("Wrong number of sampling windows.")
        boundary = 0
        for window in windows:
            start = window["starts_after_seconds"]
            elapsed = window["seconds"]
            if (window["intervals"] != stride or not isfinite(start) or not isfinite(elapsed) or elapsed <= 0
                    or abs(start - boundary) > 0.002 or window["webview"]["first"] < 1 or window["webview"]["last"] < 1):
                raise ValueError("Incomplete or discontinuous sampling window.")
            boundary = start + elapsed
        if abs(boundary - idle["seconds"]) > 0.002:
            raise ValueError("Sampling windows do not cover the measured duration.")
        close = report["close"]
        if not 0 <= close["main_ms"] <= close["observed_tree_ms"] <= 15000:
            raise ValueError("Process-tree shutdown did not complete normally.")
    except (AttributeError, KeyError, TypeError, OverflowError) as error:
        raise ValueError("Missing or invalid sampling data.") from error
    if report.get("temporary_directory_removed") is not True:
        raise ValueError("Temporary test data remains after sampling.")


def analyze_samples(samples, processors, seconds, interval_seconds, window_seconds):
    intervals, stride = sample_plan(seconds, interval_seconds, window_seconds)
    if len(samples) != intervals + 1:
        raise ValueError("Incomplete sampling run.")
    gaps = []
    for previous, current in pairwise(samples):
        gap = current["time"] - previous["time"]
        if gap <= 0 or current["cpu_seconds"] < previous["cpu_seconds"]:
            raise ValueError("Non-monotonic time or CPU counters.")
        gaps.append(gap)
    if samples[-1]["time"] - samples[0]["time"] < seconds:
        raise ValueError("Sampling ended before the requested duration.")
    idle = summarize(samples, processors)
    windows = []
    for start in range(0, intervals, stride):
        report = summarize(samples[start:start + stride + 1], processors)
        report["starts_after_seconds"] = round(samples[start]["time"] - samples[0]["time"], 3)
        windows.append(report)
    return {"requested_sample_seconds": seconds, "sample_interval_seconds": interval_seconds,
            "sample_count": len(samples), "largest_sampling_gap_seconds": round(max(gaps), 3),
            "gaps_over_3x_interval": sum(gap > 3 * interval_seconds for gap in gaps),
            "window_summaries": windows, "idle": idle}


def measure(directory, settle, seconds, interval_seconds=1, window_seconds=600):
    intervals, _ = sample_plan(seconds, interval_seconds, window_seconds)
    documents = directory / "临时资料 SC2"
    smoke_windows.fixture(documents)
    original = smoke_windows.snapshot(documents)
    expected = sum(path.suffix.lower() == ".sc2replay" for path in original)
    data = directory / "LiangSCManager" / "Native"
    environment = dict(os.environ, TMP=str(directory), TEMP=str(directory), LOCALAPPDATA=str(directory))
    if any(key.upper().startswith("WEBVIEW2_") for key in environment):
        raise RuntimeError("Use a clean environment without external WebView2 overrides.")
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = subprocess.SW_HIDE
    executable = packaging.DIST / packaging.EXE_NAME
    executable_hash = packaging.sha256(executable)
    start = perf_counter()
    process = subprocess.Popen([executable, "--documents", documents], cwd=packaging.DIST,
                               env=environment, startupinfo=startup, creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        window = AppWindow(process)
        tree = Tree(process)
        scan = []
        while True:
            if process.poll() is not None or perf_counter() - start > 45:
                raise RuntimeError("Timed out waiting for the hidden synthetic index.")
            hidden = window.hide()
            scan.append(tree.sample())
            if hidden and index_complete(data / "index.json", expected):
                break
            sleep(0.05)
        ready = perf_counter()
        while perf_counter() - ready < settle:
            sleep(min(1, max(0, settle - (perf_counter() - ready))))
            tree.sample()
        samples = [tree.sample()]
        for tick in range(1, intervals + 1):
            deadline = samples[0]["time"] + tick * interval_seconds
            sleep(max(0, deadline - perf_counter()))
            if not window.hide():
                raise RuntimeError("The test window was lost.")
            sample = tree.sample()
            if sample["webview"] < 1:
                raise RuntimeError("No live WebView2 child was present during idle sampling.")
            samples.append(sample)
        processors = os.cpu_count() or 1
        analysis = analyze_samples(samples, processors, seconds, interval_seconds, window_seconds)
        close = tree.wait_closed(process, window)
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=10)
    if smoke_windows.snapshot(documents) != original:
        raise RuntimeError("Synthetic files changed during the run.")
    cache = sum(path.stat().st_size for path in data.rglob("*") if path.is_file())
    if packaging.sha256(executable) != executable_hash:
        raise RuntimeError("The measured executable changed during the run.")
    return {**analysis, "exe_sha256": executable_hash, "logical_processors": processors,
            "synthetic_replays": expected, "settle_seconds": settle,
            "index_ms": round((ready - start) * 1000),
            "scan_samples": len(scan), "scan_peak": {key: max(row[key] for row in scan)
                                                   for key in ("private_resident", "private_commit", "working_set")},
            "close": close, "storage_bytes_after_close": cache}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--quick", action="store_true", help="Two-second setup check, not a benchmark")
    mode.add_argument("--soak-hours", type=int, help="Run the isolated synthetic desktop for up to 24 hours")
    parser.add_argument("--sample-interval", type=int, default=1,
                        help="Seconds between process-tree samples (default: 1)")
    parser.add_argument("--window-seconds", type=int, default=600,
                        help="Report per-window resource trends (default: 600)")
    parser.add_argument("--verify-report", type=Path, help="Check a saved soak report without launching the desktop")
    options = parser.parse_args()
    if options.verify_report and options.soak_hours is None:
        parser.error("--verify-report requires an explicit --soak-hours schedule")
    if options.soak_hours is not None and not 1 <= options.soak_hours <= 24:
        parser.error("--soak-hours must be a whole number from 1 to 24")
    settle = 2 if options.quick else 60
    duration = options.soak_hours * 3600 if options.soak_hours else settle
    try:
        sample_plan(duration, options.sample_interval, options.window_seconds)
    except ValueError as error:
        parser.error(str(error))
    verify_windows.check_manifest()
    if packaging.channel_settings():
        raise SystemExit("This test requires an offline build.")
    executable_hash = packaging.sha256(packaging.DIST / packaging.EXE_NAME)
    schedule = (duration, options.sample_interval, options.window_seconds)
    if options.verify_report:
        try:
            report = json.loads(options.verify_report.read_text(encoding="utf-8"),
                                object_pairs_hook=packaging.unique_object)
            validate_soak_report(report, executable_hash, *schedule)
        except (OSError, ValueError) as error:
            parser.error(str(error))
        print(f"Verified {options.verify_report.name}: {report['sample_count']} points for {executable_hash}")
        return
    import psutil
    if not hasattr(psutil.Process(), "num_handles"):
        raise SystemExit("Requires Windows psutil.")
    with sampler_mutex():
        with tempfile.TemporaryDirectory(prefix="tree-", dir=packaging.OUT, ignore_cleanup_errors=True) as folder:
            report = measure(Path(folder), settle, *schedule)
        report["temporary_directory_removed"] = not Path(folder).exists()
        if options.soak_hours:
            output = packaging.OUT / f"process-tree-{datetime.now():%Y%m%d-%H%M%S}-{os.getpid()}.json"
            report["report_file"] = output.name
            with output.open("x", encoding="utf-8") as stream:
                json.dump(report, stream, indent=2, sort_keys=True)
            try:
                validate_soak_report(report, executable_hash, *schedule)
            except ValueError as error:
                raise SystemExit(f"{output.name} is diagnostic only: {error}") from error
        elif report["gaps_over_3x_interval"]:
            raise SystemExit("Interrupted sampling. Do not use this report as a continuous run.")
        print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
