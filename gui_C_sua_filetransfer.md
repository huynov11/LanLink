# Gửi C: sửa `filetransfer.py` trước khi mở PR `c-dev` → `main`

Chào bạn, mình đọc code trên nhánh `c-dev` rồi. Phần gửi/nhận file ổn: có `.part`, chống trùng tên, `basename`, file rỗng, tiến độ 10%.
Còn vài chỗ chưa khớp **CONTRACT §0** (quy tắc import và hằng số), sửa xong là mở PR được. Chỉ đổi vài dòng, không cần viết lại.

---

## 1. `src/filetransfer.py` (bắt buộc)

**a) Đổi cách import (CONTRACT §0, quy tắc 1)**

```python
# Bỏ
from protocol import ProtocolError, recv_exact, read_until_bar, read_size
from ui import out

# Thay bằng
import protocol
import ui
```
Sau đó trong file đổi theo:

| Cũ | Mới |
|---|---|
| `out(...)` | `ui.out(...)` |
| `recv_exact(...)` | `protocol.recv_exact(...)` |
| `read_until_bar(...)` | `protocol.read_until_bar(...)` |
| `read_size(...)` | `protocol.read_size(...)` |
| `ProtocolError` | `protocol.ProtocolError` |

Lý do: `from ui import out` chép riêng một tham chiếu tới hàm vào file của bạn. Sau này nếu `ui.out` bị thay (khi test, hoặc A đổi cách in) thì `filetransfer` vẫn dùng bản cũ. Viết `import ui` thì lúc gọi mới tìm hàm, nên luôn dùng bản mới nhất. Giữ nguyên `import chat, state`, vì cách này đã đúng.

**b) Bỏ hằng số khai báo lại (CONTRACT §0, quy tắc 2)**

`state.py` đã có đủ, nên xóa 4 dòng này:
```python
# shortcut: hằng số (CONTRACT §1) đặt tạm ở đây vì nhóm chưa chốt chỗ chung, chuyển đi khi đã chốt
CHUNK = 65536
DOWNLOAD_DIR = "downloads"
MAX_FIELD = 255
```
Rồi trong file đổi `CHUNK` → `state.CHUNK`, `DOWNLOAD_DIR` → `state.DOWNLOAD_DIR`, `MAX_FIELD` → `state.MAX_FIELD`.

---

## 2. `src/test_filetransfer.py` (bắt buộc, do mục 1b)

Dòng 34:
```python
filetransfer.DOWNLOAD_DIR = self.tmp.name
```
Sau khi sửa mục 1b, dòng này **không còn tác dụng**: test vẫn chạy nhưng file sẽ bị ghi vào thư mục `downloads/` thật. Sửa thành:
```python
import state            # thêm ở đầu file

def setUp(self):
    self.tmp = tempfile.TemporaryDirectory()
    self._old_dir = state.DOWNLOAD_DIR
    state.DOWNLOAD_DIR = self.tmp.name

def tearDown(self):
    state.DOWNLOAD_DIR = self._old_dir
    self.tmp.cleanup()
```

**Không bắt buộc, sửa cho đồng bộ thì tốt hơn:**
- Dòng 16: `from protocol import ProtocolError` → `import protocol`, dùng `protocol.ProtocolError`.
- Dòng 153: `conn.recv(65536)` → `conn.recv(state.CHUNK)`.

---

## 3. Một câu hỏi
Test có dòng `sys.path.append(... "_stubs")`, nhưng thư mục `src/_stubs/` không có trên repo. Hiện tại test vẫn chạy được vì trên `main` đã có `ui.py`, `chat.py`, `state.py` thật. Bạn xóa dòng đó đi, hoặc ghi chú `_stubs` dùng để làm gì, để người khác chạy test không bị khó hiểu.

---

## 4. Để B ghép được với phần của bạn
Phần chat (B) sẽ gọi `filetransfer.handle_incoming_file(sock, addr)` **sau khi đã đọc trường `FILE`**, và bắt lỗi rồi đóng socket trong `finally`. Vì vậy bạn **giữ nguyên** hành vi hiện tại, tức là báo lỗi xong thì ném lại exception và không tự đóng socket. Không cần đổi gì ở chỗ này.

---

## Xong thì
```powershell
git switch c-dev
git pull origin main          # lấy main mới nhất (đã có state.py, ui.py, protocol.py thật)
python src/test_filetransfer.py
git add src/filetransfer.py src/test_filetransfer.py
git commit -m "C: dùng hằng số trong state, import theo CONTRACT §0"
git push
```
Sau đó mở PR `c-dev` → `main` trên GitHub. Cảm ơn bạn!
