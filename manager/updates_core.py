"""Signed GitHub release manifests and bounded installer downloads."""

import base64
import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess
import tempfile
import time
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .paths import require_local

VERSION = "0.1.0"
REPOSITORY = ""
PUBLIC_KEY_B64 = ""
MAX_METADATA = 65536
MAX_PACKAGE = 256 * 1024 * 1024
RELEASE_HOSTS = {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}


class UpdateError(Exception):
    pass


def version_parts(value):
    if not isinstance(value, str) or not re.fullmatch(r"(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}", value):
        raise UpdateError("版本格式有误。")
    major, minor, patch = map(int, value.split("."))
    if major > 255 or minor > 255 or patch > 65535:
        raise UpdateError("版本号超出安装器范围。")
    return major, minor, patch


def package_name(version):
    version_parts(version)
    return f"LiangSCManager-{version}-x64.msi"


def canonical(payload):
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate release metadata key")
        result[key] = value
    return result


def check_url(url):
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc not in RELEASE_HOSTS or parts.fragment or "\\" in url:
        raise UpdateError("更新链接不在许可范围内。")


class ReleaseRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    check_url(url)
    request = Request(url, headers={"User-Agent": "LiangSCManager-Updater/1", "Accept-Encoding": "identity"})
    return build_opener(ReleaseRedirect()).open(request, timeout=15)


@dataclass(frozen=True)
class Release:
    version: str
    notes: str
    url: str
    size: int
    digest: str

    def verify(self, path):
        require_local(path)
        if path.is_symlink() or path.stat().st_size != self.size:
            raise UpdateError("安装包大小有误，请重试。")
        with path.open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
        if digest != self.digest:
            raise UpdateError("安装包校验失败，请重新下载。")


class Channel:
    def __init__(self, repo=REPOSITORY, public_key=PUBLIC_KEY_B64):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}", repo):
            raise UpdateError("当前构建未配置发布仓库。")
        self.base = f"https://github.com/{repo}/releases"
        try:
            self.key = Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key, validate=True))
        except ValueError as exc:
            raise UpdateError("当前构建未配置有效的更新公钥。") from exc

    def parse(self, data):
        if len(data) > MAX_METADATA:
            raise UpdateError("版本清单超出大小限制。")
        try:
            payload = json.loads(data.decode("utf-8"), object_pairs_hook=unique_object)
            signature = base64.b64decode(payload.pop("signature"), validate=True)
            self.key.verify(signature, canonical(payload))
            version = payload["version"]
            target = payload["platforms"]["windows-x86_64"]
            release = Release(version, payload["notes"], target["url"], target["size"], target["sha256"])
            expected = f"{self.base}/download/v{version}/{package_name(version)}"
            if release.url != expected or not isinstance(release.notes, str) or len(release.notes) > 4096:
                raise ValueError()
            if type(release.size) is not int or not 0 < release.size <= MAX_PACKAGE:
                raise ValueError()
            if not re.fullmatch("[0-9a-f]{64}", release.digest):
                raise ValueError()
            return release
        except (InvalidSignature, ValueError, TypeError, KeyError, AttributeError, RecursionError) as exc:
            raise UpdateError("版本清单或签名校验失败。") from exc

    def check(self):
        with fetch(f"{self.base}/latest/download/latest.json") as response:
            release = self.parse(response.read(MAX_METADATA + 1))
        if version_parts(release.version) > version_parts(VERSION):
            return release
        return None


def download(release, directory, cancelled):
    if cancelled.is_set():
        raise UpdateError("更新下载已取消。")
    require_local(directory, missing=True).mkdir(parents=True, exist_ok=True)
    require_local(directory)
    start = time.monotonic()
    with tempfile.NamedTemporaryFile(prefix="setup-", suffix=".part", dir=directory, delete=False) as output:
        partial = Path(output.name)
    try:
        with fetch(release.url) as response, partial.open("wb") as output:
            while True:
                if cancelled.is_set() or time.monotonic() - start > 900:
                    raise UpdateError("下载已取消或超时。")
                block = response.read(256 * 1024)
                if not block:
                    break
                if output.tell() + len(block) > release.size:
                    raise UpdateError("下载内容超过签名标注的大小。")
                output.write(block)
            output.flush()
            os.fsync(output.fileno())
        release.verify(partial)
        final = directory / package_name(release.version)
        if cancelled.is_set():
            raise UpdateError("更新下载已取消。")
        require_local(final, missing=True)
        partial.replace(final)
        return final
    finally:
        partial.unlink(missing_ok=True)


def launch(release, path):
    if path.name != package_name(release.version) or version_parts(release.version) <= version_parts(VERSION):
        raise UpdateError("安装版本与已验证的更新不一致。")
    release.verify(path)
    installer = Path(os.environ["SystemRoot"]) / "System32" / "msiexec.exe"
    subprocess.Popen([str(installer), "/i", str(path.absolute()), "/norestart"], close_fds=True)
