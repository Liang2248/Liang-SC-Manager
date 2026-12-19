import ctypes
import os
import re
import stat
from pathlib import Path


class Unavailable(OSError):
    pass


def check_attributes(info: os.stat_result) -> None:
    flags = getattr(info, 'st_file_attributes', 0)
    if flags & (0x1000 | 0x40000 | 0x400000):
        raise Unavailable('云端占位文件，请先在本机保留副本')
    if stat.S_ISLNK(info.st_mode) or flags & 0x400:
        raise Unavailable('已跳过链接或重解析点')


def require_local(path: Path, *, missing: bool = False) -> Path:
    path = Path(path)
    if not path.is_absolute() or '..' in path.parts or '\0' in str(path):
        raise Unavailable('需要完整的本地路径')
    if os.name == 'nt':
        if not re.fullmatch('[A-Za-z]:', path.drive) or any(
            os.path.isreserved(part) for part in path.parts[1:]
        ):
            raise Unavailable('请选择本地磁盘上的有效路径')
        if ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in (2, 3, 6):
            raise Unavailable('需要可用的本地磁盘')
    for part in (*reversed(path.parents), path):
        try:
            check_attributes(part.lstat())
        except FileNotFoundError:
            if missing:
                break
            raise
    return path


def documents_root() -> Path:
    if os.name == 'nt':
        import uuid
        folder = ctypes.create_string_buffer(uuid.UUID('FDD39AD0-238F-46AF-ADB4-6C85480369C7').bytes_le)
        result = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(folder, 0x4000, None, ctypes.byref(result)) == 0:
            try:
                return Path(result.value) / 'StarCraft II'
            finally:
                ctypes.windll.ole32.CoTaskMemFree(result)
    return Path.home() / 'Documents' / 'StarCraft II'


def is_installation(path: Path) -> bool:
    try:
        return (require_local(path / 'StarCraft II.exe').is_file()
                and require_local(path / 'Versions').is_dir()
                and require_local(path / 'SC2Data').is_dir())
    except (OSError, ValueError):
        return False


def installation(root: Path) -> Path | None:
    try:
        info = require_local(root / 'ExecuteInfo.txt')
        with info.open('rb') as stream:
            raw = stream.read(65536)
        encoding = 'utf-16' if raw.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8-sig'
        for line in raw.decode(encoding).splitlines():
            key, sep, value = line.partition('=')
            if sep and key.strip().casefold() == 'executable':
                executable = Path(value.strip().strip('"'))
                if executable.suffix.lower() == '.exe' and require_local(executable).is_file():
                    return next((parent for parent in executable.parents[:4] if is_installation(parent)), None)
    except (OSError, ValueError):
        return None
    return None
