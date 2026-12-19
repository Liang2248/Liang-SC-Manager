import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from .hotkeys_model import Scheme, decode, read_small
from .library import uid


FIELD = re.compile(r'''(?im)^[ \t]*hotkeyprofile[ \t]*=[ \t]*(?P<quote>["']?)(?P<name>[^"'\r\n;#]+?)(?P=quote)[ \t]*(?:[;#][^\n\r]*)?\r?$''')


@dataclass(frozen=True)
class Reference:
    raw: bytes
    name: str
    prefix: bytes
    suffix: bytes
    encoding: str

    def replace(self, name):
        if not name or name != name.strip() or any(char in name for char in '\r\n;#="\'\\/:'):
            raise ValueError('请选择名称可直接写入配置的方案。')
        return self.prefix + name.encode(self.encoding) + self.suffix


def reference(data):
    text, encoding, bom = decode(data)
    matches = list(FIELD.finditer(text))
    if len(matches) != 1 or len(re.findall(r'(?im)^\s*hotkeyprofile\s*=', text)) != 1:
        raise ValueError('账号配置需要一条明确的 hotkeyprofile 记录，请先在游戏中选择方案。')
    match = matches[0]
    name = match['name']
    if name.casefold().endswith('.sc2hotkeys'):
        name = name[:-len('.SC2Hotkeys')]
    start = match.start('name')
    record = Reference(data, name, bom + text[:start].encode(encoding), text[start + len(name):].encode(encoding), encoding)
    if record.replace(name) != data:
        raise ValueError('当前配置格式需要手动核对。')
    return record


def digest(data):
    return hashlib.sha256(data).hexdigest()


def config_path(root, account):
    if not account or Path(account).name != account or account in ('.', '..'):
        raise ValueError('请先在顶部选择单个账号。')
    return root / 'Accounts' / account / 'Variables.txt'


def target_scheme(config, name):
    target = config.parent / 'Hotkeys' / (name + '.SC2Hotkeys')
    if target.parent != config.parent / 'Hotkeys' or target.name != name + '.SC2Hotkeys':
        raise ValueError('方案路径无效。')
    data = read_small(target)
    if Scheme(data).reason:
        raise ValueError('目标方案需要核实编码和命令格式。')
    return digest(data)


def validate_switch(config, data, target_digest):
    if not data or not target_digest:
        raise ValueError('默认方案只能通过核对后的最小更改写入。')
    before = reference(read_small(config))
    after = reference(data)
    if before.replace(after.name) != data:
        raise ValueError('仅允许修改账号的 hotkeyprofile 值。')
    if target_scheme(config, after.name) != target_digest:
        raise ValueError('目标方案已被修改，请重新预览。')
    return before.name, after.name


def snapshot(host):
    config = config_path(host.root, host.account)
    current = reference(read_small(config))
    root_config = host.root / 'Variables.txt'
    try:
        root_hash = digest(read_small(root_config))
    except FileNotFoundError:
        root_hash = None
    accounts = {}
    for account in host.library.accounts:
        if account != host.account:
            try:
                accounts[uid(account)] = digest(read_small(config_path(host.root, account)))
            except FileNotFoundError:
                accounts[uid(account)] = None
    schemes = {uid(path.stem.casefold()): digest(read_small(path)) for path in host.library.hotkeys
               if path.parent == config.parent / 'Hotkeys'}
    if uid(current.name.casefold()) not in schemes:
        raise ValueError('配置引用的方案与当前文件列表不符，请重新扫描。')
    target_scheme(config, current.name)
    return dict(name=current.name, account_hash=digest(current.raw), root_hash=root_hash,
                surrounding=digest(current.replace('SC2ManagerPlaceholder')),
                others=accounts, schemes=schemes, encoding=current.encoding)


class Experiment:
    def __init__(self, host):
        self.host = host
        self.config = config_path(host.root, host.account)
        self.key = 'default-check:' + uid(host.root, host.account)

    @property
    def state(self):
        return self.host.store.get(self.key, {})

    def status(self, selected):
        state = self.state
        written = state.get('written')
        if not written or written['name'].casefold() != selected.casefold():
            return '游戏内选择待核实。'
        if written != snapshot(self.host):
            return '配置或方案与上次写入记录不同，请重新核对或查看恢复记录。'
        if state.get('verified') == written:
            return '玩家已在游戏内确认按键效果。'
        return '文件已保存，待游戏验证。'

    def record(self, stage, build, selected):
        from .operations import _check_game
        _check_game()
        if not re.fullmatch(r'[0-9]+(?:\.[0-9]+){0,3}', build) or not selected:
            raise ValueError('请填写游戏构建号，并选中对应的快捷键方案。')
        if self.config != config_path(self.host.root, self.host.account):
            raise ValueError('资料范围已改变，请重新核对。')
        now = snapshot(self.host)
        state = self.state
        if stage == 'base':
            state = {'build': build}
        else:
            if state.get('build') != build or 'base' not in state:
                raise ValueError('构建号变化，请先记录当前版本的基线。')
            if now['name'].casefold() != selected.casefold():
                raise ValueError('所选方案和账号配置不符，请切回游戏核实并正常退出。')
            for field in ('root_hash', 'others', 'encoding', 'schemes', 'surrounding'):
                if now[field] != state['base'].get(field):
                    raise ValueError('除方案引用外，还有其他配置或方案发生变化，请核对后重新记录基线。')
            if stage == 'first':
                state = {'build': build, 'base': state['base']}
            elif stage == 'second':
                if 'first' not in state or state['first']['name'].casefold() == selected.casefold():
                    raise ValueError('先记录方案 A，再选择另一份方案 B。')
                state = {key: state[key] for key in ('build', 'base', 'first')}
            elif stage == 'recheck':
                if now != state.get('second'):
                    raise ValueError('重新登录后的配置与 B 不一致，请核对客户端同步。')
            else:
                raise ValueError('请重新开始核对。')
        state[stage] = now
        self.host.store.set(self.key, state)

    def plan(self, build, selected):
        from .operations import Change
        state = self.state
        if 'recheck' not in state or state.get('build') != build:
            raise ValueError('请完成当前构建号的 A/B 切换和重新登录核对。')
        now = snapshot(self.host)
        if now != state.get('written', state['recheck']):
            raise ValueError('游戏中的选择或文件与核对记录不同，请重新读取并核对。')
        current = reference(read_small(self.config))
        if current.name.casefold() == selected.casefold():
            raise ValueError('账号配置已经指向此方案。')
        data = current.replace(selected)
        target_digest = target_scheme(self.config, selected)
        validate_switch(self.config, data, target_digest)
        return Change(self.config, data, now['account_hash'], scheme_digest=target_digest)

    def saved(self):
        state = self.state
        state.pop('verified', None)
        state['written'] = snapshot(self.host)
        self.host.store.set(self.key, state)

    def verify(self, build, selected):
        from .operations import _check_game
        _check_game()
        state = self.state
        if not state.get('written') or state.get('build') != build or state['written'] != snapshot(self.host):
            raise ValueError('游戏退出后的配置与上次写入记录不同，请重新核对。')
        if state['written']['name'].casefold() != selected.casefold():
            raise ValueError('所选方案与游戏配置不一致。')
        state['verified'] = state['written']
        self.host.store.set(self.key, state)
