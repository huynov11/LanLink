"""
gui_main.py - Cửa sổ chính (mockup 02-chat): header, thanh điều hướng, trang chat, thanh trạng thái,
tray, thông báo, hộp thoại nhận file. Các trang khác nằm ở gui_transfer / gui_monitor / gui_inspector / gui_settings.

Sự kiện mạng tới qua gui_app.bridge.event (đã ở thread GUI) -> MainWindow.on_event -> từng trang.
"""
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QAction, QFontMetrics, QIcon
from PySide6.QtWidgets import (QApplication, QButtonGroup, QDialog, QFrame, QHBoxLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QScrollArea,
                               QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget)

import chat
import discovery
import filetransfer
import gui_app
import gui_call
import gui_inspector
import gui_monitor
import gui_settings
import gui_transfer
import state
import storage
import voice
from gui_widgets import Avatar, button, fmt_day, fmt_time, label, logo_pixmap

PRESENCE = {"online": ("success", "Online"), "away": ("warning", "Vắng mặt"), None: ("offline", "Offline")}
MSG_STATUS = {"pending": "Đang gửi…", "sent": "Đã gửi", "delivered": "Đã nhận", "failed": "Chưa gửi được"}


def presence(peer_id):
    """(token màu, chữ, peer dict|None) theo discovery của phiên hiện tại (không lấy từ DB)."""
    p = discovery.get_peer(peer_id)
    token, text = PRESENCE[p["status"] if p and p["status"] in ("online", "away") else None]
    return token, text, p


# =====================================================================
#  Trang chat
# =====================================================================
class Composer(QPlainTextEdit):
    """Enter = gửi, Shift+Enter = xuống dòng."""

    def __init__(self, on_send):
        super().__init__()
        self.on_send = on_send
        self.setPlaceholderText("Nhập tin nhắn…")
        self.setMaximumHeight(110)
        self.setFixedHeight(44)
        self.textChanged.connect(self._grow)

    def _grow(self):
        lines = max(1, min(4, int(self.document().size().height())))
        self.setFixedHeight(28 + 18 * lines)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not (e.modifiers() & Qt.ShiftModifier):
            self.on_send()
            return
        super().keyPressEvent(e)


class MessageRow(QWidget):
    def __init__(self, msg, on_resend):
        super().__init__()
        self.msg, self.on_resend = msg, on_resend
        out = msg["dir"] == "out"
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 2, 0, 2)
        v.setSpacing(2)
        bubble = QFrame()
        bubble.setObjectName("bubbleOut" if out else "bubbleIn")
        bl = QVBoxLayout(bubble)
        bl.setContentsMargins(14, 9, 14, 9)
        text = label(msg["text"], wrap=True)
        text.setTextFormat(Qt.PlainText)                 # nội dung từ mạng: không render HTML
        text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        text.setStyleSheet("font-size: 11pt;")
        bl.addWidget(text)
        # QLabel wordWrap tự chọn bề rộng rất hẹp -> đặt bề rộng tối thiểu theo dòng dài nhất (tối đa 520px)
        f = text.font()
        f.setPointSizeF(11)
        longest = max(QFontMetrics(f).horizontalAdvance(line) for line in msg["text"].split("\n"))
        text.setMinimumWidth(min(longest + 6, 520))
        bubble.setMaximumWidth(560)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        if out:
            row.addStretch()
        row.addWidget(bubble)
        if not out:
            row.addStretch()
        v.addLayout(row)
        meta = QHBoxLayout()
        meta.setContentsMargins(4, 0, 4, 0)
        self.meta = label("", "small")
        self.resend = button("Gửi lại", "link")
        self.resend.clicked.connect(lambda: self.on_resend(self.msg))
        if out:
            meta.addStretch()
        meta.addWidget(self.meta)
        meta.addWidget(self.resend)
        if not out:
            meta.addStretch()
        v.addLayout(meta)
        self.set_status(msg["status"])

    def set_status(self, status):
        self.msg["status"] = status
        t = fmt_time(self.msg["ts"])
        if self.msg["dir"] == "out":
            self.meta.setText(f"{t} • {MSG_STATUS.get(status, status)}")
            self.meta.setProperty("role", "error" if status == "failed" else "small")
            self.meta.style().unpolish(self.meta)
            self.meta.style().polish(self.meta)
        else:
            self.meta.setText(t)
        self.resend.setVisible(self.msg["dir"] == "out" and status == "failed")


class PeerItem(QWidget):
    def __init__(self, info):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(10, 8, 10, 8)
        self.avatar = Avatar(info["name"], info["peer_id"], 42, dot=info["dot"])
        h.addWidget(self.avatar)
        col = QVBoxLayout()
        col.setSpacing(1)
        name = label(info["name"])
        name.setTextFormat(Qt.PlainText)
        name.setStyleSheet("font-weight: 700; font-size: 11pt;")
        col.addWidget(name)
        prev = label("", "muted")
        prev.setTextFormat(Qt.PlainText)
        preview = (info.get("last_text") or info.get("sub") or "").replace("\n", " ")
        prev.setText(prev.fontMetrics().elidedText(preview, Qt.ElideRight, 180))
        col.addWidget(prev)
        h.addLayout(col, 1)
        if info["unread"]:
            badge = label(str(min(info["unread"], 99)))
            badge.setAlignment(Qt.AlignCenter)
            badge.setFixedSize(26, 26)
            badge.setStyleSheet("background: #3b7bf6; color: white; border-radius: 13px; font-weight: 700;")
            h.addWidget(badge)


class ChatPage(QWidget):
    PAGE = 200

    def __init__(self, main):
        super().__init__()
        self.main = main
        self.pid = None                  # peer đang mở
        self.rows, self.cards, self.drafts = {}, {}, {}
        self.limit, self.last_day = self.PAGE, None
        self.setObjectName("page")
        self.setAcceptDrops(True)
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- danh sách cuộc trò chuyện ----
        side = QWidget()
        side.setObjectName("sidebar")
        side.setFixedWidth(320)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(12, 20, 12, 12)
        sv.addWidget(label("Cuộc trò chuyện", "h2"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Tìm người hoặc tin nhắn…")
        self.search.setClearButtonEnabled(True)
        sv.addWidget(self.search)
        self.list = QListWidget()
        self.list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        sv.addWidget(self.list, 1)
        self.list_empty = label("Chưa thấy ai trong LAN.\nMở LANLink trên máy khác cùng mạng "
                                "(hoặc cửa sổ thứ 2 với --data khác).", "muted", wrap=True)
        sv.addWidget(self.list_empty)
        root.addWidget(side)

        # ---- khung chat ----
        self.right = QStackedWidget()
        empty = QWidget()
        ev = QVBoxLayout(empty)
        ev.addStretch()
        e1 = label("Chọn một người ở bên trái để bắt đầu trò chuyện", "muted")
        e1.setAlignment(Qt.AlignCenter)
        ev.addWidget(e1)
        ev.addStretch()
        self.right.addWidget(empty)

        conv = QWidget()
        cv = QVBoxLayout(conv)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(0)
        head = QWidget()
        head.setObjectName("chatHeader")
        hh = QHBoxLayout(head)
        hh.setContentsMargins(18, 12, 18, 12)
        self.h_avatar = Avatar(size=44)
        hh.addWidget(self.h_avatar)
        hc = QVBoxLayout()
        hc.setSpacing(0)
        self.h_name = label("", "h2")
        self.h_name.setTextFormat(Qt.PlainText)
        self.h_sub = label("", "muted")
        hc.addWidget(self.h_name)
        hc.addWidget(self.h_sub)
        hh.addLayout(hc, 1)
        self.b_call = button("Gọi thoại", tip="Gọi thoại qua UDP (báo hiệu trên kết nối chat)")
        self.b_leave = button("Ngắt kết nối", tip="Đóng kết nối chat TCP (lịch sử vẫn giữ)")
        hh.addWidget(self.b_call)
        hh.addWidget(self.b_leave)
        cv.addWidget(head)
        self.banner = label("", wrap=True)
        self.banner.setObjectName("banner")
        self.banner.hide()
        cv.addWidget(self.banner)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.inner = QWidget()
        self.inner.setObjectName("page")
        self.msgs = QVBoxLayout(self.inner)
        self.msgs.setContentsMargins(24, 12, 24, 12)
        self.msgs.setSpacing(6)
        self.scroll.setWidget(self.inner)
        cv.addWidget(self.scroll, 1)
        self.jump = button("↓ Có tin mới", "primary")
        self.jump.hide()
        self.jump.clicked.connect(self.scroll_bottom)
        cv.addWidget(self.jump, 0, Qt.AlignHCenter)

        comp = QWidget()
        comp.setObjectName("composer")
        ch = QHBoxLayout(comp)
        ch.setContentsMargins(16, 12, 16, 12)
        self.b_file = button("+", tip="Gửi file (hoặc kéo thả file vào khung chat)")
        self.b_file.setFixedWidth(48)
        self.input = Composer(self.send)
        self.b_send = button("Gửi", "primary")
        self.b_send.setFixedWidth(90)
        ch.addWidget(self.b_file, 0, Qt.AlignBottom)
        ch.addWidget(self.input, 1)
        ch.addWidget(self.b_send, 0, Qt.AlignBottom)
        cv.addWidget(comp)
        self.right.addWidget(conv)
        root.addWidget(self.right, 1)

        self.refresh_timer = QTimer(self, singleShot=True, interval=150)
        self.refresh_timer.timeout.connect(self.refresh_list)
        self.search.textChanged.connect(lambda: self.refresh_timer.start())
        self.list.currentItemChanged.connect(self._on_select)
        self.b_send.clicked.connect(self.send)
        self.b_file.clicked.connect(self.pick_files)
        self.b_call.clicked.connect(self.call)
        self.b_leave.clicked.connect(lambda: self.pid and gui_app.run_bg(chat.leave, self.pid))
        self.scroll.verticalScrollBar().valueChanged.connect(self._on_scroll)
        self.scroll.verticalScrollBar().rangeChanged.connect(self._on_range)
        self._stick, self._restore = True, None
        self.refresh_list()

    # ---------- danh sách ----------
    def conversations(self):
        owner = self.main.owner
        convs = {}
        try:
            for r in storage.known_peers(owner):
                convs[r["peer_id"]] = {"peer_id": r["peer_id"], "name": r["display_name"], "last_text": r["last_text"],
                                       "last_ts": r["last_ts"] or 0, "sub": r["last_ip"] or ""}
        except storage.StorageError:
            pass
        for p in discovery.list_peers():
            c = convs.setdefault(p["user_id"], {"peer_id": p["user_id"], "last_text": None, "last_ts": 0})
            c["name"], c["sub"] = p["name"], f"{p['ip']}:{p['port']}"
        with state.lock:
            unread = dict(state.unread)
        for pid, c in convs.items():
            c["dot"], c["presence"], _ = presence(pid)
            c["unread"] = unread.get(pid, 0)
        return convs

    def refresh_list(self):
        convs = self.conversations()
        q = self.search.text().strip()
        if q:
            try:
                hits = storage.search_peers(self.main.owner, q)
            except storage.StorageError:
                hits = set()
            convs = {k: c for k, c in convs.items() if k in hits or q.casefold() in c["name"].casefold()}
        order = sorted(convs.values(), key=lambda c: (c["dot"] == "offline", -c["last_ts"], c["name"].casefold()))
        self.list.blockSignals(True)
        self.list.clear()
        for c in order:
            it = QListWidgetItem()
            it.setData(Qt.UserRole, c["peer_id"])
            w = PeerItem(c)
            it.setSizeHint(w.sizeHint())
            self.list.addItem(it)
            self.list.setItemWidget(it, w)
            if c["peer_id"] == self.pid:
                self.list.setCurrentItem(it)
        self.list.blockSignals(False)
        self.list_empty.setVisible(not order and not q)
        if self.pid:
            self.update_header()

    def _on_select(self, item, _prev=None):
        if item is not None:
            self.open_peer(item.data(Qt.UserRole))

    # ---------- mở 1 cuộc trò chuyện ----------
    def open_peer(self, pid):
        if self.pid == pid:
            return
        if self.pid:
            self.drafts[self.pid] = self.input.toPlainText()
        self.pid, self.limit = pid, self.PAGE
        self.right.setCurrentIndex(1)
        self.input.setPlainText(self.drafts.get(pid, ""))
        self.banner.hide()
        self.render()
        self.update_header()
        self.main.update_current()
        self.input.setFocus()
        if discovery.get_peer(pid) and not chat.get_conn(pid):
            gui_app.run_bg(chat.open_chat, pid)          # kết nối sẵn để tin đầu tiên gửi nhanh

    def update_header(self):
        pid = self.pid
        token, text, p = presence(pid)
        name = p["name"] if p else self._known_name(pid)
        self.h_name.setText(name)
        self.h_avatar.set(name, pid, dot=token)
        connected = chat.get_conn(pid) is not None
        where = f"{p['ip']}:{p['port']}" if p else "không có trong LAN"
        self.h_sub.setText(f"{where} • {text}" + (" • đã kết nối TCP" if connected else ""))
        online = p is not None
        for w in (self.input, self.b_send, self.b_file):
            w.setEnabled(online)
        self.b_call.setEnabled(online and "voice" in p.get("caps", []) and voice.current() is None)
        self.b_call.setToolTip("" if online and "voice" in p.get("caps", [])
                               else "Người này không bật gọi thoại (không có micro/loa)")
        self.b_leave.setEnabled(connected)
        if not online:
            self.show_banner(f"{name} đang offline. Bạn vẫn xem được lịch sử nhưng chưa gửi được tin/file.")
        elif self.banner.text().endswith("chưa gửi được tin/file."):
            self.banner.hide()

    def _known_name(self, pid):
        return gui_transfer.peer_name(pid, self.main.owner)

    def show_banner(self, text):
        self.banner.setText(text)
        self.banner.show()

    def render(self):
        """Vẽ lại toàn bộ cuộc trò chuyện: tin nhắn + thẻ file, xếp theo thời gian."""
        while self.msgs.count():
            it = self.msgs.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self.rows, self.cards, self.last_day = {}, {}, None
        msgs = chat.history(self.pid, self.limit)
        more = len(msgs) == self.limit
        try:
            transfers = storage.load_transfers(self.main.owner, peer_id=self.pid)
        except storage.StorageError:
            transfers = []
        if more and msgs:
            transfers = [t for t in transfers if t["ts"] >= msgs[0]["ts"]]
        self.msgs.addStretch()
        if more:
            older = button("Tải tin cũ hơn", "link")
            older.clicked.connect(self.load_older)
            self.msgs.addWidget(older, 0, Qt.AlignHCenter)
        items = [("m", m["ts"], m) for m in msgs] + [("f", t["ts"], t) for t in transfers]
        for kind, _, obj in sorted(items, key=lambda x: x[1]):
            (self._add_msg if kind == "m" else self._add_card)(obj)
        self.jump.hide()
        if self._restore is None:
            self._stick = True
            QTimer.singleShot(0, self.scroll_bottom)

    def load_older(self):
        bar = self.scroll.verticalScrollBar()
        self._restore = bar.maximum() - bar.value()      # giữ nguyên chỗ đang đọc (tính từ đáy)
        self._stick = False
        self.limit += self.PAGE
        self.render()

    def _day(self, ts):
        day = fmt_day(ts)
        if day != self.last_day:
            self.last_day = day
            sep = label(f"{day} • {fmt_time(ts)}", "small")
            sep.setAlignment(Qt.AlignCenter)
            self.msgs.addWidget(sep)

    def _add_msg(self, msg):
        self._day(msg["ts"])
        row = MessageRow(dict(msg), self.resend)
        self.rows[msg["id"]] = row
        self.msgs.addWidget(row)

    def _add_card(self, t):
        self._day(t["ts"])
        with state.lock:
            live = state.transfers.get(t["id"])
            if live is not None:
                t = dict(t, done=live["done"], status=live["status"], speed=live["speed"], path=live["path"])
        card = gui_transfer.TransferRow(t, preview=True)
        card.setMaximumWidth(560)
        self.cards[t["id"]] = card
        wrap = QHBoxLayout()
        if t["dir"] == "out":
            wrap.addStretch()
        wrap.addWidget(card, 1)
        if t["dir"] == "in":
            wrap.addStretch()
        self.msgs.addLayout(wrap)

    # ---------- cuộn ----------
    def _on_scroll(self, value):
        bar = self.scroll.verticalScrollBar()
        self._stick = bar.maximum() - value < 40
        if self._stick:
            self.jump.hide()

    def _on_range(self, _min, _max):
        if self._restore is not None:
            self.scroll.verticalScrollBar().setValue(_max - self._restore)
            self._restore = None
        elif self._stick:
            self.scroll.verticalScrollBar().setValue(_max)

    def scroll_bottom(self):
        self._stick = True
        self.jump.hide()
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _appended(self, mine):
        if mine:
            self._stick = True
        elif not self._stick:
            self.jump.show()                       # đang đọc tin cũ: không kéo xuống, chỉ báo có tin mới

    # ---------- thao tác ----------
    def send(self):
        text = self.input.toPlainText().strip("\n")
        if not self.pid or not text.strip():
            return
        if len(text.encode("utf-8")) > state.MAX_MSG:
            QMessageBox.warning(self, "Tin quá dài", f"Tin nhắn tối đa {state.MAX_MSG} byte.")
            return
        self.input.clear()
        self.drafts.pop(self.pid, None)
        gui_app.run_bg(chat.send_text, self.pid, text)

    def resend(self, msg):
        if not discovery.get_peer(msg["peer_id"]):
            self.show_banner("Người này đang offline, chưa gửi lại được.")
            return
        self.rows[msg["id"]].set_status("pending")
        gui_app.run_bg(chat.send_text, msg["peer_id"], msg["text"], msg["id"])

    def pick_files(self):
        if self.pid:
            self.main.transfer_page.pick_and_send(self.pid)

    def call(self):
        if self.pid:
            self.b_call.setEnabled(False)
            gui_app.run_bg(voice.call, self.pid)

    def dragEnterEvent(self, e):
        if self.pid and discovery.get_peer(self.pid) and e.mimeData().hasUrls() \
                and all(u.isLocalFile() for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls()]
        gui_transfer.send_files(self, self.pid, paths)       # đích = peer lúc thả, chuyển chat không đổi đích

    # ---------- sự kiện ----------
    def on_event(self, kind, data):
        if kind in ("peer_online", "peer_offline", "peer_updated", "unread_changed", "message_added"):
            self.refresh_timer.start()
        if kind == "message_added":
            m = data["msg"]
            if m["peer_id"] == self.pid and m["id"] not in self.rows:
                self._add_msg(m)
                self._appended(m["dir"] == "out")
        elif kind == "message_status":
            row = self.rows.get(data["msg_id"])
            if row:
                row.set_status(data["status"])
        elif kind == "transfer_updated":
            t = data["transfer"]
            card = self.cards.get(t["id"])
            if card:
                card.update_t(t)
            elif t["peer_id"] == self.pid:
                self._add_card(t)
                self._appended(t["dir"] == "out")
        elif kind == "connection_changed" and data["peer_id"] == self.pid:
            if data["state"] == "failed":
                self.show_banner(f"Không kết nối được: {data['reason']}")
            elif data["state"] == "connected" and not self.banner.text().endswith("chưa gửi được tin/file."):
                self.banner.hide()
            self.update_header()
        elif kind in ("peer_online", "peer_offline", "peer_updated", "call_state") and self.pid:
            if kind == "call_state" or data.get("peer_id") == self.pid:
                self.update_header()


# =====================================================================
#  Hộp thoại lời mời nhận file
# =====================================================================
class OfferDialog(QDialog):
    def __init__(self, parent, data):
        super().__init__(parent)
        self.tid, self.answered = data["transfer_id"], False
        self.setWindowTitle("Lời mời nhận file")
        self.setModal(False)
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 18)
        who = gui_transfer.peer_name(data["peer_id"])
        v.addWidget(label(f"{who} ({data['ip']}) muốn gửi cho bạn:", "muted"))
        name = label(data["name"], "h2")
        name.setTextFormat(Qt.PlainText)
        v.addWidget(name)
        v.addWidget(label(filetransfer.human_size(data["size"]), "muted"))
        with state.lock:
            folder = state.download_dir
        v.addWidget(label(f"Lưu vào: {folder}", "small", wrap=True))
        self.left = state.ACCEPT_TIMEOUT
        self.countdown = label("", "small")
        v.addWidget(self.countdown)
        row = QHBoxLayout()
        row.addStretch()
        no = button("Từ chối")
        yes = button("Nhận file", "primary")
        row.addWidget(no)
        row.addWidget(yes)
        v.addLayout(row)
        no.clicked.connect(lambda: self.answer(False))
        yes.clicked.connect(lambda: self.answer(True))
        self.timer = QTimer(self, interval=1000)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        self.tick()

    def tick(self):
        self.countdown.setText(f"Tự từ chối sau {self.left} giây")
        self.left -= 1

    def answer(self, ok):
        self.answered = True
        filetransfer.answer_offer(self.tid, ok)
        self.close()

    def closeEvent(self, e):
        self.timer.stop()
        if not self.answered:                            # bấm X = từ chối
            self.answered = True
            filetransfer.answer_offer(self.tid, False)
        super().closeEvent(e)


# =====================================================================
#  Cửa sổ chính
# =====================================================================
class MainWindow(QMainWindow):
    NAV = ("Tin nhắn", "Truyền file", "Network Monitor", "Protocol Inspector", "Cài đặt")

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.owner = app.user["user_id"]
        self.offers, self.call_dlg, self._tray_hint_shown = {}, None, False
        self.setWindowTitle(f"LANLink - {app.user['display_name']}")
        self.resize(1360, 860)
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        rv = QVBoxLayout(root)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.setSpacing(0)

        # ---- header ----
        header = QWidget()
        header.setObjectName("header")
        hh = QHBoxLayout(header)
        hh.setContentsMargins(18, 10, 18, 10)
        logo = label()
        logo.setPixmap(logo_pixmap(42))
        hh.addWidget(logo)
        bc = QVBoxLayout()
        bc.setSpacing(0)
        t = label("LANLink")
        t.setStyleSheet("font-size: 15pt; font-weight: 700;")
        bc.addWidget(t)
        bc.addWidget(label("Local-first • Peer-to-peer", "small"))
        hh.addLayout(bc)
        hh.addStretch()
        self.pill = label("")
        self.pill.setObjectName("pill")
        hh.addWidget(self.pill)
        rv.addWidget(header)

        body = QHBoxLayout()
        body.setSpacing(0)
        # ---- điều hướng ----
        nav = QWidget()
        nav.setObjectName("nav")
        nav.setFixedWidth(220)
        nv = QVBoxLayout(nav)
        nv.setContentsMargins(12, 18, 12, 12)
        nv.addWidget(label("WORKSPACE", "small"))
        self.nav_group = QButtonGroup(self)
        self.nav_btns = []
        for i, name in enumerate(self.NAV):
            b = button(f"0{i + 1}   {name}", "nav")
            b.setCheckable(True)
            self.nav_group.addButton(b, i)
            self.nav_btns.append(b)
            nv.addWidget(b)
        nv.addStretch()
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet("background: rgba(128,128,128,0.25);")
        nv.addWidget(line)
        me_row = QHBoxLayout()
        self.me_avatar = Avatar(size=44)
        me_row.addWidget(self.me_avatar)
        mc = QVBoxLayout()
        mc.setSpacing(0)
        self.me_name = label("")
        self.me_name.setTextFormat(Qt.PlainText)
        self.me_name.setStyleSheet("font-weight: 700; font-size: 11pt;")
        self.me_status = label("", "muted")
        mc.addWidget(self.me_name)
        mc.addWidget(self.me_status)
        me_row.addLayout(mc, 1)
        nv.addLayout(me_row)
        body.addWidget(nav)

        # ---- các trang ----
        self.stack = QStackedWidget()
        self.chat_page = ChatPage(self)
        self.transfer_page = gui_transfer.TransferPage(self)
        self.monitor_page = gui_monitor.MonitorPage(self)
        self.inspector_page = gui_inspector.InspectorPage(self)
        self.settings_page = gui_settings.SettingsPage(self)
        self.pages = (self.chat_page, self.transfer_page, self.monitor_page, self.inspector_page,
                      self.settings_page)
        for p in self.pages:
            self.stack.addWidget(p)
        body.addWidget(self.stack, 1)
        rv.addLayout(body, 1)

        # ---- thanh trạng thái ----
        sb = QWidget()
        sb.setObjectName("statusbar")
        sh = QHBoxLayout(sb)
        sh.setContentsMargins(18, 6, 18, 6)
        self.sb_left = label("", "muted")
        self.sb_msg = label("", "error")
        self.sb_msg.setTextFormat(Qt.PlainText)
        self.sb_right = label("", "muted")
        sh.addWidget(self.sb_left)
        sh.addSpacing(20)
        sh.addWidget(self.sb_msg, 1)
        sh.addWidget(self.sb_right)
        rv.addWidget(sb)
        self.sb_timer = QTimer(self, singleShot=True, interval=8000)
        self.sb_timer.timeout.connect(lambda: self.sb_msg.setText(""))

        self.nav_group.idClicked.connect(self.go)
        self.nav_btns[0].setChecked(True)
        self._tray_setup()
        gui_app.bridge.event.connect(self.on_event)
        QApplication.instance().applicationStateChanged.connect(lambda _s: self.update_current())
        self.refresh_me()
        self.refresh_status()

    # ---------- chung ----------
    def go(self, i):
        self.nav_btns[i].setChecked(True)
        self.stack.setCurrentIndex(i)
        self.update_current()

    def update_current(self):
        """Báo chat module cuộc trò chuyện đang THỰC SỰ được xem (để đánh dấu đã đọc / đếm chưa đọc)."""
        # app đang được focus (kể cả khi hộp thoại cuộc gọi / nhận file đang ở trên) + cửa sổ chính đang hiện
        viewing = (self.isVisible() and not self.isMinimized()
                   and QApplication.applicationState() == Qt.ApplicationActive
                   and self.stack.currentIndex() == 0 and self.chat_page.pid)
        target = self.chat_page.pid if viewing else None
        with state.lock:
            same = state.current == target
        if not same:
            chat.set_current(target)

    def changeEvent(self, e):
        if e.type() in (QEvent.ActivationChange, QEvent.WindowStateChange):
            QTimer.singleShot(0, self.update_current)
        super().changeEvent(e)

    def refresh_me(self):
        with state.lock:
            me = dict(state.me)
        user = storage.get_user(self.owner) or {}
        self.me_name.setText(me["name"])
        token, text = PRESENCE[me["status"]]
        self.me_status.setText(f"● {text}")
        self.me_avatar.set(me["name"], me["user_id"], dot=token, image=user.get("avatar_path"))
        self.setWindowTitle(f"LANLink - {me['name']}")

    def refresh_status(self):
        n = len(discovery.list_peers())
        with state.lock:
            port = state.me["port"]
        self.sb_left.setText(f"● {n} peer online  •  Không có server trung tâm")
        self.sb_right.setText(f"TCP :{port}  /  UDP :{state.UDP_PORT}")
        self.pill.setText("LAN connected" if n else "Đang tìm peer…")
        self.pill.setProperty("bad", n == 0)
        self.pill.style().unpolish(self.pill)
        self.pill.style().polish(self.pill)

    def status_message(self, text, error=True):
        self.sb_msg.setProperty("role", "error" if error else "ok")
        self.sb_msg.style().unpolish(self.sb_msg)
        self.sb_msg.style().polish(self.sb_msg)
        self.sb_msg.setText(text)
        self.sb_timer.start()

    # ---------- sự kiện ----------
    def on_event(self, kind, data):
        for p in self.pages:
            try:
                p.on_event(kind, data)
            except RuntimeError:
                pass                                    # widget đã bị hủy (đang đăng xuất)
        if kind in ("peer_online", "peer_offline", "peer_updated"):
            self.refresh_status()
        elif kind == "message_added":
            self._notify_message(data["msg"])
        elif kind == "file_offer":
            dlg = OfferDialog(self, data)
            self.offers[data["transfer_id"]] = dlg
            dlg.show()
            self._notify("Lời mời nhận file", f"{gui_transfer.peer_name(data['peer_id'])} muốn gửi 1 file")
        elif kind == "transfer_updated":
            t = data["transfer"]
            dlg = self.offers.get(t["id"])
            if dlg is not None and t["status"] != "offered":
                del self.offers[t["id"]]
                dlg.timer.stop()
                dlg.hide()
                dlg.deleteLater()
        elif kind == "call_state":
            if self.call_dlg is None:
                self.call_dlg = gui_call.CallDialog(self)
            self.call_dlg.on_call(data["call"])
            if data["call"]["state"] == "ringing_in":
                self._notify("Cuộc gọi đến", f"{gui_transfer.peer_name(data['call']['peer_id'])} đang gọi")
        elif kind == "call_stats" and self.call_dlg is not None:
            self.call_dlg.on_stats(data["stats"])
        elif kind == "service_error":
            msg = f"[{data['where']}] {data['message']}"
            self.status_message(msg)
            if data["where"] == "call":
                QMessageBox.warning(self, "Không gọi được", str(data["message"]))
                self.chat_page.update_header() if self.chat_page.pid else None

    def _notify_message(self, m):
        with state.lock:
            viewing = state.current == m["peer_id"]
        if m["dir"] != "in" or viewing:
            return
        name = gui_transfer.peer_name(m["peer_id"])
        self._notify("Tin nhắn mới", f"Tin nhắn mới từ {name}")      # không hiện nội dung (màn hình khóa)

    def _notify(self, title, text):
        s = self.app.settings
        if s.get("sound") == "1":
            QApplication.beep()
        if s.get("notifications") != "1":
            return
        if self.tray is not None and QSystemTrayIcon.supportsMessages() and not self.isActiveWindow():
            self.tray.showMessage(title, text, QIcon(logo_pixmap(64)), 4000)
        else:
            self.status_message(text, error=False)                 # dự phòng trong app

    # ---------- tray / đóng ----------
    def _tray_setup(self):
        self.tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(QIcon(logo_pixmap(64)), self)
        self.tray.setToolTip("LANLink")
        menu = QMenu(self)
        a_show = QAction("Mở LANLink", self)
        a_quit = QAction("Thoát (ngắt mạng)", self)
        a_show.triggered.connect(self.show_normal)
        a_quit.triggered.connect(self.app.quit)
        menu.addAction(a_show)
        menu.addAction(a_quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda r: self.show_normal() if r == QSystemTrayIcon.Trigger else None)
        self.tray.show()

    def show_normal(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, e):
        if self.app.quitting or self.app.main_win is not self:
            e.accept()
            return
        if self.app.settings.get("tray") == "1" and self.tray is not None:
            e.ignore()
            self.hide()
            self.update_current()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                self.tray.showMessage("LANLink vẫn đang chạy", "Bạn vẫn online và nhận tin. "
                                      "Chuột phải biểu tượng → Thoát để tắt hẳn.", QIcon(logo_pixmap(64)), 4000)
            return
        e.accept()
        self.app.quit()

    def shutdown(self):
        """Gỡ khỏi bridge, đóng hộp thoại phụ, ẩn tray (đăng xuất / thoát)."""
        try:
            gui_app.bridge.event.disconnect(self.on_event)
        except (RuntimeError, TypeError):
            pass
        for p in self.pages:
            if hasattr(p, "shutdown"):
                p.shutdown()
        for dlg in list(self.offers.values()):
            dlg.timer.stop()
            dlg.hide()
        if self.call_dlg is not None:
            self.call_dlg.hide()
        if self.tray is not None:
            self.tray.hide()
        self.hide()
