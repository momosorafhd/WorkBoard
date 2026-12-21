"""Agent interface. Windows uses the desktop pipe. Linux uses the local task store."""
import argparse
import json
import os
from pathlib import Path
import sys
import uuid
from multiprocessing.connection import Client
from engine import agent, transaction

PIPE = "\\\\.\\pipe\\" + os.getenv("WORKBOARD_PIPE_NAME", "WorkBoardCommunity.Agent.v1")


def linux_root():
    base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return Path(os.environ.get("WORKBOARD_HOME") or base / "workboard").expanduser()


def local_call(body, root):
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    with transaction(root) as state:
        return {"ok": True, "data": agent(state, body, "Linux Agent")}


def call(body):
    if sys.platform != "win32":
        os.umask(0o077)
        return local_call(body, linux_root())
    with Client(PIPE, family="AF_PIPE") as conn:
        conn.send_bytes(json.dumps(body).encode())
        if not conn.poll(10):
            raise TimeoutError("等待超时，请先查 queue")
        return json.loads(conn.recv_bytes())


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="WorkBoard Agent")
    parser.add_argument("cmd", choices=["list", "get", "history", "queue", "propose"])
    parser.add_argument("id", nargs="?")
    parser.add_argument("--request")
    parser.add_argument(
        "--file", type=Path, help="UTF-8 JSON proposal file (default: stdin)"
    )
    args = parser.parse_args()
    if args.cmd == "get" and not args.id:
        parser.error("get requires an ID")
    body = {"cmd": args.cmd, "id": args.id}
    try:
        if args.cmd == "propose":
            body["request"] = args.request or uuid.uuid4().hex
            raw = args.file.read_bytes() if args.file else sys.stdin.buffer.read()
            body["ops"] = json.loads(raw.decode("utf-8-sig"))
        out = call(body)
    except Exception as exc:
        out = {"ok": False, "error": str(exc)}
    if "request" in body:
        out["request"] = body["request"]
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
