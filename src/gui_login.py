"""gui_login.py - Màn hình đăng nhập / đăng ký tài khoản cục bộ (mockup 01-login)."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QFrame, QHBoxLayout, QLineEdit, QStackedWidget,
                               QVBoxLayout, QWidget)

import auth
import storage
from gui_widgets import button, label, logo_pixmap


class _P2PArt(QWidget):
    """Hình minh họa 3 máy A-B-C nối trực tiếp."""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(220)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        pts = [QPointF(w * 0.25, h * 0.2), QPointF(w * 0.75, h * 0.2), QPointF(w * 0.5, h * 0.82)]
        p.setPen(QPen(QColor("#3b6fb6"), 3))
        for a, b in ((0, 1), (1, 2), (2, 0)):
            p.drawLine(pts[a], pts[b])
        f = QFont(self.font())
        f.setBold(True)
        f.setPointSize(12)
        p.setFont(f)
        for pt, ch in zip(pts, "ABC"):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#3b7bf6"))
            p.drawEllipse(pt, 30, 30)
            p.setPen(QColor("white"))
            p.drawText(QRectF(pt.x() - 30, pt.y() - 30, 60, 60), Qt.AlignCenter, ch)
        p.setPen(QColor("white"))
        p.drawText(QRectF(0, h * 0.42, w, 30), Qt.AlignCenter, "P2P • LAN")


class LoginWindow(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setObjectName("root")
        self.setWindowTitle("LANLink - Đăng nhập")
        self.resize(1100, 680)

        hero = QFrame()
        hero.setStyleSheet("QFrame { background: #13254a; border-radius: 16px; } QLabel { color: #e8edf5; }")
        hv = QVBoxLayout(hero)
        hv.setContentsMargins(40, 36, 40, 36)
        brand = QHBoxLayout()
        logo = label()
        logo.setPixmap(logo_pixmap(44))
        brand.addWidget(logo)
        name = label("LANLink")
        name.setStyleSheet("font-size: 18pt; font-weight: 700;")
        brand.addWidget(name)
        brand.addStretch()
        hv.addLayout(brand)
        hv.addSpacing(40)
        for text, size in (("Kết nối gần.", 30), ("Giao tiếp trực tiếp.", 24)):
            t = label(text)
            t.setStyleSheet(f"font-size: {size}pt; font-weight: 700;")
            hv.addWidget(t)
        sub = label("Chat, chia sẻ file và gọi thoại trong LAN.\nKhông cần Internet hay máy chủ trung tâm.", wrap=True)
        sub.setStyleSheet("color: #93a0b8; font-size: 11pt;")
        hv.addWidget(sub)
        hv.addWidget(_P2PArt(), 1)

        form = QWidget()
        fv = QVBoxLayout(form)
        fv.setContentsMargins(60, 60, 60, 40)
        self.title = label("Chào mừng trở lại", "title")
        fv.addWidget(self.title)
        self.subtitle = label("Đăng nhập tài khoản trên thiết bị này.", "muted")
        fv.addWidget(self.subtitle)
        fv.addSpacing(16)

        tabs = QFrame()
        tabs.setProperty("card", True)
        tl = QHBoxLayout(tabs)
        tl.setContentsMargins(4, 4, 4, 4)
        self.tab_login = button("Đăng nhập", "tab")
        self.tab_reg = button("Đăng ký", "tab")
        group = QButtonGroup(self)
        for b in (self.tab_login, self.tab_reg):
            b.setCheckable(True)
            group.addButton(b)
            tl.addWidget(b)
        fv.addWidget(tabs)
        fv.addSpacing(10)

        self.stack = QStackedWidget()
        # --- đăng nhập ---
        lw = QWidget()
        lv = QVBoxLayout(lw)
        lv.setContentsMargins(0, 0, 0, 0)
        self.l_user = QLineEdit()
        self.l_pass = QLineEdit()
        self.l_pass.setEchoMode(QLineEdit.Password)
        self.remember = QCheckBox("Ghi nhớ tên đăng nhập")
        for cap, w in (("Tên đăng nhập", self.l_user), ("Mật khẩu", self.l_pass)):
            lv.addWidget(label(cap, "muted"))
            lv.addWidget(w)
            lv.addSpacing(6)
        lv.addWidget(self.remember)
        self.l_btn = button("Đăng nhập", "primary")
        lv.addSpacing(8)
        lv.addWidget(self.l_btn)
        lv.addStretch()
        # --- đăng ký ---
        rw = QWidget()
        rv = QVBoxLayout(rw)
        rv.setContentsMargins(0, 0, 0, 0)
        self.r_user, self.r_name, self.r_pass, self.r_pass2 = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
        self.r_user.setPlaceholderText("3-32 ký tự: a-z 0-9 _ . -")
        self.r_name.setPlaceholderText("Tên người khác thấy trong LAN")
        self.r_name.setMaxLength(32)
        for w in (self.r_pass, self.r_pass2):
            w.setEchoMode(QLineEdit.Password)
        self.r_pass.setPlaceholderText("Ít nhất 8 ký tự")
        for cap, w in (("Tên đăng nhập", self.r_user), ("Tên hiển thị", self.r_name),
                       ("Mật khẩu", self.r_pass), ("Nhập lại mật khẩu", self.r_pass2)):
            rv.addWidget(label(cap, "muted"))
            rv.addWidget(w)
        self.r_btn = button("Tạo tài khoản", "primary")
        rv.addSpacing(8)
        rv.addWidget(self.r_btn)
        rv.addStretch()
        self.stack.addWidget(lw)
        self.stack.addWidget(rw)
        fv.addWidget(self.stack, 1)

        self.error = label("", "error", wrap=True)
        fv.addWidget(self.error)
        fv.addWidget(label("Tài khoản và lịch sử được lưu trên máy này.\n"
                           f"Thư mục dữ liệu: {app.data_dir}", "small", wrap=True))

        root = QHBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.addWidget(hero, 5)
        root.addWidget(form, 6)

        self.tab_login.clicked.connect(lambda: self.show_tab(0))
        self.tab_reg.clicked.connect(lambda: self.show_tab(1))
        self.l_btn.clicked.connect(self.do_login)
        self.r_btn.clicked.connect(self.do_register)
        for w in (self.l_user, self.l_pass):
            w.returnPressed.connect(self.do_login)
        for w in (self.r_user, self.r_name, self.r_pass, self.r_pass2):
            w.returnPressed.connect(self.do_register)

        last = app.ini.value("last_username", "")
        self.remember.setChecked(bool(last))
        self.l_user.setText(last)
        try:
            has_users = bool(storage.list_usernames())
        except storage.StorageError:
            has_users = True
        self.show_tab(0 if has_users else 1)
        (self.l_pass if last else self.l_user).setFocus()

    def show_tab(self, i):
        self.stack.setCurrentIndex(i)
        (self.tab_login if i == 0 else self.tab_reg).setChecked(True)
        self.title.setText("Chào mừng trở lại" if i == 0 else "Tạo tài khoản")
        self.subtitle.setText("Đăng nhập tài khoản trên thiết bị này." if i == 0
                              else "Tài khoản chỉ tồn tại trên máy này, không gửi qua mạng.")
        self.error.setText("")

    def do_login(self):
        try:
            user = auth.login(self.l_user.text(), self.l_pass.text())
        except (auth.AuthError, storage.StorageError) as exc:
            self.error.setText(str(exc))
            self.l_pass.selectAll()
            self.l_pass.setFocus()
            return
        self._enter(user)

    def do_register(self):
        try:
            user = auth.register(self.r_user.text(), self.r_name.text(), self.r_pass.text(), self.r_pass2.text())
        except (auth.AuthError, storage.StorageError) as exc:
            self.error.setText(str(exc))
            return
        self.remember.setChecked(True)
        self._enter(user)

    def _enter(self, user):
        self.app.ini.setValue("last_username", user["username"] if self.remember.isChecked() else "")
        self.l_pass.clear()
        self.r_pass.clear()
        self.r_pass2.clear()
        self.app.on_login(user)

    def closeEvent(self, e):
        if self.app.login_win is self and not self.app.quitting:
            self.app.quit()
        super().closeEvent(e)
