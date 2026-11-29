"""gui_call.py - Hộp thoại cuộc gọi thoại (mockup 07-voice): đổ chuông, đang gọi, kết thúc."""
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QDialog, QHBoxLayout, QProgressBar, QVBoxLayout

import gui_app
import gui_transfer
import voice
from gui_widgets import Avatar, button, fmt_duration, label

END_TEXT = {"hangup": "Cuộc gọi đã kết thúc", "rejected": "Bên kia từ chối", "busy": "Bên kia đang bận",
            "timeout": "Không ai bắt máy", "cancelled": "Đã hủy cuộc gọi", "lost": "Mất kết nối",
            "unsupported": "Máy bên kia không hỗ trợ gọi thoại", "io_error": "Lỗi micro/loa"}


class CallDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Cuộc gọi thoại")
        self.setModal(False)
        self.setMinimumWidth(420)
        self.call = None
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 22, 28, 22)
        v.setSpacing(8)
        tag = label("VOICE CALL", "ok")
        tag.setAlignment(Qt.AlignCenter)
        tag.setStyleSheet("font-weight: 700; letter-spacing: 1px;")
        v.addWidget(tag)
        self.name = label("", "title")
        self.name.setAlignment(Qt.AlignCenter)
        self.name.setTextFormat(Qt.PlainText)
        v.addWidget(self.name)
        self.state = label("", "muted")
        self.state.setAlignment(Qt.AlignCenter)
        v.addWidget(self.state)
        self.avatar = Avatar(size=120)
        v.addWidget(self.avatar, 0, Qt.AlignHCenter)
        self.timer_lbl = label("", "big")
        self.timer_lbl.setAlignment(Qt.AlignCenter)
        v.addWidget(self.timer_lbl)
        self.bars = {}
        for key, text in (("level_in", "Micro"), ("level_out", "Loa")):
            row = QHBoxLayout()
            row.addWidget(label(text, "small"))
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setTextVisible(False)
            bar.setProperty("done", True)
            row.addWidget(bar, 1)
            self.bars[key] = bar
            v.addLayout(row)
        self.stats = label("", "small")
        self.stats.setAlignment(Qt.AlignCenter)
        v.addWidget(self.stats)
        row = QHBoxLayout()
        self.b_accept = button("Nhận cuộc gọi", "primary")
        self.b_mute = button("Tắt micro")
        self.b_mute.setCheckable(True)
        self.b_end = button("Kết thúc", "danger")
        for b in (self.b_accept, self.b_mute, self.b_end):
            row.addWidget(b)
        v.addLayout(row)
        self.b_accept.clicked.connect(lambda: gui_app.run_bg(voice.accept))
        self.b_end.clicked.connect(self._end)
        self.b_mute.toggled.connect(self._mute)
        self.tick = QTimer(self, interval=500)
        self.tick.timeout.connect(self._tick)
        self.close_timer = QTimer(self, singleShot=True, interval=2500)
        self.close_timer.timeout.connect(self.hide)

    def _end(self):
        c = self.call
        if c and c["state"] == "ringing_in":
            gui_app.run_bg(voice.reject)
        elif c and c["state"] != "ended":
            gui_app.run_bg(voice.hangup)
        else:
            self.hide()

    def _mute(self, on):
        self.b_mute.setText("Bật micro" if on else "Tắt micro")
        voice.set_mute(on)

    def on_call(self, c):
        self.call = c
        name = gui_transfer.peer_name(c["peer_id"])
        self.name.setText(name)
        self.avatar.set(name, c["peer_id"])
        st = c["state"]
        self.close_timer.stop()
        self.state.setText({"ringing_out": "Đang gọi…", "ringing_in": "Cuộc gọi đến",
                            "active": "Đang trong cuộc gọi • UDP audio / TCP signaling",
                            "ended": END_TEXT.get(c["reason"], f"Kết thúc ({c['reason']})")}[st])
        self.b_accept.setVisible(st == "ringing_in")
        self.b_mute.setVisible(st == "active")
        self.b_end.setText({"ringing_in": "Từ chối", "ringing_out": "Hủy", "ended": "Đóng"}.get(st, "Kết thúc"))
        for bar in self.bars.values():
            bar.setVisible(st == "active")
            bar.setValue(0)
        if st == "active":
            self.b_mute.blockSignals(True)
            self.b_mute.setChecked(c["mute"])
            self.b_mute.setText("Bật micro" if c["mute"] else "Tắt micro")
            self.b_mute.blockSignals(False)
            self.tick.start()
        else:
            self.tick.stop()
            if st != "ended":
                self.timer_lbl.setText("")
                self.stats.setText("")
        self._tick()
        if st == "ended":
            self.close_timer.start()
        self.show()
        self.raise_()

    def _tick(self):
        c = self.call
        if c and c["state"] == "active" and c["connected"]:
            self.timer_lbl.setText(fmt_duration(time.time() - c["connected"]))

    def on_stats(self, s):
        if not self.call or s["id"] != self.call["id"]:
            return
        self.bars["level_in"].setValue(int(s["level_in"] * 100))
        self.bars["level_out"].setValue(int(s["level_out"] * 100))
        total = s["recv"] + s["lost"]
        loss = 100 * s["lost"] / total if total else 0
        self.stats.setText(f"Gửi {s['sent']} • nhận {s['recv']} gói • mất ước tính {loss:.1f}% • "
                           f"trễ {s['late']} • đệm {s['buffer']} khung")

    def closeEvent(self, e):
        c = voice.current()
        if c is not None:                 # đóng cửa sổ khi đang gọi = kết thúc / từ chối
            self._end()
        super().closeEvent(e)
