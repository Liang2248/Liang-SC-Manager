import multiprocessing


def main():
    import argparse
    import os
    from pathlib import Path
    from PySide6.QtCore import QLockFile, QStandardPaths
    from PySide6.QtWidgets import QApplication, QMessageBox
    from manager.paths import require_local
    from manager.window import Window

    args = argparse.ArgumentParser(description='Liang SC Manager')
    args.add_argument('--documents', type=Path, help='本次浏览的游戏文档目录')
    options = args.parse_args()
    app = QApplication([])
    app.setApplicationName('LiangSCManager')
    app.setApplicationDisplayName('星际资料管理器')
    directory = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
    require_local(directory, missing=True).mkdir(parents=True, exist_ok=True)
    lock = QLockFile(os.fspath(directory / 'session.lock'))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        QMessageBox.information(None, app.applicationDisplayName(), '应用已在运行，或当前用户数据目录无法写入。')
        return 1
    window = Window(directory, options.documents)
    window.show()
    return app.exec()


if __name__ == '__main__':
    multiprocessing.freeze_support()
    raise SystemExit(main())
