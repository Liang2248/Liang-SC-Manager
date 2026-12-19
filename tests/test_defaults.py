import codecs
from types import SimpleNamespace

import pytest

from manager import operations
from manager.defaults import Experiment, config_path, reference
from manager.library import scan
from manager.store import Store


@pytest.fixture
def account(tmp_path, monkeypatch):
    root = tmp_path / 'synthetic'
    config = config_path(root, '0')
    keys = config.parent / 'Hotkeys'
    keys.mkdir(parents=True)
    for name in ('A', 'B'):
        (keys / (name + '.SC2Hotkeys')).write_bytes(b'[Hotkeys]\nAttack=Q\n')
    config.write_bytes(codecs.BOM_UTF8 + 'other=中文\r\nHotkeyProfile = "A.SC2Hotkeys" ; keep\r\n'.encode())
    store = Store(tmp_path / 'user')
    host = SimpleNamespace(root=root, account='0', data_dir=tmp_path / 'user', library=scan(root), store=store,
                           status=lambda text: None, rescan=lambda: None)
    monkeypatch.setattr(operations, '_confirm', lambda *args: True)
    monkeypatch.setattr(operations, '_check_game', lambda: None)
    try:
        yield host, config, Experiment(host)
    finally:
        store.close()


def prepare(config, experiment):
    experiment.record('base', '98370', 'A')
    experiment.record('first', '98370', 'A')
    config.write_bytes(reference(config.read_bytes()).replace('B'))
    experiment.record('second', '98370', 'B')
    experiment.record('recheck', '98370', 'B')


def test_switch_after_experiment_and_restore(account):
    host, config, experiment = account
    original = config.read_bytes()
    with pytest.raises(ValueError):
        experiment.plan('98370', 'B')
    prepare(config, experiment)
    second = config.read_bytes()
    change = experiment.plan('98370', 'A')
    assert operations.transact(host, '切换', [change])
    experiment.saved()
    assert '待游戏验证' in experiment.status('A')
    assert config.read_bytes() == original
    experiment.verify('98370', 'A')
    assert '已在游戏内确认' in experiment.status('A')
    assert experiment.state['verified'] == experiment.state['written']
    record = operations.operations(host)[0]
    assert operations.restore(host, record['id'], {0: operations.fingerprint(config)})
    assert config.read_bytes() == second
    assert '不同' in experiment.status('A')


def test_refuse_unrelated_account_change(account):
    host, config, experiment = account
    experiment.record('base', '98370', 'A')
    experiment.record('first', '98370', 'A')
    config.write_bytes(reference(config.read_bytes()).replace('B') + b'otherOption=1\r\n')
    with pytest.raises(ValueError, match='其他配置'):
        experiment.record('second', '98370', 'B')


def test_change_protection(account, monkeypatch):
    host, config, experiment = account
    prepare(config, experiment)
    second = config.read_bytes()
    with pytest.raises(ValueError):
        experiment.plan('99999', 'A')
    change = experiment.plan('98370', 'A')
    assert not operations.transact(host, '禁止普通写入', [operations.Change(config, b'x', change.expected)])
    assert not operations.transact(host, '禁止更改其他值', [operations.Change(config, change.data + b'additional=1',
                                                                     change.expected, scheme_digest=change.scheme_digest)])
    def replace_target(*args):
        (config.parent / 'Hotkeys/A.SC2Hotkeys').write_bytes(b'[Hotkeys]\nAttack=E\n')
        return True
    monkeypatch.setattr(operations, '_confirm', replace_target)
    assert not operations.transact(host, '切换', [change])
    assert config.read_bytes() == second


def test_refuse_ambiguous_scope(account):
    host, config, experiment = account
    experiment.record('base', '98370', 'A')
    (host.root / 'Variables.txt').write_text('hotkeyprofile=A')
    with pytest.raises(ValueError):
        experiment.record('first', '98370', 'A')
    with pytest.raises(ValueError):
        reference(b'hotkeyprofile=abc\nhotkeyprofile=def\n')
