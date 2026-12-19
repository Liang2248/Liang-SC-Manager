import base64
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import threading
from time import monotonic, sleep
from types import SimpleNamespace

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


def test_release_publisher_rejects_inconsistent_inputs(tmp_path):
    from scripts.publish_windows import signed_manifest

    private = Ed25519PrivateKey.generate()
    channel = Channel('Example/Release', base64.b64encode(private.public_key().public_bytes_raw()).decode())
    package = tmp_path / package_name('0.1.1')
    package.write_bytes(b'synthetic MSI payload')
    with pytest.raises(ValueError):
        signed_manifest(channel, '0.1.2', package, private, 'release notes')
    with pytest.raises(ValueError):
        signed_manifest(channel, '0.1.1', package, private, ' \t\n')
    with pytest.raises(UpdateError, match='签名'):
        signed_manifest(channel, '0.1.1', package, Ed25519PrivateKey.generate(), 'release notes')


@pytest.fixture
def release_package_workspace(tmp_path, monkeypatch):
    from scripts import verify_windows
    from scripts.package_windows import source_sha256
    from manager.updates_core import VERSION

    root = tmp_path / 'workspace'
    output = root / 'out'
    distribution = output / 'dist'
    distribution.mkdir(parents=True)
    executable = distribution / 'LiangSCManager.exe'
    license_file = root / 'LICENSE'
    notices_file = root / 'THIRD_PARTY_NOTICES.md'
    installer = distribution / package_name(VERSION)
    files = (executable, license_file, notices_file, installer)
    for path in files:
        path.write_bytes(('synthetic fixture: ' + path.name).encode())
    for name in ('main.py', 'manager/update.py', 'requirements-lock.txt',
                 'scripts/package_windows.py', 'scripts/installer.wxs'):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'synthetic build input')
    report = {'version': VERSION, 'architecture': 'windows-x86_64',
              'source_sha256': source_sha256(root),
              'artifacts': [verify_windows.fingerprint(path) for path in (executable, installer)]}
    manifest = output / 'release-manifest.json'
    manifest.write_text(json.dumps(report), encoding='utf-8')
    monkeypatch.setattr(verify_windows, 'ROOT', root)
    monkeypatch.setattr(verify_windows, 'OUT', output)
    monkeypatch.setattr(verify_windows, 'DIST', distribution)
    monkeypatch.setattr(verify_windows, 'EXE', executable)
    return SimpleNamespace(verify=verify_windows, output=output, executable=executable, installer=installer,
                           payload=files[:3], report=report, manifest=manifest)


def test_windows_release_manifest_matches_exact_artifacts(release_package_workspace):
    workspace = release_package_workspace
    assert workspace.verify.check_manifest() == workspace.installer
    for path, entry in zip((workspace.executable, workspace.installer), workspace.report['artifacts'], strict=True):
        assert entry == {'name': path.name, 'size': path.stat().st_size,
                         'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


@pytest.mark.parametrize('name', ['main.py', 'manager/update.py', 'manager/new.py', 'requirements-lock.txt',
                                  'scripts/package_windows.py', 'scripts/installer.wxs', 'LICENSE',
                                  'THIRD_PARTY_NOTICES.md'])
def test_windows_release_rejects_stale_build_inputs(release_package_workspace, name):
    workspace = release_package_workspace
    path = workspace.verify.ROOT / name
    path.write_bytes(b'!' * path.stat().st_size if path.exists() else b'new module')
    with pytest.raises(SystemExit, match='重新构建'):
        workspace.verify.check_manifest()


def test_windows_build_binds_inputs_and_rejects_mid_build_change(release_package_workspace, monkeypatch):
    from scripts import package_windows

    workspace = release_package_workspace
    for attribute in ('ROOT', 'OUT', 'DIST'):
        monkeypatch.setattr(package_windows, attribute, getattr(workspace.verify, attribute))
    monkeypatch.setattr(package_windows, 'build_msi', lambda version, name: workspace.installer)
    monkeypatch.setattr(package_windows, 'run', lambda *args: None)
    package_windows.build(installer=True, console=False)
    manifest_bytes = workspace.manifest.read_bytes()
    (workspace.verify.ROOT / 'README.md').write_text('not an application input')
    assert workspace.verify.check_manifest() == workspace.installer

    def change_during_packaging(*args):
        if 'PyInstaller' in args:
            (workspace.verify.ROOT / 'manager/update.py').write_bytes(b'changed')

    monkeypatch.setattr(package_windows, 'run', change_during_packaging)
    with pytest.raises(SystemExit, match='构建期间'):
        package_windows.build(installer=True, console=False)
    assert workspace.manifest.read_bytes() == manifest_bytes
    with pytest.raises(SystemExit, match='重新构建'):
        workspace.verify.check_manifest()


@pytest.mark.parametrize('mutation', ['wrong-version', 'wrong-architecture', 'partial', 'extra-entry',
                                      'wrong-name', 'wrong-size', 'wrong-digest', 'local-file-changed',
                                      'missing-source-hash', 'removed-module'])
def test_windows_release_manifest_rejects_mismatched_artifacts(release_package_workspace, mutation):
    workspace = release_package_workspace
    report = workspace.report
    if mutation == 'wrong-version':
        report['version'] += '.invalid'
    elif mutation == 'wrong-architecture':
        report['architecture'] = 'windows-x86'
    elif mutation == 'partial':
        report['artifacts'].pop()
    elif mutation == 'extra-entry':
        report['artifacts'].append(dict(report['artifacts'][0]))
    elif mutation == 'wrong-name':
        report['artifacts'][0]['name'] = 'LiangSCManager-console.exe'
    elif mutation == 'wrong-size':
        report['artifacts'][1]['size'] += 1
    elif mutation == 'wrong-digest':
        report['artifacts'][0]['sha256'] = '0' * 64
    elif mutation == 'local-file-changed':
        workspace.executable.write_bytes(b'!' * workspace.executable.stat().st_size)
    elif mutation == 'missing-source-hash':
        report.pop('source_sha256')
    elif mutation == 'removed-module':
        (workspace.verify.ROOT / 'manager/update.py').unlink()
    workspace.manifest.write_text(json.dumps(report), encoding='utf-8')
    with pytest.raises(SystemExit):
        workspace.verify.check_manifest()


@pytest.mark.parametrize('mutation', ['valid', 'missing', 'extra', 'changed', 'duplicate'])
def test_windows_msi_payload_requires_exact_files_and_contents(release_package_workspace, mutation):
    workspace = release_package_workspace
    stage = workspace.output / 'synthetic-extraction'
    stage.mkdir()
    (stage / workspace.installer.name).write_bytes(b'synthetic MSI administrative-copy marker')
    application = stage / 'Programs' / 'LiangSCManager'
    application.mkdir(parents=True)
    for path in workspace.payload:
        if mutation == 'missing' and path == workspace.executable:
            continue
        content = path.read_bytes()
        if mutation == 'changed' and path == workspace.executable:
            content = b'!' * len(content)
        (application / path.name).write_bytes(content)
    if mutation == 'extra':
        (application / 'unlisted.dat').write_bytes(b'unlisted installer payload')
    elif mutation == 'duplicate':
        extra = stage / 'unexpected-copy'
        extra.mkdir()
        (extra / 'LICENSE').write_bytes((application / 'LICENSE').read_bytes())
    if mutation == 'valid':
        workspace.verify.check_payload(stage, workspace.installer)
    else:
        with pytest.raises(SystemExit):
            workspace.verify.check_payload(stage, workspace.installer)


@pytest.fixture
def update_panel(signed_channel, monkeypatch, tmp_path):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication, QWidget
    from manager import update

    app = QApplication.instance() or QApplication([])
    host = QWidget()
    host.data_dir = tmp_path
    settings = {'update_mode': 1, 'update_checked': 123}
    host.store = SimpleNamespace(get=settings.get, set=settings.__setitem__)
    host.status = lambda message: None
    monkeypatch.setattr(update, 'Channel', lambda: signed_channel[0])
    monkeypatch.setattr(update, 'Thread', lambda **kwargs: SimpleNamespace(start=lambda: None))
    monkeypatch.setattr(update, 'time', SimpleNamespace(time=lambda: 100000))
    panel = update.UpdatePanel(host)
    try:
        yield panel, settings
    finally:
        panel.safe_exit()
        host.deleteLater()
        app.processEvents()


def test_check_failure_and_cancel_do_not_delay_retry(update_panel):
    panel, settings = update_panel
    panel._automatic()
    assert panel.busy and settings['update_checked'] == 123
    panel._finish(panel.generation, None, '断网')
    panel._automatic()
    assert panel.busy
    cancelled = panel.generation
    panel._click()
    panel._finish(cancelled, None, '')
    assert not panel.busy and settings['update_checked'] == 123
    panel._automatic()
    panel._finish(panel.generation, None, '')
    assert settings['update_checked'] == 100000
    panel._automatic()
    assert not panel.busy


def test_signed_update_marks_check_not_download(update_panel, signed_channel):
    panel, settings = update_panel
    channel, manifest, _ = signed_channel
    release = channel.parse(json.dumps(manifest).encode())
    panel.mode.setCurrentIndex(2)
    assert panel.busy
    panel._finish(panel.generation, release, '')
    assert panel.busy and settings['update_checked'] == 100000
    panel._finish(panel.generation, None, '下载失败')
    assert panel.action.text() == '重试下载'
    panel._click()
    assert panel.busy
    panel._finish(panel.generation, Path('synthetic.msi'), '')
    assert panel.install_on_exit
    panel._click()
    assert not panel.install_on_exit


def test_early_shutdown_cancels_startup_and_hourly_checks(update_panel, monkeypatch):
    panel, settings = update_panel
    assert panel.timer.isActive() and panel.timer.interval() == 5000
    panel.safe_exit()
    assert not panel.timer.isActive()
    monkeypatch.setattr(panel.host.store, 'get', lambda *args: pytest.fail('退出后不应继续读取数据库'))
    panel._automatic()
    assert not panel.busy and settings['update_checked'] == 123


@pytest.mark.parametrize('mode', [0, 1, 2])
def test_published_update_through_worker_and_qt(monkeypatch, tmp_path, mode):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication, QWidget
    from manager import update, updates_core
    from manager.store import Store
    from scripts.publish_windows import signed_manifest

    app = QApplication.instance() or QApplication([])
    private = Ed25519PrivateKey.generate()
    channel = Channel('Example/Release', base64.b64encode(private.public_key().public_bytes_raw()).decode())
    package = tmp_path / package_name('0.1.1')
    package.write_bytes(b'synthetic MSI payload, never executed')
    manifest = signed_manifest(channel, '0.1.1', package, private, '测试更新说明')
    latest = f'{channel.base}/latest/download/latest.json'
    attachment = f'{channel.base}/download/v0.1.1/{package.name}'
    responses = {latest: canonical(manifest), attachment: package.read_bytes()}
    requests = []
    launches = []
    notices = []
    errors = []

    def fetch(url):
        requests.append((url, threading.current_thread()))
        return BytesIO(responses[url])

    def wait_for_worker():
        deadline = monotonic() + 5
        while panel.busy and monotonic() < deadline and not errors:
            app.processEvents()
            sleep(0.01)
        assert not errors and not panel.busy

    monkeypatch.setattr('sys.excepthook', lambda kind, error, traceback: errors.append(error))
    monkeypatch.setattr(updates_core, 'VERSION', '0.1.0')
    monkeypatch.setattr(updates_core, 'fetch', fetch)
    monkeypatch.setattr(update, 'Channel', lambda: channel)
    monkeypatch.setattr(update, 'launch', lambda *args: launches.append(args))
    host = QWidget()
    host.status = notices.append
    host.data_dir = tmp_path / 'user'
    host.store = Store(host.data_dir)
    host.store.set('update_mode', mode)
    panel = update.UpdatePanel(host)
    try:
        panel._automatic()
        assert panel.timer.interval() == 3600_000
        if mode == 0:
            assert not panel.busy and not requests
            panel.action.click()
        wait_for_worker()
        assert host.store.get('update_checked') > 0
        if mode != 2:
            assert [url for url, thread in requests] == [latest]
            assert panel.action.text() == '下载更新' and panel.installer is None
            panel.action.click()
            wait_for_worker()
        assert [url for url, thread in requests] == [latest, attachment]
        assert all(thread is not threading.main_thread() for url, thread in requests)
        assert panel.installer.read_bytes() == package.read_bytes()
        assert panel.release.notes in panel.message.text() and len(notices) == 2
        assert panel.install_on_exit == (mode == 2) and not launches
    finally:
        panel.safe_exit()
        host.store.close()
        host.deleteLater()
        app.processEvents()
    assert not panel.timer.isActive() and not errors
    assert launches == ([(panel.release, panel.installer)] if mode == 2 else [])
