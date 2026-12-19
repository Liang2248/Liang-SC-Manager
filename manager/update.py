"""Desktop update controls. Installation only starts from the host's safe close path."""

from threading import Event, Thread
import time

from PySide6.QtCore import Qt, QTimer, Signal, Slot
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from .updates_core import VERSION, Channel, UpdateError, download, launch


class UpdatePanel(QWidget):
    done = Signal(int, object, str)

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.generation = 0
        self.busy = False
        self.cancelled = Event()
        self.release = None
        self.installer = None
        self.install_on_exit = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        row.addWidget(QLabel(f"应用更新  ·  {VERSION}"))
        row.addStretch()
        self.mode = QComboBox()
        self.mode.addItems(["仅手动检查", "自动检查，确认后安装", "自动下载，退出时安装"])
        mode = host.store.get("update_mode", 0)
        self.mode.setCurrentIndex(mode if mode in (0, 1, 2) else 0)
        row.addWidget(self.mode)
        self.action = QPushButton("检查更新")
        row.addWidget(self.action)
        layout.addLayout(row)
        self.message = QLabel("仅通过 GitHub Releases 获取版本清单和安装包。")
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setObjectName("muted")
        layout.addWidget(self.message)
        self.timer = QTimer(self)
        try:
            self.channel = Channel()
        except UpdateError as exc:
            self.channel = None
            self.mode.setCurrentIndex(0)
            self.mode.setEnabled(False)
            self.action.setEnabled(False)
            self.message.setText(f"{exc} 此版本保持离线。")
            return
        self.done.connect(self._finish)
        self.mode.currentIndexChanged.connect(self._mode_changed)
        self.action.clicked.connect(self._click)
        self.timer.timeout.connect(self._automatic)
        self.timer.start(5000)

    def _automatic(self):
        if not self.timer.isActive():
            return
        if self.timer.interval() != 3600_000:
            self.timer.setInterval(3600_000)
        if self.busy or not self.mode.currentIndex() or self.installer:
            return
        if self.release:
            return
        last = self.host.store.get("update_checked", 0)
        if not isinstance(last, (int, float)) or not 0 <= time.time() - last < 86400:
            self._start(False)

    def _mode_changed(self, index):
        self.host.store.set("update_mode", index)
        self._cancel()
        self.installer = self.release = None
        self.install_on_exit = False
        self.action.setText("检查更新")
        self.message.setText("仅手动检查。" if index == 0 else "启用每日检查，检查失败时每小时重试。")
        self._automatic()

    def _cancel(self):
        self.generation += 1
        self.cancelled.set()
        self.busy = False

    def _click(self):
        if self.busy:
            self._cancel()
            self.message.setText("已取消，稍后可重试。")
            self.action.setText("重试下载" if self.release else "检查更新")
        elif self.install_on_exit:
            self.install_on_exit = False
            self.action.setText("退出并安装")
            self.message.setText("已暂缓安装，关闭应用时将保留当前版本。")
        elif self.installer:
            if QMessageBox.question(self, "安装更新", "退出应用并启动新版安装程序？") == QMessageBox.StandardButton.Yes:
                self.install_on_exit = True
                if not self.host.close():
                    self.install_on_exit = False
        else:
            self._start(self.release is not None)

    def _start(self, downloading):
        if self.busy or self.channel is None:
            return
        self.busy = True
        self.cancelled = cancel = Event()
        self.generation += 1
        generation = self.generation
        self.action.setText("取消")
        self.message.setText("正在下载并校验安装包…" if downloading else "正在检查更新…")
        release = self.release
        directory = self.host.data_dir / "updates"

        def run():
            try:
                result = download(release, directory, cancel) if downloading else self.channel.check()
                error = ""
            except UpdateError as exc:
                result, error = None, str(exc)
            except Exception:
                result, error = None, "无法获取更新。请检查网络和磁盘空间后重试。"
            if not cancel.is_set():
                self.done.emit(generation, result, error)

        Thread(target=run, daemon=True, name="release-check").start()

    @Slot(int, object, str)
    def _finish(self, generation, result, error):
        if generation != self.generation:
            return
        self.busy = False
        self.action.setText("检查更新")
        if not error and self.release is None:
            self.host.store.set("update_checked", int(time.time()))
        if error:
            self.message.setText(error)
            if self.release:
                self.action.setText("重试下载")
        elif result is None:
            self.message.setText("已是最新版本。")
        elif self.release is None:
            self.release = result
            self.message.setText(f"发现新版本 {result.version}\n{result.notes}")
            self.action.setText("下载更新")
            self.host.status(f"发现新版本 {result.version}，可在设置中查看。")
            if self.mode.currentIndex() == 2:
                self._start(True)
        else:
            self.installer = result
            self.install_on_exit = self.mode.currentIndex() == 2
            self.action.setText("稍后安装" if self.install_on_exit else "退出并安装")
            notice = "将在退出时启动安装程序" if self.install_on_exit else "等待确认安装"
            self.message.setText(f"{self.release.version} 已通过校验，{notice}。\n{self.release.notes}")
            self.host.status(f"更新已下载，{notice}。")

    def safe_exit(self):
        self.timer.stop()
        self._cancel()
        if self.install_on_exit and self.installer:
            self.install_on_exit = False
            try:
                launch(self.release, self.installer)
            except (OSError, UpdateError):
                QMessageBox.warning(self, "更新失败", "安装包复核或启动失败。请重新下载更新。")
