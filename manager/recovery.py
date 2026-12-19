from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel, QListWidget,
    QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from .library import format_size
from .operations import inspect_item, operations, restore

STATES = {'backing_up': '备份中断', 'applying': '待核对', 'completed': '完成', 'corrupt': '记录损坏'}


class RecoveryDialog(QDialog):
    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.setWindowTitle('恢复记录')
        self.resize(850, 560)
        layout = QVBoxLayout(self)
        self.summary = QLabel()
        layout.addWidget(self.summary)
        self.history = QListWidget()
        self.history.currentRowChanged.connect(self.inspect)
        layout.addWidget(self.history, 1)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(['文件位置', '核对结果', '原件', '当前 → 备份摘要'])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, 2)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        for label, callback in [('重新核对', self.refresh), ('关闭', self.reject), ('预览恢复', self.recover)]:
            button = QPushButton(label)
            if label == '预览恢复':
                button.setObjectName('primary')
                self.apply_button = button
            button.clicked.connect(callback)
            actions.addWidget(button)
            if label == '重新核对':
                actions.addStretch()
        self.table.itemChanged.connect(self.update_button)
        self.refresh()

    def refresh(self):
        self.history.clear()
        self.table.setRowCount(0)
        self.apply_button.setEnabled(False)
        try:
            self.records = operations(self.host)
        except OSError as error:
            self.summary.setText(f'记录目录不可用，{error}')
            return
        total = 0
        for record in self.records:
            try:
                date = datetime.fromisoformat(record['created_at']).astimezone().strftime('%Y-%m-%d %H:%M:%S')
            except (ValueError, OverflowError):
                date = '未知日期'
            total += sum(item['size'] for item in record['items'])
            label = f'{date}     {record["title"]}  ·  {len(record["items"])} 项  ·  {STATES[record["state"]]}'
            self.history.addItem(label)
        self.summary.setText(f'共 {len(self.records)} 条记录，清单原件合计 {format_size(total)}。勾选文件后预览，恢复时会先备份当前版本。')
        if self.records:
            self.history.setCurrentRow(0)

    def inspect(self, row):
        if row < 0:
            return
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        self.current = {}
        record = self.records[row]
        for index, item in enumerate(record['items']):
            self.table.insertRow(index)
            try:
                state, enabled, digest = inspect_item(self.host, record, item)
            except (KeyError, ValueError, OSError) as error:
                state, enabled, digest = f'无法核对，{error}', False, None
            name = QTableWidgetItem(item['path'])
            if enabled:
                self.current[index] = digest
                name.setCheckState(Qt.CheckState.Unchecked)
            hashes = f'{(digest or "—")[:10]} → {(item["before"] or "无")[:10]}' if enabled else '—'
            for column, cell in enumerate([name, QTableWidgetItem(state), QTableWidgetItem(format_size(item['size'])), QTableWidgetItem(hashes)]):
                cell.setToolTip(cell.text())
                self.table.setItem(index, column, cell)
        self.table.blockSignals(False)
        self.update_button()

    def selected(self):
        return {row: digest for row, digest in self.current.items()
                if self.table.item(row, 0).checkState() == Qt.CheckState.Checked}

    def update_button(self):
        self.apply_button.setEnabled(bool(self.selected()))

    def recover(self):
        selected = self.selected()
        if not selected:
            return
        record = self.records[self.history.currentRow()]
        changed = [record['items'][index]['path'] for index, digest in selected.items()
                   if digest and record['items'][index]['backup_only']]
        if changed:
            warning = '这些文件已有新进度，确认要将它们换回历史版本吗？\n' + '\n'.join(changed)
            yes = QMessageBox.StandardButton.Yes
            no = QMessageBox.StandardButton.No
            if QMessageBox.warning(self, '确认替换当前进度', warning, yes | no, no) != yes:
                return
        try:
            restore(self.host, record['id'], selected)
        except (ValueError, OSError, KeyError, IndexError) as error:
            QMessageBox.warning(self, '恢复已停止', str(error))
        self.refresh()
