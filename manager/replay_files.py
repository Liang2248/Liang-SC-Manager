from collections import defaultdict
from hashlib import sha256
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFileDialog, QInputDialog, QListWidget, QListWidgetItem, QVBoxLayout,
)

from .library import format_size
from .operations import Change, fingerprint, transact
from .paths import require_local
from .widgets import label


def duplicate_ids(entries, cancel):
    by_size = defaultdict(list)
    for entry in entries:
        by_size[entry.size].append(entry)
    duplicates = set()
    for group in by_size.values():
        if len(group) < 2:
            continue
        hashes = {}
        for entry in group:
            digest = sha256()
            with entry.verify().open('rb') as stream:
                while chunk := stream.read(1024 * 1024):
                    if cancel.is_set():
                        return set()
                    digest.update(chunk)
            entry.verify()
            key = digest.digest()
            if key in hashes:
                duplicates.update((entry.identity, hashes[key]))
            hashes[key] = entry.identity
    return duplicates


def choose_batch(parent, title, plans):
    dialog = QDialog(parent, windowTitle=title)
    dialog.resize(670, 420)
    layout = QVBoxLayout(dialog)
    layout.addWidget(label('勾选要处理的文件，同名冲突项已停用。'))
    listing = QListWidget()
    layout.addWidget(listing)
    seen = set()
    for entry, target in plans:
        conflict = target and (target in seen or target.exists())
        if target:
            seen.add(target)
        info = f'{entry.path}  ·  {format_size(entry.size)}'
        if target:
            info += f'\n→ {target}'
        item = QListWidgetItem(('已存在同名文件 · ' if conflict else '') + info)
        item.setToolTip(info)
        item.setCheckState(Qt.Unchecked if conflict else Qt.Checked)
        if conflict:
            item.setFlags(Qt.NoItemFlags)
        listing.addItem(item)
    actions = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    actions.accepted.connect(dialog.accept)
    actions.rejected.connect(dialog.reject)
    layout.addWidget(actions)
    if dialog.exec() != QDialog.Accepted:
        return []
    return [plan for index, plan in enumerate(plans) if listing.item(index).checkState() == Qt.Checked]


def edit_files(page, action):
    host = page.host
    entries = page.selected()
    if not entries:
        return
    plans = []
    if action == '重命名':
        if len(entries) != 1:
            host.status('请单选一份录像再重命名')
            return
        entry = entries[0]
        value, ok = QInputDialog.getText(page, '重命名录像', '文件名', text=entry.path.stem)
        if not ok:
            return
        name = value.strip().removesuffix('.SC2Replay')
        if not name or name in ('.', '..') or any(char in name for char in '/\\:'):
            host.status('请输入有效的文件名')
            return
        plans = [(entry, entry.path.with_name(name + '.SC2Replay'))]
    elif action == '导出副本':
        value = QFileDialog.getExistingDirectory(page, '选择本地导出目录')
        if not value:
            return
        folder = Path(value)
        if folder.is_relative_to(host.root) or folder.is_relative_to(host.data_dir):
            host.status('请在游戏文档和应用数据目录外导出副本')
            return
        plans = [(entry, folder / entry.path.name) for entry in entries]
    elif action == '移至子目录':
        name, ok = QInputDialog.getText(page, '整理录像', '在各自录像目录下建立子目录')
        if not ok:
            return
        name = name.strip()
        if not name or name in ('.', '..') or any(char in name for char in '/\\:'):
            host.status('请输入单层目录名称')
            return
        plans = [(entry, entry.path.parent / name / entry.path.name) for entry in entries]
    elif action == '移入保管区':
        plans = [(entry, None) for entry in entries]
    if not plans:
        return
    try:
        for entry, target in plans:
            if target:
                require_local(target, missing=True)
        plans = choose_batch(page, action, plans)
        if not plans:
            return
        if sum(entry.size for entry, target in plans if target) > 256 * 1024 * 1024:
            host.status('本批次超过 256 MiB，请分批处理')
            return
        copies, removals, external = [], [], []
        for entry, target in plans:
            path = entry.verify()
            digest = fingerprint(path)
            if not digest:
                raise OSError('录像已移走，请重新扫描')
            if target:
                with path.open('rb') as stream:
                    data = stream.read(entry.size + 1)
                if sha256(data).hexdigest() != digest:
                    raise OSError('文件已发生变化，请重新扫描')
                origin = None if action == '导出副本' else entry.identity
                copies.append(Change(target, data, None, origin=origin))
            if action == '导出副本':
                external.append(target)
            else:
                removals.append(Change(path, None, digest))
        if transact(host, action, copies + removals, external=tuple(external)):
            if action != '导出副本':
                host.rescan()
    except (OSError, ValueError) as error:
        host.status(str(error))
