from __future__ import annotations

import ctypes
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import threading
import time
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QLabel, QMessageBox, QPlainTextEdit,
    QVBoxLayout, QWidget,
)

from .defaults import config_path, reference, target_scheme, validate_switch
from .hotkeys_model import Scheme, guard_delete, read_small
from .library import PROFILE, file_identity, format_size, signature, uid
from .paths import require_local


@dataclass(frozen=True)
class Change:
    path: Path
    data: bytes | None
    expected: str | None
    backup_only: bool = False
    origin: str | None = None
    scheme_digest: str | None = None


@dataclass(frozen=True)
class FileState:
    digest: str | None
    stamp: str = ''
    size: int = 0


@dataclass(frozen=True)
class Item:
    change: Change
    state: FileState
    after: str | None
    external: bool

    def manifest(self, root: Path) -> dict:
        relative = self.change.path.name if self.external else str(self.change.path.relative_to(root))
        return dict(path=relative, before=self.state.digest, after=self.after, size=self.state.size,
                    backup_only=self.change.backup_only, external=self.external, applied=False)


GAME_PROCESSES = {'sc2.exe', 'sc2_x64.exe', 'starcraft ii.exe', 'sc2switcher.exe',
                  'sc2switcher_x64.exe', 'sc2editor.exe', 'sc2editor_x64.exe'}
EXTENSIONS = {'.sc2hotkeys', '.sc2replay', '.sc2save', '.sc2bank'}
MAX_CHANGES = 2000
PLAN_LIFETIME = 180
_lock = threading.Lock()


def _check_game():
    if os.name != 'nt':
        raise OSError('当前系统无法核实游戏状态。')
    from ctypes import wintypes as win

    class Process(ctypes.Structure):
        _fields_ = [('dwSize', win.DWORD), ('usage', win.DWORD), ('pid', win.DWORD),
                    ('heap', ctypes.c_size_t), ('module', win.DWORD), ('threads', win.DWORD),
                    ('parent', win.DWORD), ('priority', win.LONG), ('flags', win.DWORD),
                    ('name', win.WCHAR * 260)]

    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateToolhelp32Snapshot.restype = win.HANDLE
    snapshot = kernel.CreateToolhelp32Snapshot(2, 0)
    if snapshot in (None, ctypes.c_void_p(-1).value):
        raise OSError('无法确认游戏已退出，请稍后重试。')
    handle = win.HANDLE(snapshot)
    try:
        process = Process()
        process.dwSize = ctypes.sizeof(process)
        if not kernel.Process32FirstW(handle, ctypes.byref(process)):
            raise OSError('无法读取进程列表。')
        while True:
            if process.name.casefold() in GAME_PROCESSES:
                raise OSError('请先正常退出游戏及编辑器，再重新预览。')
            if not kernel.Process32NextW(handle, ctypes.byref(process)):
                if ctypes.get_last_error() != 18:
                    raise OSError('进程列表读取中断。')
                return
    finally:
        kernel.CloseHandle(handle)


def _check_writable(path: Path):
    if not os.access(path, os.W_OK):
        raise OSError(f'{path.name} 只读，请检查权限。')
    if os.name == 'nt':
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateFileW.restype = ctypes.c_void_p
        handle = kernel.CreateFileW(str(path), 0x80010000, 0, None, 3, 0, None)
        if handle in (None, ctypes.c_void_p(-1).value):
            raise OSError(f'{path.name} 正在使用或禁止替换。')
        kernel.CloseHandle(ctypes.c_void_p(handle))


def _state(path: Path) -> FileState:
    require_local(path, missing=True)
    try:
        before = path.lstat()
    except FileNotFoundError:
        return FileState(None)
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise OSError('需要普通本地文件，请移除链接或改选其他文件。')
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    if signature(before) != signature(require_local(path).stat()):
        raise OSError(f'读取期间 {path.name} 已更改。')
    return FileState(digest, signature(before), before.st_size)


def fingerprint(path: Path) -> str | None:
    return _state(path).digest


def _protected(root: Path, path: Path, *, switching=False):
    require_local(root)
    require_local(path, missing=True)
    parts = path.relative_to(root).parts
    if switching and len(parts) == 3 and path == config_path(root, parts[1]):
        return
    suffix = path.suffix.casefold()
    if len(parts) >= 2 and parts[0].casefold() == 'banks' and suffix == '.sc2bank':
        return
    if len(parts) >= 4 and parts[0].casefold() == 'accounts':
        require_local(root / parts[0] / parts[1])
        if len(parts) == 4 and parts[2].casefold() == 'hotkeys' and suffix == '.sc2hotkeys':
            return
        if len(parts) >= 5 and PROFILE.fullmatch(parts[2]):
            require_local(root / parts[0] / parts[1] / parts[2])
            accepted = {'replays': '.sc2replay', 'banks': '.sc2bank', 'saves': '.sc2save'}
            if suffix == accepted.get(parts[3].casefold()):
                return
    raise ValueError('目标不属于当前游戏的录像、存档或快捷键目录。')


def _check_item(root: Path, item: Item):
    change = item.change
    path = change.path
    if not item.external:
        _protected(root, path, switching=bool(change.scheme_digest))
        if change.scheme_digest:
            validate_switch(path, change.data, change.scheme_digest)
    if _state(path) != item.state:
        raise OSError(f'{path.name} 已变化，请重新预览。')
    if not change.backup_only and change.expected:
        _check_writable(path)
        if change.data is None and path.suffix.casefold() == '.sc2hotkeys':
            guard_delete(root, path)


def _plan(root: Path, data_dir: Path, changes: list[Change], external: tuple[Path, ...]) -> list[Item]:
    if not 0 < len(changes) <= MAX_CHANGES:
        raise ValueError(f'每次选择 1 至 {MAX_CHANGES} 个文件。')
    seen = set()
    items = []
    for change in changes:
        if not isinstance(change.data, (bytes, type(None))) or not isinstance(change.backup_only, bool):
            raise ValueError('文件变更数据或备份类型无效。')
        if (change.expected is not None
                and (not isinstance(change.expected, str) or not re.fullmatch('[0-9a-f]{64}', change.expected))):
            raise ValueError('原文件摘要必须是 SHA256 十六进制值。')
        if change.backup_only and (change.data is not None or change.expected is None):
            raise ValueError('仅备份操作需要已存在的原文件，并且不得替换内容。')
        path = require_local(change.path, missing=True)
        key = os.path.normcase(path)
        if key in seen:
            raise ValueError('操作包含重复目标。')
        seen.add(key)
        if path.is_relative_to(data_dir):
            raise ValueError('请勿将游戏资料导出到应用数据目录。')
        export = path in external
        if export:
            if path.is_relative_to(root) or change.expected or change.data is None or change.backup_only:
                raise ValueError('导出仅可在游戏资料目录外新建文件。')
            if path.suffix.casefold() not in EXTENSIONS:
                raise ValueError('请保留原始扩展名。')
        else:
            _protected(root, path, switching=bool(change.scheme_digest))
        if change.scheme_digest:
            if export or len(changes) != 1 or path.name.casefold() != 'variables.txt':
                raise ValueError('配置切换必须单独执行。')
            validate_switch(path, change.data, change.scheme_digest)
        state = _state(path)
        if state.digest != change.expected:
            raise OSError(f'{path.name} 已存在或文件内容已更改，请重新选择。')
        if change.backup_only:
            if not state.digest:
                raise OSError('找不到要备份的原件。')
            after = state.digest
        else:
            after = hashlib.sha256(change.data).hexdigest() if change.data is not None else None
            if state.digest == after:
                continue
        items.append(Item(change, state, after, export))
    if not items:
        raise ValueError('文件内容一致，无需更改。')
    return sorted(items, key=lambda item: item.after is None)


def _preview(item: Item) -> str:
    change = item.change
    if change.backup_only:
        action = '仅备份'
    elif item.after is None:
        action = '移入备份'
    elif change.expected is None:
        action = '新建'
    else:
        action = '替换'
    lines = [f'{action}  {change.path}']
    size_after = item.state.size if change.backup_only else len(change.data or b'')
    lines.append(f'{format_size(item.state.size)} → {format_size(size_after)}  ·  '
                 f'{(change.expected or "无")[:12]} → {(item.after or "无")[:12]}')
    if change.scheme_digest:
        before, after = validate_switch(change.path, change.data, change.scheme_digest)
        lines.append(f'hotkeyprofile  {before} → {after}')
    if change.path.suffix.casefold() == '.sc2hotkeys' and change.data is not None:
        try:
            scheme = Scheme(change.data)
            if change.expected:
                old = Scheme(read_small(change.path))
                lines.extend(old.compare(scheme))
            else:
                lines.extend(f'{entry.label} = {entry.value or "〈显式空值〉"}' for entry in scheme.bindings)
            if scheme.reason:
                lines.append(scheme.reason)
        except ValueError:
            lines.append('仅按原始文件整体处理，无法比较命令。')
    return '\n'.join(lines)


def _confirm(host, title: str, items: list[Item], backup_dir: Path) -> bool:
    dialog = QDialog(host)
    dialog.setWindowTitle('核对文件变更')
    dialog.resize(710, 480)
    layout = QVBoxLayout(dialog)
    heading = QLabel()
    heading.setTextFormat(Qt.TextFormat.PlainText)
    heading.setObjectName('heading')
    heading.setWordWrap(True)
    heading.setText(f'{title}  ·  {len(items)} 项')
    layout.addWidget(heading)
    text = QPlainTextEdit()
    text.setReadOnly(True)
    overview = '\n\n'.join(_preview(item) for item in items)
    if any(item.state.digest for item in items):
        overview = f'原件备份目录  {backup_dir}\n\n' + overview
    text.setPlainText(overview)
    layout.addWidget(text, 1)
    buttons = QDialogButtonBox()
    cancel = buttons.addButton('取消', QDialogButtonBox.ButtonRole.RejectRole)
    cancel.setDefault(True)
    confirm = buttons.addButton('确认执行', QDialogButtonBox.ButtonRole.AcceptRole)
    confirm.setAutoDefault(False)
    confirm.setObjectName('primary')
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    return dialog.exec() == QDialog.DialogCode.Accepted


def _persist(path: Path, record: dict):
    require_local(path, missing=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, suffix='.tmp')
    try:
        with os.fdopen(handle, 'w', encoding='utf-8') as stream:
            json.dump(record, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def _space(data_dir: Path, items: list[Item]):
    needed = Counter({data_dir.anchor: 1024 * 1024})
    for item in items:
        needed[data_dir.anchor] += item.state.size + 8192
        if not item.change.backup_only and item.change.data is not None:
            needed[item.change.path.anchor] += len(item.change.data) + 8192
    for drive, size in needed.items():
        if shutil.disk_usage(drive).free < size:
            raise OSError(f'{drive} 空间不足，至少需要 {format_size(size)}。')


def _backup(item: Item, target: Path):
    require_local(target.parent, missing=True).mkdir(parents=True, exist_ok=True)
    require_local(target, missing=True)
    with require_local(item.change.path).open('rb') as source, target.open('xb') as stream:
        shutil.copyfileobj(source, stream, 1024 * 1024)
        stream.flush()
        os.fsync(stream.fileno())
    if fingerprint(target) != item.state.digest:
        raise OSError('备份校验失败，请检查备份位置。')


def _commit_file(root: Path, item: Item):
    change = item.change
    path = change.path
    if change.data is None:
        _check_item(root, item)
        path.unlink()
        return
    require_local(path.parent, missing=True).mkdir(parents=True, exist_ok=True)
    require_local(path.parent)
    handle, temporary = tempfile.mkstemp(prefix='.sc2-', suffix='.tmp', dir=path.parent)
    temp = Path(temporary)
    try:
        with os.fdopen(handle, 'wb') as stream:
            stream.write(change.data)
            stream.flush()
            os.fsync(stream.fileno())
        if fingerprint(temp) != item.after:
            raise OSError('临时副本校验失败。')
        _check_item(root, item)
        if item.state.digest:
            os.replace(temp, path)
        elif os.name == 'nt':
            os.rename(temp, path)
        else:
            os.link(temp, path)
    finally:
        require_local(temp, missing=True).unlink(missing_ok=True)


def _execute(host, title: str, changes: list[Change], external: tuple[Path, ...]) -> bool:
    root = require_local(host.root)
    data_dir = require_local(host.data_dir, missing=True)
    if data_dir.is_relative_to(root):
        raise ValueError('应用目录需要与游戏资料目录分开。')
    items = _plan(root, data_dir, changes, external)
    if any(item.change.scheme_digest and item.change.path != config_path(root, host.account) for item in items):
        raise ValueError('请切换到配置所属账号。')
    identifier = uuid.uuid4().hex
    backup_dir = data_dir / 'backups' / identifier
    log = data_dir / 'operations' / (identifier + '.json')
    scope = host.account, getattr(host, 'profile', None)
    start = time.monotonic()
    if not _confirm(host, title, items, backup_dir):
        return False
    if (time.monotonic() - start > PLAN_LIFETIME or host.root != root or host.data_dir != data_dir
            or scope != (host.account, getattr(host, 'profile', None))):
        raise ValueError('预览已过期或资料范围已变化，请重新预览。')
    protected_write = any(not item.external and not item.change.backup_only for item in items)
    if protected_write:
        _check_game()
    _space(data_dir, items)
    for item in items:
        _check_item(root, item)
    require_local(log.parent, missing=True).mkdir(parents=True, exist_ok=True)
    record = dict(version=1, id=identifier, title=title, state='backing_up', root=uid(os.path.normcase(root)),
                  created_at=datetime.now(timezone.utc).isoformat(), items=[item.manifest(root) for item in items])
    store = getattr(host, 'store', None)
    for item, info in zip(items, record['items']):
        if item.change.scheme_digest:
            info['switch'] = True
    if store is not None:
        for item, info in zip(items, record['items']):
            path = item.change.path
            if item.state.digest and path.suffix.casefold() in ('.sc2replay', '.sc2bank'):
                identity = file_identity(path, require_local(path).lstat())
                info['origin'] = store.get('origin:' + identity, identity)
    _persist(log, record)
    for item, info in zip(items, record['items']):
        if item.state.digest:
            _backup(item, backup_dir / info['path'])
    record['state'] = 'applying'
    _persist(log, record)
    for item in items:
        _check_item(root, item)
    copies = {}
    for item, info in zip(items, record['items']):
        if not item.change.backup_only:
            if not item.external:
                _check_game()
            if item.after is None and item.state.digest in copies:
                if any(fingerprint(path) != item.state.digest for path in copies[item.state.digest]):
                    raise OSError('副本已变化，已保留源文件。')
            _commit_file(root, item)
            if fingerprint(item.change.path) != item.after:
                raise OSError('回读校验失败，请检查恢复记录。')
            if item.after is not None:
                copies.setdefault(item.after, []).append(item.change.path)
                if item.change.origin and store is not None and not item.external:
                    path = item.change.path
                    identity = file_identity(path, require_local(path).lstat())
                    store.set('origin:' + identity, item.change.origin)
        info['applied'] = True
        _persist(log, record)
    record['state'] = 'completed'
    _persist(log, record)
    return True


def transact(host, title: str, changes: list[Change], *, external: tuple[Path, ...] = ()) -> bool:
    if not _lock.acquire(blocking=False):
        host.status('请等待当前文件操作结束。')
        return False
    try:
        if not _execute(host, title, changes, external):
            return False
        host.status('已完成，原件备份可在设置的「恢复记录」中查看。')
        return True
    except (OSError, ValueError) as error:
        message = f'已停止后续操作。{error}\n如有部分文件已提交，请在设置中查看恢复记录。'
        host.status(message)
        if isinstance(host, QWidget):
            QMessageBox.warning(host, '操作未完成', message)
        return False
    finally:
        _lock.release()


def _load(host, identifier: str) -> dict:
    if not re.fullmatch('[0-9a-f]{32}', identifier):
        raise ValueError('操作标识无效。')
    path = require_local(host.data_dir / 'operations' / (identifier + '.json'))
    if path.stat().st_size > 32 * 1024 * 1024:
        raise ValueError('操作清单过大。')
    record = json.loads(path.read_text(encoding='utf-8'))
    if (not isinstance(record, dict) or record.get('id') != identifier or record.get('version') != 1
            or record.get('state') not in ('completed', 'applying', 'backing_up')
            or not isinstance(record.get('title'), str) or not isinstance(record.get('created_at'), str)
            or not re.fullmatch('[0-9a-f]{64}', record.get('root', ''))
            or not isinstance(record.get('items'), list) or not 1 <= len(record['items']) <= MAX_CHANGES):
        raise ValueError('清单格式异常。')
    for item in record['items']:
        if (not isinstance(item['path'], str) or not item['path'] or Path(item['path']).anchor
                or '..' in Path(item['path']).parts or type(item['size']) is not int or item['size'] < 0
                or any(type(item[key]) is not bool for key in ('external', 'backup_only', 'applied'))
                or any(item[key] is not None and not re.fullmatch('[0-9a-f]{64}', item[key]) for key in ('before', 'after'))):
            raise ValueError('清单条目异常。')
    return record


def operations(host) -> list[dict]:
    directory = require_local(host.data_dir / 'operations', missing=True)
    records = []
    for path in directory.glob('*.json'):
        try:
            records.append(_load(host, path.stem))
        except (ValueError, TypeError, OSError, KeyError):
            records.append(dict(id=path.stem, title='无法读取的记录', state='corrupt', created_at='', items=[]))
    return sorted(records, key=lambda record: record['created_at'], reverse=True)


def inspect_item(host, record: dict, item: dict) -> tuple[str, bool, str | None]:
    if item['external']:
        return ('外部导出已完成' if item['applied'] else '请核对导出目录'), False, None
    if record['root'] != uid(os.path.normcase(host.root)):
        return '请切回原资料目录', False, None
    if record['state'] == 'backing_up':
        return '备份阶段中断，原件未提交', False, None
    path = host.root / item['path']
    switching = item.get('switch') is True
    _protected(host.root, path, switching=switching)
    if switching and (not host.account or path != config_path(host.root, host.account)):
        return '请先切换到配置所属账号', False, None
    current = fingerprint(path)
    if item['backup_only']:
        if current == item['before']:
            return '与备份一致', False, current
        return ('可恢复缺失文件' if current is None else '现有版本不同，需再次确认'), True, current
    if current == item['before']:
        return '已恢复或未提交', False, current
    if current == item['after']:
        return '已提交，支持撤销', True, current
    return '有外部改动，已保护', False, current


def restore(host, identifier: str, selected: dict[int, str | None]) -> bool:
    record = _load(host, identifier)
    changes = []
    for index, current in selected.items():
        if type(index) is not int or not 0 <= index < len(record['items']):
            raise ValueError('恢复项目编号无效。')
        if current is not None and (not isinstance(current, str)
                                    or not re.fullmatch('[0-9a-f]{64}', current)):
            raise ValueError('当前文件摘要格式无效。')
        item = record['items'][index]
        status, allowed, actual = inspect_item(host, record, item)
        if not allowed or actual != current:
            raise OSError(f'请刷新后重选。{status}')
        data = None
        if item['before'] is not None:
            path = require_local(host.data_dir / 'backups' / identifier / item['path'])
            if path.stat().st_size != item['size'] or path.stat().st_size > 512 * 1024 * 1024:
                raise OSError('备份长度异常或超过 512 MiB。')
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() != item['before']:
                raise OSError('备份内容校验失败，已停止。')
        origin = item.get('origin')
        if origin is not None and (not isinstance(origin, str) or not re.fullmatch('[0-9a-f]{64}', origin)):
            raise ValueError('备份中的文件身份无效。')
        target = host.root / item['path']
        scheme_digest = None
        if item.get('switch') is True:
            scheme_digest = target_scheme(target, reference(data).name)
        changes.append(Change(target, data, current, origin=origin, scheme_digest=scheme_digest))
    if transact(host, '恢复所选版本', changes):
        host.rescan()
        return True
    return False
