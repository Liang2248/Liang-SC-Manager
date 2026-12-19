from PySide6.QtWidgets import QDialog, QLineEdit, QMessageBox, QVBoxLayout

from .defaults import Experiment
from .operations import transact
from .widgets import button, confirm, label, row


class DefaultDialog(QDialog):
    def __init__(self, page):
        super().__init__(page)
        self.setWindowTitle('游戏默认方案')
        self.resize(590, 390)
        self.host = page.host
        self.selected = page.path.stem
        self.check = Experiment(self.host)
        self.build = QLineEdit(self.check.state.get('build', ''))
        self.build.setPlaceholderText('输入登录界面显示的构建号')
        self.result = label()
        layout = QVBoxLayout(self)
        layout.addWidget(label(self.host.account_label(self.host.account) + '  ·  ' + self.selected, 'heading'))
        layout.addLayout(row(label('游戏构建号'), self.build))
        layout.addWidget(label('在测试账号中先记录基线。每次在游戏里切换方案后，正常退出游戏，再回到快捷键页选中同一方案。记录 A、B 后重新登录，检查 B 仍然生效并退出。', 'muted'))
        layout.addLayout(row(button('记录基线', lambda: self.record('base')),
                             button('记录 A', lambda: self.record('first')),
                             button('记录 B', lambda: self.record('second')),
                             button('重登后核对 B', lambda: self.record('recheck'))))
        layout.addWidget(self.result)
        layout.addStretch()
        layout.addWidget(label('写入后请重新登录并测试一个已修改的按键。若游戏同步覆盖选择，可在设置中核对恢复记录。', 'muted'))
        self.apply_button = button('预览设为默认', self.apply_default, 'primary')
        self.verified = button('确认游戏内按键生效', self.verify)
        layout.addLayout(row(self.apply_button, self.verified, None, button('关闭', self.accept)))
        self.refresh()

    def refresh(self):
        state = self.check.state
        stages = [('base', '基线'), ('first', 'A'), ('second', 'B'), ('recheck', '重登核对'), ('written', '文件已保存')]
        lines = [title + '  ·  ' + state[key]['name'] for key, title in stages if key in state]
        if 'written' in state:
            lines.append('已由玩家确认游戏内效果' if state.get('verified') == state['written'] else '待游戏内验证')
        self.result.setText('\n'.join(lines) or '请选择两份已有的本地方案进行核对。')
        self.apply_button.setEnabled('recheck' in state)
        self.verified.setEnabled('written' in state)

    def record(self, stage):
        if stage == 'base' and self.check.state and not confirm(self, '重新核对', '用当前配置替换上次实验记录？'):
            return
        try:
            self.check.record(stage, self.build.text().strip(), self.selected)
            self.refresh()
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, '核对已暂停', str(error))

    def apply_default(self):
        try:
            change = self.check.plan(self.build.text().strip(), self.selected)
            if transact(self.host, '切换账号默认快捷键方案', [change]):
                self.check.saved()
                self.refresh()
                self.host.status('文件已保存，待游戏验证。')
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, '请核对配置', str(error))

    def verify(self):
        if confirm(self, '记录实际结果', '已经重新登录，确认选中了当前方案，并在游戏里测试了修改的按键？'):
            try:
                self.check.verify(self.build.text().strip(), self.selected)
                self.refresh()
            except (ValueError, OSError) as error:
                QMessageBox.warning(self, '核对失败', str(error))
