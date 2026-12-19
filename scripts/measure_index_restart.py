"""Close the offline Windows desktop during a synthetic scan, then verify its persisted restart."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
from time import perf_counter, sleep

from . import package_windows as packaging, smoke_windows, verify_windows
from .measure_resources import AppWindow, Tree


REPLAYS = 2000
CHECKPOINT = 400


def replay_ids(documents, snapshot):
    return {hashlib.sha256(str(documents / relative).lower().encode()).hexdigest()
            for relative in snapshot if relative.suffix.lower() == ".sc2replay"}


def read_cache(index, expected, previous):
    rows = json.loads(index.read_bytes())
    if not isinstance(rows, dict) or not rows:
        raise RuntimeError("Missing replay index.")
    identifiers = {key.partition(":")[0] for key in rows}
    if len(identifiers) != len(rows) or not identifiers <= expected:
        raise RuntimeError("Duplicate or unexpected files in the persisted index.")
    if any(not isinstance(row, dict) or row.get("events_checked") is not True or not row.get("error")
           for row in rows.values()):
        raise RuntimeError("Every truncated fixture must have a completed error result.")
    if any(rows.get(key) != value for key, value in previous.items()):
        raise RuntimeError("A previous checkpoint was lost or changed.")
    return rows


def scan(directory, documents, expected, previous):
    index = directory / "LiangSCManager/Native/index.json"
    environment = dict(os.environ, TMP=str(directory), TEMP=str(directory), LOCALAPPDATA=str(directory))
    if any(key.upper().startswith("WEBVIEW2_") for key in environment):
        raise RuntimeError("Remove external WebView2 overrides before this test.")
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = subprocess.SW_HIDE
    executable = packaging.DIST / packaging.EXE_NAME
    baseline = index.stat().st_mtime_ns if previous else None
    started = perf_counter()
    process = subprocess.Popen([executable, "--documents", documents], cwd=packaging.DIST,
                               env=environment, startupinfo=startup, creationflags=subprocess.CREATE_NO_WINDOW)
    rows = previous
    checkpoints = []
    try:
        window = AppWindow(process)
        tree = Tree(process)
        while True:
            if process.poll() is not None or perf_counter() - started > 150:
                raise RuntimeError("Desktop exited or timed out before the expected checkpoint.")
            hidden = window.hide()
            sleep(0.05)
            if not hidden:
                continue
            try:
                modified = index.stat().st_mtime_ns
                if modified == baseline:
                    continue
                rows = read_cache(index, expected, rows)
            except (FileNotFoundError, PermissionError):
                continue
            baseline = modified
            checkpoints.append({"completed": len(rows), "observed_ms": round((perf_counter() - started) * 1000)})
            if len(checkpoints) == 1 and len(rows) != len(previous) + CHECKPOINT:
                raise RuntimeError("First observed batch did not extend the saved index by one checkpoint.")
            if not previous or len(rows) == len(expected):
                break
        sample = tree.sample()
        if sample["webview"] < 1:
            raise RuntimeError("No live WebView2 helpers observed.")
        closing = tree.wait_closed(process, window)
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=10)
    saved = read_cache(index, expected, rows)
    if not previous and len(saved) >= len(expected):
        raise RuntimeError("The initial scan finished before it could be closed.")
    if previous and len(saved) != len(expected):
        raise RuntimeError("The resumed scan did not finish.")
    return saved, {"checkpoints": checkpoints, "saved_after_close": len(saved),
                   "webview_before_close": sample["webview"], "close": closing}


def measure(directory):
    documents = directory / "临时资料 SC2"
    smoke_windows.fixture(documents)
    folders = sorted(documents.glob("Accounts/*/*/Replays/Multiplayer"))
    if len(folders) != 2:
        raise RuntimeError("Expected two synthetic replay directories.")
    for folder in folders:
        for number in range(REPLAYS // 2 - 1):
            (folder / f"截断 {number:04}.SC2Replay").write_bytes(b"MPQ")
    snapshot = smoke_windows.snapshot(documents)
    expected = replay_ids(documents, snapshot)
    if len(expected) != REPLAYS:
        raise RuntimeError("Unexpected synthetic replay count.")
    executable = packaging.DIST / packaging.EXE_NAME
    digest = packaging.sha256(executable)
    partial, first = scan(directory, documents, expected, {})
    if smoke_windows.snapshot(documents) != snapshot:
        raise RuntimeError("Synthetic game files changed during the initial scan.")
    complete, restart = scan(directory, documents, expected, partial)
    if smoke_windows.snapshot(documents) != snapshot or packaging.sha256(executable) != digest:
        raise RuntimeError("Synthetic game files or measured executable changed.")
    return {"exe_sha256": digest, "synthetic_files_unchanged": len(snapshot),
            "truncated_replays": len(complete), "initial": first, "restart": restart}


def main():
    verify_windows.check_manifest()
    if packaging.channel_settings():
        raise SystemExit("This test requires an offline build.")
    import psutil
    if not hasattr(psutil.Process(), "num_handles"):
        raise SystemExit("Requires Windows psutil.")
    with tempfile.TemporaryDirectory(prefix="index-restart-", dir=packaging.OUT, ignore_cleanup_errors=True) as folder:
        report = measure(Path(folder))
    report["temporary_directory_removed"] = not Path(folder).exists()
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
