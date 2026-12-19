import sys

from PySide6.QtCore import QTimer, Qt


def check_desktop(app, window):
    from .default_dialog import DefaultDialog

    timer = QTimer(window, interval=80)
    deadline = QTimer(window, singleShot=True, interval=45000)
    exit_code = 1
    requested = None
    previous_hook = sys.excepthook

    def finish(code):
        nonlocal exit_code
        timer.stop()
        deadline.stop()
        exit_code = code
        window.close()
        app.exit(code)

    def inspect():
        nonlocal requested
        if window.jobs.scanning or not window.library.accounts:
            if window.library.issues and not window.jobs.scanning:
                finish(2)
            return
        entry = window.replays.current()
        if entry is None:
            finish(3)
            return
        if entry.identity not in window.summaries:
            return
        summary = window.summaries[entry.identity]
        if not summary.get('map') or summary.get('error'):
            finish(4)
            return
        if not summary.get('events_checked'):
            if requested != entry.identity:
                requested = entry.identity
                window.jobs.pause(True)
                window.jobs.find_banks(entry)
            return
        if summary.get('error'):
            finish(4)
            return
        timer.stop()
        window.replays.find_banks()
        if window.saves.source != entry.identity:
            finish(5)
            return
        window.switch(1)
        if window.hotkeys.path:
            account = window.hotkeys.path.parent.parent.name
            window.accounts.setCurrentIndex(window.accounts_list.index(account))
            window.change_scope(True)
            dialog = DefaultDialog(window.hotkeys)
            dialog.reject()
        window.switch(3)
        window.switch(0)
        window.find()
        finish(0 if window.replays.current() else 6)

    timer.timeout.connect(inspect)
    deadline.timeout.connect(lambda: finish(7))
    sys.excepthook = lambda *args: finish(8)
    try:
        window.setAttribute(Qt.WA_DontShowOnScreen)
        window.show()
        timer.start()
        deadline.start()
        app.exec()
        return exit_code
    finally:
        sys.excepthook = previous_hook
