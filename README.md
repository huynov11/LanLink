# LANLink 2.0

Chat, gửi file và gọi thoại P2P trong mạng LAN, không cần Internet hay server trung tâm.
Python + socket TCP/UDP tự thiết kế protocol (V2), GUI PySide6.

> Bản CLI 1.0 của đồ án nằm ở tag `v1.0-cli` (repo `huynov11/socket-MMT`).

## Cài và chạy

```
pip install -r requirements.txt
python src/gui_app.py --data data/huy
```

Lần đầu mở sẽ vào màn hình **Đăng ký** (tài khoản chỉ lưu trên máy này). Sau đó các máy cùng LAN tự thấy nhau.

| Tham số | Ý nghĩa |
|---|---|
| `--data THƯ_MỤC` | dữ liệu của instance: DB, file nhận (`downloads/`), avatar. Mỗi cửa sổ 1 thư mục |
| `--port N` | cổng TCP; bỏ trống = cổng trống đầu tiên từ 5000 |
| `--broadcast IP` | địa chỉ broadcast; `127.255.255.255` khi thử nhiều cửa sổ trên 1 máy không có mạng |

**Thử trên 1 máy:** mở 2 terminal

```
python src/gui_app.py --data data/a --broadcast 127.255.255.255
python src/gui_app.py --data data/b --broadcast 127.255.255.255
```

File nhận được nằm ở `data/<tên>/downloads/` (đổi được trong Cài đặt).
Không có micro/loa thì app vẫn chạy, chỉ tắt nút gọi thoại.

## Tính năng

- Tìm peer bằng UDP broadcast (cổng 9999), trạng thái online / vắng mặt.
- Chat TCP có xác nhận "Đã nhận" (ACK sau khi bên kia lưu), gửi lại tin lỗi, lịch sử SQLite, số tin chưa đọc, tìm kiếm.
- Gửi file: hỏi người nhận, tiến độ / tốc độ / ETA, hủy, trùng tên tự đổi `tên (1).ext`, xem trước ảnh, kéo thả.
- Network Monitor: RTT (PING2/PONG2), biến động RTT, % probe timeout, thông lượng — đo ở tầng ứng dụng.
- Protocol Inspector: xem từng frame TX/RX, header/payload/hex; nội dung tin ẩn mặc định.
- Gọi thoại 1-1: báo hiệu trên TCP, âm thanh PCM 16 kHz qua UDP, bộ đệm jitter, tắt micro.
- Tài khoản cục bộ (scrypt), dark/light, thông báo, âm thanh, system tray, avatar, đổi thư mục nhận.

## Test

Chạy từ gốc repo, mỗi file in `...: OK` khi qua:

```
python src/test_protocol.py      python src/test_storage.py     python src/test_chat.py
python src/test_discovery.py     python src/test_filetransfer.py
python src/test_monitor.py       python src/test_voice.py
python src/test_gui.py           # GUI thật ở chế độ offscreen, thêm --shots THƯ_MỤC để lưu ảnh từng trang
python src/test_e2e.py           # 2 instance thật ở 2 tiến trình nói chuyện qua mạng
```

## Tài liệu

- [docs/CONTRACT_V2.md](docs/CONTRACT_V2.md) — protocol V2, module, sự kiện, thread (luật để code theo)
- [docs/LANLink_2.0_SCOPE.md](docs/LANLink_2.0_SCOPE.md) — phạm vi và thiết kế 2.0, mockup trong `docs/assets/`
- [docs/CONTRACT.md](docs/CONTRACT.md) — protocol V1 (bản CLI)
