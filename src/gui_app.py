"""
gui_app.py - File chạy chính của LANLink 2.0 (CONTRACT_V2 §0, §7).

    python src/gui_app.py --data data/huy [--port 5000] [--broadcast 127.255.255.255]

- Bridge: chuyển events.emit (từ thread mạng) sang signal Qt -> slot chạy trên thread GUI.
- run_bg(fn, *args, done=None): việc có thể chặn (kết nối, gửi tin, gọi) chạy tuần tự trên 1 thread lệnh;
  lỗi -> service_error; done(kết_quả) được gọi lại trên thread GUI.
- Phiên: đăng nhập -> start_session() bật server TCP, discovery, monitor, inspector, voice;
  đăng xuất / thoát -> stop_session() tắt hết theo thứ tự ngược lại.
"""
import argparse
import os
import queue
import sys
import threading

from PySide6.QtCore import QLockFile, QObject, QSettings, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

import chat
import discovery
import events
import filetransfer
import gui_theme
import gui_widgets
import inspector
import monitor
import state
import storage
import voice


class Bridge(QObject):
    event = Signal(str, object)          # (kind, data) của events.emit
    done = Signal(object, object)        # (callback, kết quả) của run_bg


bridge = None
_jobs = queue.Queue()


def _job_loop():
    while True:
        fn, args, done = _jobs.get()
        try:
            result = fn(*args)
        except Exception as exc:                  # lỗi của 1 lệnh không được làm chết thread lệnh
            events.error(getattr(fn, "__name__", "lệnh"), exc)
            continue
        if done is not None and bridge is not None:
            bridge.done.emit(done, result)


def run_bg(fn, *args, done=None):
    _jobs.put((fn, args, done))


def audio_index(name, inputs=True):
    """Tên thiết bị (lưu trong settings) -> index của sounddevice; không thấy -> None (mặc định)."""
    if not name:
        return None
    ins, outs = voice.list_devices()
    for i, n in ins if inputs else outs:
        if n == name:
            return i
    return None


class App:
    def __init__(self, qapp, data_dir, port=None, broadcast=discovery.DEFAULT_BROADCAST):
        self.qapp, self.data_dir, self.fixed_port, self.broadcast = qapp, os.path.abspath(data_dir), port, broadcast
        self.user, self.settings, self.login_win, self.main_win = None, {}, None, None
        self.ini = QSettings(os.path.join(self.data_dir, "gui.ini"), QSettings.IniFormat)
        self.quitting = False

    # ---------------- đường dẫn ----------------
    def resolve_dir(self, path):
        """Thư mục tải về tương đối thì tính theo thư mục --data (2 instance trên 1 máy không ghi chung)."""
        return path if os.path.isabs(path) else os.path.join(self.data_dir, path)

    # ---------------- màn hình ----------------
    def show_login(self):
        import gui_login
        if self.main_win is not None:
            self.main_win.shutdown()
            self.main_win.deleteLater()
            self.main_win = None
        gui_theme.apply(self.qapp, self.ini.value("theme", "dark"))
        self.login_win = gui_login.LoginWindow(self)
        self.login_win.show()

    def on_login(self, user):
        try:
            self.start_session(user)
        except (OSError, storage.StorageError) as exc:
            self.stop_session()
            QMessageBox.critical(self.login_win, "Không khởi động được",
                                 f"Không mở được dịch vụ mạng:\n{exc}\n\n"
                                 "Kiểm tra cổng TCP/UDP có bị chương trình khác chiếm không.")
            return
        import gui_main
        win, self.login_win = self.login_win, None      # gỡ trước khi close() để closeEvent không thoát app
        win.close()
        win.deleteLater()
        self.main_win = gui_main.MainWindow(self)
        self.main_win.show()

    def logout(self):
        self.stop_session()
        self.show_login()

    def quit(self):
        self.quitting = True
        self.stop_session()
        if self.main_win is not None:
            self.main_win.shutdown()
        events.unsubscribe(_forward)
        storage.close()
        self.qapp.quit()

    # ---------------- phiên ----------------
    def _open_port(self):
        if self.fixed_port:
            chat.start_server(self.fixed_port)
            return self.fixed_port
        last = None
        for port in range(state.DEFAULT_TCP_PORT, state.DEFAULT_TCP_PORT + 20):   # 2 instance cùng máy: tự lấy cổng kế
            try:
                chat.start_server(port)
                return port
            except OSError as exc:
                last = exc
        raise last

    def start_session(self, user):
        uid = user["user_id"]
        self.user = user
        self.settings = storage.get_settings(uid)
        voice.input_device = audio_index(self.settings["audio_input"], True)
        voice.output_device = audio_index(self.settings["audio_output"], False)
        caps = ["chat", "file", "monitor"] + (["voice"] if voice.available() else [])
        state.reset()
        with state.lock:
            state.me.update(user_id=uid, name=user["display_name"], status="online", caps=caps)
            state.download_dir = self.resolve_dir(self.settings["download_dir"])
        port = self._open_port()
        with state.lock:
            state.me["port"] = port
        inspector.show_payload = self.settings["show_payload"] == "1"
        inspector.start()
        discovery.start_discovery(self.broadcast)
        monitor.start()
        voice.start()
        chat.load_unread(uid)
        self.ini.setValue("theme", self.settings["theme"])
        gui_theme.apply(self.qapp, self.settings["theme"])

    def stop_session(self):
        voice.stop()
        filetransfer.cancel_all()
        monitor.stop()
        discovery.stop_discovery()
        chat.stop()
        inspector.stop()
        inspector.clear()
        state.reset()
        self.user = None

    def save_setting(self, key, value):
        self.settings[key] = str(value)
        try:
            storage.save_setting(self.user["user_id"], key, value)
        except storage.StorageError as exc:
            events.error("storage", exc)


def _forward(kind, data):
    if bridge is not None:
        bridge.event.emit(kind, data)


def init_runtime():
    """Tạo bridge + thread lệnh (gọi 1 lần, sau khi có QApplication)."""
    global bridge
    bridge = Bridge()
    bridge.done.connect(lambda cb, result: cb(result))
    events.subscribe(_forward)
    threading.Thread(target=_job_loop, daemon=True, name="gui-jobs").start()


def main(argv=None):
    ap =argparse.ArgumentParser(description="LANLink 2.0 - chat, file, gọi thoại trong LAN")
    ap.add_argument("--data", default="data/default", help="thư mục dữ liệu (DB, file nhận); mỗi instance 1 thư mục")
    ap.add_argument("--port", type=int, default=None, help="cổng TCP (mặc định: cổng trống đầu tiên từ 5000)")
    ap.add_argument("--broadcast", default=discovery.DEFAULT_BROADCAST,
                    help="địa chỉ broadcast (127.255.255.255 khi chạy nhiều cửa sổ trên 1 máy không có mạng)")
    args = ap.parse_args(argv)

    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    qapp = QApplication.instance() or QApplication(sys.argv)
    qapp.setApplicationName("LANLink")
    qapp.setWindowIcon(QIcon(gui_widgets.logo_pixmap(64)))
    qapp.setQuitOnLastWindowClosed(False)          # đóng cửa sổ khi bật tray không được thoát app

    os.makedirs(args.data, exist_ok=True)
    lock = QLockFile(os.path.join(args.data, "lanlink.lock"))
    if not lock.tryLock(100):
        QMessageBox.critical(None, "LANLink", f"Thư mục dữ liệu {args.data} đang được 1 cửa sổ LANLink khác dùng.\n"
                                              "Mỗi cửa sổ cần --data riêng.")
        return 1
    try:
        storage.open_db(os.path.join(args.data, "lanlink.db"))
    except storage.StorageError as exc:
        QMessageBox.critical(None, "LANLink", f"Không mở được dữ liệu: {exc}")
        return 1

    init_runtime()
    app = App(qapp, args.data, args.port, args.broadcast)
    app.show_login()
    code = qapp.exec()
    lock.unlock()
    return code


if __name__ == "__main__":
    # chạy qua module "gui_app" (không phải "__main__"), nếu không gui_main import ra bản thứ 2 có bridge = None
    import gui_app
    sys.exit(gui_app.main())
