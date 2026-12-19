import os
from time import monotonic, sleep
from unittest.mock import patch

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from manager import operations
from manager.library import scan
from manager.replay_files import edit_files
from manager.store import Store
from manager.window import Window


def finish(condition):
    deadline = monotonic() + 12
    while not condition() and monotonic() < deadline:
        QApplication.processEvents()
        sleep(0.01)
    assert condition()


def synthetic(root):
    profile = root / 'Accounts' / '0' / '1-S2-1-1'
    directory = profile / 'Replays' / 'Multiplayer'
    directory.mkdir(parents=True)
    replay = directory / '合成 录像.SC2Replay'
    replay.write_bytes(b'Synthetic only')
    for folder in ['甲', '乙', '甲/backup']:
        bank = profile / 'Banks' / folder / 'Progress.SC2Bank'
        bank.parent.mkdir(parents=True)
        bank.write_bytes(b'synthetic bank')
    hotkeys = profile.parent / 'Hotkeys' / '合成.SC2Hotkeys'
    hotkeys.parent.mkdir()
    hotkeys.write_bytes(b'[Hotkeys]\r\nAttack=\r\nTargetChoose=LeftMouseButton,Q\r\n')
    return replay


@pytest.fixture
def desktop(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    root = tmp_path / '合成 资料'
    replay = synthetic(root)
    failures = []
    monkeypatch.setattr('sys.excepthook', lambda kind, value, trace: failures.append(value))
    window = Window(tmp_path / 'user', root)
    window.show()
    try:
        finish(lambda: bool(window.library.replays))
        yield window, replay
    finally:
        window.close()
        app.processEvents()
    assert not failures
    assert not window.jobs.worker.is_alive()


def test_parser_restart_and_new_root(desktop, tmp_path):
    window, replay = desktop
    finish(lambda: bool(window.summaries))
    assert window.replays.current().path == replay
    assert window.replays.summary(window.replays.current()).get('error')
    window.replays.find_banks()
    finish(lambda: window.summaries[window.saves.source].get('events_checked'))
    assert not window.saves.rows.items
    window.saves.toggle_source()
    assert len(window.saves.rows.items) == 3
    new_root = tmp_path / '另一个根目录'
    other = synthetic(new_root)
    window.rescan()
    window.rebind(new_root)
    finish(lambda: bool(window.library.replays) and not window.jobs.scanning)
    assert [entry.path for entry in window.library.replays] == [other]
    assert window.replays.current().path == other
    assert window.saves.source is None
    assert all(item.path.is_relative_to(new_root) for item in window.saves.rows.items)


def test_batch_rename_undo_and_annotations(desktop, monkeypatch):
    window, replay = desktop
    original_id = window.replays.current().identity
    bank = window.library.saves[0]
    window.store.link(original_id, bank.identity, '手动确认', '合成地图')
    monkeypatch.setattr(operations, '_confirm', lambda *args: True)
    monkeypatch.setattr(operations, '_check_game', lambda: None)
    monkeypatch.setattr('manager.replay_files.choose_batch', lambda page, title, plans: plans)
    window.replays.favorite()
    window.replays.annotate('text', '保留此备注')
    with patch('manager.replay_files.QInputDialog.getText', return_value=('重命名', True)):
        edit_files(window.replays, '重命名')
    finish(lambda: not window.jobs.scanning)
    target = replay.with_name('重命名.SC2Replay')
    assert window.replays.current().path == target
    assert window.replays.current().identity == original_id
    assert target.read_bytes() == b'Synthetic only'
    assert not replay.exists()
    assert window.replays.note_text.text() == '保留此备注'
    record = operations.operations(window)[0]
    selected = {index: operations.fingerprint(window.root / item['path'])
                for index, item in enumerate(record['items'])}
    assert operations.restore(window, record['id'], selected)
    finish(lambda: not window.jobs.scanning)
    assert window.replays.current().path == replay
    assert not target.exists()
    assert replay.read_bytes() == b'Synthetic only'
    assert window.replays.note_text.text() == '保留此备注'
    reopened = Store(window.data_dir)
    try:
        library = scan(window.root)
        reopened.apply_identities(library)
        restored = library.replays[0]
        assert restored.identity == original_id
        assert reopened.get('note:' + restored.identity) == {'star': True, 'text': '保留此备注'}
        assert reopened.links()[restored.identity, bank.identity][0] == '手动确认'
        replacement = replay.with_suffix('.tmp')
        replacement.write_bytes(b'Unrelated replay')
        replacement.replace(replay)
        library = scan(window.root)
        reopened.apply_identities(library)
        assert library.replays[0].identity != original_id
    finally:
        reopened.close()


def test_hotkey_cancel_and_restore(desktop, monkeypatch):
    window, replay = desktop
    window.accounts.setCurrentIndex(1)
    window.accounts.activated.emit(1)
    window.switch(1)
    page = window.hotkeys
    original = page.path.read_bytes()
    page.scheme.set(page.scheme.bindings[1], 'LeftMouseButton,Q,E')
    page.render()
    monkeypatch.setattr(operations, '_confirm', lambda *args: False)
    assert not page.save()
    assert page.path.read_bytes() == original and page.scheme.pending
    monkeypatch.setattr(operations, '_confirm', lambda *args: True)
    monkeypatch.setattr(operations, '_check_game', lambda: None)
    assert page.save()
    assert page.path.read_bytes() == original.replace(b'Button,Q', b'Button,Q,E')
    record = operations.operations(window)[0]
    assert operations.restore(window, record['id'], {0: operations.fingerprint(page.path)})
    finish(lambda: not window.jobs.scanning)
    assert page.path.read_bytes() == original
    assert page.table.item(1, 1).data(Qt.DisplayRole) == 'LeftMouseButton,Q'
