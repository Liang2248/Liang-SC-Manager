from pathlib import Path

from PySide6.QtCore import QSignalBlocker, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFrame, QInputDialog, QMainWindow,
    QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from .hotkeys import HotkeysPage
from .jobs import Jobs
from .library import Library, REGIONS, uid
from .paths import documents_root, is_installation, require_local
from .recovery import RecoveryDialog
from .replays import ReplaysPage
from .saves import SavesPage
from .store import Store
from .theme import apply_theme
from .update import UpdatePanel, VERSION
from .widgets import button, confirm, label, row


class Window(QMainWindow):
    def __init__(self, data_dir: Path, root: Path | None = None):
        super().__init__()
        self.data_dir = data_dir
        self.store = Store(data_dir)
        self.root = root.absolute() if root else Path(self.store.get('root') or documents_root())
        self.account = self.profile = None
        self.aliases = {key: value for key, value in self.store.group('alias:').items() if value}
        self.library = Library(self.root)
        self.summaries = {}
        self.jobs = Jobs(self)
        self.jobs.scanned.connect(self.accept_scan)
        self.jobs.parsed.connect(self.accept_summaries)
        self.jobs.problem.connect(self.status)
        self.jobs.problem.connect(lambda: self.hotkeys.setEnabled(not self.jobs.scanning))
        self.setWindowTitle('星际资料管理器  ·  Liang SC Manager')
        area = self.screen().availableGeometry()
        self.resize(min(area.width(), 1150), min(area.height() - 48, 750))
        self.setMinimumSize(700, 470)
        self.build_shell()
        self.replays = ReplaysPage(self)
        self.saves = SavesPage(self)
        self.hotkeys = HotkeysPage(self)
        self.settings = self.build_settings()
        for page in [self.replays, self.hotkeys, self.saves, self.settings]:
            self.stack.addWidget(page)
        self.jobs.progress.connect(self.progress.setText)
        self.jobs.duplicates.connect(self.replays.set_duplicates)
        self.switch(self.store.get('page', 0))
        self.shortcuts = []
        for keys, callback in [('Ctrl+F', self.find), ('F5', self.rescan), ('Escape', self.escape)]:
            shortcut = QShortcut(QKeySequence(keys), self)
            shortcut.activated.connect(callback)
            self.shortcuts.append(shortcut)
        QApplication.styleHints().colorSchemeChanged.connect(self.sync_theme)
        self.sync_theme()
        QTimer.singleShot(0, self.rescan)

    def build_shell(self):
        container = QWidget()
        self.setCentralWidget(container)
        self.rail = QFrame(objectName='rail')
        nav = QVBoxLayout(self.rail)
        nav.setContentsMargins(12, 21, 12, 14)
        self.brand = label('星际资料', 'brand')
        nav.addWidget(self.brand)
        nav.addSpacing(22)
        self.links = []
        for index, title in enumerate(['录像', '快捷键', '存档', '设置']):
            if index == 3:
                nav.addStretch()
            link = button(title, lambda index=index: self.switch(index), 'nav')
            link.setCheckable(True)
            self.links.append(link)
            nav.addWidget(link)
        self.accounts = QComboBox(accessibleName='账号')
        self.profiles = QComboBox(accessibleName='档案')
        self.accounts.setMinimumWidth(116)
        self.profiles.setMinimumWidth(168)
        self.accounts.activated.connect(lambda: self.change_scope(True))
        self.profiles.activated.connect(lambda: self.change_scope(False))
        self.pause = button('暂停解析', self.toggle_pause)
        top = QFrame(objectName='top')
        top.setLayout(row(self.accounts, self.profiles, None, self.pause, button('重新扫描', self.rescan)))
        top.layout().setContentsMargins(20, 12, 20, 12)
        self.stack = QStackedWidget()
        center = QWidget()
        content = QVBoxLayout(center)
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(0)
        content.addWidget(top)
        content.addWidget(self.stack, 1)
        shell = row(self.rail, center)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        shell.setStretch(1, 1)
        container.setLayout(shell)
        self.progress = label('', 'muted')
        self.statusBar().addPermanentWidget(self.progress)
        self.statusBar().setSizeGripEnabled(False)

    def resizeEvent(self, event):
        if hasattr(self, 'rail'):
            compact = event.size().width() < 870
            self.rail.setFixedWidth(102 if compact else 166)
            self.brand.setText('星际' if compact else '星际资料')
        super().resizeEvent(event)

    def status(self, message):
        self.statusBar().showMessage(str(message))

    def sync_theme(self):
        apply_theme(self.theme.currentText())

    def toggle_pause(self):
        self.jobs.pause(not self.jobs.paused)
        self.pause.setText('继续解析' if self.jobs.paused else '暂停解析')

    def escape(self):
        page = self.stack.currentWidget()
        if page in (self.replays, self.saves):
            page.show_list()
            page.table.setFocus()

    def find(self):
        search = getattr(self.stack.currentWidget(), 'search', None)
        if search is not None:
            search.setFocus()
            search.selectAll()

    def switch(self, index):
        if self.stack.currentWidget() is self.hotkeys and index != 1 and not self.hotkeys.can_leave():
            index = 1
        for number, link in enumerate(self.links):
            link.setChecked(number == index)
        self.profiles.setVisible(index != 1)
        self.stack.setCurrentIndex(index)
        self.store.set('page', index)
        if index == 2:
            self.saves.refresh()

    def account_label(self, account):
        if account is None:
            return '文档根目录'
        key = uid(self.root, account)
        if key in self.aliases:
            return self.aliases[key]
        return '账号 ' + (str(self.library.accounts.index(account) + 1) if account in self.library.accounts else '—')

    def profile_label(self, account, profile):
        if not profile:
            return self.account_label(account)
        region = profile.partition('-')[0]
        zone = REGIONS.get(region, '地区 ' + region)
        key = uid(self.root, account, profile)
        number = self.library.profiles.index((account, profile)) + 1
        alias = self.aliases.get(key, '档案 ' + str(number))
        return f'{self.account_label(account)} · {zone} · {alias}'

    def in_scope(self, entry):
        if self.profile:
            return entry.scope == self.profile
        return not self.account or entry.account == self.account

    def selectors(self):
        with QSignalBlocker(self.accounts), QSignalBlocker(self.profiles):
            self.accounts.clear()
            self.accounts.addItem('全部账号', None)
            self.accounts_list = [None, *self.library.accounts]
            for account in self.library.accounts:
                self.accounts.addItem(self.account_label(account))
            self.accounts.setCurrentIndex(self.accounts_list.index(self.account))
            self.profiles.clear()
            self.profiles.addItem('全部档案')
            self.profile_list = [None]
            for pair in self.library.profiles:
                if not self.account or self.account == pair[0]:
                    self.profile_list.append(pair)
                    self.profiles.addItem(self.profile_label(*pair))
            self.profiles.setCurrentIndex(self.profile_list.index(self.profile))
        self.replays.refresh()
        self.saves.refresh()
        self.hotkeys.refresh()
        self.paths_status()

    def change_scope(self, account_change):
        if not self.hotkeys.can_leave():
            self.accounts.setCurrentIndex(self.accounts_list.index(self.account))
            self.profiles.setCurrentIndex(self.profile_list.index(self.profile))
            return
        if account_change:
            self.account = self.accounts_list[self.accounts.currentIndex()]
            self.profile = None
        else:
            self.profile = self.profile_list[self.profiles.currentIndex()]
        self.saves.clear_source()
        self.store.set('scope:' + uid(self.root), [self.account, self.profile])
        self.selectors()

    def rescan(self):
        if not self.hotkeys.can_leave():
            return
        self.hotkeys.setEnabled(False)
        self.status('正在读取档案…')
        self.jobs.rescan(self.root)

    def accept_scan(self, library):
        self.hotkeys.setEnabled(True)
        self.store.apply_identities(library)
        self.library = library
        self.summaries = self.store.summaries(library.replays)
        self.replays.duplicates.clear()
        account, profile = self.store.get('scope:' + uid(self.root), [None, None])
        self.account = account if account in library.accounts else None
        pair = tuple(profile) if profile else None
        self.profile = pair if pair in library.profiles and (not self.account or pair[0] == self.account) else None
        self.jobs.enqueue(entry for entry in library.replays if entry.identity not in self.summaries)
        self.selectors()
        info = f'{len(library.accounts)} 个账号  ·  {len(library.profiles)} 份档案  ·  {len(library.replays):,} 份录像'
        self.status(next(iter(library.issues), info))

    def accept_summaries(self, batch):
        self.store.cache(batch)
        for entry, data in batch:
            self.summaries[entry.identity] = data
        self.replays.updated(batch)
        self.saves.updated(batch)

    def build_settings(self):
        scroll = QScrollArea(widgetResizable=True)
        panel = QWidget()
        scroll.setWidget(panel)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(24, 18, 24, 24)
        layout.setSpacing(13)
        layout.addWidget(label('设置', 'heading'))
        self.locations = label('', 'muted')
        layout.addWidget(label('资料位置', 'subheading'))
        layout.addWidget(self.locations)
        layout.addLayout(row(button('选择游戏文档', self.choose_documents), button('使用系统文档', self.reset_documents),
                             button('添加游戏安装目录', self.choose_install), button('移除手选安装', self.remove_install), None))
        layout.addLayout(row(button('账号别名', lambda: self.rename_scope(False)),
                             button('档案别名', lambda: self.rename_scope(True)), None))
        self.theme = QComboBox()
        self.theme.addItems(['跟随系统', '浅色', '深色'])
        self.theme.setCurrentText(self.store.get('theme', '跟随系统'))
        self.theme.currentTextChanged.connect(lambda mode: self.store.set('theme', mode))
        self.theme.currentTextChanged.connect(self.sync_theme)
        layout.addLayout(row(label('外观', 'subheading'), self.theme, None))
        layout.addWidget(label('本地数据', 'subheading'))
        layout.addLayout(row(button('备份与恢复记录', self.recovery), button('清空解析缓存并重扫', self.reset_cache), None))
        layout.addWidget(label(f'收藏、备注、别名、关联记录与备份保存在本机。\n{self.data_dir}', 'muted'))
        self.updates = UpdatePanel(self)
        layout.addWidget(self.updates)
        layout.addWidget(label(f'Liang SC Manager   {VERSION}  ·  社区工具，与暴雪无隶属关系', 'muted'))
        layout.addStretch()
        return scroll

    def installs(self):
        roots = [Path(value) for value in self.store.get('installs', [])]
        if self.library.install and self.library.install not in roots:
            roots.append(self.library.install)
        return roots

    def paths_status(self):
        sources = [f'游戏文档   {self.root}']
        for root in self.installs():
            source = '自动发现' if root == self.library.install else '手动选择'
            if not is_installation(root):
                source += '，暂时不可用'
            sources.append(f'安装目录（{source}）   {root}')
        if len(sources) == 1:
            sources.append('尚未找到安装位置，可继续浏览本地资料。')
        sources.extend(f'{issue}  × {count}' for issue, count in self.library.issues.items())
        self.locations.setText('\n'.join(sources))

    def choose_documents(self):
        path = QFileDialog.getExistingDirectory(self, '选择含 Accounts 的 StarCraft II 文档目录')
        if path:
            self.rebind(Path(path))

    def reset_documents(self):
        self.rebind(documents_root(), automatic=True)

    def rebind(self, path, automatic=False):
        if not self.hotkeys.can_leave():
            return
        try:
            if not automatic and not require_local(path / 'Accounts').is_dir():
                raise OSError()
        except OSError:
            self.status('请选择本地磁盘上包含 Accounts 的游戏文档目录')
            return
        self.store.set('root', None if automatic else str(path))
        self.root = path
        self.saves.clear_source()
        self.account = self.profile = None
        self.library = Library(path)
        self.summaries.clear()
        self.selectors()
        self.rescan()

    def choose_install(self):
        value = QFileDialog.getExistingDirectory(self, '选择 StarCraft II 安装位置')
        if not value:
            return
        if not is_installation(Path(value)):
            self.status('需要 StarCraft II.exe、Versions 和 SC2Data')
            return
        self.store.set('installs', sorted(set(self.store.get('installs', []) + [value])))
        self.paths_status()

    def remove_install(self):
        choices = self.store.get('installs', [])
        if not choices:
            self.status('当前没有手选安装位置')
            return
        value, ok = QInputDialog.getItem(self, '移除本地记录', '安装位置', choices, editable=False)
        if ok:
            choices.remove(value)
            self.store.set('installs', choices)
            self.paths_status()

    def rename_scope(self, profile):
        pair = self.profile if profile else (self.account,)
        if not pair or not pair[0]:
            self.status('请先在顶部选择一个' + ('档案' if profile else '账号'))
            return
        key = uid(self.root, *pair)
        value, ok = QInputDialog.getText(self, '本地别名', '留空恢复默认名称', text=self.aliases.get(key, ''))
        if ok:
            self.store.set('alias:' + key, value.strip()[:32])
            self.aliases = {key: name for key, name in self.store.group('alias:').items() if name}
            self.selectors()

    def reset_cache(self):
        if confirm(self, '重建索引', '将重新解析录像。保留收藏、备注、备份和手动关联。'):
            self.store.clear()
            self.rescan()

    def recovery(self):
        RecoveryDialog(self).exec()

    def closeEvent(self, event):
        if not self.hotkeys.can_leave():
            event.ignore()
            return
        self.jobs.shutdown()
        self.updates.safe_exit()
        self.store.close()
        event.accept()
