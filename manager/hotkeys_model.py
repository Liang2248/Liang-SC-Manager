from __future__ import annotations

import codecs
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from .paths import require_local


MAX_SIZE = 2 * 1024 * 1024
ALIASES = {
    'targetchoose': '选择目标', 'targetcancel': '取消目标', 'attack': '攻击',
    'move': '移动', 'patrol': '巡逻', 'stop': '停止', 'holdposition': '保持位置',
    'rally': '集结点', 'cancel': '取消', 'selectarmy': '选择部队', 'build': '建造',
    'chat': '聊天', 'ping': '标记', 'pause': '暂停',
}


def read_small(path: Path) -> bytes:
    require_local(path)
    with path.open('rb') as stream:
        data = stream.read(MAX_SIZE + 1)
    if len(data) > MAX_SIZE:
        raise ValueError('文件超过 2 MiB，无法安全预览。')
    return data


def decode(data: bytes) -> tuple[str, str, bytes]:
    for bom, encoding in [(codecs.BOM_UTF8, 'utf-8'), (codecs.BOM_UTF16_LE, 'utf-16-le'),
                          (codecs.BOM_UTF16_BE, 'utf-16-be'), (b'', 'utf-8')]:
        if data.startswith(bom):
            text = data[len(bom):].decode(encoding)
            if '\0' in text:
                raise ValueError('检测到二进制内容或未知编码。')
            return text, encoding, bom
    raise ValueError('无法确认编码。')


@dataclass(frozen=True)
class Binding:
    line: int
    section: str
    command: str
    value: str
    prefix: str
    suffix: str

    @property
    def identity(self):
        return self.section.casefold(), self.command.casefold()

    @property
    def label(self):
        return f'[{self.section}] {self.command}'

    @property
    def alias(self):
        return ALIASES.get(self.command.partition('/')[0].casefold(), '')

    @property
    def editable(self):
        return self.section.casefold() in ('hotkeys', 'commands') and self.command.casefold() != 'ignorehotkeyconflicts'


class Scheme:
    def __init__(self, data: bytes):
        if len(data) > MAX_SIZE:
            raise ValueError('方案超过 2 MiB。')
        self.original = data
        self.reason = ''
        self.bindings: list[Binding] = []
        self.pending: dict[int, str | None] = {}
        try:
            text, self.encoding, self.bom = decode(data)
        except ValueError:
            self.reason = '无法确认文件编码，仅允许原样导出。'
            return
        self.lines = text.splitlines(keepends=True)
        seen = set()
        section = ''
        for index, line in enumerate(self.lines):
            stripped = line.strip()
            if not stripped or stripped.startswith((';', '#', '//')):
                continue
            if stripped.startswith('['):
                header = re.fullmatch(r'\[([^\]]+)\]\s*(?:(?:;|#|//).*)?', stripped)
                section = header[1].strip() if header else ''
                if not section:
                    self.reason = '节标题不完整，已设为只读。'
                continue
            key, separator, rest = line.partition('=')
            if not (separator and section and key.strip()):
                self.reason = '存在无法识别的行，已设为只读。'
                continue
            body = re.split(r'(?:;|(?<!\S)(?:#|//))', rest, maxsplit=1)[0]
            value = body.strip()
            pad = len(body) - len(body.lstrip(' \t')) if value else 0
            binding = Binding(index, section, key.strip(), value, key + '=' + rest[:pad], rest[pad + len(value):])
            if binding.identity in seen:
                self.reason = '同一节含重复命令，已设为只读，避免误改覆盖顺序。'
            seen.add(binding.identity)
            self.bindings.append(binding)
            if len(self.bindings) > 10000:
                raise ValueError('命令数量超过 10000 行。')
        if not any(item.editable for item in self.bindings):
            self.reason = self.reason or '缺少可编辑的 Hotkeys 或 Commands 覆盖项。'

    def current(self, item: Binding) -> str | None:
        return self.pending.get(item.line, item.value)

    def set(self, item: Binding, value: str | None):
        if self.reason or not item.editable or item not in self.bindings:
            raise ValueError(self.reason or '此命令只读。')
        if value is not None:
            if len(value) > 1024 or any(ord(ch) < 32 or ch in '=;#[]/' for ch in value):
                raise ValueError('按键列表含非法字符或过长。')
            value = value.strip()
            if value and not all(key.strip() for key in value.split(',')):
                raise ValueError('多键之间用英文逗号分隔，逗号两侧都要有按键。')
        if value == item.value:
            self.pending.pop(item.line, None)
        else:
            self.pending[item.line] = value

    def render(self) -> bytes:
        if not self.pending:
            return self.original
        lines = self.lines.copy()
        for item in self.bindings:
            if item.line in self.pending:
                value = self.current(item)
                if value is None:
                    lines[item.line] = ''
                else:
                    separator = ' ' if value and item.suffix.startswith(('#', '//')) else ''
                    lines[item.line] = item.prefix + value + separator + item.suffix
        result = self.bom + ''.join(lines).encode(self.encoding)
        if len(result) > MAX_SIZE:
            raise ValueError('保存后会超过 2 MiB。')
        return result

    def conflicts(self) -> list[str]:
        used = defaultdict(list)
        warnings = []
        for item in self.bindings:
            if not item.editable:
                continue
            context = item.command.partition('/')[2].casefold()
            for key in (self.current(item) or '').split(','):
                if not key.strip():
                    continue
                parts = [name.strip().casefold() for name in key.split('+')]
                chord = tuple(sorted(parts[:-1])) + (parts[-1],)
                group = item.section.casefold(), context, chord
                matches = used[group]
                if matches and (item.line in self.pending or any(other.line in self.pending for other in matches)):
                    warnings.append(f'{key.strip()} 可能重复使用于 {matches[0].label} 与 {item.label}')
                matches.append(item)
        return warnings

    def compare(self, other: Scheme) -> list[str]:
        if any(x.reason and not x.bindings for x in [self, other]):
            raise ValueError('无法识别其中一份方案。')
        def indexed(scheme):
            values = {}
            for item in scheme.bindings:
                if item.identity in values:
                    raise ValueError('方案含重复键，无法可靠比较。')
                if scheme.current(item) is not None:
                    values[item.identity] = (item.label, scheme.current(item) or '〈显式空值〉')
            return values
        before, after = indexed(self), indexed(other)
        lines = []
        for key in sorted(before.keys() | after.keys()):
            if key not in before:
                lines.append(f'新增  {after[key][0]}  {after[key][1]}')
            elif key not in after:
                lines.append(f'删除  {before[key][0]}  {before[key][1]}')
            elif before[key][1] != after[key][1]:
                lines.append(f'修改  {before[key][0]}  {before[key][1]} → {after[key][1]}')
        return lines


def references(root: Path, account: str) -> dict[str, list[str]]:
    refs = {}
    for name, path in [('账号', root / 'Accounts' / account / 'Variables.txt'), ('文档根', root / 'Variables.txt')]:
        require_local(path.parent)
        try:
            path.lstat()
        except FileNotFoundError:
            refs[name] = []
            continue
        text, _, _ = decode(read_small(path))
        names = []
        for line in text.splitlines():
            key, sep, value = line.partition('=')
            if sep and key.strip().casefold() == 'hotkeyprofile':
                value = re.split(r'[;#]', value, maxsplit=1)[0].strip().strip('"\'')
                value = value.replace('\\', '/').rsplit('/', 1)[-1]
                if value:
                    names.append(re.sub(r'(?i)\.sc2hotkeys$', '', value))
        refs[name] = names
    return refs


def guard_delete(root: Path, path: Path):
    try:
        refs = references(root, path.parent.parent.name)
    except (ValueError, OSError) as error:
        raise ValueError('无法核实配置引用，请先确认 Variables.txt 可读取。') from error
    if any(path.stem.casefold() == value.casefold() for names in refs.values() for value in names):
        raise ValueError('配置正在引用此方案。请先在游戏中切换到其他方案并正常退出，然后重新扫描。')
