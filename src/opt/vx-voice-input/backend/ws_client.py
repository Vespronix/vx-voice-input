"""Minimal RFC 6455 WebSocket client built purely on Python stdlib."""
from __future__ import annotations

import base64
import hashlib
import os
import socket
import ssl
import struct
import threading
import urllib.parse

_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class WebSocketError(Exception):
    """Base error for WebSocket failures."""


class WebSocketHandshakeError(WebSocketError):
    """Raised when the HTTP Upgrade handshake fails."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(f"WebSocket handshake failed (HTTP {status_code}): {message}")
        self.status_code = status_code
        self.message = message


class WebSocketClosedError(WebSocketError):
    """Raised when the remote peer closes the WebSocket connection."""

    def __init__(self, code: int = 1000, reason: str = "") -> None:
        msg = f"WebSocket closed ({code})" + (f": {reason}" if reason else "")
        super().__init__(msg)
        self.code = code
        self.reason = reason


def encode_client_frame(payload: bytes, opcode: int = 0x1, mask_key: bytes | None = None) -> bytes:
    """Encode a masked RFC 6455 client-to-server frame."""
    first_byte = 0x80 | (opcode & 0x0F)
    length = len(payload)
    mask = mask_key if (mask_key is not None and len(mask_key) == 4) else os.urandom(4)

    header = bytearray([first_byte])
    if length < 126:
        header.append(0x80 | length)
    elif length <= 0xFFFF:
        header.append(0x80 | 126)
        header.extend(struct.pack("!H", length))
    else:
        header.append(0x80 | 127)
        header.extend(struct.pack("!Q", length))

    header.extend(mask)
    masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    return bytes(header) + masked


def _recv_exact(sock: socket.socket, count: int) -> bytes:
    buf = bytearray()
    while len(buf) < count:
        chunk = sock.recv(count - len(buf))
        if not chunk:
            raise WebSocketClosedError(1006, "Unexpected EOF")
        buf.extend(chunk)
    return bytes(buf)


def read_frame(sock: socket.socket) -> tuple[bool, int, bytes]:
    """Read a single RFC 6455 frame from a socket."""
    b0, b1 = _recv_exact(sock, 2)
    fin = bool(b0 & 0x80)
    opcode = b0 & 0x0F
    is_masked = bool(b1 & 0x80)
    length = b1 & 0x7F

    if length == 126:
        (length,) = struct.unpack("!H", _recv_exact(sock, 2))
    elif length == 127:
        (length,) = struct.unpack("!Q", _recv_exact(sock, 8))

    mask_key = _recv_exact(sock, 4) if is_masked else None
    payload = _recv_exact(sock, length) if length > 0 else b""
    if mask_key is not None:
        payload = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
    return fin, opcode, payload


def parse_close_payload(payload: bytes) -> tuple[int, str]:
    if len(payload) >= 2:
        (code,) = struct.unpack("!H", payload[:2])
        reason = payload[2:].decode("utf-8", errors="replace")
        return code, reason
    return 1000, ""


class SimpleWebSocket:
    """Thread-safe RFC 6455 WebSocket client supporting ws:// and wss://."""

    def __init__(self, sock: socket.socket) -> None:
        self._sock = sock
        self._send_lock = threading.Lock()
        self._closed = False
        self._frag_opcode: int | None = None
        self._frag_buf = bytearray()

    @classmethod
    def connect(cls, url: str, timeout: float = 15.0) -> "SimpleWebSocket":
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in ("ws", "wss"):
            raise WebSocketError(f"Unsupported WebSocket scheme: {parsed.scheme}")

        host = parsed.hostname
        if not host:
            raise WebSocketError("WebSocket URL is missing hostname.")

        is_tls = parsed.scheme == "wss"
        port = parsed.port or (443 if is_tls else 80)
        resource = parsed.path or "/"
        if parsed.query:
            resource = f"{resource}?{parsed.query}"

        raw_sock = socket.create_connection((host, port), timeout=timeout)
        if is_tls:
            ctx = ssl.create_default_context()
            sock: socket.socket = ctx.wrap_socket(raw_sock, server_hostname=host)
        else:
            sock = raw_sock

        ws_key = base64.b64encode(os.urandom(16)).decode("ascii")
        expected_accept = base64.b64encode(
            hashlib.sha1((ws_key + _WS_GUID).encode("ascii")).digest()
        ).decode("ascii")

        host_header = host if (
            (is_tls and port == 443) or (not is_tls and port == 80)
        ) else f"{host}:{port}"

        request = (
            f"GET {resource} HTTP/1.1\r\n"
            f"Host: {host_header}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {ws_key}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            "\r\n"
        ).encode("ascii")

        try:
            sock.sendall(request)
            response_buf = bytearray()
            while b"\r\n\r\n" not in response_buf:
                chunk = sock.recv(4096)
                if not chunk:
                    raise WebSocketHandshakeError(0, "Connection closed during handshake")
                response_buf.extend(chunk)
                if len(response_buf) > 65536:
                    raise WebSocketHandshakeError(0, "Handshake headers too large")

            header_bytes = bytes(response_buf).split(b"\r\n\r\n", 1)[0]
            lines = header_bytes.decode("latin-1", errors="replace").split("\r\n")
            status_line = lines[0] if lines else ""
            parts = status_line.split(" ", 2)
            status_code = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else 0
            reason = parts[2] if len(parts) >= 3 else status_line

            if status_code != 101:
                raise WebSocketHandshakeError(status_code, reason)

            headers: dict[str, str] = {}
            for line in lines[1:]:
                if ":" in line:
                    k, v = line.split(":", 1)
                    headers[k.strip().lower()] = v.strip()

            accept = headers.get("sec-websocket-accept", "")
            if accept != expected_accept:
                raise WebSocketHandshakeError(status_code, "Invalid Sec-WebSocket-Accept header")
        except Exception:
            try:
                sock.close()
            except OSError:
                pass
            raise

        return cls(sock)

    def send_text(self, payload: str) -> None:
        if self._closed:
            raise WebSocketClosedError(1000, "Socket already closed")
        frame = encode_client_frame(payload.encode("utf-8"), opcode=0x1)
        with self._send_lock:
            self._sock.sendall(frame)

    def send_pong(self, payload: bytes = b"") -> None:
        if self._closed:
            return
        frame = encode_client_frame(payload, opcode=0xA)
        with self._send_lock:
            try:
                self._sock.sendall(frame)
            except OSError:
                pass

    def recv(self, timeout: float = 1.0) -> str | None:
        """Receive the next complete text message, or None on socket timeout."""
        self._sock.settimeout(timeout)
        while not self._closed:
            try:
                fin, opcode, payload = read_frame(self._sock)
            except socket.timeout:
                return None
            except OSError as exc:
                if self._closed:
                    return None
                raise WebSocketClosedError(1006, str(exc)) from exc

            if opcode == 0x9:  # Ping
                self.send_pong(payload)
                continue
            if opcode == 0xA:  # Pong
                continue
            if opcode == 0x8:  # Close
                code, reason = parse_close_payload(payload)
                self._closed = True
                try:
                    self._sock.close()
                except OSError:
                    pass
                raise WebSocketClosedError(code, reason)

            if opcode in (0x1, 0x2):
                if fin:
                    return payload.decode("utf-8", errors="replace")
                self._frag_opcode = opcode
                self._frag_buf = bytearray(payload)
                continue

            if opcode == 0x0 and self._frag_opcode is not None:
                self._frag_buf.extend(payload)
                if fin:
                    text = bytes(self._frag_buf).decode("utf-8", errors="replace")
                    self._frag_opcode = None
                    self._frag_buf.clear()
                    return text
        return None

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            frame = encode_client_frame(struct.pack("!H", 1000), opcode=0x8)
            with self._send_lock:
                self._sock.sendall(frame)
        except OSError:
            pass
        try:
            self._sock.close()
        except OSError:
            pass
