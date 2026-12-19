from collections import defaultdict

from PySide6.QtWidgets import QComboBox, QInputDialog

from .library import format_size
from .operations import Change, fingerprint, transact
from .widgets import FilePage, button, label, row


class SavesPage(FilePage):
    def __init__(self, host):
        super().__init__(host, '存档', '搜索地图、别名、分组或文件名  Ctrl+F',
                         ['地图 / 文件名', '类别', '分组', '修改时间'], [90, 90, 146])
        self.source = None
        self.all_source = False
        self.evidence = defaultdict(list)
        self.mode = QComboBox(accessibleName='存档视图')
        self.mode.addItems(['按地图', '按文件夹', '普通存档'])
        self.mode.activated.connect(self.clear_source)
        self.mode.activated.connect(self.refresh)
        self.filters.addWidget(self.mode)
        self.reset = button('全部存档', self.reset_view)
        self.filters.addWidget(self.reset)
        self.tools.addWidget(button('备份与恢复记录', host.recovery))
        self.notice = label('', 'muted')
        self.layout_box.insertWidget(2, self.notice)
        self.title = label('', 'subheading')
        self.meta = label('', 'muted')
        self.reason = label()
        self.bind = button('关联到录像', self.bind_to)
        self.alias = button('设置地图别名', self.set_alias)
        self.exclude = button('排除此候选', lambda: self.decide('排除'))
        self.undo = button('解除关联', self.unbind)
        self.backup = button('备份所选', self.backup_files, 'primary')
        self.group_backup = button('整组备份', lambda: self.backup_files(True))
        self.folder = button('在文件夹中显示', self.locate)
        self.copy = button('复制路径', self.copy_path)
        for widget in (self.title, self.meta, self.reason, self.bind, self.alias, self.exclude, self.undo):
            self.panel.addWidget(widget)
        self.panel.addLayout(row(self.backup, self.group_backup))
        self.panel.addWidget(self.folder)
        self.panel.addWidget(self.copy)
        self.panel.addStretch()
        self.source_options = button('浏览同档案的所有 Bank', self.toggle_source)
        self.filters.addWidget(self.source_options)
        self.links = host.store.links()
        self.aliases = host.store.group('map:')

    def clear_source(self):
        self.source = None
        self.all_source = False

    def reset_view(self):
        self.clear_source()
        self.search.clear()
        self.mode.setCurrentIndex(0)
        self.refresh()

    def toggle_source(self):
        self.all_source = not self.all_source
        self.refresh()

    def from_replay(self, entry):
        self.source = entry.identity
        self.all_source = False
        self.search.clear()
        self.mode.setCurrentIndex(0)
        if not self.host.summaries.get(self.source, {}).get('events_checked'):
            self.host.jobs.find_banks(entry)
        self.refresh()

    def title_for(self, entry):
        return (self.aliases.get(entry.identity) or self.host.summaries.get(entry.identity, {}).get('map')
                or entry.path.stem)

    def updated(self, batch):
        if any(data.get('events_checked') or entry.identity == self.source for entry, data in batch):
            self.refresh()

    def render(self, entry):
        names = self.evidence.get(entry.identity, [])
        name = entry.path.name
        if self.mode.currentIndex() == 0 and names:
            name = names[0][0] + ' · ' + name
        return name, entry.kind, entry.group or '—', entry.timestamp

    def build_evidence(self):
        self.evidence.clear()
        self.links = self.host.store.links()
        self.replays = {entry.identity: entry for entry in self.host.library.replays if self.host.in_scope(entry)}
        if self.source and self.source not in self.replays:
            self.clear_source()
        self.origin = self.replays.get(self.source)
        by_name = defaultdict(list)
        for item in self.host.library.saves:
            if item.kind == '分组' and self.host.in_scope(item):
                by_name[item.scope, item.path.stem.casefold()].append(item)
        for (rid, bid), (choice, title) in self.links.items():
            if rid in self.replays and choice == '手动确认' and (not self.source or rid == self.source):
                self.evidence[bid].append((self.title_for(self.replays[rid]), choice, rid))
        for replay in ([self.origin] if self.origin else self.replays.values()):
            data = self.host.summaries.get(replay.identity, {})
            for name in set(data.get('banks') or []):
                key = name.casefold().removesuffix('.sc2bank')
                for bank in by_name.get((replay.scope, key), []):
                    if (replay.identity, bank.identity) not in self.links:
                        self.evidence[bank.identity].append((self.title_for(replay), '录像推测', replay.identity))

    def refresh(self):
        self.build_evidence()
        self.source_options.setVisible(bool(self.source))
        self.source_options.setText('仅查看候选' if self.all_source else '浏览同档案的所有 Bank')
        query = self.search.text().casefold().strip()
        mode = self.mode.currentIndex()
        items = []
        for item in self.host.library.saves:
            if not self.host.in_scope(item) or (mode == 2) != (item.kind == '普通存档'):
                continue
            evidence = self.evidence.get(item.identity, [])
            if self.origin and (item.scope != self.origin.scope or (not self.all_source and not evidence)):
                continue
            names = ' '.join(title for title, reason, rid in evidence)
            if query and query not in f'{names} {item.group} {item.path.name}'.casefold():
                continue
            items.append(item)
        if mode == 0:
            items.sort(key=self.rank)
        elif mode == 1:
            items.sort(key=lambda item: (item.path.parent, -item.modified))
        self.notice.setVisible(bool(self.origin))
        if self.origin:
            data = self.host.summaries.get(self.source, {})
            hint = '正在读取录像事件…'
            if data.get('events_checked'):
                hint = data.get('error') or ('按同档案分组文件匹配' if data.get('banks') else '当前录像中没有可用的存档名称')
            self.notice.setText(self.title_for(self.origin) + '  ·  ' + hint)
        self.display(items, '当前没有候选，请浏览同档案的所有 Bank 并手动关联。' if self.origin else '当前范围内没有匹配的存档')

    def rank(self, item):
        evidence = self.evidence.get(item.identity, [])
        return (not any(reason == '手动确认' for title, reason, rid in evidence),
                not evidence, evidence[0][0] if evidence else '', -len(evidence), -item.modified)

    def selection_changed(self):
        item = self.current()
        for widget in (self.folder, self.copy, self.backup):
            widget.setEnabled(bool(item))
        can_bind = bool(item and item.kind in ('分组', '直属', '其他目录'))
        self.bind.setVisible(can_bind)
        self.group_backup.setVisible(bool(item and item.kind == '分组'))
        self.exclude.setVisible(bool(can_bind and self.origin))
        self.alias.setVisible(bool(self.origin))
        self.undo.setVisible(bool(item and any(bid == item.identity and rid in self.replays
                                              for rid, bid in self.links)))
        if not item:
            self.title.setText('选择一份存档')
            self.meta.clear()
            self.reason.clear()
            return
        self.title.setText(item.path.name)
        self.meta.setText(f'{self.host.profile_label(*item.scope)}\n{item.kind}  ·  {item.group or "无分组"}\n'
                          f'{item.timestamp}  ·  {format_size(item.size)}')
        self.bind.setText('确认关联到所选录像' if self.origin else '手动关联到录像')
        evidence = [f'{choice} · {title}\n{self.replays[rid].path.name}'
                    for title, choice, rid in self.evidence.get(item.identity, [])]
        if self.links.get((self.source, item.identity), ('',))[0] == '排除':
            evidence.append('已手动排除，可解除后重新匹配')
        self.reason.setText('\n'.join(evidence) if evidence else ('地图归属未知' if can_bind else ''))

    def pick_replay(self, choices):
        if not choices:
            self.host.status('同档案内没有可关联的录像')
            return None
        labels = [f'{index + 1}. {self.title_for(entry)} · {entry.timestamp} · {entry.path.name}'
                  for index, entry in enumerate(choices)]
        value, ok = QInputDialog.getItem(self, '选择关联来源', '同档案录像', labels, editable=False)
        return choices[labels.index(value)] if ok else None

    def bind_to(self):
        self.decide('手动确认')

    def unbind(self):
        self.decide('')

    def decide(self, choice):
        item = self.current()
        if not item:
            return
        replay = self.origin
        if not replay or (not choice and (self.source, item.identity) not in self.links):
            choices = [entry for entry in self.replays.values() if entry.scope == item.scope and
                       (choice or (entry.identity, item.identity) in self.links)]
            replay = self.pick_replay(choices)
        if replay and replay.scope == item.scope:
            self.host.store.link(replay.identity, item.identity, choice, self.title_for(replay))
            self.refresh()

    def set_alias(self):
        if self.origin:
            text, ok = QInputDialog.getText(self, '地图别名', '此录像的本地地图名称', text=self.title_for(self.origin))
            if ok:
                self.aliases[self.source] = text.strip()
                self.host.store.set('map:' + self.source, text.strip())
                self.refresh()

    def backup_files(self, group=False):
        items = self.selected()
        if group and items:
            current = items[0]
            items = [entry for entry in self.host.library.saves if entry.path.parent == current.path.parent
                     and entry.kind == '分组' and entry.scope == current.scope]
        if not items:
            return
        try:
            changes = []
            for item in items:
                digest = fingerprint(item.verify())
                if not digest:
                    raise OSError('文件已变化，请重扫')
                changes.append(Change(item.path, None, digest, backup_only=True))
            title = '备份分组直属 Bank（排除子目录及 backup）' if group else '备份所选存档'
            if transact(self.host, title, changes):
                self.host.status('备份已完成，可在备份与恢复记录中查看')
        except (ValueError, OSError) as error:
            self.host.status(str(error))
