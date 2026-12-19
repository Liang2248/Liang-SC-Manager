"""Build a self-contained Windows x64 application and an optional per-user MSI."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import urllib.request
import venv
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"
DIST = OUT / "dist"
PYTHON = OUT / "pack-env" / "Scripts" / "python.exe"
WIX = "wixsharp.wix.bin.3.14.1"
WIX_SHA256 = "e1864fca96756322eaa1d8ac64bb9ec2ca83adcd25b2da08126cab8ad9c681f2"


def run(*args):
    subprocess.run([str(arg) for arg in args], cwd=ROOT, check=True, timeout=1200)


def sha256(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def source_sha256(root):
    inputs = [root / filename for filename in (
        "main.py", "requirements-lock.txt", "scripts/package_windows.py", "scripts/installer.wxs",
        "LICENSE", "THIRD_PARTY_NOTICES.md",
    )]
    inputs.extend((root / "manager").rglob("*.py"))
    digest = hashlib.sha256()
    for path in sorted(inputs, key=lambda item: item.relative_to(root).as_posix()):
        if not path.is_file() or path.resolve(strict=True) != path:
            raise SystemExit(f"构建输入缺失或路径被重定向：{path.relative_to(root)}")
        digest.update(path.relative_to(root).as_posix().encode("utf-8") + b"\0")
        digest.update(bytes.fromhex(sha256(path)))
    return digest.hexdigest()


def wix_bin(directory):
    archive = OUT / (WIX + ".zip")
    if not archive.exists():
        url = f"https://api.nuget.org/v3-flatcontainer/wixsharp.wix.bin/3.14.1/{WIX}.nupkg"
        with urllib.request.urlopen(url, timeout=60) as response:
            contents = response.read(32 * 1024 * 1024)
        if hashlib.sha256(contents).hexdigest() != WIX_SHA256:
            raise SystemExit("WiX 下载内容校验失败。")
        archive.write_bytes(contents)
    if sha256(archive) != WIX_SHA256:
        raise SystemExit("WiX 缓存完整性检查失败，请核对 out 中的工具归档。")
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(directory)
    return directory / "tools" / "bin"


def build_msi(version, name):
    installer = DIST / name
    with tempfile.TemporaryDirectory(prefix="wix-", dir=OUT) as directory:
        stage = Path(directory)
        tools = wix_bin(stage)
        obj = stage / "installer.wixobj"
        run(tools / "candle.exe", "-nologo", "-arch", "x64", f"-dVersion={version}",
            "-out", obj, ROOT / "scripts" / "installer.wxs")
        run(tools / "light.exe", "-nologo", "-sval", "-spdb", "-out", installer, obj)
    return installer


def build(installer, console):
    inputs = source_sha256(ROOT)
    from manager.updates_core import VERSION, Channel, PUBLIC_KEY_B64, REPOSITORY, package_name
    if REPOSITORY or PUBLIC_KEY_B64:
        Channel()
    DIST.mkdir(parents=True, exist_ok=True)
    run(PYTHON, "-c", "from manager.window import Window")
    name = "LiangSCManager-console" if console else "LiangSCManager"
    run(PYTHON, "-m", "PyInstaller", "--noconfirm", "--console" if console else "--windowed", "--onefile", "--noupx",
        "--name", name, "--distpath", DIST, "--log-level", "WARN",
        "--workpath", OUT / "pyinstaller-build", "--specpath", OUT / "pyinstaller-spec",
        "--collect-data", "sc2reader", "--hidden-import", "win32api", "--hidden-import", "win32job",
        "--hidden-import", "multiprocessing.spawn", ROOT / "main.py")
    artifacts = [DIST / f"{name}.exe"]
    if installer:
        artifacts.append(build_msi(VERSION, package_name(VERSION)))
    report = {
        "version": VERSION, "architecture": "windows-x86_64", "python": sys.version.split()[0],
        "source_sha256": inputs,
        "updater_enabled": bool(REPOSITORY),
        "artifacts": [{"name": path.name, "size": path.stat().st_size, "sha256": sha256(path)}
                      for path in artifacts],
    }
    if source_sha256(ROOT) != inputs:
        raise SystemExit("构建期间源文件或打包配置发生变化，请重新构建。")
    text = json.dumps(report, indent=2)
    report_name = "console-manifest.json" if console else "release-manifest.json"
    (OUT / report_name).write_text(text + "\n", encoding="utf-8")
    print(text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--installer", action="store_true", help="同步构建当前用户 MSI 安装包")
    mode.add_argument("--console", action="store_true", help="构建诊断版本")
    args = parser.parse_args()
    if sys.platform != "win32" or sys.maxsize < 2**32 or sys.version_info[:2] != (3, 13):
        raise SystemExit("需要 Windows x64 和 Python 3.13 x64。")
    if Path(sys.executable).absolute() != PYTHON.absolute():
        if not PYTHON.is_file():
            venv.create(PYTHON.parents[1], with_pip=True)
        run(PYTHON, "-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", ROOT / "requirements-lock.txt")
        run(PYTHON, Path(__file__).resolve(), *sys.argv[1:])
        return
    sys.path.insert(0, str(ROOT))
    build(args.installer, args.console)


if __name__ == "__main__":
    main()
