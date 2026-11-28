"""Test chat.py (B). Chạy từ gốc repo: python src/test_chat.py

Chạy chat.py thật trong process này; "người khác" là socket thô tự viết tay frame.
"""
import socket
import sys
import threading
import time
import types

try:
    import filetransfer
except ModuleNotFoundError:            # C chưa gộp vào main: dùng module giả cho test
    filetransfer = types.ModuleType("filetransfer")
    sys.modules["filetransfer"] = filetransfer

import chat
import protocol
import state
import ui

# ---------- chuẩn bị ----------
outputs = []
ui.out = outputs.append                # chat.py gọi ui.out(...) lúc chạy nên bắt được (CONTRACT §0 quy tắc 1)

files = []
filetransfer.handle_incoming_file = lambda sock, addr: files.append(protocol.read_until_bar(sock))


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait(cond, msg, timeout=3):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.02)
    raise AssertionError(f"{msg}\n  outputs = {outputs}")


def connect_as(name):
    """Giả làm người `name` mở kết nối chat tới mình."""
    s = socket.create_connection(("127.0.0.1", MY_PORT), timeout=3)
    protocol.send_hi(s, name)
    return s


class FakePeer:
    """Giả làm người `name` đang nghe TCP, để mình /chat tới."""
    def __init__(self, name):
        self.name, self.srv = name, socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen()
        self.srv.settimeout(3)
        with state.lock:
            state.peers[name] = {"ip": "127.0.0.1", "port": self.srv.getsockname()[1],
                                 "status": "online", "last_seen": time.time()}

    def accept(self):
        conn, _ = self.srv.accept()
        conn.settimeout(3)
        assert protocol.read_until_bar(conn) == "HI"
        assert protocol.read_until_bar(conn) == state.me["name"]
        return conn


def closed_by_peer(s):
    """Bên kia đã đóng: nhận EOF, hoặc RST (Windows gửi RST khi đóng mà còn dữ liệu chưa đọc)."""
    s.settimeout(3)
    try:
        return s.recv(1) == b""
    except ConnectionResetError:
        return True


def chats():
    with state.lock:
        return dict(state.chats)


MY_PORT = free_port()
with state.lock:
    state.me.update(name="Bo", port=MY_PORT)
chat.start_server(MY_PORT)

# ---------- 1. người khác mở chat tới mình, mình chưa chọn ai -> unread ----------
an = connect_as("An")
protocol.send_msg(an, "xin chào")
protocol.send_msg(an, "có | không")
wait(lambda: state.unread.get("An") == 2, "phải đếm 2 tin chưa đọc từ An")
assert "[*] New message from An (2 unread)" in outputs

# ---------- 2. /chat An -> hiện lại tin chưa đọc, unread về 0, gửi được ----------
with state.lock:
    state.peers["An"] = {"ip": "127.0.0.1", "port": 1, "status": "online", "last_seen": time.time()}
outputs.clear()
chat.open_chat("An")                       # đã có kết nối -> không connect lại
assert state.current == "An" and "An" not in state.unread
assert outputs == ["[*] Switched to An — 2 unread:\n[An] xin chào\n[An] có | không"], outputs
chat.send_text("chào An")
an.settimeout(3)
assert protocol.read_chat_frame(an) == ("MSG", "chào An")
protocol.send_msg(an, "tin mới")
wait(lambda: "[An] tin mới" in outputs, "tin của người đang chat phải hiện ngay")
assert chat.get_current() == {"name": "An", "ip": "127.0.0.1", "port": 1}

# ---------- 3. mình /chat tới người đang nghe ----------
cu = FakePeer("Cu")
outputs.clear()
chat.open_chat("Cu")
cu_conn = cu.accept()
assert state.current == "Cu"
assert outputs[0].startswith("[*] Connected to Cu (127.0.0.1:"), outputs
chat.send_text("tiếng Việt có dấu")
assert protocol.read_chat_frame(cu_conn) == ("MSG", "tiếng Việt có dấu")

# ---------- 4. kết nối trùng: tên lớn hơn mình (Cu > Bo) mở thêm -> giữ kết nối của mình ----------
cu_dup = connect_as("Cu")
assert closed_by_peer(cu_dup), "kết nối do Cu mở phải bị đóng"
assert chats()["Cu"] is not None
chat.send_text("vẫn kết nối cũ")
assert protocol.read_chat_frame(cu_conn) == ("MSG", "vẫn kết nối cũ")

# ---------- 5. kết nối trùng: tên nhỏ hơn mình (Ai < Bo) -> kết nối của Ai thắng ----------
ai = FakePeer("Ai")
chat.open_chat("Ai")
ai_mine = ai.accept()                      # kết nối do mình mở
ai_theirs = connect_as("Ai")               # Ai cũng mở tới mình
assert closed_by_peer(ai_mine), "kết nối do mình (Bo) mở phải bị đóng"
outputs.clear()
chat.send_text("qua kết nối của Ai")
ai_theirs.settimeout(3)
assert protocol.read_chat_frame(ai_theirs) == ("MSG", "qua kết nối của Ai")
time.sleep(0.2)
assert not any("Lost connection" in o for o in outputs), "thay kết nối không được báo mất kết nối"

# ---------- 6. người kia gửi BYE / crash ----------
protocol.send_bye(ai_theirs)
wait(lambda: "[*] Ai left the chat" in outputs, "BYE phải được báo")
assert "Ai" not in chats() and state.current is None
cu_conn.close()                            # Cu "crash"
wait(lambda: "[!] Lost connection to Cu" in outputs, "mất kết nối phải được báo")

# ---------- 7. /leave gửi BYE, gửi khi chưa chat thì báo ----------
chat.open_chat("An")
chat.leave()
assert protocol.read_chat_frame(an) == ("BYE", None)
assert "An" not in chats() and state.current is None
outputs.clear()
chat.send_text("gửi cho ai?")
assert outputs[0].startswith("[!]"), outputs

# ---------- 8. lỗi khi /chat ----------
outputs.clear()
chat.open_chat("KhongCo")
assert outputs[0].startswith("[!] Không tìm thấy"), outputs
with state.lock:
    state.peers["Tat"] = {"ip": "127.0.0.1", "port": free_port(), "status": "online", "last_seen": time.time()}
outputs.clear()
chat.open_chat("Tat")                      # người đã tắt máy
assert outputs[0].startswith("[!] Không kết nối được tới Tat"), outputs

# ---------- 9. worker: FILE chuyển cho C, rác thì đóng, server vẫn sống ----------
s = socket.create_connection(("127.0.0.1", MY_PORT))
s.sendall(b"FILE|Minh|")
wait(lambda: files == ["Minh"], "kết nối FILE phải được giao cho filetransfer.handle_incoming_file")
s.close()
for junk in (b"XYZ|", b"HI|a|b|", b"HI|Bo|", b"A" * 300):
    s = socket.create_connection(("127.0.0.1", MY_PORT))
    s.sendall(junk)
    assert closed_by_peer(s), f"rác {junk[:10]!r} phải bị đóng kết nối"
    s.close()
silent = socket.create_connection(("127.0.0.1", MY_PORT))   # mở rồi im lặng
dao = connect_as("Dao")                                      # người khác vẫn vào được
protocol.send_msg(dao, "hello")
wait(lambda: state.unread.get("Dao") == 1, "kết nối im lặng không được làm treo server")
silent.close()

# ---------- 10. /quit gửi BYE cho mọi kết nối ----------
dao.settimeout(3)
chat.close_all()
assert protocol.read_chat_frame(dao) == ("BYE", None)
assert chats() == {} and state.current is None

print("test_chat: OK")
