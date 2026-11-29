"""gui_widgets.py - Widget nhỏ dùng chung: avatar chữ cái, biểu đồ đường, thẻ số liệu, hàm định dạng."""
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

import gui_theme

_AVATAR_COLORS = ("#3b7bf6", "#7c5cd6", "#16889a", "#d9822b", "#2f9e6e", "#c2456f", "#5b6b8c")


def label(text="", role=None, wrap=False):
    w = QLabel(text)
    if role:
        w.setProperty("role", role)
    w.setWordWrap(wrap)
    return w


def button(text, kind=None, tip=None):
    b = QPushButton(text)
    if kind:
        b.setProperty("kind", kind)
    if tip:
        b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    return b


def card():
    f = QFrame()
    f.setProperty("card", True)
    return f


def repolish(w):
    """Áp lại stylesheet sau khi đổi property (ví dụ trạng thái progress bar)."""
    w.style().unpolish(w)
    w.style().polish(w)


def initials(name):
    parts = [p for p in name.split() if p]
    if not parts:
        return "?"
    return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()


def color_for(key):
    return _AVATAR_COLORS[sum(map(ord, key or "?")) % len(_AVATAR_COLORS)]


def fmt_time(ts):
    return time.strftime("%H:%M", time.localtime(ts))


def fmt_day(ts):
    d = time.localtime(ts)
    if time.strftime("%Y%m%d", d) == time.strftime("%Y%m%d"):
        return "Hôm nay"
    return time.strftime("%d/%m/%Y", d)


def fmt_bps(bps):
    """bit/s -> chuỗi có đơn vị; None -> N/A."""
    if bps is None:
        return "N/A"
    for unit, k in (("Gb/s", 1e9), ("Mb/s", 1e6), ("kb/s", 1e3)):
        if bps >= k:
            return f"{bps / k:.1f} {unit}"
    return f"{bps:.0f} b/s"


def fmt_duration(sec):
    sec = int(max(0, sec))
    return f"{sec // 3600:02d}:{sec // 60 % 60:02d}:{sec % 60:02d}"


class Avatar(QWidget):
    """Ảnh đại diện tròn: ảnh cục bộ nếu có, không thì chữ cái đầu trên nền màu theo user_id."""

    def __init__(self, name="?", key="", size=40, dot=None, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.name, self.key, self.size_, self.dot, self.pixmap = name, key, size, dot, None

    def set(self, name=None, key=None, dot=None, image=None):
        if name is not None:
            self.name = name
        if key is not None:
            self.key = key
        self.dot = dot
        self.pixmap = None
        if image:
            pm = QPixmap(image)
            if not pm.isNull():
                self.pixmap = pm.scaled(self.size_, self.size_, Qt.KeepAspectRatioByExpanding,
                                        Qt.SmoothTransformation)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = self.size_
        path = QPainterPath()
        path.addEllipse(QRectF(0, 0, s, s))
        if self.pixmap:
            p.setClipPath(path)
            p.drawPixmap(0, 0, self.pixmap)
            p.setClipping(False)
        else:
            p.fillPath(path, QColor(color_for(self.key or self.name)))
            f = QFont(self.font())
            f.setBold(True)
            f.setPixelSize(int(s * 0.38))
            p.setFont(f)
            p.setPen(QColor("white"))
            p.drawText(QRectF(0, 0, s, s), Qt.AlignCenter, initials(self.name))
        if self.dot:
            r = max(8, s // 4)
            p.setPen(QPen(QColor(gui_theme.C["panel"]), 2))
            p.setBrush(QColor(gui_theme.C[self.dot]))
            p.drawEllipse(QRectF(s - r - 1, s - r - 1, r, r))


class LineChart(QWidget):
    """Biểu đồ đường đơn giản (vẽ tay, không cần QtCharts). series: [(nhãn, màu-token, [giá trị|None])]."""

    def __init__(self, unit="", parent=None):
        super().__init__(parent)
        self.unit, self.series, self.interval = unit, [], 1.0
        self.setMinimumHeight(150)

    def set_series(self, series, interval=1.0):
        self.series, self.interval = series, interval
        self.update()

    def paintEvent(self, _):
        c = gui_theme.C
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        left, right, top, bottom = 46, 10, 18, 22
        w, h = self.width() - left - right, self.height() - top - bottom
        if w < 20 or h < 20:
            return
        values = [v for _, _, vs in self.series for v in vs if v is not None]
        vmax = max(values) if values else 0
        nice = 1.0
        while nice < vmax * 1.15:
            nice *= 2 if str(nice)[0] in "15" else 2.5     # 1, 2, 5, 10, 20, 50 ...
        if vmax == 0:
            nice = 1.0
        p.setFont(QFont(self.font().family(), 8))
        for i in range(5):                                  # lưới ngang + nhãn trục y
            y = top + h - h * i / 4
            p.setPen(QPen(QColor(c["border"]), 1))
            p.drawLine(QPointF(left, y), QPointF(left + w, y))
            p.setPen(QColor(c["muted"]))
            p.drawText(QRectF(0, y - 8, left - 6, 16), Qt.AlignRight | Qt.AlignVCenter, f"{nice * i / 4:g}")
        n = max((len(vs) for _, _, vs in self.series), default=0)
        if n:
            span = (n - 1) * self.interval
            p.drawText(QRectF(left - 20, top + h + 4, 60, 16), Qt.AlignLeft, f"-{span:.0f}s")
            p.drawText(QRectF(left + w - 60, top + h + 4, 60, 16), Qt.AlignRight, "bây giờ")
        legend_x = left + 4
        for label_, token, vs in self.series:
            color = QColor(c[token])
            pts = [(i, v) for i, v in enumerate(vs) if v is not None]
            if len(pts) >= 1:
                step = w / max(1, n - 1)
                line = QPainterPath()
                for j, (i, v) in enumerate(pts):
                    pt = QPointF(left + i * step, top + h - h * min(v, nice) / nice)
                    line.moveTo(pt) if j == 0 else line.lineTo(pt)
                area = QPainterPath(line)
                area.lineTo(QPointF(left + pts[-1][0] * step, top + h))
                area.lineTo(QPointF(left + pts[0][0] * step, top + h))
                fill = QColor(color)
                fill.setAlpha(45)
                p.fillPath(area, QBrush(fill))
                p.setPen(QPen(color, 2))
                p.drawPath(line)
                if len(pts) == 1:
                    p.drawEllipse(line.currentPosition(), 2, 2)
            p.setPen(color)
            p.drawText(QRectF(legend_x, 0, 200, 16), Qt.AlignLeft, f"● {label_}")
            legend_x += p.fontMetrics().horizontalAdvance(f"● {label_}") + 16
        if not values:
            p.setPen(QColor(c["muted"]))
            p.drawText(QRectF(left, top, w, h), Qt.AlignCenter, "Chưa có dữ liệu")


class Metric(QFrame):
    """Thẻ số liệu: tiêu đề / số lớn + đơn vị / chú thích."""

    def __init__(self, title, unit="", hint=""):
        super().__init__()
        self.setProperty("card", True)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 12, 16, 12)
        v.addWidget(label(title, "muted"))
        row = QHBoxLayout()
        self.value = label("N/A", "big")
        self.unit = label(unit, "muted")
        row.addWidget(self.value)
        row.addStretch()
        row.addWidget(self.unit)
        v.addLayout(row)
        self.hint = label(hint, "small")
        v.addWidget(self.hint)

    def set(self, value, unit=None, hint=None):
        self.value.setText(value)
        if unit is not None:
            self.unit.setText(unit)
        if hint is not None:
            self.hint.setText(hint)


def page_header(title, subtitle, *right):
    """Tiêu đề trang + phụ đề + các nút bên phải."""
    row = QHBoxLayout()
    col = QVBoxLayout()
    col.setSpacing(2)
    col.addWidget(label(title, "title"))
    col.addWidget(label(subtitle, "muted"))
    row.addLayout(col)
    row.addStretch()
    for w in right:
        row.addWidget(w, 0, Qt.AlignTop)
    return row


def logo_pixmap(size=40):
    """Logo LANLink vẽ bằng code (3 nút nối nhau), dùng cho header, tray, icon cửa sổ."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#3b7bf6"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(QRectF(0, 0, size, size), size * 0.22, size * 0.22)
    pts = [QPointF(size * 0.28, size * 0.3), QPointF(size * 0.72, size * 0.3), QPointF(size * 0.5, size * 0.72)]
    p.setPen(QPen(QColor("white"), max(1.5, size / 16)))
    for a, b in ((0, 1), (1, 2), (2, 0)):
        p.drawLine(pts[a], pts[b])
    p.setBrush(QColor("white"))
    for pt in pts:
        p.drawEllipse(pt, size * 0.09, size * 0.09)
    p.end()
    return pm
