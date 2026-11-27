"""
test_discovery.py (A) - Kiểm thử phần discovery.  Chạy từ gốc repo:
    python src/test_discovery.py

Phần 1 test từng hàm, không cần mạng.
Phần 2 chạy thật discovery trên loopback (127.255.255.255) và gửi gói HELLO vào cổng 9999.
"""
import socket
import time

import discovery
import state
import ui

printed = []
ui.out = lambda text: printed.append(text)      # bắt mọi thông báo thay vì in ra màn hình

passed = 0


def check(cond, what):
    global passed
    if not cond:
        raise AssertionError(what)
    passed += 1


def reset(name="Me", port=5000):
    with state.lock:
        state.me.update(name=name, port=port, status="online")
        state.peers.clear()
        state.last_list = []
    discovery._seen_ips.clear()
    discovery._warned_dupes.clear()
    printed.clear()


# ---------------------------------------------------------------- 1. kiểm tra gói HELLO
check(discovery._parse_hello(b"HELLO|Quan|5000|online") == ("Quan", 5000, "online"), "gói hợp lệ")
check(discovery._parse_hello("HELLO|Bé Na|5001|away".encode()) == ("Bé Na", 5001, "away"), "tên tiếng Việt")
for junk in [b"\xff\xfe", b"HELLO|x", b"HELLO|a|5000|online|extra", b"HI|a|5000|online",
             b"HELLO||5000|online", b"HELLO|" + b"a" * 33 + b"|5000|online",
             b"HELLO|a|0|online", b"HELLO|a|65536|online", b"HELLO|a|-1|online", b"HELLO|a|50a0|online",
             "HELLO|a|５０００|online".encode(), b"HELLO|a|5000|busy", b"HELLO|a|5000|"]:
    check(discovery._parse_hello(junk) is None, f"gói rác phải bị bỏ: {junk!r}")
check(discovery.valid_name("Quan") and not discovery.valid_name("a|b") and not discovery.valid_name("a\nb")
      and not discovery.valid_name("") and not discovery.valid_name("x" * 33), "valid_name")

# ---------------------------------------------------------------- 2. nhận gói, trùng tên, đổi trạng thái
reset(name="Me", port=5000)
discovery._handle_packet(b"HELLO|Me|5000|online", "10.0.0.1")
check("Me" not in state.peers and printed == [], "bỏ qua gói của chính mình")
discovery._handle_packet(b"HELLO|Me|6000|online", "10.0.0.2")
discovery._handle_packet(b"HELLO|Me|6000|online", "10.0.0.2")
check(printed == ["[!] Tên Me bị trùng"], "trùng tên khác port chỉ cảnh báo 1 lần")
check("Me" not in state.peers, "người trùng tên không được thêm vào peers")

printed.clear()
discovery._handle_packet(b"HELLO|Minh|5002|online", "10.0.0.5")
check(printed == ["[*] Minh is online"], "báo người mới online")
discovery._handle_packet(b"HELLO|Minh|5002|away", "10.0.0.5")
check(printed[-1] == "[*] Minh is now away" and state.peers["Minh"]["status"] == "away", "đổi trạng thái")

# ---------------------------------------------------------------- 3. list_peers / get_peer
reset()
now = time.time()
with state.lock:
    for n, ip in [("minh", "10.0.0.5"), ("Huy", "10.0.0.6"), ("An", "10.0.0.7")]:
        state.peers[n] = {"ip": ip, "port": 5000, "status": "online", "last_seen": now}
lst = discovery.list_peers()
check([p["name"] for p in lst] == ["An", "Huy", "minh"] and state.last_list == ["An", "Huy", "minh"],
      "list_peers sắp theo tên, cập nhật last_list")
check(discovery.get_peer("2")["name"] == "Huy", "get_peer theo số thứ tự")
check(discovery.get_peer("MINH")["name"] == "minh", "get_peer theo tên không phân biệt hoa thường")
check(discovery.get_peer("9") is None and discovery.get_peer("Zzz") is None, "không tìm thấy -> None")
p = discovery.get_peer("An")
p["ip"] = "1.2.3.4"
check(state.peers["An"]["ip"] == "10.0.0.7", "get_peer trả về bản copy")
check(set(p) == {"name", "ip", "port", "status"}, "get_peer đúng các trường CONTRACT")

# ---------------------------------------------------------------- 4. timeout 10 giây
printed.clear()
with state.lock:
    state.peers["Huy"]["last_seen"] = now - state.PEER_TIMEOUT - 1
discovery._remove_expired(now)
check("Huy" not in state.peers and printed == ["[*] Huy went offline"], "quá 10 giây -> offline")
discovery._remove_expired(now)
check(printed == ["[*] Huy went offline"], "không báo offline 2 lần")

# ---------------------------------------------------------------- 5. chọn IP khi 1 người phát từ nhiều card mạng
discovery._seen_ips["X"] = {"26.1.1.1": now, "192.168.1.9": now}
check(discovery._choose_ip("X", "26.1.1.1", now, ["192.168.1.4"]) == "192.168.1.9", "ưu tiên IP cùng LAN")
check(discovery._choose_ip("X", "192.168.1.9", now, ["192.168.1.4"]) == "192.168.1.9", "giữ IP ổn định")

# ---------------------------------------------------------------- 6. set_status
try:
    discovery.set_status("busy")
    check(False, "status sai phải báo lỗi")
except ValueError:
    passed += 1
print(f"Phần 1 (không cần mạng): {passed} kiểm tra đạt")

# ---------------------------------------------------------------- 7. chạy thật trên loopback
reset(name="Tester", port=5555)
discovery.start_discovery("127.255.255.255")
time.sleep(0.5)
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
for pkt in [b"rac rac", b"HELLO|Ghost|7000|online"]:
    s.sendto(pkt, ("127.255.255.255", state.UDP_PORT))
time.sleep(1)
check(discovery.get_peer("Ghost") is not None, "listener thật nhận được HELLO")
check("[*] Ghost is online" in printed, "báo online qua ui.out")
discovery.set_status("away")
check(state.me["status"] == "away", "set_status đổi trạng thái của mình")
print(f"Phần 2 (loopback thật): đạt. Tổng {passed} kiểm tra đều OK.")
