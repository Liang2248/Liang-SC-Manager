import hashlib
import os
from threading import Event
from time import monotonic, sleep

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from manager import operations
from manager.library import bank_matches, scan
from manager.paths import Unavailable, require_local
from manager.replay_files import duplicate_ids
from manager.store import Store
from manager.updates_core import Release, package_name
from manager.window import Window


def write(path, data=b'synthetic'):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


@pytest.fixture
def root(tmp_path):
    root = tmp_path / '合成 资料' / 'StarCraft II'
    install = tmp_path / '合成 安装'
    write(install / 'StarCraft II.exe')
    (install / 'SC2Data').mkdir()
    exe = write(install / 'Versions/Base100/SC2_x64.exe')
    write(root / 'ExecuteInfo.txt', f'executable = "{exe}"'.encode('utf-8-sig'))
    write(root / 'Banks/Progress.SC2Bank')
    first = root / 'Accounts/0/2-S2-1-0001'
    other = root / 'Accounts/200/2-S2-1-0001'
    for profile in (first, other):
        write(profile / 'Replays/Multiplayer/同名 录像.SC2Replay', profile.parent.name.encode())
        write(profile / 'Banks/甲/Progress.SC2Bank')
    write(first / 'Replays/Campaign/备份.sc2replay', b'0')
    write(first / 'Banks/乙/progress.sc2bank')
    write(first / 'Banks/甲/backup/Progress.SC2Bank')
    write(first / 'Banks/Progress.SC2Bank')
    write(first / 'Saves/Progress.SC2Save')
    write(first.parent / 'Hotkeys/多键.SC2Hotkeys', b'[Hotkeys]\r\nAttack=\r\nTargetChoose=LeftMouseButton,Q\r\n')
    write(first.parent / 'invalid/Replays/ignore.SC2Replay')
    for profile in ('99-S2-4-1', '2-S2-2-0002', '5-S2-1-1'):
        (first.parent / profile).mkdir()
    return root


def inventory(root):
    return {item.relative_to(root): hashlib.sha256(item.read_bytes()).hexdigest() if item.is_file() else None
            for item in root.rglob('*')}


def test_read_only_inventory(root, tmp_path):
    before = inventory(root)
    result = scan(root)
    assert result.accounts == ['0', '200'] and len(result.profiles) == 5
    assert result.install == tmp_path / '合成 安装'
    assert not result.issues
    assert len(result.hotkeys) == 1 and len(result.replays) == 3
    assert all(item.verify() == item.path for item in [*result.replays, *result.saves])
    assert len({item.identity for item in result.replays}) == 3
    assert duplicate_ids(result.replays, Event()) == {item.identity for item in result.replays if item.account == '0'}
    assert {item.kind for item in result.saves} == {'分组', '直属', '备份', '普通存档', '根目录'}
    for replay in result.replays:
        expected = {'甲', '乙'} if replay.account == '0' else {'甲'}
        assert {item.group for item in bank_matches(replay, ['pROgress.SC2Bank'], result.saves)} == expected
        assert not bank_matches(replay, ['../Progress', 'Other'], result.saves)
    assert inventory(root) == before
    assert not scan(tmp_path / 'missing').accounts
    assert scan(tmp_path / 'missing').issues
    (result.install / 'StarCraft II.exe').unlink()
    assert not scan(root).install
    with pytest.raises(Unavailable):
        require_local(root / '..' / 'outside', missing=True)
    result.replays[0].path.write_bytes(b'changed externally')
    with pytest.raises(OSError):
        result.replays[0].verify()


def wait_for(condition):
    deadline = monotonic() + 8
    while not condition() and monotonic() < deadline:
        QApplication.processEvents()
        sleep(0.015)
    assert condition()


def test_scope_selection_and_persistence(root, tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    data_dir = tmp_path / 'user'
    before = inventory(root)
    errors = []
    monkeypatch.setattr('sys.excepthook', lambda kind, value, tb: errors.append(value))
    window = Window(data_dir, root)
    window.jobs.pause(True)
    window.show()
    try:
        wait_for(lambda: len(window.library.accounts) == 2 or errors or '失败' in window.statusBar().currentMessage())
        assert len(window.library.accounts) == 2, (window.statusBar().currentMessage(), errors)
        assert not errors
        page = window.replays
        assert page.rows.rowCount() == 3
        for number in (1, 2, 1, 2, 1):
            window.accounts.setCurrentIndex(number)
            window.accounts.activated.emit(number)
            assert {entry.account for entry in page.rows.items} == {window.account}
        window.switch(1)
        assert window.hotkeys.scheme.bindings[1].value == 'LeftMouseButton,Q'
        window.switch(0)
        page.search.setText('同名')
        assert page.rows.rowCount() == 1
        replay = page.current()
        assert replay.account == '0'
        page.favorite()
        page.annotate('text', '训练')
        window.accept_summaries([(replay, dict(map='合成地图', banks=['Progress'], events_checked=True,
                                             players=[dict(name='队友', team=1, race='人族', result='未知')]))])
        page.search.setText('队友')
        assert page.current() == replay
        page.find_banks()
        assert window.stack.currentWidget() == window.saves
        assert len(window.saves.rows.items) == 2
        window.saves.bind_to()
        bank = window.saves.current()
        assert window.saves.evidence[bank.identity][0][1] == '手动确认'
        window.saves.table.selectRow(1)
        window.saves.decide('排除')
        assert len(window.saves.rows.items) == 1
        window.saves.toggle_source()
        assert len(window.saves.rows.items) == 4
        window.saves.reset_view()
        window.saves.mode.setCurrentIndex(2)
        window.saves.refresh()
        assert len(window.saves.rows.items) == 1
        window.switch(3)
        window.theme.setCurrentText('深色')
        window.switch(0)
        window.resize(760, 540)
        app.processEvents()
        page.show_detail()
        assert page.detail.isVisible()
        window.escape()
        window.store.clear()
        window.rescan()
        window.rescan()
        wait_for(lambda: not window.jobs.scanning)
        assert not window.summaries
        assert not errors
    finally:
        window.close()
        app.processEvents()
    assert inventory(root) == before
    storage = Store(data_dir)
    try:
        assert storage.get('note:' + replay.identity) == {'star': True, 'text': '训练'}
        assert storage.links()[replay.identity, bank.identity][0] == '手动确认'
        assert storage.get('theme') == '深色'
    finally:
        storage.close()
    assert not errors


def test_safe_close_saves_before_install_and_reopens_for_undo(root, tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    errors = []
    warnings = []
    launches = []
    data_dir = tmp_path / 'safe-close-user'
    monkeypatch.setattr('sys.excepthook', lambda kind, value, tb: errors.append(value))
    monkeypatch.setattr(operations, '_check_game', lambda: None)
    monkeypatch.setattr(operations, '_confirm', lambda *args: True)
    monkeypatch.setattr(QMessageBox, 'warning', lambda *args: warnings.append(args))

    def fail_backup(*args):
        raise OSError('synthetic backup failure')

    def window_with_scan():
        window = Window(data_dir, root)
        window.jobs.pause(True)
        window.show()
        wait_for(lambda: len(window.library.accounts) == 2 or errors)
        assert not errors
        window.accounts.setCurrentIndex(1)
        window.accounts.activated.emit(1)
        window.switch(1)
        assert window.hotkeys.scheme
        return window

    window = window_with_scan()
    scheme_path = window.hotkeys.path
    original = scheme_path.read_bytes()
    changed = original.replace(b'Attack=', b'Attack=E', 1)
    window.hotkeys.scheme.set(window.hotkeys.scheme.bindings[0], 'E')
    window.hotkeys.render()
    window.store.set('note:fixture', {'star': True, 'text': '训练'})
    package = write(data_dir / package_name('0.1.1'), b'synthetic non-installable package')
    release = Release('0.1.1', 'synthetic', '', package.stat().st_size, hashlib.sha256(package.read_bytes()).hexdigest())
    window.updates.release = release
    window.updates.installer = package
    window.updates.install_on_exit = True

    def observe_launch(found, installer):
        states = sorted(record['state'] for record in operations.operations(window))
        launches.append((found, installer, scheme_path.read_bytes(), window.jobs.stop.is_set(),
                         operations._lock.locked(), states))

    def close_with(role):
        show_prompt = QMessageBox.exec

        def respond(prompt):
            button = next(button for button in prompt.buttons() if prompt.buttonRole(button) == role)
            QTimer.singleShot(0, button.click)
            return show_prompt(prompt)

        with monkeypatch.context() as scoped:
            scoped.setattr(QMessageBox, 'exec', respond)
            return window.close()

    monkeypatch.setattr('manager.update.launch', observe_launch)
    try:
        assert not close_with(QMessageBox.ButtonRole.RejectRole)
        assert window.isVisible() and window.hotkeys.scheme.pending and not launches
        assert scheme_path.read_bytes() == original and not operations.operations(window)
        with monkeypatch.context() as scoped:
            scoped.setattr(operations, '_backup', fail_backup)
            assert not close_with(QMessageBox.ButtonRole.AcceptRole)
        assert len(warnings) == 1 and 'synthetic backup failure' in warnings[0][2]
        assert window.isVisible() and window.hotkeys.scheme.pending and window.updates.install_on_exit
        assert scheme_path.read_bytes() == original and not launches
        assert close_with(QMessageBox.ButtonRole.AcceptRole) and not window.isVisible()
        assert launches == [(release, package, changed, True, False, ['backing_up', 'completed'])]
        assert not errors
    finally:
        if window.isVisible():
            window.updates.install_on_exit = False
            window.hotkeys.discard()
            window.close()
        window.deleteLater()
        app.processEvents()

    reopened = window_with_scan()
    try:
        assert reopened.hotkeys.scheme.render() == changed
        assert reopened.store.get('note:fixture') == {'star': True, 'text': '训练'}
        history = operations.operations(reopened)
        interrupted = next(record for record in history if record['state'] == 'backing_up')
        assert not operations.inspect_item(reopened, interrupted, interrupted['items'][0])[1]
        completed = next(record for record in history if record['state'] == 'completed')
        assert operations.restore(reopened, completed['id'], {0: operations.fingerprint(scheme_path)})
        assert scheme_path.read_bytes() == original and not errors
    finally:
        reopened.close()
    assert len(launches) == 1
