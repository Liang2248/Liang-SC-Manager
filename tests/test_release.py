import base64
import hashlib
from io import BytesIO
import json
from pathlib import Path
import threading

import pytest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from manager.updates_core import (
    Channel, MAX_PACKAGE, MAX_METADATA, Release, UpdateError,
    canonical, check_url, download, package_name, version_parts,
)


@pytest.fixture
def signed_channel():
    private = Ed25519PrivateKey.generate()
    raw = private.public_key().public_bytes_raw()
    channel = Channel("OpenAI/SC2Manager", base64.b64encode(raw).decode())
    package = b"A synthetic unsigned test package, never executed."
    version = "0.1.1"
    manifest = {
        "version": version,
        "notes": "Synthetic update test.",
        "platforms": {"windows-x86_64": {
            "url": f"https://github.com/OpenAI/SC2Manager/releases/download/v{version}/{package_name(version)}",
            "size": len(package), "sha256": hashlib.sha256(package).hexdigest()}},
    }
    manifest["signature"] = base64.b64encode(private.sign(canonical(manifest))).decode()
    return channel, manifest, package


def test_ed25519_manifest_verifies(signed_channel):
    channel, manifest, _ = signed_channel
    release = channel.parse(json.dumps(manifest).encode())
    assert release.version == "0.1.1"
    assert release.size == manifest["platforms"]["windows-x86_64"]["size"]


def test_notes_tampering_invalidates_signature(signed_channel):
    channel, manifest, _ = signed_channel
    manifest["notes"] = "A forged note."
    with pytest.raises(UpdateError, match="签名"):
        channel.parse(json.dumps(manifest).encode())


def test_unsigned_and_malformed_manifest_fail_closed():
    channel = Channel("OpenAI/SC2Manager", base64.b64encode(Ed25519PrivateKey.generate().public_key().public_bytes_raw()).decode())
    with pytest.raises(UpdateError):
        channel.parse(b"{}")
    with pytest.raises(UpdateError):
        channel.parse(b" " * (MAX_METADATA + 1))


def test_duplicate_json_member_is_rejected(signed_channel):
    channel, manifest, _ = signed_channel
    encoded = json.dumps(manifest, separators=(",", ":")).encode()
    ambiguous = encoded.replace(b'"notes":', b'"signature":"forged","notes":', 1)
    with pytest.raises(UpdateError):
        channel.parse(ambiguous)


def test_only_exact_github_release_attachment_is_allowed(signed_channel):
    channel, manifest, _ = signed_channel
    manifest["signature"] = base64.b64encode(b"not an Ed25519 signature").decode()
    with pytest.raises(UpdateError):
        channel.parse(json.dumps(manifest).encode())
    for url in (
        "http://github.com/OpenAI/SC2Manager/releases/download/v1/file.exe",
        "https://evil.example/file.exe",
        "https://github.com.evil.example/file.exe",
        "https://example.com/releases/download/v1/file.exe",
        "https://github.com/OpenAI/SC2Manager/releases/download/v1/file.exe#ignored",
    ):
        with pytest.raises(UpdateError):
            check_url(url)
    check_url("https://github.com/OpenAI/SC2Manager/releases/download/v0.1.1/LiangSCManager-0.1.1-x64.msi")
    check_url("https://release-assets.githubusercontent.com/objects/test")


def test_verified_installer_hash(tmp_path: Path):
    content = b"synthetic data"
    installer = tmp_path / package_name("0.1.1")
    installer.write_bytes(content)
    release = Release("0.1.1", "test", "https://github.com/OpenAI/SC2Manager/releases/download/v0.1.1/" + installer.name,
                      len(content), hashlib.sha256(content).hexdigest())
    release.verify(installer)
    installer.write_bytes(b"tampered data")
    with pytest.raises(UpdateError):
        release.verify(installer)


def test_download_cancellation_cleans_partial_file(tmp_path: Path, signed_channel, monkeypatch):
    channel, manifest, _ = signed_channel
    release = channel.parse(json.dumps(manifest).encode())
    stop = threading.Event()
    stop.set()
    monkeypatch.setattr("manager.updates_core.fetch", lambda url: pytest.fail("取消后出现联网操作"))
    with pytest.raises(UpdateError):
        download(release, tmp_path, stop)
    assert list(tmp_path.iterdir()) == []


def test_interrupted_retry_and_tampering(tmp_path, signed_channel, monkeypatch):
    channel, manifest, package = signed_channel
    release = channel.parse(json.dumps(manifest).encode())
    for data in [package[:4], package + b"extra", b"!" * len(package)]:
        monkeypatch.setattr("manager.updates_core.fetch", lambda url: BytesIO(data))
        with pytest.raises(UpdateError):
            download(release, tmp_path, threading.Event())
        assert not list(tmp_path.iterdir())
    monkeypatch.setattr("manager.updates_core.fetch", lambda url: BytesIO(package))
    setup = download(release, tmp_path, threading.Event())
    assert setup.read_bytes() == package
    setup.write_bytes(b"!" * len(package))
    monkeypatch.setattr("subprocess.Popen", lambda *args, **kwargs: pytest.fail("篡改安装包被启动"))
    from manager.updates_core import launch
    with pytest.raises(UpdateError):
        launch(release, setup)


def test_versions_are_ordered_and_bounded():
    assert version_parts("0.1.10") > version_parts("0.1.9")
    with pytest.raises(UpdateError):
        version_parts("1.2.3-rc.1")
    with pytest.raises(UpdateError):
        package_name("256.0.1")
    with pytest.raises(UpdateError):
        package_name("0.0.65536")
    assert MAX_PACKAGE == 256 * 1024 * 1024
