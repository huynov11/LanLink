import state

class ProtocolError(Exception):
    pass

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
    field = read_until_bar(sock)

    if not field.isascii() or not field.isdecimal():
        raise ProtocolError("Độ dài không hợp lệ")

    size = int(field)
    if size > limit:
        raise ProtocolError("Độ dài vượt giới hạn")

    return size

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

def send_hi(sock, name: str) -> None:
    if not 1 <= len(name) <= 32 or "|" in name or "\n" in name or "\r" in name:
        raise ProtocolError("Tên người dùng không hợp lệ")

    try:
        sock.sendall(f"HI|{name}|".encode("utf-8"))
    except OSError as exc:
        raise ConnectionError("Không gửi được HI") from exc

def send_msg(sock, text: str) -> None:
    body = text.encode("utf-8")
    if len(body) > state.MAX_MSG:
        raise ProtocolError("Tin nhắn quá dài")

    header = f"MSG|{len(body)}|".encode("ascii")
    try:
        sock.sendall(header + body)
    except OSError as exc:
        raise ConnectionError("Không gửi được tin nhắn") from exc

def send_bye(sock) -> None:
    try:
        sock.sendall(b"BYE|")
    except OSError as exc:
        raise ConnectionError("Không gửi được BYE") from exc

def read_chat_frame(sock) -> tuple:
    kind = read_until_bar(sock)

    if kind == "BYE":
        return ("BYE", None)

    if kind == "MSG":
        length = read_size(sock, state.MAX_MSG)
        body = recv_exact(sock, length)
        try:
            text = body.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ProtocolError("Tin nhắn không phải UTF-8 hợp lệ") from exc
        return ("MSG", text)

    raise ProtocolError(f"Loại frame không hợp lệ: {kind}")