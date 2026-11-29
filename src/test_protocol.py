"""Test protocol.py V2 (Huy). Chạy từ gốc repo: python src/test_protocol.py"""
import socket
import threading
import time
import uuid

import protocol
import state

PE = protocol.ProtocolError


def pair():
    a, b = socket.socketpair()
    b.settimeout(2)          # test viết sai thì báo lỗi sau 2 giây, không treo
    return a, b


def new_id():
    return str(uuid.uuid4())


def expect(exc, func, *args):
    try:
        func(*args)
    except exc:
        return
    raise AssertionError(f"{func.__name__}{args!r} phải ném {exc.__name__}")


def fails_on(raw, reader=protocol.read_chat_frame):
    """Gửi bytes thô cho bên nhận, bên nhận phải báo ProtocolError."""
    a, b = pair()
    a.sendall(raw)
    expect(PE, reader, b)
    a.close(); b.close()


ME, PEER, MID, PID = new_id(), new_id(), new_id(), new_id()

# --- kiểm tra ID / tên ---
assert protocol.valid_id(ME)
for bad in (ME.upper(), ME.replace("-", ""), ME[:-1], "x" * 36, str(uuid.uuid1()), None, ""):
    assert not protocol.valid_id(bad), bad
for good in ("Huy", "Hoàng 🙂", "a", "x" * state.MAX_NAME):
    assert protocol.valid_name(good), good
for bad in ("", "x" * (state.MAX_NAME + 1), "a|b", "a\nb", "a\rb", "a\tb", None):
    assert not protocol.valid_name(bad), bad

# --- gửi rồi đọc lại đúng ---
a, b = pair()
for frame in (protocol.encode_msg(MID, "chào"),               # 4 ký tự nhưng 5 byte
              protocol.encode_msg(MID, "x|y"),                # nội dung có '|'
              protocol.encode_msg(MID, ""),                   # tin rỗng
              protocol.encode_msg(MID, "a" * state.MAX_MSG),  # đúng giới hạn
              protocol.encode_ack(MID),
              protocol.encode_ping(PID),
              protocol.encode_pong(PID),
              protocol.encode_bye()):
    protocol.send(a, frame)
assert protocol.read_chat_frame(b) == ("MSG2", MID, "chào")
assert protocol.read_chat_frame(b) == ("MSG2", MID, "x|y")
assert protocol.read_chat_frame(b) == ("MSG2", MID, "")
assert protocol.read_chat_frame(b) == ("MSG2", MID, "a" * state.MAX_MSG)
assert protocol.read_chat_frame(b) == ("ACK2", MID)
assert protocol.read_chat_frame(b) == ("PING2", PID)
assert protocol.read_chat_frame(b) == ("PONG2", PID)
assert protocol.read_chat_frame(b) == ("BYE2",)
assert protocol.encode_msg(MID, "chào") == f"MSG2|{MID}|5|chào".encode()

# --- HI2: bên mở đọc trọn frame; worker đọc trường đầu rồi đọc tiếp ---
protocol.send(a, protocol.encode_hi(ME, "Huy"))
assert protocol.read_hi(b) == (ME, "Huy")
protocol.send(a, protocol.encode_hi(PEER, "Hoàng"))
assert protocol.read_until_bar(b) == "HI2"
assert (protocol.read_id(b), protocol.read_name(b)) == (PEER, "Hoàng")

# --- dữ liệu đến từng byte một vẫn đọc đúng ---
for byte in protocol.encode_msg(MID, "chào"):
    a.sendall(bytes([byte]))
assert protocol.read_chat_frame(b) == ("MSG2", MID, "chào")
a.close(); b.close()

# --- encode từ chối dữ liệu sai, không tạo frame ---
expect(PE, protocol.encode_msg, MID, "a" * (state.MAX_MSG + 1))
expect(PE, protocol.encode_msg, "abc", "hi")
expect(PE, protocol.encode_ack, ME.upper())
for bad_name in ("", "a|b", "a\nb", "x" * (state.MAX_NAME + 1)):
    expect(PE, protocol.encode_hi, ME, bad_name)
expect(PE, protocol.encode_hi, "not-an-id", "Huy")

# --- frame sai -> ProtocolError (mỗi ca một cặp socket mới) ---
for bad in (b"ABC|",                                     # loại frame lạ
            b"MSG|5|hello",                              # frame V1
            f"MSG2|{MID}|12a|".encode(),                 # độ dài không phải số
            f"MSG2|{MID}||".encode(),                    # độ dài rỗng
            f"MSG2|{MID}|+5|".encode(),                  # dấu cộng
            f"MSG2|{MID}|５|".encode(),                  # chữ số Unicode
            f"MSG2|{MID}|{state.MAX_MSG + 1}|".encode(), # vượt MAX_MSG
            f"MSG2|{MID}|2|".encode() + b"\xff\xfe",     # nội dung không phải UTF-8
            f"MSG2|{MID.upper()}|1|x".encode(),          # ID chữ hoa
            b"ACK2|123|",                                # ID sai
            b"PING2||",                                  # ID rỗng
            b"X" * (state.MAX_FIELD + 1) + b"|"):        # trường quá dài
    fails_on(bad)
fails_on(f"HELLO|{ME}|Huy|".encode(), protocol.read_hi)  # không phải HI2
fails_on(f"HI2|{ME}|a\nb|".encode(), protocol.read_hi)   # tên có xuống dòng
fails_on(f"HI2|{ME}||".encode(), protocol.read_hi)       # tên rỗng

# --- kết nối đóng giữa chừng -> ConnectionError ---
a, b = pair()
a.sendall(f"MSG2|{MID}|10|abc".encode())
a.close()
expect(ConnectionError, protocol.read_chat_frame, b)
b.close()

# --- send(): gửi vào socket đã đóng -> ConnectionError ---
a, b = pair()
b.close(); a.close()
expect(ConnectionError, protocol.send, a, protocol.encode_bye())

# --- send() có lock: 2 thread gửi cùng lúc, frame không bị chen byte ---
# Trên Windows sendall của socket thật gửi trọn 1 lần nên không tái hiện được lỗi chen byte.
# Dùng socket giả gửi từng mảnh 7 byte và nhường CPU giữa các mảnh (giống Linux gửi thiếu).
class SlowSock:
    def __init__(self):
        self.buf = bytearray()

    def sendall(self, data):
        for i in range(0, len(data), 7):
            self.buf += data[i:i + 7]
            time.sleep(0.0005)


def two_senders(lock):
    s = SlowSock()
    frames = [protocol.encode_msg(MID, "aaaa" * 20), protocol.encode_msg(MID, "bbbb" * 20)]
    threads = [threading.Thread(target=lambda f=f: [protocol.send(s, f, lock) for _ in range(5)])
               for f in frames]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return all(bytes(s.buf).count(f) == 5 for f in frames)


assert two_senders(threading.Lock()), "có lock thì mỗi frame phải liền mạch"
assert not two_senders(None), "bỏ lock mà vẫn liền mạch -> test không kiểm tra được gì"

# --- HELLO2 ---
hello = protocol.encode_hello(ME, "Huy", 5001, "online", ["chat", "file"])
assert hello == f"HELLO2|{ME}|Huy|5001|online|chat,file|".encode()
assert protocol.parse_hello(hello) == {"user_id": ME, "name": "Huy", "port": 5001,
                                       "status": "online", "caps": ["chat", "file"]}
assert protocol.parse_hello(protocol.encode_hello(ME, "Hoàng", 1, "away", ["chat"]))["name"] == "Hoàng"

for bad in (f"HELLO|Huy|5000|online".encode(),                       # gói V1
            f"HELLO2|{ME}|Huy|5001|online|chat".encode(),            # thiếu '|' cuối
            f"HELLO2|{ME}|Huy|5001|online|".encode(),                # thiếu trường caps
            f"HELLO2|{ME}|Huy|5001|online|chat|x|".encode(),         # thừa trường
            f"HELLO2|{ME}|Huy|0|online|chat|".encode(),              # port 0
            f"HELLO2|{ME}|Huy|70000|online|chat|".encode(),          # port quá lớn
            f"HELLO2|{ME}|Huy|+50|online|chat|".encode(),            # port có dấu
            f"HELLO2|{ME}|Huy|5001|busy|chat|".encode(),             # status lạ
            f"HELLO2|{ME}|Huy|5001|online||".encode(),               # caps rỗng
            f"HELLO2|{ME}|Huy|5001|online|chat,|".encode(),          # caps có token rỗng
            f"HELLO2|{ME}|Huy|5001|online|Chat|".encode(),           # caps chữ hoa
            f"HELLO2|abc|Huy|5001|online|chat|".encode(),            # ID sai
            f"HELLO2|{ME}||5001|online|chat|".encode(),              # tên rỗng
            b"HELLO2|\xff|",                                         # không phải UTF-8
            b"x" * (state.MAX_DATAGRAM + 1)):                        # quá dài
    expect(PE, protocol.parse_hello, bad)

expect(PE, protocol.encode_hello, ME, "Huy", 0, "online", ["chat"])
expect(PE, protocol.encode_hello, ME, "Huy", 5001, "busy", ["chat"])
expect(PE, protocol.encode_hello, ME, "Huy", 5001, "online", [])
expect(PE, protocol.encode_hello, ME, "a|b", 5001, "online", ["chat"])

print("test_protocol: OK")
