"""Test protocol.py (B). Chạy từ gốc repo: python src/test_protocol.py"""
import socket

import protocol
import state


def pair():
    a, b = socket.socketpair()
    b.settimeout(2)          # test viết sai thì báo lỗi sau 2 giây, không treo
    return a, b


def expect(exc, func, *args):
    try:
        func(*args)
    except exc:
        return
    raise AssertionError(f"{func.__name__}{args!r} phải ném {exc.__name__}")


# --- gửi rồi đọc lại đúng ---
a, b = pair()
protocol.send_msg(a, "chào")              # 4 ký tự nhưng 5 byte
protocol.send_msg(a, "x|y")               # nội dung có '|'
protocol.send_msg(a, "")                  # tin rỗng
protocol.send_msg(a, "a" * state.MAX_MSG) # đúng giới hạn
protocol.send_bye(a)
assert protocol.read_chat_frame(b) == ("MSG", "chào")
assert protocol.read_chat_frame(b) == ("MSG", "x|y")
assert protocol.read_chat_frame(b) == ("MSG", "")
assert protocol.read_chat_frame(b) == ("MSG", "a" * state.MAX_MSG)
assert protocol.read_chat_frame(b) == ("BYE", None)

# --- HI ---
protocol.send_hi(a, "Quân")
assert protocol.read_until_bar(b) == "HI"
assert protocol.read_until_bar(b) == "Quân"
expect(protocol.ProtocolError, protocol.send_hi, a, "a|b")
expect(protocol.ProtocolError, protocol.send_hi, a, "")

# --- dữ liệu đến thành nhiều mảnh nhỏ vẫn đọc đúng ---
for byte in b"MSG|5|ch\xc3\xa0o":
    a.sendall(bytes([byte]))
assert protocol.read_chat_frame(b) == ("MSG", "chào")
a.close(); b.close()

# --- header sai -> ProtocolError (mỗi ca một cặp socket mới) ---
for bad in (b"ABC|",                             # loại frame lạ
            b"MSG|12a|",                         # độ dài không phải số
            b"MSG||",                            # độ dài rỗng
            b"MSG|%d|" % (state.MAX_MSG + 1),    # vượt MAX_MSG
            b"X" * (state.MAX_FIELD + 1) + b"|", # trường quá dài
            b"MSG|2|\xff\xfe"):                  # không phải UTF-8
    a, b = pair()
    a.sendall(bad)
    expect(protocol.ProtocolError, protocol.read_chat_frame, b)
    a.close(); b.close()

# --- kết nối đóng giữa chừng -> ConnectionError ---
a, b = pair()
a.sendall(b"MSG|10|abc")
a.close()
expect(ConnectionError, protocol.read_chat_frame, b)
b.close()

# --- gửi tin quá dài -> ProtocolError, không gửi gì ---
a, b = pair()
expect(protocol.ProtocolError, protocol.send_msg, a, "a" * (state.MAX_MSG + 1))
a.close(); b.close()

print("test_protocol: OK")
