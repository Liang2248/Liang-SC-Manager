import ctypes
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication


def apply_theme(mode):
    app = QApplication.instance()
    app.setFont(QFont('Microsoft YaHei UI', 10))
    app.setStyleSheet('')
    if os.name == 'nt':
        flags = (ctypes.c_uint * 4)(16)
        if ctypes.windll.user32.SystemParametersInfoW(66, 16, flags, 0) and flags[1] & 1:
            app.setPalette(app.style().standardPalette())
            return
    dark = mode == '深色' or (mode == '跟随系统' and app.styleHints().colorScheme() == Qt.ColorScheme.Dark)
    if dark:
        base, surface, ink, muted, line, active, soft, inverse = (
            '#171c21', '#20272e', '#edf1f5', '#b6c3ce', '#37444f', '#74d3c9', '#254443', '#142420')
    else:
        base, surface, ink, muted, line, active, soft, inverse = (
            '#f4f6f8', '#ffffff', '#18212b', '#526571', '#dce3e6', '#176b70', '#dcf0ed', '#ffffff')
    palette = QPalette()
    for role, value in [('Window', base), ('WindowText', ink), ('Base', surface), ('Text', ink),
                        ('Button', surface), ('ButtonText', ink), ('Highlight', active),
                        ('HighlightedText', inverse), ('PlaceholderText', muted), ('AlternateBase', base)]:
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(value))
    app.setPalette(palette)
    app.setStyleSheet(f'''
        QWidget {{ color:{ink}; font-size:14px; }}
        QFrame#rail, QFrame#detail, QFrame#top, QMenu, QComboBox QAbstractItemView {{ background:{surface}; }}
        QFrame#rail {{ border-right:1px solid {line}; }}
        QFrame#top {{ border-bottom:1px solid {line}; }}
        QLabel#heading {{ font-size:22px; font-weight:600; }}
        QLabel#subheading {{ font-size:16px; font-weight:600; }}
        QLabel#muted {{ color:{muted}; font-size:13px; }}
        QLabel#brand {{ color:{active}; font-size:17px; font-weight:600; }}
        QLineEdit, QComboBox, QTextEdit, QPlainTextEdit, QPushButton, QToolButton, QDateEdit {{
            background:{surface}; border:1px solid {line}; border-radius:6px; padding:6px 10px; min-height:20px; }}
        QComboBox {{ padding-right:22px; }}
        QComboBox::drop-down {{ border:0; width:22px; }}
        QPushButton#nav {{ border:0; padding:11px 14px; text-align:left; }}
        QPushButton:hover, QMenu::item:selected, QToolButton:hover, QPushButton:checked {{ background:{soft}; color:{active}; }}
        QPushButton#nav:checked {{ font-weight:600; border-left:3px solid {active}; }}
        QPushButton#primary:enabled {{ background:{active}; color:{inverse}; border-color:{active}; font-weight:600; }}
        QPushButton:disabled, QToolButton:disabled {{ color:{muted}; background:{base}; }}
        QTableView, QListView, QTreeView, QScrollArea {{ background:{surface}; border:1px solid {line}; border-radius:7px; }}
        QTableView::item {{ padding:4px 8px; border-bottom:1px solid {line}; }}
        QTableView::item:selected, QListView::item:selected {{ background:{soft}; color:{active}; }}
        QHeaderView::section {{ background:{surface}; color:{muted}; padding:9px 4px; border:0; border-bottom:1px solid {line}; }}
        QSplitter::handle {{ width:12px; }}
        QMenu::item {{ padding:8px 18px; }}
        QLineEdit:focus, QComboBox:focus, QPushButton:focus, QTextEdit:focus, QTableView:focus, QToolButton:focus {{ border:1px solid {active}; }}
    ''')
