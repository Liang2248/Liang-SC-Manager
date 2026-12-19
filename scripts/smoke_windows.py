"""Check the packaged WebView2 app with isolated storage, without launching SC2."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
from time import perf_counter

if __package__:
    from . import package_windows as packaging
else:
    import package_windows as packaging


def fixture(root):
    for account in ("10000001", "20000002"):
        folder = root / "Accounts" / account
        (folder / "Hotkeys").mkdir(parents=True)
        (folder / "Variables.txt").write_bytes(b"hotkeyprofile=Demo\r\n")
        (folder / "Hotkeys/Demo.SC2Hotkeys").write_bytes(
            b"[Settings]\r\n[Hotkeys]\r\nTargetChoose=LeftMouseButton,E,A\r\n[Commands]\r\n"
        )
        profile = folder / "5-S2-1-1200"
        (profile / "Banks/Example").mkdir(parents=True)
        (profile / "Banks/Example/Story.SC2Bank").write_bytes(b"demo")
        (profile / "Replays/Multiplayer").mkdir(parents=True)
        (profile / "Replays/Multiplayer/truncated.SC2Replay").write_bytes(b"MPQ")


def snapshot(root):
    return {path.relative_to(root): hashlib.sha256(path.read_bytes()).digest()
            for path in root.rglob("*") if path.is_file()}


def check(documents, directory):
    executable = packaging.DIST / packaging.EXE_NAME
    loader = packaging.DIST / packaging.LOADER_NAME
    packaging.check_pe(executable)
    packaging.check_pe(loader, dll=True)
    manifest = json.loads((packaging.OUT / "release-manifest.json").read_text(encoding="utf8"))
    if manifest.get("schema") != 2 or manifest["version"] != packaging.version_of(packaging.ROOT):
        raise RuntimeError("Build the current desktop first.")
    if any(packaging.fingerprint(path) not in manifest["artifacts"] for path in (executable, loader)):
        raise RuntimeError("Stale application or WebView2 loader.")
    isolated = documents is None
    if isolated:
        documents = directory / "临时资料 SC2"
        fixture(documents)
        before = snapshot(documents)
    elif not documents.is_absolute() or not (documents / "Accounts").is_dir():
        raise ValueError("Expected an absolute StarCraft II documents directory containing Accounts.")
    env = dict(os.environ, TMP=str(directory), TEMP=str(directory), LOCALAPPDATA=str(directory))
    started = perf_counter()
    process = subprocess.run([executable, "--check", "--documents", documents], cwd=packaging.DIST,
                             env=env, timeout=52, creationflags=subprocess.CREATE_NO_WINDOW)
    elapsed = round((perf_counter() - started) * 1000)
    reports = list(directory.glob("LiangCheck-*/check.log"))
    if len(reports) != 1:
        raise RuntimeError(f"Missing WebView2 check log. Exit: {process.returncode}")
    events = [line.split() for line in reports[0].read_text(encoding="utf8").splitlines()]
    stages = {name: int(tick) for tick, name in events}
    required = {"webview", "loaded", "bootstrap", "scanned", "uiReady", "history", "finish", "complete"}
    if isolated:
        required.add("batch")
        if snapshot(documents) != before:
            raise RuntimeError("Check unexpectedly changed the synthetic game directory.")
    if (process.returncode or required - stages.keys() or sum(name == "keysView" for _, name in events) < 6
            or {"request-error", "blocked", "reply-error", "checkFailed"}.intersection(stages)):
        raise RuntimeError(f"Desktop check failed: {process.returncode}, {stages}")
    return {"synthetic": isolated, "process_ms": elapsed, "stages_ms": stages}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--documents", type=Path, help="Read-only local fixture instead of generated data")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="smoke-", dir=packaging.OUT, ignore_cleanup_errors=True) as temp:
        print(json.dumps(check(args.documents, Path(temp))))


if __name__ == "__main__":
    main()
