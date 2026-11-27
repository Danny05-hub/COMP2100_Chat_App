import json
import socket
import struct
from typing import Any, Dict, Optional
HEADER_SIZE = 4
MAX_MESSAGE_BYTES = 65_536
def send_message(sock: socket.socket, payload: Dict[str, Any]) -> None:
    """Serialize a dictionary as JSON and send it with a 4-byte length header."""
    raw = json.dumps(payload).encode("utf-8")
    if len(raw) > MAX_MESSAGE_BYTES:
        raise ValueError("Message exceeds maximum allowed size.")
    header = struct.pack("!I", len(raw))
    sock.sendall(header + raw)
def _recv_exact(sock: socket.socket, n: int) -> Optional[bytes]:
    """Read exact n bytes from a socket; return None on clean disconnect (EOF)."""
    chunks = []
    remaining = n
    while remaining > 0:
        chunk = sock.recv(remaining)
        if not chunk:
            return None
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)
def recv_message(sock: socket.socket) -> Optional[Dict[str, Any]]:
    """Receive one length-prefixed JSON payload. Returns None if closed cleanly."""
    header = _recv_exact(sock, HEADER_SIZE)
    if header is None:
        return None
    (msg_len,) = struct.unpack("!I", header)
    if msg_len <= 0 or msg_len > MAX_MESSAGE_BYTES:
        raise ValueError(f"Invalid frame length: {msg_len}")
    body = _recv_exact(sock, msg_len)
    if body is None:
        raise ConnectionResetError("Connection closed mid-frame.")
    return json.loads(body.decode("utf-8"))
