"""Read-only DVRIP (XiongMai/Sofia) login probe for port 8000.

Confirms whether the camera's port 8000 speaks the local DVRIP protocol and
accepts our account. It logs in, prints the login reply (device type, channels,
session), then logs out. It changes nothing on the camera.

Run from the repo root:  python3 -I scripts/probe_dvrip.py [host]
Default host is 192.168.178.41. Credentials come from .env; never printed.
"""

import hashlib
import json
import socket
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOST = sys.argv[1] if len(sys.argv) > 1 else "192.168.178.41"
PORT = 8000
TIMEOUT = 8.0

# DVRIP message ids
LOGIN_REQ2 = 1000
LOGOUT_REQ = 1001


def load_env() -> dict:
    env = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.startswith("#"):
            key, value = line.strip().split("=", 1)
            env[key] = value
    return env


def sofia_hash(password: str) -> str:
    """XiongMai's custom 8-char password hash used by DVRIP login."""
    digest = hashlib.md5(password.encode("utf-8")).digest()
    out = ""
    for i in range(8):
        n = (digest[2 * i] + digest[2 * i + 1]) % 62
        if n > 9:
            n += 61 if n > 35 else 55
        else:
            n += 0x30
        out += chr(n)
    return out


def build_packet(session: int, sequence: int, msgid: int, payload: dict) -> bytes:
    body = json.dumps(payload).encode("utf-8")
    header = struct.pack("<BBBBIIBBHI", 0xFF, 0x00, 0x00, 0x00,
                         session, sequence, 0, 0, msgid, len(body) + 2)
    return header + body + b"\x0a\x00"


def recv_packet(sock: socket.socket):
    header = b""
    while len(header) < 20:
        chunk = sock.recv(20 - len(header))
        if not chunk:
            raise ConnectionError("closed during header")
        header += chunk
    session = struct.unpack("<I", header[4:8])[0]
    data_len = struct.unpack("<I", header[16:20])[0]
    body = b""
    while len(body) < data_len:
        chunk = sock.recv(data_len - len(body))
        if not chunk:
            break
        body += chunk
    text = body.rstrip(b"\x00").decode("utf-8", "replace")
    try:
        return session, json.loads(text)
    except json.JSONDecodeError:
        return session, text


def main() -> None:
    env = load_env()
    user = env.get("TENDA_USER", "admin")
    pw_hash = sofia_hash(env.get("TENDA_PASS", ""))

    with socket.create_connection((HOST, PORT), timeout=TIMEOUT) as sock:
        sock.settimeout(TIMEOUT)
        login = {"EncryptType": "MD5", "LoginType": "DVRIP-Web",
                 "UserName": user, "PassWord": pw_hash}
        sock.sendall(build_packet(0, 0, LOGIN_REQ2, login))
        session, reply = recv_packet(sock)
        print("login reply:", json.dumps(reply, ensure_ascii=False)
              if isinstance(reply, dict) else repr(reply))
        ret = reply.get("Ret") if isinstance(reply, dict) else None
        print("session:", hex(session), "Ret:", ret,
              "->", "OK" if ret in (100, 515) else "check code")
        if isinstance(reply, dict) and reply.get("SessionID"):
            sid = int(reply["SessionID"], 16)
            sock.sendall(build_packet(sid, 1, LOGOUT_REQ,
                                      {"Name": "", "SessionID": reply["SessionID"]}))
            print("logout sent")


if __name__ == "__main__":
    try:
        main()
    except OSError as exc:
        print("connection problem:", exc)
