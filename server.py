import logging
import select
import socket
from typing import Dict, Tuple
from protocol import recv_message, send_message
HOST = "127.0.0.1"
PORT = 5000
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
class ClientSession:
    def __init__(self, sock: socket.socket, addr: Tuple[str, int]):
        self.sock = sock
        self.addr = addr
        self.username: str | None = None
def broadcast(
        sessions: Dict[socket.socket, ClientSession],
        message: dict,
        exclude_sock: socket.socket | None = None,
) -> None:
    """Send a message to all registered clients except exclude_sock."""
    for sock, sessions in list(sessions.items()):
        if sock is exclude_sock or sessions.username is None:
            continue
        try:
            send_message(sock, message)
        except OSError:
            logging.warning("Failed sending broadcast to %s.", sessions.addr)
def disconnect_client(
        sock: socket.socket,
        sessions: Dict[socket.socket, ClientSession],
        users_to_sock: Dict[str, socket.socket],
        sockets_list: list[socket.socket],
) -> None:
    """Cleanly remove a client from active structures and notify others."""
    session = sessions.pop(sock, None)
    if sock in sockets_list:
        sockets_list.remove(sock)
    if session and session.username:
        users_to_sock.pop(session.username, None)
        logging.info("User '%s' (%s) disconnected.", session.username, session.addr)
        broadcast(
            sessions,
            {"type": "system", "text": f"{session.username} has left the chat."},
            exclude_sock=sock
        )
    elif session:
        logging.info("Unregistered client %s disconnected.", session.addr)
    try:
        sock.close()
    except OSError:
        pass
def handle_command(
    sock: socket.socket,
    session: ClientSession,
    text: str,
    users_to_sock: Dict[str, socket.socket],
) -> bool:
    """Handle slash commands (/users, /w, /quit). Returns False to disconnect."""
    parts = text.strip().split(" ", 2)
    cmd = parts[0].lower()
    if cmd == "/quit":
        send_message(sock, {"type": "system", "text": "Goodbye!"})
        return False
    if cmd == "/users":
        active = sorted(users_to_sock.keys())
        send_message(
            sock,
            {"type:": "system", "text": f"Online users({len(active)}): {', '.join(active)}"}
        )
        return True
    if cmd in ("/w", "/whisper", "/msg"):
        if len(parts) < 3 or not parts[2].strip():
            send_message(sock, {"type": "error", "text": "Usage: /w <username> <message>"})
            return True
        target_name, whisper_body = parts[1], parts[2].strip()
        target_sock = users_to_sock.get[target_name]
        if not target_sock:
            send_message(sock, {"type": "error", "text": f"User '{target_name}' is not online"})
            return True
        send_message(
            target_sock,
            {"type": "whisper", "from": session.username, "text":whisper_body},
        )
        send_message(
            sock,
            {"type": "whisper_sent", "to": target_name, "text": whisper_body},
        )
        return True
    send_message(
        {"type": "error", "text": f"Unknown command '{cmd}'. use /users, /w <user> <msg>, or /quit."},
    )
    return True
def run_server(host: str = HOST, port: int = PORT) -> None:
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.bind((host, port))
    server_sock.listen()
    server_sock.setblocking(False)
    sockets_list: list[socket.socket] = [server_sock]
    sessions: Dict[socket.socket, ClientSession] = {}
    users_to_sock: Dict[str, socket.socket] = {}
    logging.info("Chat server listening on %s:%d", host, port)
    try:
        while True:
            readable, _, exceptional = select.select(sockets_list, [], sockets_list, 0.5)
            for sock in readable:
                if sock is server_sock:
                    conn, addr = server_sock.accept()
                    conn.setblocking(False)
                    sockets_list.append(conn)
                    sessions[conn] = ClientSession(conn, addr)
                    logging.info("Accepted connection from %s", addr)
                    send_message(conn, {"type": "prompt_username", "text": "Enter a unique username:"})
                else:
                    session = sessions.get(sock)
                    if not session:
                        continue
                    try:
                        sock.setblocking(True)
                        msg = recv_message(sock)
                        sock.setblocking(False)
                    except (ConnectionResetError, ValueError, OSError) as exc:
                        logging.warning("Socket error from %s", session.addr)
                        disconnect_client(sock, sessions, users_to_sock, sockets_list)
                        continue
                    if msg is None:
                        disconnect_client(sock, sessions, users_to_sock, sockets_list)
                        continue
                    if session.username is None:
                        desired = str(msg.get("username", "")).strip()
                        if not desired or " " in desired or len(desired) > 24:
                            send_message(
                                sock,
                                {"type": "error", "text": "Invalid username (1-24 chars, no space). Try again:"},
                            )
                        elif desired in users_to_sock:
                            send_message(
                                sock,
                                {"type": "error", "text": f"Username '{desired}' is already taken. Try another:"},
                            )
                        else:
                            session.username = desired
                            users_to_sock[desired] = sock
                            logging.info("Registered user '%s' from %s", desired, session.addr)
                            send_message(
                                sock,
                                {
                                    "type": "welcome",
                                    "text": f"Welcome, {desired}! Commands: /users, /w <user> <msg>, /quit",
                                },
                            )
                            broadcast(
                                sessions,
                                {"type": "system", "text": f"{desired} joined the chat."},
                            )
                        continue
                    if msg.get("type") == "chat":
                        text = str(msg.get("text", "")).strip()
                        if not text:
                            continue
                        if text.startswith("/"):
                            keep_going = handle_command(sock, session, text, sessions, users_to_sock)
                            if not keep_going:
                                disconnect_client(sock, sessions, users_to_sock, sockets_list)
                        else:
                            broadcast(
                                sessions,
                                {"type": "chat", "from": session.username, "text": text},
                            )
            for sock in exceptional:
                disconnect_client(sock, sessions, users_to_sock, sockets_list)
    except KeyboardInterrupt:
        logging.info("Shutting down server...")
    finally:
        for sock in list(sessions.keys()):
            disconnect_client(sock, sessions, users_to_sock, sockets_list)
        server_sock.close()
if __name__ == "__main__":
    run_server()
