"""Generate release metadata locally. Use python -m scripts.publish_windows."""

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from manager.updates_core import VERSION, Channel, canonical, package_name

ROOT = Path(__file__).resolve().parents[1]


def signed_manifest(channel, version, package, key, notes):
    if not notes.strip() or package.name != package_name(version):
        raise ValueError("请核对当前 MSI 文件名和发行说明。")
    with package.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    target = {"url": f"{channel.base}/download/v{version}/{package.name}",
              "size": package.stat().st_size, "sha256": digest}
    manifest = {"version": version, "notes": notes, "pub_date": datetime.now(timezone.utc).isoformat(),
                "platforms": {"windows-x86_64": target}}
    manifest["signature"] = base64.b64encode(key.sign(canonical(manifest))).decode()
    channel.parse(canonical(manifest)).verify(package)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-key", type=Path, required=True)
    parser.add_argument("--notes", required=True)
    args = parser.parse_args()
    channel = Channel()
    key_path = args.private_key.resolve(strict=True)
    if key_path.is_relative_to(ROOT):
        raise SystemExit("请在工作树外保管更新签名密钥。")
    key = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise SystemExit("需要 Ed25519 PEM 签名密钥。")
    directory = ROOT / "out" / "dist"
    package = directory / package_name(VERSION)
    payload = signed_manifest(channel, VERSION, package, key, args.notes)
    digest = payload["platforms"]["windows-x86_64"]["sha256"]
    (directory / "latest.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    package.with_suffix(".msi.sha256").write_text(f"{digest}  {package.name}\n", encoding="ascii")
    package.with_suffix(".msi.sig").write_text(payload["signature"], encoding="ascii")
    print("已在 out/dist 创建并验证签名清单。")


if __name__ == "__main__":
    main()
