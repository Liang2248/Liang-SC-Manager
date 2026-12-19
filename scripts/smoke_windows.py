"""Exercise the actual CLI and Qt event loop in an isolated local directory."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', action='store_true')
    parser.add_argument('--documents', type=Path, required=True)
    args = parser.parse_args()
    command = [sys.executable, str(ROOT / 'main.py')] if args.source else [str(ROOT / 'out/dist/LiangSCManager.exe')]
    start = perf_counter()
    result = subprocess.run([*command, '--check', '--documents', str(args.documents)], cwd=ROOT,
                            timeout=60, env={**os.environ, 'QT_QPA_PLATFORM': 'offscreen'})
    print(json.dumps(dict(exit_code=result.returncode, process_ms=round((perf_counter() - start) * 1000))))
    return result.returncode


if __name__ == '__main__':
    raise SystemExit(main())
