import socket
import sys
import threading
from protocol import recv_message, send_message
HOST = "127.0.0.1"
PORT = 5000
def listen_loop(
    sock: socket.socket,
    stop_event: threading.Event,
    registered_event: threading.Event,
) -> None:
    try:
        while not stop_event.is_set():
            msg = recv_message(sock)
            if msg is None:
                print("\n[Disconnected from server]")
                stop_event.set()
                registered_event.set()
                break
            mtype = msg.get("type")
            if mtype == "chat":
                print(f"\n[{msg.get('from')}]: {msg.get('text')}")
            elif mtype == "whisper":
                print(f"\n[Whisper from {msg.get('from')}]: {msg.get('text')}")
            elif mtype == "whisper_sent":
                print(f"\n[Whisper to {msg.get('to')}]: {msg.get('text')}")
            elif mtype == "welcome":
                print(f"\n* {msg.get('text')}")
                registered_event.set()
            elif mtype == "system":
                print(f"\n* {msg.get('text')}")
            elif mtype == "error":
                print(f"\n! {msg.get('text')}")
            elif mtype == "prompt_username":
                print(f"\n* {msg.get('text')}")
    except OSError:
        if not stop_event.is_set():
            print("\n[Connection lost]")
            stop_event.set()
            registered_event.set()
def main() -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.connect((HOST, PORT))
    except OSError as exc:
        print(f"Could not connect to {HOST}:{PORT} — {exc}")
        sys.exit(1)
    stop_event = threading.Event()
    registered_event = threading.Event()

    listener = threading.Thread(
        target=listen_loop,
        args=(sock, stop_event, registered_event),
        daemon=True,
    )
    listener.start()
    try:
        while not stop_event.is_set() and not registered_event.is_set():
            username = input("Username: ").strip()
            if not username:
                continue
            send_message(sock, {"type": "register", "username": username})
            registered_event.wait(timeout=1.0)

        while not stop_event.is_set():
            line = input()
            if stop_event.is_set():
                break
            if not line.strip():
                continue
            send_message(sock, {"type": "chat", "text": line})
            if line.strip().lower() == "/quit":
                stop_event.set()
                break
    except (KeyboardInterrupt, EOFError):
        stop_event.set()
    finally:
        try:
            sock.close()
        except OSError:
            pass
if __name__ == "__main__":
    main()