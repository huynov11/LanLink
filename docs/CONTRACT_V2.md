# CONTRACT V2 – LANLink 2.0 (bản thử nghiệm của Huy)

Tài liệu này chốt những chỗ các module chạm vào nhau ở bản 2.0: cấu trúc file, protocol V2, dữ liệu dùng chung, sự kiện gửi lên GUI, thread và lỗi.
Phạm vi tính năng và lý do thiết kế xem `LANLink_2.0_SCOPE.md`; tài liệu này là **luật để code theo**, ngắn hơn và cụ thể hơn.

- Làm trên nhánh `v2` → repo `huynov11/LanLink`. Bản CLI 1.0 giữ ở tag `v1.0-cli` (repo `socket-MMT`), **không** tương thích với V2.
- Trạng thái mỗi mục: **Chốt** = code theo đúng như ghi; **Mở** = chốt khi tới milestone đó, sửa tài liệu này trước rồi mới code.

---

## 0. Cấu trúc dự án — Chốt

Giữ `src/` **phẳng** như V1 (không package, không `__init__.py`): ít đổi import, test cũ chạy cùng một kiểu `python src/test_x.py`.

```
LanLink/
├── README.md · requirements.txt · .gitignore
├── src/
│   ├── state.py          hằng số + dữ liệu runtime dùng chung + state.lock
│   ├── events.py         phát/nhận sự kiện (thay ui.out của V1)
│   ├── protocol.py       đóng gói / đọc frame V2, kiểm tra dữ liệu
│   ├── discovery.py      UDP HELLO2, danh sách peer, timeout
│   ├── chat.py           acceptor, worker, kết nối chat, ACK, PING/PONG
│   ├── filetransfer.py   kết nối file, accept/reject, tiến độ, hủy
│   ├── storage.py        SQLite: hồ sơ, lịch sử tin, metadata file        (M3)
│   ├── auth.py           đăng ký / đăng nhập cục bộ                         (M6, Mở)
│   ├── monitor.py        RTT, thông lượng                                   (M5)
│   ├── inspector.py      log frame TX/RX                                    (M5)
│   ├── voice.py          gọi thoại                                          (M7, Mở)
│   ├── gui_app.py        file chạy chính: đọc tham số, khởi động, Qt loop
│   ├── gui_*.py          các màn hình (gui_main.py, gui_transfer.py, ...)
│   └── test_*.py
├── data/                 dữ liệu runtime mỗi instance (SQLite, avatar) — gitignore
├── downloads/            file nhận — gitignore
└── docs/  CONTRACT.md (V1) · CONTRACT_V2.md · LANLink_2.0_SCOPE.md · assets/
```
`lanchat.py` và `ui.py` của V1 **bị bỏ** trên nhánh `v2` (CLI nằm ở tag `v1.0-cli`).

**Chạy** (từ gốc repo):
```
python src/gui_app.py --data data/huy --name Huy [--port 5000] [--broadcast 127.255.255.255]
```
- `--data`: thư mục dữ liệu riêng của instance. Lần đầu chạy sẽ tạo `user_id` và lưu lại; lần sau đọc lại nên **ID không đổi**. Test 2 instance trên 1 máy: mỗi instance một `--data` và một `--port`.
- `--name`: tên hiển thị, chỉ cần lần đầu (đổi sau trong Settings). Khi có `auth.py` (M6) thì thay bằng màn hình đăng nhập.

**Ai import ai**
```
gui_*.py ──► chat, filetransfer, discovery, storage, monitor, inspector, events, state
chat.py  ──► filetransfer (giao kết nối FILE2), protocol, storage, events, state
filetransfer.py, discovery.py, monitor.py ──► protocol, events, state
storage.py, protocol.py ──► state (chỉ lấy hằng số)        inspector.py ──► protocol, events
events.py, state.py ──► (không import file nào của dự án)
```
`filetransfer` **không** import `chat` (người nhận được truyền vào hàm) → hết import vòng tròn của V1.

**Quy tắc**
1. Import module rồi gọi qua tên module (`import chat` → `chat.send_text(...)`), không `from chat import ...`.
2. Hằng số chỉ khai báo trong `state.py`.
3. Import một file không mở socket, không chạy thread, không mở DB.
4. Module mạng **không** biết đến Qt và **không** `print`: mọi thông báo đi qua `events.emit(...)`.
5. GUI **không** gọi hàm mạng/DB chậm trên thread GUI: đưa vào `gui_app.run_bg(fn, *args)` (1 thread lệnh, chạy tuần tự).

---

## 1. Môi trường & hằng số — Chốt

- Python 3.11 (máy dev). Thư viện ngoài: `PySide6` (ghi version cụ thể vào `requirements.txt` khi cài thử được). `sounddevice` chỉ thêm ở M7.
- Thư viện chuẩn: `socket`, `threading`, `queue`, `sqlite3`, `uuid`, `hashlib`, `secrets`, `time`, `os`, `argparse`.

| Hằng số | Giá trị | Ghi chú |
|---|---|---|
| `UDP_PORT` | 9999 | discovery (đề bài) |
| `BROADCAST_INTERVAL` | 3 s | đề bài |
| `PEER_TIMEOUT` | 10 s | đề bài, so bằng `time.monotonic()` |
| `DEFAULT_TCP_PORT` | 5000 | |
| `CONNECT_TIMEOUT` | 3 s | |
| `HEADER_TIMEOUT` | 10 s | kết nối mới phải gửi xong frame đầu trong thời gian này |
| `MAX_FIELD` | 255 byte | một trường header |
| `MAX_MSG` | 65536 byte | nội dung một tin |
| `MAX_DATAGRAM` | 1200 byte | gói UDP tối đa |
| `CHUNK` | 65536 byte | khối gửi file |
| `MAX_FILE_SIZE` | 2 GiB | file lớn hơn → `FILE_REJECT2 ... too_large` |
| `ACCEPT_TIMEOUT` | 30 s | chờ người nhận bấm Nhận/Từ chối |
| `PROBE_INTERVAL` / `PROBE_TIMEOUT` | 1 s / 3 s | monitor |
| `DOWNLOAD_DIR` | `downloads/` | đề bài |

**Định danh**
- `user_id`: UUID4 dạng chuẩn chữ thường có gạch, 36 ký tự (`str(uuid.uuid4())`). **Mọi dict và bảng đều lấy khóa theo `user_id`**, không theo tên, không theo IP.
- Tên hiển thị: 1–32 ký tự, không chứa `|`, CR, LF hay ký tự điều khiển. **Được trùng** giữa các máy; GUI hiện thêm 4 ký tự đầu của ID khi trùng.
- Trạng thái: `online` | `away`.
- ID khác (`message_id`, `transfer_id`, `probe_id`): cùng dạng UUID4.

---

## 2. Quy tắc chung của frame V2 — Chốt

- Mọi trường header là UTF-8, **kết thúc bằng `|`** (kể cả trường cuối, kể cả gói UDP).
- Trường không được rỗng (trừ khi ghi rõ), không dài quá `MAX_FIELD` byte, không chứa CR/LF.
- Trường số: chỉ chữ số ASCII (`isascii() and isdecimal()`), nằm trong giới hạn ghi ở từng frame.
- Trường ID: đúng dạng UUID4 chuẩn ở mục 1.
- Phần nội dung (`MSG2`, byte file) đọc **theo độ dài**, không tìm `|` → nội dung được chứa `|`.
- Tên loại frame có hậu tố `2`: peer V1 gặp `HI2`/`HELLO2` sẽ thấy loại lạ và đóng kết nối, không đọc nhầm.
- Sai bất kỳ điều nào → `protocol.ProtocolError` → đóng **đúng** kết nối đó, phát `service_error`. Không crash.

---

## 3. UDP discovery — Chốt

```
HELLO2|<user_id>|<display_name>|<tcp_port>|<status>|<caps>|
ví dụ: HELLO2|3f2b...-...|Huy|5001|online|chat,file|
```
- `caps`: các token ASCII nối bằng `,` trong số `chat,file,monitor,voice` (chỉ khai cái đã làm được).
- Gửi mỗi 3 s và **ngay khi** đổi status/tên. Socket: `SO_REUSEADDR` + `SO_BROADCAST`, bind `""`.
- Nhận: gói sai hoặc dài quá `MAX_DATAGRAM` → bỏ qua im lặng. IP lấy từ `recvfrom`, không tin IP trong gói.
- `user_id` của chính mình → bỏ qua. (Cùng ID mà khác port → phát `service_error` "trùng ID", không gộp.)
- Peer mới → `peer_online`; đổi tên/status/endpoint → `peer_updated`; quá `PEER_TIMEOUT` → xóa khỏi `state.peers` + `peer_offline`.
- Chỉ quảng bá **sau khi** TCP listener đã bind thành công.

---

## 4. TCP — Chốt (trừ mục 4.4)

Frame đầu tiên của kết nối quyết định loại: `HI2` = chat, `FILE2` = file, khác → đóng.
Worker đặt `HEADER_TIMEOUT` khi đọc frame đầu; acceptor không đọc gì, chỉ giao socket cho worker.

### 4.1 Kết nối chat (mỗi cặp peer một kết nối, hai chiều)
```
A → B   HI2|<A_user_id>|<A_display_name>|          bên mở gửi trước
B → A   HI2|<B_user_id>|<B_display_name>|          bên nhận trả lời ngay
        ── từ đây hai chiều, bất kỳ lúc nào ──
MSG2|<message_id>|<length>|<length byte UTF-8>     length ≤ MAX_MSG
ACK2|<message_id>|                                 bên nhận trả SAU KHI đã lưu tin
PING2|<probe_id>|                                  monitor
PONG2|<probe_id>|                                  trả ngay khi nhận PING2
BYE2|                                              /leave hoặc thoát
```
- A kiểm tra `B_user_id` trả về đúng ID mong đợi (lấy từ discovery); sai → đóng, báo lỗi.
- B kiểm tra `A_user_id` không phải ID của mình.
- **Kết nối trùng:** giữ kết nối do bên có `user_id` nhỏ hơn (so chuỗi) **mở**; cùng một bên mở lại thì kết nối mới thay kết nối cũ. Dọn theo đúng đối tượng socket (`is`), như `_register`/`_drop` ở V1.
- **Ghi socket:** mỗi kết nối có `send_lock` riêng; mọi frame (MSG2, ACK2, PING2, PONG2, BYE2) gửi bằng **một** `sendall` trong `send_lock`. Không giữ `state.lock` khi gửi.
- **Trạng thái tin gửi:** `pending` (đã tạo, chưa gửi) → `sent` (sendall xong) → `delivered` (nhận ACK2). Lỗi gửi → `failed`. Không bao giờ tự đánh `delivered` khi chưa có ACK2.
- **Tin nhận:** nếu `message_id` đã có → không lưu lại, vẫn trả ACK2 (bên kia gửi lại do mất ACK).

### 4.2 Kết nối file (mỗi file một kết nối riêng)
```
S → R   FILE2|<sender_id>|<transfer_id>|<filename>|<size>|
R → S   FILE_ACCEPT2|<transfer_id>|
   hoặc FILE_REJECT2|<transfer_id>|<reason>|      → S đóng kết nối
S → R   <size> byte thô
R → S   FILE_RESULT2|<transfer_id>|<ok|error>|<reason>|
```
- R chỉ nhận file từ `sender_id` đang có trong `state.peers` và đúng IP của peer đó.
- `size` ≤ `MAX_FILE_SIZE`. `filename` qua `os.path.basename`; từ chối nếu rỗng, `.`, `..`, chứa `/ \ :`, tên thiết bị Windows (`CON`, `PRN`, `AUX`, `NUL`, `COM1–9`, `LPT1–9`), hoặc kết thúc bằng dấu chấm/khoảng trắng.
- R hỏi người dùng (sự kiện `file_offer`), quá `ACCEPT_TIMEOUT` → `FILE_REJECT2|...|timeout|`.
- R ghi `downloads/recv-<transfer_id>.part`, nhận đủ mới đổi tên; trùng tên → `tên (1).ext`. Lỗi/hủy → xóa `.part`.
- S chỉ báo **completed** khi nhận `FILE_RESULT2 ok`; mất kết nối trước đó → `unconfirmed`.
- **Hủy:** bên nào hủy thì `shutdown` + `close` socket; bên kia thấy đứt kết nối → `failed`/`cancelled`.
- `reason`: một trong `ok, rejected, timeout, too_large, invalid, io_error, cancelled`.

### 4.3 Giá trị kiểm tra — tóm tắt
| Trường | Giới hạn |
|---|---|
| `length` (MSG2) | 0 … `MAX_MSG` |
| `size` (FILE2) | 0 … `MAX_FILE_SIZE` |
| `tcp_port` | 1 … 65535 |
| loại frame trên kết nối chat | chỉ `MSG2, ACK2, PING2, PONG2, BYE2` (+ `CALL_*` từ M7) |

### 4.4 Gọi thoại — Mở (M7)
Dành sẵn tên frame trên kết nối chat: `CALL_OFFER2, CALL_ACCEPT2, CALL_REJECT2, CALL_BUSY2, CALL_CANCEL2, CALL_END2`; âm thanh đi UDP unicast cổng động, không dùng 9999. Chi tiết theo `LANLink_2.0_SCOPE.md` §7.3, chốt khi tới M7. Trước M7, nhận `CALL_*` → coi như frame lạ.

---

## 5. Dữ liệu runtime – `state.py` — Chốt

Một lock: `state.lock`. Mọi đọc/ghi các biến dưới đây nằm trong `with state.lock:`; **không** gửi/nhận socket, truy vấn DB hay `events.emit` khi đang giữ lock (copy ra rồi thả lock).

| Biến | Kiểu | Module ghi |
|---|---|---|
| `me` | `{"user_id", "name", "port", "status"}` | gui_app (khởi động), discovery (status) |
| `peers` | `user_id → {"name", "ip", "port", "status", "caps", "last_seen"(monotonic)}` | discovery |
| `chats` | `user_id → Conn` (đối tượng có `sock`, `send_lock`, `opener_id`) | chat |
| `current` | `user_id` hoặc `None`: cuộc trò chuyện đang mở trên GUI | chat |
| `unread` | `user_id → int` | chat |
| `transfers` | `transfer_id → {"peer_id", "name", "size", "done", "dir", "status", "sock"}` | filetransfer |

Lịch sử tin **không** nằm trong `state`: trước M3 giữ trong `chat` (RAM), từ M3 nằm trong SQLite (`storage`). Một tin luôn có dạng:
```
{"id", "peer_id", "dir": "in"|"out", "text", "ts"(epoch UTC, float), "status"}
```

---

## 6. Sự kiện – `events.py` — Chốt

Thay `ui.out` của V1. Module mạng gọi `events.emit(kind, **data)`; GUI đăng ký `events.subscribe(fn)` và tự chuyển sang thread GUI (Qt signal, queued). `emit` an toàn đa thread, không chặn, không ném lỗi ra ngoài.

| `kind` | `data` | Ai phát |
|---|---|---|
| `peer_online` / `peer_updated` / `peer_offline` | `peer_id`, `peer` (bản copy) | discovery |
| `connection_changed` | `peer_id`, `state` (`connecting/connected/closed/failed`), `reason` | chat |
| `message_received` | `msg` (dict mục 5) | chat |
| `message_status` | `msg_id`, `peer_id`, `status` | chat |
| `unread_changed` | `peer_id`, `count` | chat |
| `file_offer` | `transfer_id`, `peer_id`, `name`, `size` | filetransfer |
| `transfer_updated` | `transfer_id`, `done`, `size`, `status`, `speed` (B/s) | filetransfer (tối đa ~5 lần/s mỗi transfer) |
| `monitor_sample` | `peer_id`, `rtt_ms`, `tx_bps`, `rx_bps`, `t` | monitor |
| `protocol_event` | `t`, `transport`, `dir` (`TX/RX`), `peer`, `type`, `header_len`, `payload_len`, `preview` | inspector |
| `service_error` | `where`, `message` | mọi module |

Inspector **không** làm protocol import nó: `protocol.py` có biến `tap = None`; nếu khác `None` thì `protocol.send(...)` và các hàm `read_*`/`parse_hello` gọi `tap(...)` cho mỗi frame. `inspector.start()` gán `protocol.tap` (M5).

---

## 7. Chữ ký hàm — Chốt cho M1–M2, các mốc sau bổ sung khi tới

### `protocol.py`
| Hàm | Mô tả |
|---|---|
| `ProtocolError` | dữ liệu sai định dạng |
| `recv_exact`, `read_until_bar`, `read_size` | giữ từ V1 |
| `valid_id(s)`, `valid_name(s)` → `bool` | kiểm tra ID / tên hiển thị (discovery, gui dùng lại) |
| `read_id(sock)`, `read_name(sock)` | đọc + kiểm tra trường ID / tên |
| `read_hi(sock) -> (uid, name)` | đọc cả frame `HI2` (bên mở đọc câu trả lời) |
| `encode_hi(uid, name)`, `encode_msg(mid, text)`, `encode_ack(mid)`, `encode_ping(pid)`, `encode_pong(pid)`, `encode_bye()` → `bytes` | đóng gói, **không** gửi |
| `send(sock, frame, lock=None)` | `sendall` một frame (trong `lock` nếu có); lỗi → `ConnectionError`. Chỗ duy nhất ghi socket chat |
| `read_chat_frame(sock)` → `("MSG2", mid, text)` \| `("ACK2", mid)` \| `("PING2", pid)` \| `("PONG2", pid)` \| `("BYE2",)` | sau frame `HI2` |
| `encode_hello(...)` / `parse_hello(data: bytes) -> dict` | UDP |
| `encode_file(...)`, `read_file_header(sock)`, `encode_file_reply(...)`, `read_file_reply(sock)` | M4 |

### `chat.py`
`start_server(port)`, `open_chat(peer_id)`, `send_text(peer_id, text) -> msg_id`, `leave(peer_id)`, `close_all()`, `set_current(peer_id | None)`, `history(peer_id) -> list[msg]` (trước M3).

### `discovery.py`
`start_discovery(broadcast)`, `list_peers() -> list[dict]`, `get_peer(peer_id) -> dict | None`, `set_status(status)`, `set_name(name)`.

### `filetransfer.py` (M4)
`send_file(peer_id, path) -> transfer_id`, `answer_offer(transfer_id, accept: bool)`, `cancel(transfer_id)`, `handle_incoming_file(sock, addr)` (chat gọi sau khi đọc `FILE2`).

### `gui_app.py`
`run_bg(fn, *args)`: chạy trên thread lệnh; lỗi → `service_error`.

---

## 8. Thread — Chốt

| Thread | Chờ gì | Ghi chú |
|---|---|---|
| GUI (main) | sự kiện Qt | không I/O mạng/DB |
| Lệnh (`run_bg`) | hàng đợi lệnh | connect, gửi tin, mở file… chạy tuần tự |
| UDP broadcaster / listener / quét timeout | hẹn giờ / gói UDP / hẹn giờ | discovery |
| TCP acceptor | `accept()` | giao ngay cho worker |
| Worker → receiver | socket | 1 thread mỗi kết nối; chat: đọc frame, trả ACK2/PONG2 |
| File sender / receiver | file + socket | 1 thread mỗi transfer |
| Monitor | hẹn giờ 1 s | M5 |

Thoát: dừng broadcaster → gửi `BYE2` (có hạn giờ) → `shutdown` + `close` mọi socket → đóng DB. Không `join()` trên thread GUI.

---

## 9. Thứ tự làm (bản thử của Huy)

| Mốc | Nội dung | Xong khi |
|---|---|---|
| M1 | `protocol.py` V2 + `test_protocol.py` | test encode/decode, chia nhỏ, frame sai đều OK |
| M2 | **Lát cắt mỏng**: `state`, `events`, `discovery` (HELLO2), `chat` (HI2/MSG2/ACK2/BYE2), `gui_app` + `gui_main` tối thiểu | 2 cửa sổ trên 1 máy thấy nhau, chat 2 chiều, tin hiện "Đã nhận" |
| M3 | `storage.py`: hồ sơ, lịch sử, unread | tắt mở lại vẫn còn lịch sử |
| M4 | File V2 + màn hình truyền file | gửi file kèm hỏi nhận, tiến độ, hủy, SHA-256 khớp |
| M5 | Monitor + Inspector | RTT/thông lượng thật, log frame lọc được |
| M6 | Auth, theme, settings (**Mở**) | |
| M7 | Voice (**Mở**) | |

Đăng nhập (M6) đặt **sau** lát cắt vì không cần để kiểm tra tính khả thi của mạng + GUI; `--data` đã cho mỗi instance một ID cố định.

---

## 10. Không làm

Server trung tâm, Internet/NAT, chat nhóm, video, gửi tiếp file bị đứt, mã hóa, hàng đợi tin khi peer offline, tương thích ngược với V1, CLI trên nhánh `v2`.
