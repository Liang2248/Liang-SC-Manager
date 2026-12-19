from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from manager import operations as ops
from manager.operations import Change, fingerprint, transact


@pytest.fixture
def host(tmp_path, monkeypatch):
    root = tmp_path / '模拟游戏 资料'
    profile = root / 'Accounts' / '10001' / '1-S2-0-70001'
    bank = profile / 'Banks' / 'Group A' / '关卡.SC2Bank'
    replay = profile / 'Replays' / 'Multiplayer' / 'example.SC2Replay'
    for path in (bank, replay):
        path.parent.mkdir(parents=True)
        path.write_bytes(b'original')
    data = tmp_path / 'app data'
    data.mkdir()
    monkeypatch.setattr(ops, '_confirm', lambda *args: True)
    monkeypatch.setattr(ops, '_check_game', lambda: None)
    return SimpleNamespace(root=root, data_dir=data, account='10001', replay=replay,
                           bank=bank, status=Mock(), rescan=Mock())


def fail(*args):
    raise OSError('synthetic failure')


@pytest.mark.parametrize('phase', ['cancel', 'expired', 'game', 'space', 'backup', 'changed'])
def test_precommit_failures_preserve_source(host, monkeypatch, phase):
    original = fingerprint(host.replay)
    if phase == 'cancel':
        monkeypatch.setattr(ops, '_confirm', lambda *args: False)
    elif phase == 'expired':
        monkeypatch.setattr(ops, 'PLAN_LIFETIME', -1)
    elif phase == 'changed':
        def change(*args):
            host.replay.write_bytes(b'changed externally')
            return True
        monkeypatch.setattr(ops, '_confirm', change)
    else:
        monkeypatch.setattr(ops, {'game': '_check_game', 'space': '_space', 'backup': '_backup'}[phase], fail)
    assert not transact(host, '操作', [Change(host.replay, b'new', original)])
    expected = b'changed externally' if phase == 'changed' else b'original'
    assert host.replay.read_bytes() == expected
    if phase == 'cancel':
        assert not list(host.data_dir.iterdir())


def test_bank_restore_after_reload_keeps_new_progress_backup(host):
    source = host.bank
    original = fingerprint(source)
    assert transact(host, '备份存档', [Change(source, None, original, backup_only=True)])
    assert fingerprint(source) == original
    record = ops.operations(host)[0]
    assert not ops.inspect_item(host, record, record['items'][0])[1]
    source.write_bytes(b'new progress')
    changed = fingerprint(source)
    record = ops.operations(host)[0]
    assert ops.inspect_item(host, record, record['items'][0])[1:] == (True, changed)
    assert ops.restore(host, record['id'], {0: changed})
    host.rescan.assert_called_once()
    assert fingerprint(source) == original
    restored = next(entry for entry in ops.operations(host) if entry['id'] != record['id'])
    assert fingerprint(host.data_dir / 'backups' / restored['id'] / source.relative_to(host.root)) == changed
    assert ops.restore(host, restored['id'], {0: original})
    assert fingerprint(source) == changed


def test_corrupt_backup_or_newer_file_cannot_be_restored(host):
    original = fingerprint(host.replay)
    assert transact(host, '修改', [Change(host.replay, b'new', original)])
    record = ops.operations(host)[0]
    changed = fingerprint(host.replay)
    backup = host.data_dir / 'backups' / record['id'] / host.replay.relative_to(host.root)
    backup.write_bytes(b'corrupt!')
    with pytest.raises(OSError):
        ops.restore(host, record['id'], {0: changed})
    assert fingerprint(host.replay) == changed
    host.replay.write_bytes(b'newer')
    with pytest.raises(OSError):
        ops.restore(host, record['id'], {0: changed})
    assert host.replay.read_bytes() == b'newer'


def test_restore_rechecks_progress_after_selection(host):
    assert transact(host, '备份', [Change(host.bank, None, fingerprint(host.bank), backup_only=True)])
    record = ops.operations(host)[0]
    host.bank.write_bytes(b'new level')
    selected = ops.inspect_item(host, record, record['items'][0])[2]
    host.bank.write_bytes(b'newer level')
    with pytest.raises(OSError):
        ops.restore(host, record['id'], {0: selected})
    assert host.bank.read_bytes() == b'newer level'
    host.rescan.assert_not_called()


def test_account_changed_during_confirmation_invalidates_plan(host, monkeypatch):
    def switch(*args):
        host.account = '200'
        return True
    monkeypatch.setattr(ops, '_confirm', switch)
    assert not transact(host, '删除', [Change(host.replay, None, fingerprint(host.replay))])
    assert host.replay.read_bytes() == b'original'
    assert not list(host.data_dir.iterdir())


def test_hard_link_is_not_modified(host, tmp_path):
    external = tmp_path / 'other.SC2Replay'
    external.hardlink_to(host.replay)
    with pytest.raises(OSError):
        fingerprint(host.replay)
    assert external.read_bytes() == b'original'


def test_restart_after_copy_before_journal_update(host, monkeypatch):
    target = host.replay.with_name('renamed.SC2Replay')
    commit = ops._commit_file

    def interrupted(root, item):
        commit(root, item)
        raise OSError('synthetic crash')

    with monkeypatch.context() as patch:
        patch.setattr(ops, '_commit_file', interrupted)
        assert not transact(host, '移动', [Change(host.replay, None, fingerprint(host.replay)),
                                          Change(target, host.replay.read_bytes(), None)])
    assert target.read_bytes() == host.replay.read_bytes() == b'original'
    record = ops.operations(host)[0]
    assert record['state'] == 'applying'
    states = [ops.inspect_item(host, record, item)[1] for item in record['items']]
    assert states == [True, False]
    assert ops.restore(host, record['id'], {0: fingerprint(target)})
    assert not target.exists() and host.replay.read_bytes() == b'original'


def test_journal_failure_after_replacement_recovers_through_dialog(host, monkeypatch):
    import os
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QWidget
    from manager.recovery import RecoveryDialog

    persist = ops._persist

    def interrupted(path, record):
        if record['items'][0]['applied']:
            raise OSError('synthetic interruption after replacement')
        persist(path, record)

    with monkeypatch.context() as patch:
        patch.setattr(ops, '_persist', interrupted)
        assert not transact(host, '修改', [Change(host.replay, b'committed', fingerprint(host.replay))])
    assert host.replay.read_bytes() == b'committed'
    record = ops.operations(host)[0]
    assert record['state'] == 'applying' and not record['items'][0]['applied']
    app = QApplication.instance() or QApplication([])
    parent = QWidget()
    for name, value in vars(host).items():
        setattr(parent, name, value)
    dialog = RecoveryDialog(parent)
    assert dialog.table.rowCount() == 1 and not dialog.apply_button.isEnabled()
    dialog.table.item(0, 0).setCheckState(Qt.CheckState.Checked)
    assert dialog.apply_button.isEnabled()
    dialog.apply_button.click()
    host.rescan.assert_called_once()
    assert host.replay.read_bytes() == b'original'
    dialog.close()
    parent.close()
    app.processEvents()


def test_scope_duplicate_and_external_new_only(host, tmp_path):
    path = tmp_path / 'outside.SC2Replay'
    change = Change(path, b'new', None)
    assert not transact(host, '越界', [change])
    assert not transact(host, '重复', [change, change], external=(path,))
    assert not path.exists()
    assert transact(host, '导出', [change], external=(path,))
    assert not transact(host, '覆盖', [Change(path, b'different', fingerprint(path))], external=(path,))
    assert path.read_bytes() == b'new'
    assert not transact(host, '目录无效', [Change(host.root / 'Variables.txt', b'new', None)])


def test_copy_move_delete_restore_hotkeys(host):
    first = host.root / 'Accounts' / '10001' / 'Hotkeys' / 'first.SC2Hotkeys'
    second = host.root / 'Accounts' / '10002' / 'Hotkeys' / 'copy.SC2Hotkeys'
    second.parent.parent.mkdir()
    data = b'[Hotkeys]\nA=Q,W\nB=\n'
    assert transact(host, '导入', [Change(first, data, None)])
    assert transact(host, '复制', [Change(second, first.read_bytes(), None)])
    assert first.read_bytes() == second.read_bytes()
    renamed = second.with_name('new.SC2Hotkeys')
    assert transact(host, '重命名', [Change(second, None, fingerprint(second)), Change(renamed, data, None)])
    assert renamed.read_bytes() == data and not second.exists()
    assert transact(host, '删除', [Change(renamed, None, fingerprint(renamed))])
    assert not renamed.exists()
    deleted = next(record for record in ops.operations(host) if record['title'] == '删除')
    assert ops.restore(host, deleted['id'], {0: None})
    assert renamed.read_bytes() == data
