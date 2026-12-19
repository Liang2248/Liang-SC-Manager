from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
import hashlib
import os
from pathlib import Path
import re
import stat
from threading import Event

from .paths import check_attributes, installation, require_local, Unavailable

PROFILE = re.compile(r'([0-9]+)-S2-([0-9]+)-([0-9]+)', re.I)
REGIONS = {'1': '美服', '2': '欧服', '3': '亚服', '5': '国服'}


def uid(*parts) -> str:
    return hashlib.sha256('\0'.join(str(part) for part in parts).encode('utf-8', 'surrogatepass')).hexdigest()


def format_size(size: int) -> str:
    for unit in ('B', 'KiB', 'MiB', 'GiB'):
        if size < 1024 or unit == 'GiB':
            return f'{size:,} B' if unit == 'B' else f'{size:.1f} {unit}'
        size /= 1024


@dataclass(frozen=True)
class Entry:
    path: Path
    account: str | None
    profile: str | None
    kind: str
    group: str
    size: int
    modified: int
    identity: str
    stamp: str

    @property
    def timestamp(self):
        return datetime.fromtimestamp(self.modified / 1e9).strftime('%Y-%m-%d %H:%M')

    @property
    def scope(self):
        return self.account, self.profile

    def verify(self):
        info = require_local(self.path).stat()
        if not stat.S_ISREG(info.st_mode) or signature(info) != self.stamp:
            raise OSError('文件已被替换或修改，请重新扫描')
        return self.path


def file_identity(path, info):
    return uid(os.path.normcase(path), info.st_dev, info.st_ino, getattr(info, 'st_birthtime_ns', 0))


def signature(info):
    return f'{info.st_dev}:{info.st_ino}:{info.st_size}:{info.st_mtime_ns}'


@dataclass
class Library:
    root: Path
    accounts: list[str] = field(default_factory=list)
    profiles: list[tuple[str, str]] = field(default_factory=list)
    hotkeys: list[Path] = field(default_factory=list)
    replays: list[Entry] = field(default_factory=list)
    saves: list[Entry] = field(default_factory=list)
    issues: Counter = field(default_factory=Counter)
    install: Path | None = None


def scan(root: Path, cancel: Event | None = None) -> Library:
    result = Library(root)
    cancel = cancel or Event()

    def problem(error):
        if isinstance(error, Unavailable):
            result.issues[str(error)] += 1
        elif isinstance(error, PermissionError):
            result.issues['权限不足，请检查目录访问权限'] += 1
        else:
            result.issues['部分文件或目录不可用，请重扫'] += 1

    def children(folder, optional=False):
        try:
            require_local(folder)
            with os.scandir(folder) as items:
                for item in items:
                    if cancel.is_set():
                        return
                    try:
                        info = item.stat(follow_symlinks=False)
                        check_attributes(info)
                        yield Path(item.path), info
                    except OSError as error:
                        problem(error)
        except FileNotFoundError:
            if not optional:
                result.issues['未找到游戏文档或 Accounts，请在设置中选择目录'] += 1
        except OSError as error:
            problem(error)

    def directories(folder):
        return sorted(path for path, info in children(folder) if stat.S_ISDIR(info.st_mode))

    def collect(start, account, profile, extension):
        pending = [start]
        while pending and not cancel.is_set():
            folder = pending.pop()
            for path, info in children(folder, folder == start):
                if stat.S_ISDIR(info.st_mode):
                    pending.append(path)
                    continue
                if not stat.S_ISREG(info.st_mode) or path.suffix.lower() != extension:
                    continue
                if extension == '.sc2hotkeys':
                    if folder == start:
                        result.hotkeys.append(path)
                    continue
                parts = folder.relative_to(start).parts
                group = parts[0] if parts else ''
                target = result.saves
                if extension == '.sc2replay':
                    target = result.replays
                    kind = {'multiplayer': '多人目录', 'campaign': '战役目录'}.get(group.casefold(), '其他目录')
                elif extension == '.sc2save':
                    kind = '普通存档'
                elif account is None:
                    kind = '根目录'
                elif any(part.casefold() == 'backup' for part in parts):
                    kind = '备份'
                elif not parts:
                    kind = '直属'
                else:
                    kind = '分组' if len(parts) == 1 else '其他目录'
                try:
                    info = path.lstat()
                    check_attributes(info)
                    if not stat.S_ISREG(info.st_mode):
                        continue
                except OSError as error:
                    problem(error)
                    continue
                identity = file_identity(path, info)
                target.append(Entry(path, account, profile, kind, group, info.st_size,
                                    info.st_mtime_ns, identity, signature(info)))

    result.install = installation(root)
    for account in directories(root / 'Accounts'):
        if cancel.is_set():
            break
        result.accounts.append(account.name)
        for profile in directories(account):
            if not PROFILE.fullmatch(profile.name):
                continue
            result.profiles.append((account.name, profile.name))
            for folder, ext in [('Replays', '.sc2replay'), ('Saves', '.sc2save'), ('Banks', '.sc2bank')]:
                collect(profile / folder, account.name, profile.name, ext)
        collect(account / 'Hotkeys', account.name, None, '.sc2hotkeys')
    collect(root / 'Banks', None, None, '.sc2bank')
    for records in (result.replays, result.saves):
        records.sort(key=lambda entry: (-entry.modified, entry.path))
    result.hotkeys.sort()
    return result


def bank_matches(replay: Entry, names: list[str], saves: list[Entry]) -> list[Entry]:
    keys = {name.casefold().removesuffix('.sc2bank') for name in names if name}
    return [item for item in saves if item.kind == '分组' and item.scope == replay.scope
            and item.path.stem.casefold() in keys]
