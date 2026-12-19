from __future__ import annotations

import hashlib
from pathlib import Path

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout,
    QHeaderView, QInputDialog, QLabel, QLineEdit, QMenu, QMessageBox, QPlainTextEdit,
    QPushButton, QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .defaults import Experiment
from .hotkeys_model import Binding, Scheme, guard_delete, read_small, references
from .library import uid
from .operations import Change, fingerprint, transact
from .paths import require_local


FILTER = '快捷键方案 (*.SC2Hotkeys)'


def _label(text, style='muted'):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setObjectName(style)
    label.setWordWrap(True)
    return label


def _display(value):
    if value is None:
        return '移除覆盖'
    return value or '显式空值'


def _account(path):
    return path.parent.parent.name


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def destination(root: Path, account: str, name: str) -> Path:
    stem = name.strip()
    if stem.casefold().endswith('.sc2hotkeys'):
        stem = stem[:-len('.SC2Hotkeys')]
    if (not stem or stem.endswith(('.', ' ')) or len(stem) > 128
            or any(ord(char) < 32 or char in '<>:"/\\|?*' for char in stem)):
        raise ValueError('请使用有效的方案名称，最长 128 个字符。')
    directory = require_local(root / 'Accounts' / account)
    return require_local(directory / 'Hotkeys' / (stem + '.SC2Hotkeys'), missing=True)


class KeyCapture(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle('录入按键')
        self.value = ''
        layout = QVBoxLayout(self)
        layout.addWidget(_label('按下单键或组合键。按 Esc 退出，特殊按键可手工输入。'))

    def event(self, event):
        if event.type() == QEvent.Type.ShortcutOverride:
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.reject()
            return
        if event.isAutoRepeat() or event.key() in (Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Shift, Qt.Key.Key_Meta):
            return
        text = QKeySequence(event.keyCombination()).toString(QKeySequence.SequenceFormat.PortableText)
        if text and ',' not in text:
            self.value = text
            self.accept()


class EditDialog(QDialog):
    def __init__(self, parent, scheme: Scheme, entry: Binding):
        super().__init__(parent)
        self.setWindowTitle('编辑按键')
        self.resize(510, 240)
        self.scheme = scheme
        self.entry = entry
        layout = QVBoxLayout(self)
        layout.addWidget(_label(entry.label, 'subheading'))
        layout.addWidget(_label(f'文件原值  {_display(entry.value)}。多个按键用英文逗号分隔。'))
        self.field = QLineEdit(scheme.current(entry) or '')
        self.field.setPlaceholderText('留空表示显式空赋值')
        self.field.setMaxLength(max(1024, len(entry.value)))
        layout.addWidget(self.field)
        choices = QHBoxLayout()
        layout.addLayout(choices)
        for title, callback in [('追加录入', self.capture), ('恢复原值', lambda: self.apply(entry.value)),
                                ('移除覆盖', lambda: self.apply(None))]:
            button = QPushButton(title)
            button.setAutoDefault(False)
            button.clicked.connect(callback)
            choices.addWidget(button)
        layout.addWidget(_label('移除覆盖会删去整行。游戏继承值未知，请在游戏内核对。'))
        actions = QDialogButtonBox()
        actions.addButton('取消', QDialogButtonBox.ButtonRole.RejectRole)
        actions.addButton('应用到草稿', QDialogButtonBox.ButtonRole.AcceptRole).setDefault(True)
        actions.rejected.connect(self.reject)
        actions.accepted.connect(lambda: self.apply(self.field.text()))
        layout.addWidget(actions)

    def capture(self):
        capture = KeyCapture(self)
        if capture.exec():
            self.field.setText(','.join(filter(None, (self.field.text().strip(), capture.value))))

    def apply(self, value):
        try:
            self.scheme.set(self.entry, value)
        except ValueError as error:
            QMessageBox.warning(self, '按键格式', str(error))
            return
        self.accept()


class HotkeysPage(QWidget):
    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.path = None
        self.scheme = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        top = QHBoxLayout()
        layout.addLayout(top)
        top.addWidget(_label('快捷键', 'heading'))
        top.addStretch()
        self.search = QLineEdit()
        self.search.setPlaceholderText('搜索命令、中文别名或按键')
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter)
        top.addWidget(self.search, 1)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        self.selector = QComboBox()
        self.selector.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.selector.setMinimumContentsLength(8)
        self.selector.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.selector.activated.connect(self.choose)
        controls.addWidget(self.selector, 1)
        self.import_button = QPushButton('导入')
        self.import_button.clicked.connect(lambda: self.manage('导入'))
        controls.addWidget(self.import_button)
        self.more = QPushButton('方案操作')
        self.menu = QMenu(self.more)
        self.more.setMenu(self.menu)
        self.actions = {}
        for name in ['比较差异', '导出', '复制到账号', '移动到账号', '重命名', '删除']:
            action = self.menu.addAction(name)
            action.triggered.connect(lambda checked=False, operation=name: self.manage(operation))
            self.actions[name] = action
        controls.addWidget(self.more)
        self.hint = _label('')
        layout.addWidget(self.hint)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(['命令', '当前值', '待改值'])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.cellActivated.connect(self.edit)
        self.table.currentCellChanged.connect(self.update_editor)
        layout.addWidget(self.table, 1)
        self.warning = _label('')
        layout.addWidget(self.warning)
        footer = QHBoxLayout()
        layout.addLayout(footer)
        self.guide = QPushButton('游戏内切换方法')
        self.guide.clicked.connect(self.instructions)
        footer.addWidget(self.guide)
        self.default = QPushButton('游戏默认方案')
        self.default.clicked.connect(self.check_default)
        self.default.setEnabled(False)
        footer.addWidget(self.default)
        footer.addStretch()
        self.edit_button = QPushButton('编辑按键')
        self.edit_button.clicked.connect(lambda: self.edit(self.table.currentRow()))
        footer.addWidget(self.edit_button)
        self.discard_button = QPushButton('放弃草稿')
        self.discard_button.clicked.connect(self.discard)
        footer.addWidget(self.discard_button)
        self.save_button = QPushButton('查看并保存')
        self.save_button.setObjectName('primary')
        self.save_button.clicked.connect(self.save)
        footer.addWidget(self.save_button)
        self.refresh()

    def preference(self):
        return 'hotkeys:' + uid(self.host.root, self.host.account or '*')

    def refresh(self):
        if self.scheme and self.scheme.pending:
            return
        remembered = self.host.store.get(self.preference())
        self.selector.clear()
        index = 0
        for path in self.host.library.hotkeys:
            account = _account(path)
            if self.host.account and account != self.host.account:
                continue
            if uid(path) == remembered:
                index = self.selector.count()
            self.selector.addItem(f'{self.host.account_label(account)}  ·  {path.stem}', path)
        self.selector.setCurrentIndex(index if self.selector.count() else -1)
        self.load(self.selector.currentData())

    def choose(self, index):
        previous = self.path
        if not self.can_leave():
            previous_index = next((row for row in range(self.selector.count())
                                   if self.selector.itemData(row) == previous), -1)
            self.selector.setCurrentIndex(previous_index)
            return
        self.load(self.selector.itemData(index))

    def load(self, path):
        self.path = path
        self.scheme = None
        restricted = self.host.account is None
        self.import_button.setEnabled(not restricted)
        self.more.setEnabled(bool(path))
        for name, action in self.actions.items():
            action.setEnabled(not restricted or name in ('比较差异', '导出'))
        info = ['方案属于账号，可能影响多个地区。']
        if restricted:
            info.append('请在顶部选择一个账号后编辑或导入。')
        if path is None:
            info.append('当前范围没有本地方案。')
        else:
            try:
                self.scheme = Scheme(read_small(path))
                self.host.store.set(self.preference(), uid(path))
                if self.scheme.reason:
                    info.append(self.scheme.reason)
                refs = references(self.host.root, _account(path))
                for source, names in refs.items():
                    if names:
                        info.append(f'{source}配置指向 {"、".join(names)[:100]}。')
                if not any(refs.values()):
                    info.append('配置中未找到方案引用。')
                if not restricted:
                    info.append(Experiment(self.host).status(path.stem))
            except (OSError, ValueError) as error:
                info.append(f'读取方案或配置失败，{error}')
        self.default.setEnabled(bool(self.scheme and not restricted and not self.scheme.reason))
        self.hint.setText(' '.join(info))
        self.render()

    def render(self):
        previous = self.table.currentRow()
        entries = self.scheme.bindings if self.scheme else []
        self.table.setUpdatesEnabled(False)
        self.table.setRowCount(0)
        self.table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            label = f'{entry.alias}  ·  {entry.command}' if entry.alias else entry.command
            pending = _display(self.scheme.current(entry)) if entry.line in self.scheme.pending else '—'
            for column, value in enumerate([label, _display(entry.value), pending]):
                cell = QTableWidgetItem(value)
                cell.setToolTip(f'{entry.label}\n{value}')
                self.table.setItem(row, column, cell)
        self.table.setUpdatesEnabled(True)
        if entries:
            self.table.setCurrentCell(max(0, min(previous, len(entries) - 1)), 0)
        self.filter()
        dirty = bool(self.scheme and self.scheme.pending)
        self.save_button.setVisible(dirty)
        self.discard_button.setVisible(dirty)
        conflicts = self.scheme.conflicts() if dirty else []
        self.warning.setText(conflicts[0] if conflicts else '')
        self.warning.setToolTip('\n'.join(conflicts))
        self.warning.setVisible(bool(conflicts))

    def filter(self):
        query = self.search.text().strip().casefold()
        if self.scheme:
            for row, entry in enumerate(self.scheme.bindings):
                source = ' '.join([entry.label, entry.alias, entry.value, self.scheme.current(entry) or ''])
                self.table.setRowHidden(row, query not in source.casefold())
        self.update_editor()

    def update_editor(self):
        row = self.table.currentRow()
        self.edit_button.setEnabled(bool(self.scheme and self.host.account and not self.scheme.reason
                                         and 0 <= row < len(self.scheme.bindings) and not self.table.isRowHidden(row)
                                         and self.scheme.bindings[row].editable))

    def edit(self, row, column=0):
        if self.edit_button.isEnabled() and row == self.table.currentRow():
            if EditDialog(self, self.scheme, self.scheme.bindings[row]).exec():
                self.render()

    def discard(self):
        self.scheme.pending.clear()
        self.render()

    def save(self):
        if not self.scheme or not self.scheme.pending or self.host.account != _account(self.path):
            return False
        conflicts = self.scheme.conflicts()
        if conflicts:
            message = '以下按键可能冲突。继续预览吗？\n' + '\n'.join(conflicts[:10])
            yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
            if QMessageBox.question(self, '核对按键', message, yes | no, no) != yes:
                return False
        try:
            data = self.scheme.render()
        except ValueError as error:
            QMessageBox.warning(self, '无法保存', str(error))
            return False
        if not transact(self.host, '保存快捷键', [Change(self.path, data, _digest(self.scheme.original))]):
            return False
        self.scheme = Scheme(data)
        self.render()
        self.host.status('文件已保存，待游戏验证。可在设置中恢复原件。')
        return True

    def can_leave(self):
        if not self.scheme or not self.scheme.pending:
            return True
        prompt = QMessageBox(self)
        prompt.setWindowTitle('未保存的快捷键')
        prompt.setText('当前方案还有待保存的修改。')
        back = prompt.addButton('返回编辑', QMessageBox.ButtonRole.RejectRole)
        discard = prompt.addButton('放弃', QMessageBox.ButtonRole.DestructiveRole)
        save = prompt.addButton('查看并保存', QMessageBox.ButtonRole.AcceptRole)
        prompt.setDefaultButton(back)
        prompt.exec()
        if prompt.clickedButton() == discard:
            self.discard()
            return True
        return prompt.clickedButton() == save and self.save()

    def check_default(self):
        from .default_dialog import DefaultDialog
        if self.path and self.host.account and self.can_leave():
            DefaultDialog(self).exec()
            self.load(self.path)

    def instructions(self):
        QMessageBox.information(self, '在游戏内切换方案',
                                '在对应账号的游戏选项中打开快捷键，选择需要的方案并正常退出。'
                                '再次进入游戏核实按键，再回到这里重扫，查看配置文件引用。')

    def compare(self):
        selected, _ = QFileDialog.getOpenFileName(self, '选择要比较的方案', '', FILTER)
        if not selected:
            return
        other = Scheme(read_small(Path(selected)))
        changes = self.scheme.compare(other)
        dialog = QDialog(self)
        dialog.resize(640, 410)
        dialog.setWindowTitle('方案差异')
        layout = QVBoxLayout(dialog)
        layout.addWidget(_label(f'当前草稿  {self.path.stem}  →  {Path(selected).stem}'))
        details = QPlainTextEdit()
        details.setReadOnly(True)
        details.setPlainText('\n'.join(changes) or '命令值一致。')
        layout.addWidget(details)
        done = QPushButton('关闭')
        done.clicked.connect(dialog.accept)
        layout.addWidget(done)
        dialog.exec()

    def ask_target(self, operation, account, stem):
        if operation in ('复制到账号', '移动到账号'):
            targets = [name for name in self.host.library.accounts if name != account]
            if not targets:
                raise ValueError('还没有其他账号。')
            labels = [f'{index + 1}  ·  {self.host.account_label(value)}' for index, value in enumerate(targets)]
            choice, ok = QInputDialog.getItem(self, operation, '目标账号', labels, editable=False)
            if not ok:
                return None
            account = targets[labels.index(choice)]
        suggestion = stem
        if operation != '重命名':
            counter = 1
            while fingerprint(destination(self.host.root, account, suggestion)):
                counter += 1
                suggestion = f'{stem} ({counter})'
        name, ok = QInputDialog.getText(self, operation, f'{self.host.account_label(account)}  ·  方案名称', text=suggestion)
        if not ok:
            return None
        target = destination(self.host.root, account, name)
        if fingerprint(target):
            raise ValueError('已有同名方案，请另选名称。')
        return target

    def manage(self, operation):
        try:
            if operation == '比较差异':
                if not self.scheme:
                    raise ValueError('请先选择一份可以读取的方案。')
                self.compare()
                return
            if not self.can_leave():
                return
            account = self.host.account
            if operation != '导出' and not account:
                raise ValueError('请先选择单个账号。')
            if operation == '导入':
                selected, _ = QFileDialog.getOpenFileName(self, '导入方案', '', FILTER)
                if not selected:
                    return
                source = Path(selected)
                data = read_small(source)
                scheme = Scheme(data)
                if source.suffix.casefold() != '.sc2hotkeys' or scheme.reason:
                    raise ValueError(scheme.reason or '请使用 SC2Hotkeys 文件。')
            else:
                source = self.path
                if not source or not self.scheme:
                    raise ValueError('请先选择一份可以读取的方案。')
                data = self.scheme.original
                if _digest(data) != fingerprint(source):
                    raise ValueError('方案已被外部修改，请重扫。')
            if operation == '导出':
                selected, _ = QFileDialog.getSaveFileName(self, '导出方案', source.name, FILTER)
                if selected:
                    target = Path(selected)
                    if target.suffix.casefold() != '.sc2hotkeys':
                        target = target.with_name(target.name + '.SC2Hotkeys')
                    if transact(self.host, '导出快捷键', [Change(target, data, None)], external=(target,)):
                        self.host.status('已导出所选方案。')
                return
            changes = []
            if operation in ('移动到账号', '重命名', '删除'):
                guard_delete(self.host.root, source)
                changes.append(Change(source, None, _digest(data)))
            if operation != '删除':
                target = self.ask_target(operation, account, source.stem)
                if not target:
                    return
                changes.append(Change(target, data, None))
            if transact(self.host, operation + '快捷键方案', changes):
                if operation in ('导入', '重命名'):
                    self.host.store.set(self.preference(), uid(target))
                self.host.rescan()
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, operation, str(error))
