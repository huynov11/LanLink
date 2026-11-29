"""gui_theme.py - Màu (token của scope §8) và Qt stylesheet cho chế độ tối/sáng."""

DARK = {
    "bg": "#0f1625", "panel": "#141c2c", "card": "#1a2335", "card2": "#212c42", "input": "#0d1320",
    "border": "#2a3550", "text": "#e8edf5", "muted": "#93a0b8", "primary": "#3b7bf6", "primary_hi": "#5b91f8",
    "nav_active": "#22345a", "bubble_in": "#1f2a40", "bubble_out": "#3b7bf6", "bubble_out_text": "#ffffff",
    "success": "#34d399", "warning": "#f6bd60", "danger": "#e5484d", "tcp": "#34d399", "udp": "#5b91f8",
    "tx": "#f6bd60", "offline": "#6b778c",
}
LIGHT = {
    "bg": "#f3f5fa", "panel": "#ffffff", "card": "#ffffff", "card2": "#eef2f8", "input": "#ffffff",
    "border": "#d9e0ec", "text": "#111827", "muted": "#5b6578", "primary": "#2563eb", "primary_hi": "#1d4ed8",
    "nav_active": "#dbe6fd", "bubble_in": "#e9eef7", "bubble_out": "#2563eb", "bubble_out_text": "#ffffff",
    "success": "#15803d", "warning": "#a16207", "danger": "#c62828", "tcp": "#15803d", "udp": "#2563eb",
    "tx": "#a16207", "offline": "#8b95a7",
}

C = dict(DARK)          # bảng màu đang dùng; widget tự vẽ (avatar, biểu đồ) đọc từ đây
name = "dark"


def stylesheet(c):
    return f"""
* {{ font-family: "Segoe UI", "Noto Sans", sans-serif; font-size: 10pt; color: {c['text']}; }}
QMainWindow, QDialog, #root {{ background: {c['bg']}; }}
QWidget#page, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {c['bg']}; border: none; }}
#header, #statusbar {{ background: {c['panel']}; }}
#nav {{ background: {c['panel']}; }}
#sidebar {{ background: {c['panel']}; border-right: 1px solid {c['border']}; }}
#chatHeader, #composer {{ background: {c['panel']}; }}
QLabel {{ background: transparent; }}
QLabel[role="title"] {{ font-size: 20pt; font-weight: 700; }}
QLabel[role="h2"] {{ font-size: 13pt; font-weight: 700; }}
QLabel[role="muted"] {{ color: {c['muted']}; }}
QLabel[role="small"] {{ color: {c['muted']}; font-size: 8.5pt; }}
QLabel[role="big"] {{ font-size: 20pt; font-weight: 700; }}
QLabel[role="warn"] {{ color: {c['warning']}; }}
QLabel[role="error"] {{ color: {c['danger']}; }}
QLabel[role="ok"] {{ color: {c['success']}; }}
QLabel[role="pct"] {{ color: {c['primary']}; font-weight: 700; font-size: 12pt; }}
QLabel[role="pct_ok"] {{ color: {c['success']}; font-weight: 700; font-size: 12pt; }}
QLabel[role="pct_bad"] {{ color: {c['danger']}; font-weight: 700; font-size: 12pt; }}
QLabel#pill {{ background: {c['card2']}; color: {c['success']}; border-radius: 11px; padding: 3px 14px; font-weight: 600; }}
QLabel#pill[bad="true"] {{ color: {c['warning']}; }}
QLabel#banner {{ background: {c['card2']}; color: {c['warning']}; padding: 6px 12px; border-radius: 6px; }}
QFrame[card="true"] {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 12px; }}
QFrame[card="true"] QLabel {{ border: none; }}
QFrame#bubbleIn {{ background: {c['bubble_in']}; border-radius: 12px; }}
QFrame#bubbleOut {{ background: {c['bubble_out']}; border-radius: 12px; }}
QFrame#bubbleOut QLabel {{ color: {c['bubble_out_text']}; }}
QFrame#bubbleSys {{ background: transparent; }}
QPushButton {{ background: {c['card2']}; border: 1px solid {c['border']}; border-radius: 8px; padding: 7px 14px; font-weight: 600; }}
QPushButton:hover {{ border-color: {c['primary']}; }}
QPushButton:disabled {{ color: {c['muted']}; background: {c['card']}; }}
QPushButton[kind="primary"] {{ background: {c['primary']}; color: white; border: none; }}
QPushButton[kind="primary"]:hover {{ background: {c['primary_hi']}; }}
QPushButton[kind="primary"]:disabled {{ background: {c['card2']}; color: {c['muted']}; }}
QPushButton[kind="danger"] {{ background: {c['danger']}; color: white; border: none; }}
QPushButton[kind="link"] {{ background: transparent; border: none; color: {c['primary']}; padding: 0; }}
QPushButton[kind="chip"] {{ border-radius: 14px; padding: 4px 14px; }}
QPushButton[kind="chip"]:checked {{ background: {c['primary']}; color: white; border: none; }}
QPushButton[kind="nav"] {{ background: transparent; border: none; text-align: left; padding: 10px 12px; color: {c['muted']}; font-weight: 500; }}
QPushButton[kind="nav"]:hover {{ color: {c['text']}; }}
QPushButton[kind="nav"]:checked {{ background: {c['nav_active']}; color: {c['text']}; font-weight: 700; border-radius: 8px; }}
QPushButton[kind="tab"] {{ background: transparent; border: none; border-radius: 6px; padding: 8px; color: {c['muted']}; }}
QPushButton[kind="tab"]:checked {{ background: {c['nav_active']}; color: {c['text']}; }}
QLineEdit, QPlainTextEdit, QComboBox, QSpinBox {{ background: {c['input']}; border: 1px solid {c['border']}; border-radius: 8px; padding: 7px 10px; selection-background-color: {c['primary']}; }}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{ border-color: {c['primary']}; }}
QComboBox QAbstractItemView {{ background: {c['card']}; border: 1px solid {c['border']}; selection-background-color: {c['nav_active']}; }}
QCheckBox {{ spacing: 8px; }}
QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ border-radius: 10px; margin: 2px 6px; }}
QListWidget::item:selected {{ background: {c['nav_active']}; }}
QListWidget::item:hover:!selected {{ background: {c['card']}; }}
QTableView {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 12px; gridline-color: transparent;
             selection-background-color: {c['nav_active']}; selection-color: {c['text']}; outline: none; }}
QHeaderView::section {{ background: {c['card']}; color: {c['muted']}; border: none; padding: 8px 6px; font-weight: 700; }}
QProgressBar {{ background: {c['card2']}; border: none; border-radius: 3px; max-height: 6px; }}
QProgressBar::chunk {{ background: {c['primary']}; border-radius: 3px; }}
QProgressBar[done="true"]::chunk {{ background: {c['success']}; }}
QProgressBar[failed="true"]::chunk {{ background: {c['danger']}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {c['border']}; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: {c['border']}; border-radius: 5px; min-width: 30px; }}
QToolTip {{ background: {c['card']}; color: {c['text']}; border: 1px solid {c['border']}; }}
QMenu {{ background: {c['card']}; border: 1px solid {c['border']}; }}
QMenu::item:selected {{ background: {c['nav_active']}; }}
"""


def apply(app, theme):
    """Đổi bảng màu của cả ứng dụng. theme = 'dark' | 'light'."""
    global name
    name = "light" if theme == "light" else "dark"
    C.clear()
    C.update(LIGHT if name == "light" else DARK)
    app.setStyleSheet(stylesheet(C))
