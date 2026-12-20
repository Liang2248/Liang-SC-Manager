"""Create signed release metadata locally; this command never uploads artifacts."""

import argparse
import base64
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

if __package__:
    from . import package_windows as packaging, verify_windows
else:
    import package_windows as packaging
    import verify_windows


def canonical(payload):
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def release_tag(channel, version):
    if channel == "stable":
        return f"v{version}"
    if channel == "beta":
        return f"beta-v{version}"
    raise ValueError("更新通道无效。")


def signed_manifest(repository, version, package, key, notes, public_key, channel="stable"):
    if not notes.strip() or len(notes) > 4096 or package.name != packaging.package_name(version):
        raise ValueError("请核对当前 MSI 文件名和发行说明。")
    tag = release_tag(channel, version)
    entry = packaging.fingerprint(package)
    if not 1 <= entry["size"] <= packaging.MAX_PACKAGE:
        raise ValueError("安装包长度超出更新协议限制。")
    url = f"https://github.com/{repository}/releases/download/{tag}/{package.name}"
    target = {"url": url, "size": entry["size"], "sha256": entry["sha256"]}
    manifest = {"version": version, "notes": notes, "channel": channel,
                "pub_date": datetime.now(timezone.utc).isoformat(),
                "platforms": {"windows-x86_64": target}}
    data = canonical(manifest)
    signature = key.sign(data)
    public_key.verify(signature, data)
    manifest["signature"] = base64.b64encode(signature).decode("ascii")
    if len(canonical(manifest)) > 65536:
        raise ValueError("更新清单超过 64 KiB。")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-key", type=Path, required=True)
    parser.add_argument("--channel", choices=("stable", "beta"), required=True)
    notes = parser.add_mutually_exclusive_group(required=True)
    notes.add_argument("--notes")
    notes.add_argument("--notes-file", type=Path)
    args = parser.parse_args()
    config = packaging.update_config()
    packaging.channel_settings()
    if args.notes_file:
        if not args.notes_file.is_file() or args.notes_file.stat().st_size > 16384:
            raise SystemExit("请提供 UTF-8 编码的发行说明文件，且不要超过 16 KiB。")
        try:
            release_notes = args.notes_file.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raise SystemExit("发行说明必须使用 UTF-8 编码。") from None
    else:
        release_notes = args.notes
    version = packaging.version_of(packaging.ROOT)
    package = verify_windows.check_manifest()
    verify_windows.check_package(package)
    key_path = args.private_key.resolve(strict=True)
    if key_path.is_relative_to(packaging.ROOT) or not key_path.is_file():
        raise SystemExit("请在工作树外保管更新签名密钥。")
    key = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
    public = Ed25519PublicKey.from_public_bytes(
        base64.b64decode(config["channels"][args.channel]["public_key"], validate=True)
    )
    if not isinstance(key, Ed25519PrivateKey) or key.public_key().public_bytes_raw() != public.public_bytes_raw():
        raise SystemExit("私钥与当前更新通道的编译时公钥不配对。")
    payload = signed_manifest(config["repository"], version, package, key, release_notes, public, args.channel)
    digest = payload["platforms"]["windows-x86_64"]["sha256"]
    with tempfile.TemporaryDirectory(prefix="sign-", dir=packaging.OUT) as directory:
        stage = Path(directory)
        checksum = stage / (package.name + ".sha256")
        signature = stage / (package.name + ".sig")
        manifest = stage / "latest.json"
        checksum.write_text(f"{digest}  {package.name}\n", encoding="ascii")
        signature.write_text(payload["signature"], encoding="ascii")
        manifest.write_bytes(canonical(payload))
        verify_windows.check_manifest()
        if packaging.sha256(package) != digest:
            raise SystemExit("签发期间 MSI 已变化，请重新验包。")
        for path in (checksum, signature, manifest):
            path.replace(packaging.DIST / path.name)
    print(f"已在 out/dist 创建并验证 {args.channel} 通道的签名清单，未上传任何文件。")


if __name__ == "__main__":
    main()
