import base64
import json
import os
import socket
import struct
import time


def port() -> int:
    try:
        return int(os.environ.get("SAPO_PORT", "8765"))
    except ValueError:
        return 8765


class Cable:
    def __init__(self, sock: socket.socket, extra: bytes = b""):
        self.sock = sock
        self.data = extra
        self.open = True

    def frame(self, op: int, body: bytes) -> None:
        mask = os.urandom(4)
        size = len(body)
        head = bytes([0x80 | op]) + (bytes([0x80 | size]) if size < 126 else bytes([0xFE]) + struct.pack(">H", size))
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(body)))

    def send(self, msg: dict) -> None:
        self.frame(1, json.dumps(msg, ensure_ascii=False).encode())

    def take(self) -> tuple[int, bytes] | None:
        d = self.data
        if len(d) < 2:
            return None
        size, at = d[1] & 0x7F, 2
        if size == 126:
            if len(d) < 4:
                return None
            size, at = struct.unpack(">H", d[2:4])[0], 4
        elif size == 127:
            if len(d) < 10:
                return None
            size, at = struct.unpack(">Q", d[2:10])[0], 10
        if len(d) < at + size:
            return None
        self.data = d[at + size :]
        return d[0] & 0x0F, d[at : at + size]

    def read(self, wait: float) -> dict | None:
        end = time.monotonic() + wait
        while self.open:
            got = self.take()
            if got is None:
                left = end - time.monotonic()
                if left <= 0:
                    return None
                self.sock.settimeout(left)
                try:
                    chunk = self.sock.recv(65536)
                except TimeoutError:
                    return None
                except OSError:
                    chunk = b""
                if not chunk:
                    self.open = False
                self.data += chunk
                continue
            op, body = got
            if op == 8:
                self.open = False
            elif op == 9:
                self.frame(10, body)
            elif op == 1:
                try:
                    msg = json.loads(body)
                except ValueError:
                    continue
                if isinstance(msg, dict):
                    return msg
        return None

    def close(self) -> None:
        self.open = False
        try:
            self.sock.close()
        except OSError:
            pass


def reach(timeout: float = 0.6) -> Cable | None:
    where = port()
    sock = None
    try:
        sock = socket.create_connection(("127.0.0.1", where), timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        sock.sendall(f"GET / HTTP/1.1\r\nHost: 127.0.0.1:{where}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = sock.recv(4096)
            if not chunk or len(data) > 16384:
                raise OSError("sin saludo")
            data += chunk
        head, extra = data.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise OSError("saludo rechazado")
        return Cable(sock, extra)
    except OSError:
        if sock is not None:
            sock.close()
        return None
