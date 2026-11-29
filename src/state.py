import threading

UDP_PORT = 9999
BROADCAST_INTERVAL = 3
PEER_TIMEOUT = 10
DEFAULT_TCP_PORT = 5000
MAX_FIELD = 255
MAX_MSG = 65536 
CHUNK = 65536
CONNECT_TIMEOUT = 3
DOWNLOAD_DIR = r"downloads/"

# V2 (CONTRACT_V2 §1)
HEADER_TIMEOUT = 10
MAX_NAME = 32                 # ký tự của tên hiển thị
MAX_DATAGRAM = 1200
MAX_FILE_SIZE = 2 * 1024 ** 3
ACCEPT_TIMEOUT = 30
PROBE_INTERVAL = 1
PROBE_TIMEOUT = 3
STATUSES = ("online", "away")

lock = threading.Lock()

me = {
    "name" : "",
    "port" : DEFAULT_TCP_PORT,
    "status" : "online",
}
peers = {}
last_list = []

chats = {}
history = {}
unread = {}
current = None