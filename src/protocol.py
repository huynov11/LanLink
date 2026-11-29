"""
protocol.py (Huy) - Đóng gói và đọc frame V2 (CONTRACT_V2 §2-4).

Quy tắc chung: mọi trường header là UTF-8 và kết thúc bằng '|'.
Phần nội dung (MSG2) đọc theo độ dài, nên được phép chứa '|'.

Hàm encode_* chỉ tạo bytes, không gửi. Gửi bằng send() - chỗ duy nhất ghi socket chat,
để 2 thread (gửi tin và trả ACK) không ghi chen byte vào nhau.
"""
import re

import state

# UUID4 dạng chuẩn: chữ thường, có gạch, ký tự đầu nhóm 3 là '4', đầu nhóm 4 là 8/9/a/b
_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
_CAP = re.compile(r"[a-z]+")

tap = None   # inspector (M5) gán hàm vào đây để quan sát frame; None = không quan sát


class ProtocolError(Exception):
    pass


# =====================================================================
#  Kiểm tra giá trị
# =====================================================================
def valid_id(s) -> bool:
    return isinstance(s, str) and _ID.fullmatch(s) is not None


def valid_name(s) -> bool:
    """1..MAX_NAME ký tự, không có '|', không có ký tự điều khiển (CR, LF, tab, ...)."""
    return (isinstance(s, str) and 1 <= len(s) <= state.MAX_NAME
            and "|" not in s and s.isprintable())


def _check_id(s):
    if not valid_id(s):
        raise ProtocolError(f"ID không hợp lệ: {s!r}")
    return s


def _check_name(s):
    if not valid_name(s):
        raise ProtocolError(f"Tên không hợp lệ: {s!r}")
    return s


def _to_int(s, lo, hi, what):
    if not (s.isascii() and s.isdecimal()):
        raise ProtocolError(f"{what} không phải số: {s!r}")
    n = int(s)
    if not lo <= n <= hi:
        raise ProtocolError(f"{what} ngoài khoảng {lo}..{hi}: {n}")
    return n


# =====================================================================
#  Đọc từ socket TCP (giữ từ V1)
# =====================================================================
def recv_exact(sock, n: int) -> bytes:
    if n < 0:
        raise ProtocolError("Số byte cần đọc không hợp lệ")

    data = bytearray()
    while len(data) < n:
        try:
            part = sock.recv(n - len(data))
        except OSError as exc:
            raise ConnectionError("Không đọc được dữ liệu") from exc

        if not part:
            raise ConnectionError("Kết nối đóng khi chưa nhận đủ dữ liệu")

        data.extend(part)

    return bytes(data)


def read_until_bar(sock) -> str:
    raw = bytearray()

    while True:
        byte = recv_exact(sock, 1)

        if byte == b"|":
            try:
                return raw.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ProtocolError("Header không phải UTF-8 hợp lệ") from exc

        if len(raw) >= state.MAX_FIELD:
            raise ProtocolError("Trường header quá dài")

        raw.extend(byte)


def read_size(sock, limit: int) -> int:
    return _to_int(read_until_bar(sock), 0, limit, "Độ dài")


def read_id(sock) -> str:
    return _check_id(read_until_bar(sock))


def read_name(sock) -> str:
    return _check_name(read_until_bar(sock))


# =====================================================================
#  Kết nối chat
# =====================================================================
def encode_hi(uid: str, name: str) -> bytes:
    return f"HI2|{_check_id(uid)}|{_check_name(name)}|".encode("utf-8")


def read_hi(sock) -> tuple:
    """Đọc trọn frame HI2 (bên mở kết nối đọc câu trả lời của bên kia). Trả về (uid, name)."""
    kind = read_until_bar(sock)
    if kind != "HI2":
        raise ProtocolError(f"Chờ HI2 nhưng nhận {kind!r}")
    return read_id(sock), read_name(sock)


def encode_msg(mid: str, text: str) -> bytes:
    body = text.encode("utf-8")
    if len(body) > state.MAX_MSG:
        raise ProtocolError("Tin nhắn quá dài")
    return f"MSG2|{_check_id(mid)}|{len(body)}|".encode("ascii") + body


def encode_ack(mid: str) -> bytes:
    return f"ACK2|{_check_id(mid)}|".encode("ascii")


def encode_ping(pid: str) -> bytes:
    return f"PING2|{_check_id(pid)}|".encode("ascii")


def encode_pong(pid: str) -> bytes:
    return f"PONG2|{_check_id(pid)}|".encode("ascii")


def encode_bye() -> bytes:
    return b"BYE2|"


def send(sock, frame: bytes, lock=None) -> None:
    """Gửi trọn 1 frame. Có lock thì giữ lock trong lúc gửi để frame không bị chen."""
    try:
        if lock is None:
            sock.sendall(frame)
        else:
            with lock:
                sock.sendall(frame)
    except OSError as exc:
        raise ConnectionError("Không gửi được dữ liệu") from exc


def read_chat_frame(sock) -> tuple:
    """Đọc 1 frame sau HI2. Trả về:
    ("MSG2", mid, text) | ("ACK2", mid) | ("PING2", pid) | ("PONG2", pid) | ("BYE2",)"""
    kind = read_until_bar(sock)

    if kind == "MSG2":
        mid = read_id(sock)
        body = recv_exact(sock, read_size(sock, state.MAX_MSG))
        try:
            return ("MSG2", mid, body.decode("utf-8"))
        except UnicodeDecodeError as exc:
            raise ProtocolError("Tin nhắn không phải UTF-8 hợp lệ") from exc

    if kind in ("ACK2", "PING2", "PONG2"):
        return (kind, read_id(sock))

    if kind == "BYE2":
        return ("BYE2",)

    raise ProtocolError(f"Loại frame không hợp lệ: {kind!r}")


# =====================================================================
#  UDP discovery
# =====================================================================
def encode_hello(uid: str, name: str, port: int, status: str, caps) -> bytes:
    if not 1 <= port <= 65535 or status not in state.STATUSES:
        raise ProtocolError("Port hoặc status không hợp lệ")
    if not caps or not all(_CAP.fullmatch(c) for c in caps):
        raise ProtocolError("caps không hợp lệ")
    data = f"HELLO2|{_check_id(uid)}|{_check_name(name)}|{port}|{status}|{','.join(caps)}|".encode("utf-8")
    if len(data) > state.MAX_DATAGRAM:
        raise ProtocolError("Gói HELLO2 quá dài")
    return data


def parse_hello(data: bytes) -> dict:
    """Tách 1 datagram HELLO2. Sai bất kỳ điểm nào -> ProtocolError (discovery bỏ qua im lặng)."""
    if len(data) > state.MAX_DATAGRAM:
        raise ProtocolError("Gói quá dài")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ProtocolError("Gói không phải UTF-8") from exc
    if not text.endswith("|"):
        raise ProtocolError("Gói phải kết thúc bằng '|'")

    parts = text[:-1].split("|")
    if len(parts) != 6 or parts[0] != "HELLO2":
        raise ProtocolError("Không phải gói HELLO2")
    _, uid, name, port, status, caps = parts

    if status not in state.STATUSES:
        raise ProtocolError(f"Status không hợp lệ: {status!r}")
    cap_list = caps.split(",")
    if not all(_CAP.fullmatch(c) for c in cap_list):
        raise ProtocolError(f"caps không hợp lệ: {caps!r}")
    return {"user_id": _check_id(uid), "name": _check_name(name),
            "port": _to_int(port, 1, 65535, "Port"), "status": status, "caps": cap_list}
