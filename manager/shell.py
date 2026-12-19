import ctypes
import os
from pathlib import Path

from .paths import is_installation, require_local


def reveal(entry):
    path = entry.verify()
    if os.name != 'nt':
        raise OSError('此功能需要 Windows 资源管理器')
    shell = ctypes.windll.shell32
    item = ctypes.c_void_p()
    if shell.SHParseDisplayName(str(path), None, ctypes.byref(item), 0, None):
        raise OSError('无法定位所选文件')
    try:
        if shell.SHOpenFolderAndSelectItems(item, 0, None, 0):
            raise OSError('无法打开所在文件夹')
    finally:
        ctypes.windll.ole32.CoTaskMemFree(item)


def open_replay(entry, installations):
    path = entry.verify()
    if path.suffix.casefold() != '.sc2replay' or os.name != 'nt':
        raise OSError('请在 Windows 中选择本机录像')
    size = ctypes.c_ulong(32768)
    handler = ctypes.create_unicode_buffer(size.value)
    result = ctypes.windll.shlwapi.AssocQueryStringW(0, 2, '.SC2Replay', 'open', handler, ctypes.byref(size))
    fallback = '请在文件夹中定位录像，或通过游戏的「录像」页面打开。'
    if result or not handler.value:
        raise OSError('系统未提供可用的录像关联。' + fallback)
    executable = require_local(Path(handler.value))
    allowed = {'starcraft ii.exe', 'sc2.exe', 'sc2_x64.exe', 'sc2switcher.exe', 'sc2switcher_x64.exe'}
    if executable.name.casefold() not in allowed or not any(
        root and executable.is_relative_to(root) and is_installation(root) for root in installations
    ):
        raise OSError('请先在设置中确认游戏安装位置和系统默认打开方式。' + fallback)
    try:
        os.startfile(str(path), 'open')
    except OSError as error:
        raise OSError('系统未接受打开请求。' + fallback) from error
