"""Build the Windows x64 Rust/WebView2 desktop app and optionally its per-user MSI."""

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import tomllib
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"
DIST = OUT / "dist"
EXE_NAME = "LiangSCManager.exe"
LOADER_NAME = "WebView2Loader.dll"
LOADER_SHA256 = "8427b1fc58ec707813e5c0a51eb5d69397bb333250a7b891be4d3b123f1e0f1c"
NOTICES = ("LICENSE", "THIRD_PARTY_NOTICES.md")
TARGET = "x86_64-pc-windows-gnu"
WIX = "wixsharp.wix.bin.3.14.1"
WIX_SHA256 = "e1864fca96756322eaa1d8ac64bb9ec2ca83adcd25b2da08126cab8ad9c681f2"
MAX_PACKAGE = 256 * 1024 * 1024
UPDATE_CONFIG = "update-config.json"


def package_name(version):
    if not isinstance(version, str) or not re.fullmatch(r"(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}", version):
        raise ValueError("需要三段规范十进制版本号。")
    major, minor, patch = map(int, version.split("."))
    if major > 255 or minor > 255 or patch > 65535:
        raise ValueError("版本号超过 Windows Installer 范围。")
    return f"LiangSCManager-{version}-x64.msi"


def portable_name(version):
    return package_name(version).removesuffix(".msi") + "-portable.zip"


def version_of(root):
    package = tomllib.loads((root / "native/Cargo.toml").read_text(encoding="utf-8"))["package"]
    if package["name"] != "liang-sc-manager":
        raise SystemExit("原生程序名称与打包目标不符。")
    version = package["version"]
    package_name(version)
    return version


def update_config():
    path = ROOT / UPDATE_CONFIG
    if not path.is_file():
        raise SystemExit("缺少 update-config.json，无法构建可验证的更新通道。")
    try:
        config = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    except (UnicodeDecodeError, ValueError):
        raise SystemExit("update-config.json 格式无效。") from None
    if (not isinstance(config, dict) or set(config) != {"schema", "repository", "channels"}
            or type(config.get("schema")) is not int or config["schema"] != 1
            or not isinstance(config.get("channels"), dict)
            or set(config["channels"]) != {"stable", "beta"}):
        raise SystemExit("update-config.json 必须是第 1 版双通道配置。")
    repo = config["repository"]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}", repo):
        raise SystemExit("update-config.json 中的更新仓库无效。")
    for channel, entry in config["channels"].items():
        if not isinstance(entry, dict) or set(entry) != {"public_key"} or not isinstance(entry["public_key"], str):
            raise SystemExit(f"{channel} 更新通道配置无效。")
        encoded = entry["public_key"]
        try:
            key = base64.b64decode(encoded, validate=True)
        except ValueError:
            raise SystemExit(f"{channel} 更新公钥不是标准 Base64。") from None
        if len(key) != 32 or base64.b64encode(key).decode() != encoded or not any(key):
            raise SystemExit(f"{channel} 更新通道需要 32 字节 Ed25519 公钥。")
    return config


def channel_settings():
    config = update_config()
    channels = {}
    for channel, entry in config["channels"].items():
        key = base64.b64decode(entry["public_key"], validate=True)
        channels[channel] = {"public_key_sha256": hashlib.sha256(key).hexdigest()}
    if channels["stable"]["public_key_sha256"] == channels["beta"]["public_key_sha256"]:
        raise SystemExit("正式版与测试版必须使用不同的更新公钥。")
    return {"repository": config["repository"], "channels": channels}


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("构建清单包含重复字段。")
        result[key] = value
    return result


def sha256(path):
    if not path.is_file() or path.resolve(strict=True) != path:
        raise SystemExit(f"文件缺失或路径被重定向：{path.name}")
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def fingerprint(path):
    return {"name": path.name, "sha256": sha256(path), "size": path.stat().st_size}


def source_sha256(root):
    inputs = {root / name for name in (
        "native/Cargo.toml", "native/Cargo.lock", "native/build.rs", "native/assets/liang-manager.rc",
        "native/assets/liang-manager.ico", "native/src/main.rs", "native/src/lib.rs",
        "web/package.json", "web/package-lock.json", "web/tsconfig.json", "web/bundle.mjs", "web/src/main.tsx",
        "scripts/package_windows.py", "scripts/installer.wxs", UPDATE_CONFIG, *NOTICES,
    )}
    for name in ("native/src", "native/assets", "web/src", "web/public"):
        for path in (root / name).rglob("*"):
            if path.is_file():
                inputs.add(path)
    for name in ("native/build.rs", ".cargo/config.toml", "native/.cargo/config.toml", "rust-toolchain.toml"):
        if (root / name).exists():
            inputs.add(root / name)
    digest = hashlib.sha256()
    for path in sorted(inputs, key=lambda item: item.relative_to(root).as_posix()):
        digest.update(path.relative_to(root).as_posix().encode("utf-8") + b"\0")
        digest.update(bytes.fromhex(sha256(path)))
    return digest.hexdigest()


def check_pe(path, *, dll=False):
    with path.open("rb") as executable:
        header = executable.read(64)
        if len(header) != 64 or header[:2] != b"MZ":
            raise SystemExit(f"无效的 Windows 文件头：{path.name}")
        executable.seek(struct.unpack_from("<I", header, 60)[0])
        pe = executable.read(94)
        if (len(pe) != 94 or pe[:4] != b"PE\0\0" or struct.unpack_from("<H", pe, 4)[0] != 0x8664
                or struct.unpack_from("<H", pe, 24)[0] != 0x20B
                or bool(struct.unpack_from("<H", pe, 22)[0] & 0x2000) != dll
                or (not dll and struct.unpack_from("<H", pe, 92)[0] != 2)):
            raise SystemExit(f"需要 AMD64 窗口版 EXE 和同架构 DLL：{path.name}")


def cargo_env():
    env = os.environ.copy()
    encoded = env.get("CARGO_ENCODED_RUSTFLAGS")
    flags = encoded.split("\x1f") if encoded else env.get("RUSTFLAGS", "").split()
    paths = [(Path.home(), "user"), (ROOT, "."),
             (Path(env.get("CARGO_HOME", Path.home() / ".cargo")).resolve(), "cargo")]
    for path, label in paths:
        flags.append(f"--remap-path-prefix={path}={label}")
    env["CARGO_ENCODED_RUSTFLAGS"] = "\x1f".join(flags)
    return env


def check_privacy(path):
    data = path.read_bytes().lower()
    for location in (ROOT, Path.home()):
        for prefix in {str(location), location.as_posix()}:
            if any(prefix.encode(codec).lower() in data for codec in ("utf8", "utf-16le")):
                raise SystemExit("程序含构建机的本地路径，请检查 Rust 路径映射。")


def run(*args, capture=False):
    process = subprocess.run([str(arg) for arg in args], cwd=ROOT, check=True, timeout=1800,
                             env=cargo_env() if args[0] == "cargo" else None,
                             stdout=subprocess.PIPE if capture else None, encoding="utf-8" if capture else None)
    return process.stdout


def wix_bin(directory):
    archive = OUT / (WIX + ".zip")
    if not archive.exists():
        if os.environ.get("CARGO_NET_OFFLINE", "").lower() == "true":
            raise SystemExit(f"离线模式缺少固定 WiX 归档：{archive.name}")
        url = f"https://api.nuget.org/v3-flatcontainer/wixsharp.wix.bin/3.14.1/{WIX}.nupkg"
        with urllib.request.urlopen(url, timeout=60) as response:
            contents = response.read(32 * 1024 * 1024)
        if hashlib.sha256(contents).hexdigest() != WIX_SHA256:
            raise SystemExit("WiX 下载内容校验失败。")
        with archive.open("xb") as output:
            output.write(contents)
    if sha256(archive) != WIX_SHA256:
        raise SystemExit("WiX 缓存完整性检查失败，请核对 out 中的工具归档。")
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(directory)
    return directory / "tools" / "bin"


def build_msi(stage, version):
    installer = stage / package_name(version)
    tools = wix_bin(stage)
    obj = stage / "installer.wixobj"
    run(tools / "candle.exe", "-nologo", "-arch", "x64", f"-dVersion={version}", f"-dPayload={stage}",
        f"-dProjectRoot={ROOT}",
        "-out", obj, ROOT / "scripts/installer.wxs")
    run(tools / "light.exe", "-nologo", "-sval", "-spdb", "-out", installer, obj)
    if not 0 < installer.stat().st_size <= MAX_PACKAGE:
        raise SystemExit("MSI 长度超出本版更新协议范围。")
    return installer


def build_portable(stage, version):
    archive = stage / portable_name(version)
    with zipfile.ZipFile(archive, "x") as bundle:
        for name in (EXE_NAME, LOADER_NAME, *NOTICES):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, (stage / name).read_bytes(), compresslevel=9)
    return archive


def cargo_files(lines, root):
    packages = tomllib.loads((root / "native/Cargo.lock").read_text(encoding="utf-8"))["package"]
    versions = [package["version"] for package in packages if package["name"] == "webview2-com-sys"]
    if len(versions) != 1:
        raise SystemExit("Cargo.lock 中的 webview2-com-sys 版本不唯一。")
    executables, loaders = set(), set()
    for line in lines:
        message = json.loads(line)
        if message["reason"] == "compiler-artifact" and message.get("executable"):
            if message["target"]["name"] == "liang-sc-manager" and message["target"]["kind"] == ["bin"]:
                executables.add(Path(message["executable"]))
        if (message["reason"] == "build-script-executed"
                and message["package_id"].endswith("#webview2-com-sys@" + versions[0])):
            loaders.add(Path(message["out_dir"]) / "x64" / LOADER_NAME)
    if len(executables) != 1 or len(loaders) != 1:
        raise SystemExit("Cargo 本次构建没有唯一的桌面程序或锁定版 x64 WebView2 Loader。")
    exe, loader = executables.pop(), loaders.pop()
    if exe.name != "liang-sc-manager.exe" or exe.parent.name != "release":
        raise SystemExit("只支持桌面程序的 Release 构建。")
    return exe, loader


def build(installer):
    version = version_of(ROOT)
    inputs = source_sha256(ROOT)
    channel = channel_settings()
    if OUT.resolve() != OUT or DIST.resolve() != DIST:
        raise SystemExit("构建输出目录已被重定向。")
    rustc = run("rustc", "-vV", capture=True).splitlines()
    if f"host: {TARGET}" not in rustc or os.environ.get("CARGO_BUILD_TARGET", TARGET) != TARGET:
        raise SystemExit(f"请使用 {TARGET} 版 Rust 工具链。")
    DIST.mkdir(parents=True, exist_ok=True)
    run("npm.cmd", "--prefix", "web", "run", "build")
    page = ROOT / "web/dist/index.html"
    html_digest = sha256(page)
    messages = run("cargo", "build", "--release", "--locked", "--manifest-path", "native/Cargo.toml",
                   "--message-format=json-render-diagnostics", capture=True)
    exe, loader = cargo_files(messages.splitlines(), ROOT)
    if sha256(loader) != LOADER_SHA256:
        raise SystemExit("x64 WebView2 Loader 与已核验依赖不符。升级依赖时请重新核对来源和摘要。")
    with tempfile.TemporaryDirectory(prefix="native-build-", dir=OUT) as directory:
        stage = Path(directory)
        sources = [(exe, EXE_NAME), (loader, LOADER_NAME)] + [(ROOT / name, name) for name in NOTICES]
        artifacts = []
        for source, name in sources:
            path = stage / name
            digest = sha256(source)
            shutil.copyfile(source, path)
            if sha256(path) != digest:
                raise SystemExit(f"构建输出复制后校验不一致：{name}")
            artifacts.append(path)
        check_pe(stage / EXE_NAME)
        check_privacy(stage / EXE_NAME)
        check_pe(stage / LOADER_NAME, dll=True)
        if installer:
            artifacts.append(build_msi(stage, version))
        artifacts.append(build_portable(stage, version))
        if source_sha256(ROOT) != inputs or sha256(page) != html_digest or channel_settings() != channel:
            raise SystemExit("构建期间源文件或打包配置发生变化，请重新构建。")
        report = {
            "schema": 2, "version": version, "architecture": "windows-x86_64", "target": TARGET,
            "rustc": rustc[0], "source_sha256": inputs, "web_sha256": html_digest,
            "updater_enabled": bool(channel), "channel": channel,
            "artifacts": [fingerprint(path) for path in artifacts],
        }
        text = json.dumps(report, indent=2) + "\n"
        manifest = stage / "release-manifest.json"
        manifest.write_text(text, encoding="utf-8")
        for path in artifacts:
            path.replace(DIST / path.name)
        manifest.replace(OUT / manifest.name)
    print(text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installer", action="store_true", help="同步构建当前用户 MSI 安装包")
    args = parser.parse_args()
    if sys.platform != "win32" or sys.maxsize < 2**32 or sys.version_info < (3, 12):
        raise SystemExit("需要 Windows x64 和 Python 3.12+ x64。")
    build(args.installer)


if __name__ == "__main__":
    main()
