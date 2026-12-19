from datetime import date, timedelta

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QComboBox, QInputDialog, QMenu, QPushButton

from .library import bank_matches, format_size
from .replay_files import edit_files
from .shell import open_replay
from .widgets import FilePage, button, confirm, label, row


def duration(seconds):
    if seconds is None:
        return '—'
    minutes, seconds = divmod(int(seconds), 60)
    return f'{minutes}:{seconds:02}'


def player_text(player):
    return ' · '.join(str(value) for value in (player.get('name'), player.get('race'), player.get('result')) if value)


class ReplaysPage(FilePage):
    def __init__(self, host):
        super().__init__(host, '最近录像', '搜索地图、玩家、文件名或备注  Ctrl+F',
                         ['地图 / 文件名', '时长', '时间', '目录'], [76, 144, 90])
        self.annotations = host.store.group('note:')
        self.duplicates = set()
        self.index = {}
        self.filters_list = []
        for name, choices in [('类型', ['全部目录', '多人目录', '战役目录', '其他目录']),
                              ('日期', ['全部日期', '今天', '近 7 天', '近 30 天']),
                              ('种族', ['全部种族', '人族', '虫族', '星灵', '未知']),
                              ('标记', ['全部录像', '已收藏', '有备注', '重复项', '读取异常'])]:
            box = QComboBox(accessibleName=name)
            box.addItems(choices)
            box.setCurrentText(host.store.get('filter:' + name, choices[0]))
            box.currentIndexChanged.connect(self.refresh)
            box.activated.connect(lambda index, box=box, name=name: host.store.set('filter:' + name, box.currentText()))
            self.filters_list.append(box)
            self.filters.addWidget(box)
        self.kind, self.date_filter, self.race, self.mark = self.filters_list
        more = QPushButton('整理与导出')
        menu = QMenu(more)
        for action in ['重命名', '导出副本', '移至子目录', '移入保管区']:
            menu.addAction(action, lambda checked=False, action=action: edit_files(self, action))
        menu.addSeparator()
        menu.addAction('按内容查重', self.check_duplicates)
        menu.addAction('为当前列表查找存档线索', self.link_library)
        menu.addAction('取消后台存档关联', lambda: host.jobs.link_all([]))
        more.setMenu(menu)
        self.tools.addWidget(more)
        self.tools.addWidget(button('清除筛选', self.clear_filters))
        self.name = label('', 'subheading')
        self.meta = label('', 'muted')
        self.play = button('用游戏打开', self.play_game, 'primary')
        self.players = label()
        self.star = button('收藏', self.favorite)
        self.note = button('编辑备注', self.edit_note)
        self.note_text = label('', 'muted')
        self.banks = button('查找候选存档', self.find_banks)
        self.file = label('', 'muted')
        self.reveal = button('在文件夹中显示', self.locate)
        self.panel.addWidget(self.name)
        self.panel.addWidget(self.meta)
        self.panel.addWidget(self.play)
        self.panel.addWidget(self.players)
        self.panel.addLayout(row(self.star, self.note))
        self.panel.addWidget(self.note_text)
        self.panel.addWidget(self.banks)
        self.panel.addWidget(self.file)
        self.panel.addWidget(self.reveal)
        self.panel.addStretch()
        self.table.verticalScrollBar().valueChanged.connect(self.prioritize)
        self.delay = QTimer(self, singleShot=True, interval=300)
        self.delay.timeout.connect(self.refresh)

    def clear_filters(self):
        for box in self.filters_list:
            box.setCurrentIndex(0)
            self.host.store.set('filter:' + box.accessibleName(), box.currentText())
        self.search.clear()

    def check_duplicates(self):
        self.host.jobs.compare([entry for entry in self.host.library.replays if self.host.in_scope(entry)])

    def set_duplicates(self, ids):
        self.duplicates = ids
        self.refresh()
        self.host.status(f'发现 {len(ids)} 份重复录像，已标记')

    def link_library(self):
        self.host.jobs.link_all(entry for entry in self.rows.items if not self.summary(entry).get('events_checked'))

    def summary(self, entry):
        return self.host.summaries.get(entry.identity, {})

    def render(self, entry):
        data = self.summary(entry)
        star = '★ ' if self.annotations.get(entry.identity, {}).get('star') else ''
        duplicate = '重复 · ' if entry.identity in self.duplicates else ''
        name = data.get('map') or entry.path.stem
        time = str(data['date'])[:16] if data.get('date') else '文件 ' + entry.timestamp[5:]
        return star + duplicate + name, duration(data.get('duration')), time, entry.kind

    def matches(self, entry, query, cutoff):
        if not self.host.in_scope(entry) or (self.kind.currentIndex() and self.kind.currentText() != entry.kind):
            return False
        data = self.summary(entry)
        note = self.annotations.get(entry.identity, {})
        if cutoff and (data.get('date') or entry.timestamp)[:10] < cutoff:
            return False
        if self.mark.currentIndex() and not (None, note.get('star'), note.get('text'),
                                            entry.identity in self.duplicates, data.get('error'))[self.mark.currentIndex()]:
            return False
        players = data.get('players') or []
        if self.race.currentIndex():
            known = {'Terran': '人族', 'Zerg': '虫族', 'Protoss': '星灵', '神族': '星灵'}
            races = [known.get(player.get('race'), player.get('race') or '未知') for player in players]
            if self.race.currentText() not in (races or ['未知']):
                return False
        if not query:
            return True
        text = ' '.join([entry.path.name, data.get('map') or '', note.get('text', ''),
                         data.get('date') or entry.timestamp, *(player_text(player) for player in players)])
        return query in text.casefold()

    def refresh(self):
        query = self.search.text().strip().casefold()
        days = [None, 0, 6, 29][self.date_filter.currentIndex()]
        cutoff = None if days is None else (date.today() - timedelta(days=days)).isoformat()
        items = [entry for entry in self.host.library.replays if self.matches(entry, query, cutoff)]
        self.index = {entry.identity: number for number, entry in enumerate(items)}
        self.display(items, '当前范围内没有录像。\n可清除筛选，或在设置中选择游戏文档。')
        self.prioritize()

    def prioritize(self):
        start = max(0, self.table.rowAt(0))
        entries = self.rows.items[start:start + 32]
        selected = self.current()
        if selected:
            entries.insert(0, selected)
        self.host.jobs.prioritize(entries)

    def updated(self, batch):
        selected = self.current()
        for entry, data in batch:
            index = self.index.get(entry.identity)
            if index is not None:
                self.rows.dataChanged.emit(self.rows.index(index, 0), self.rows.index(index, 3))
            if selected == entry:
                self.selection_changed()
        if self.search.text() or any(box.currentIndex() for box in [self.race, self.date_filter, self.mark]):
            if not self.delay.isActive():
                self.delay.start()

    def selection_changed(self):
        entry = self.current()
        for widget in [self.play, self.star, self.note, self.banks, self.reveal]:
            widget.setEnabled(bool(entry))
        if not entry:
            self.name.setText('选择一份录像')
            for field in (self.meta, self.players, self.note_text, self.file):
                field.clear()
            return
        data = self.summary(entry)
        note = self.annotations.get(entry.identity, {})
        self.name.setText(data.get('map') or entry.path.stem)
        time = '对局时间 ' + data['date'] if data.get('date') else '文件修改 ' + entry.timestamp
        self.meta.setText(f'{time}\n时长 {duration(data.get("duration"))}  ·  版本 {data.get("build") or "未知"}')
        lines = []
        for player in data.get('players') or []:
            team = player.get('team')
            lines.append((f'队伍 {team}  ' if team is not None else '') + player_text(player))
        if data.get('error'):
            lines.append(data['error'])
        self.players.setText('\n'.join(lines) or ('缺少玩家资料' if data else '等待解析…'))
        self.star.setText('取消收藏' if note.get('star') else '收藏')
        self.note_text.setText(note.get('text', ''))
        self.note_text.setVisible(bool(note.get('text')))
        count = len(bank_matches(entry, data.get('banks') or [], self.host.library.saves))
        self.banks.setText(f'查看候选存档 · {count}' if count else '查找候选存档')
        self.file.setText(f'{self.host.profile_label(*entry.scope)}\n{entry.path.name}\n{entry.kind}  ·  {format_size(entry.size)}')
        self.prioritize()

    def annotate(self, key, value):
        entry = self.current()
        if entry:
            note = self.annotations.setdefault(entry.identity, {})
            note[key] = value
            self.host.store.set('note:' + entry.identity, note)
            self.refresh()

    def favorite(self):
        if entry := self.current():
            self.annotate('star', not self.annotations.get(entry.identity, {}).get('star'))

    def edit_note(self):
        if entry := self.current():
            text, ok = QInputDialog.getMultiLineText(self, '本地备注', entry.path.name,
                                                    self.annotations.get(entry.identity, {}).get('text', ''))
            if ok and self.current() == entry:
                self.annotate('text', text.strip())

    def play_game(self):
        entry = self.current()
        if not entry or not confirm(self, '用游戏打开', f'通过系统关联启动游戏并打开 {entry.path.name}？'):
            return
        try:
            open_replay(entry, self.host.installs())
            self.host.status('已提交打开请求，播放结果请在游戏中查看')
        except OSError as error:
            self.host.status(str(error))

    def find_banks(self):
        entry = self.current()
        if entry:
            self.host.saves.from_replay(entry)
            self.host.switch(2)
