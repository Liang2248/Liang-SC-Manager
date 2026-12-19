"""Check the local release manifest and administratively extract the built MSI."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"
DIST = OUT / "dist"
EXE = DIST / "LiangSCManager.exe"


def fingerprint(path):
    from scripts.package_windows import sha256

    if not path.is_file() or path.resolve(strict=True) != path:
        raise SystemExit(f"文件缺失或路径被重定向：{path}")
    return {"name": path.name, "size": path.stat().st_size, "sha256": sha256(path)}


def check_manifest():
    from manager.updates_core import VERSION, package_name, unique_object

    installer = DIST / package_name(VERSION)
    report = json.loads((OUT / "release-manifest.json").read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    if report.get("version") != VERSION or report.get("architecture") != "windows-x86_64":
        raise SystemExit("构建清单与当前版本或目标架构不符。")
    entries = report.get("artifacts")
    if not isinstance(entries, list) or len(entries) != 2:
        raise SystemExit("构建清单必须仅包含窗口版 EXE 和 MSI。")
    for path in (EXE, installer):
        if fingerprint(path) not in entries:
            raise SystemExit(f"版本文件名、大小或 SHA-256 与构建清单不符：{path.name}")
    return installer


def check_payload(stage, installer):
    expected = {path.name: fingerprint(path) for path in (EXE, ROOT / "LICENSE", ROOT / "THIRD_PARTY_NOTICES.md")}
    for directory, folders, files in stage.walk():
        for name in folders + files:
            path = directory / name
            if path.is_symlink() or path.is_junction() or path.resolve(strict=True) != path:
                raise SystemExit(f"解压目录存在重定向：{path}")
        for name in files:
            if directory == stage and name == installer.name:
                continue
            if name not in expected or fingerprint(directory / name) != expected.pop(name):
                raise SystemExit(f"MSI 文件内容、名称或数量不符：{name}")
    if expected:
        raise SystemExit(f"MSI 缺少文件：{', '.join(expected)}")


def main():
    if sys.platform != "win32" or sys.maxsize < 2**32:
        raise SystemExit("请在 Windows x64 上运行此核验。")
    if OUT.resolve(strict=True) != OUT or DIST.resolve(strict=True) != DIST:
        raise SystemExit("构建输出目录已被重定向。")
    sys.path.insert(0, str(ROOT))
    installer = check_manifest()
    msiexec = Path(os.environ["SystemRoot"]) / "System32" / "msiexec.exe"
    stage = Path(tempfile.mkdtemp(prefix="verify-msi-", dir=OUT))
    identity = stage.stat()
    try:
        if stage.resolve(strict=True).parent != OUT or any(stage.iterdir()):
            raise SystemExit("临时解压目录无效。")
        subprocess.run([str(msiexec), "/a", str(installer), "/qn", "/norestart", f"TARGETDIR={stage}"],
                       cwd=ROOT, check=True, timeout=180)
        check_payload(stage, installer)
    finally:
        if stage.resolve(strict=True).parent != OUT or not os.path.samestat(identity, stage.stat()):
            raise SystemExit("临时目录位置或标识已改变，已停止自动清理。")
        shutil.rmtree(stage)
    print(f"核验通过：{installer.name}、EXE 与清单一致，管理解压的 EXE、许可证及第三方声明均与原件一致。")


if __name__ == "__main__":
    main()
