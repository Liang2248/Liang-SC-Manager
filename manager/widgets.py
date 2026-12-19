from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMessageBox, QPushButton, QScrollArea, QSplitter, QTableView, QVBoxLayout, QWidget,
)

from .shell import reveal


def label(text='', name=''):
    widget = QLabel()
    widget.setTextFormat(Qt.PlainText)
    widget.setText(str(text))
    widget.setObjectName(name)
    widget.setWordWrap(True)
    widget.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return widget


def button(title, action, name=''):
    widget = QPushButton(title)
    widget.setObjectName(name)
    widget.clicked.connect(lambda checked=False: action())
    return widget


def row(*items):
    layout = QHBoxLayout()
    layout.setSpacing(8)
    for item in items:
        if item is None:
            layout.addStretch()
        else:
            layout.addWidget(item)
    return layout


def confirm(parent, title, text):
    dialog = QMessageBox(QMessageBox.Question, title, '', QMessageBox.Yes | QMessageBox.Cancel, parent)
    dialog.setDefaultButton(QMessageBox.Cancel)
    dialog.setTextFormat(Qt.PlainText)
    dialog.setText(text)
    return dialog.exec() == QMessageBox.Yes


class Rows(QAbstractTableModel):
    def __init__(self, headers, render):
        super().__init__()
        self.headers = headers
        self.render = render
        self.items = []

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.items)

    def columnCount(self, parent=QModelIndex()):
        return len(self.headers)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.headers[section]

    def data(self, index, role=Qt.DisplayRole):
        if index.isValid() and role in (Qt.DisplayRole, Qt.ToolTipRole):
            return self.render(self.items[index.row()])[index.column()]


class FileTable(QTableView):
    details = Signal()

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.details.emit()
        else:
            super().keyPressEvent(event)


class FilePage(QWidget):
    def __init__(self, host, title, hint, headers, widths):
        super().__init__()
        self.host = host
        self.search = QLineEdit(placeholderText=hint, clearButtonEnabled=True)
        self.search.setAccessibleName(hint)
        self.count = label('', 'muted')
        self.tools = row(label(title, 'heading'), self.count, None)
        self.filters = row(self.search)
        self.layout_box = QVBoxLayout(self)
        self.layout_box.setSpacing(12)
        self.layout_box.setContentsMargins(20, 16, 20, 16)
        self.layout_box.addLayout(self.tools)
        self.layout_box.addLayout(self.filters)
        self.splitter = QSplitter()
        self.splitter.setChildrenCollapsible(False)
        self.layout_box.addWidget(self.splitter, 1)
        self.rows = Rows(headers, self.render)
        self.table = FileTable()
        self.table.setModel(self.rows)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(45)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setMinimumSectionSize(70)
        for column, width in enumerate(widths, 1):
            self.table.setColumnWidth(column, width)
        self.table.setAccessibleName(title)
        self.empty = label('', 'muted')
        self.empty.setAlignment(Qt.AlignCenter)
        self.left = QWidget()
        center = QVBoxLayout(self.left)
        center.setContentsMargins(0, 0, 0, 0)
        center.addWidget(self.table)
        center.addWidget(self.empty, 1)
        self.splitter.addWidget(self.left)
        self.detail = QScrollArea(widgetResizable=True)
        self.detail.setMinimumWidth(252)
        body = QFrame(objectName='detail')
        self.panel = QVBoxLayout(body)
        self.panel.setContentsMargins(16, 16, 16, 16)
        self.panel.setSpacing(12)
        self.back = button('返回列表', self.show_list)
        self.panel.addWidget(self.back)
        self.detail.setWidget(body)
        self.splitter.addWidget(self.detail)
        self.splitter.setSizes([620, 306])
        self.splitter.setStretchFactor(0, 1)
        self.narrow = False
        self.table.selectionModel().selectionChanged.connect(self.selection_changed)
        self.table.doubleClicked.connect(self.show_detail)
        self.table.details.connect(self.show_detail)
        self.view_button = button('详情', self.show_detail)
        self.tools.addWidget(self.view_button)
        self.search.textChanged.connect(self.refresh)

    def resizeEvent(self, event):
        self.narrow = event.size().width() < 780
        self.show_list()
        self.view_button.setVisible(self.narrow)
        self.back.setVisible(self.narrow)
        super().resizeEvent(event)

    def show_list(self):
        self.left.show()
        self.detail.setVisible(not self.narrow)

    def show_detail(self):
        if self.current():
            self.left.setVisible(not self.narrow)
            self.detail.show()

    def selected(self):
        return [self.rows.items[index.row()] for index in self.table.selectionModel().selectedRows()]

    def current(self):
        selected = self.selected()
        return selected[0] if selected else None

    def display(self, items, empty):
        previous = {item.identity for item in self.selected()}
        scroll = self.table.verticalScrollBar().value()
        self.rows.beginResetModel()
        self.rows.items = items
        self.rows.endResetModel()
        self.table.setVisible(bool(items))
        self.empty.setVisible(not items)
        self.empty.setText(empty)
        self.count.setText(f'{len(items):,} 份')
        if items:
            selection = self.table.selectionModel()
            selection.blockSignals(True)
            for index, item in enumerate(items):
                if item.identity in previous:
                    selection.select(self.rows.index(index, 0), selection.SelectionFlag.Select | selection.SelectionFlag.Rows)
            selection.blockSignals(False)
            if selection.hasSelection():
                self.table.verticalScrollBar().setValue(scroll)
            else:
                self.table.selectRow(0)
        else:
            self.show_list()
        self.selection_changed()

    def locate(self):
        entry = self.current()
        if entry:
            try:
                reveal(entry)
            except OSError as error:
                self.host.status(str(error))

    def copy_path(self):
        if self.current():
            QApplication.clipboard().setText(str(self.current().path))
            self.host.status('已复制本地路径')
