"""Desktop host: private stdio for UI and a separate, proposal-only agent pipe."""
from engine import *
import sys, threading, subprocess, os, shlex
from multiprocessing.connection import Listener
from agent import PIPE

root = Path(sys.argv[1])
remote = None
wake = threading.Event()


def sync_command():
    """No configuration means no outgoing connection."""
    config = root / "sync.json"
    if not config.exists():
        return None
    settings = json.loads(config.read_text("utf-8-sig"))
    host = settings["host"]
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", host), "请使用 SSH 配置中的主机别名")
    script = settings["server"]
    directory = settings["data_dir"]
    require(
        all(isinstance(v, str) and v.startswith("/") for v in (script, directory)),
        "远端路径必须是绝对路径",
    )
    return [
        "ssh.exe",
        "-T",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=5",
        host,
        shlex.join(["python3", script, "--data-dir", directory]),
    ]


def initialize(d):
    if "pair" not in d:
        d.update(pair=uid(), serial=0, base={}, folders={})


def refresh_daily(d):
    """Only the paired PC advances a daily task. Keep its identity and checklist."""
    day = today().isoformat()
    for t in d["tasks"].values():
        status, end = t["status"]
        if not t.get("daily") or status == 0:
            continue
        if t["daily"] >= day and not (status == 4 and end < day):
            continue
        t["daily"] = day
        # A completion recorded on the web today can arrive before the PC wakes.
        if status != 4 or not end or end < day:
            t["status"] = [2, ""]
            t.pop("progress", None)
            for sub in t["subs"].values():
                sub["done"] = False
        wake.set()


def exchange():
    with transaction(root) as d:
        if "flight" not in d:
            refresh_daily(d)
            d["flight"] = dict(
                schema=2,
                rid=uid(),
                localConflicts=d.get("unsent", {}),
                decision=d.pop("decision", None),
                **{k: d[k] for k in ("base", "tasks", "queue", "serial", "pair")}
            )
        m = d["flight"]
    p = subprocess.run(
        remote,
        input=dump(m).encode(),
        capture_output=True,
        timeout=18,
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )
    if p.returncode:
        raise ValueError(
            "同步基准异常，请检查备份" if b"ValueError" in p.stderr else "服务器离线或同步服务不可用"
        )
    reply = json.loads(p.stdout)
    with transaction(root) as d:
        newer = d["tasks"]
        pending = {k: v for k, v in d["queue"].items() if k not in m["queue"]}
        synced = set(reply["conflicts"])
        d.update(reply)
        d["remoteIds"] = list(reply["queue"])
        d["base"] = copy.deepcopy(reply["tasks"])
        d["queue"].update(pending)
        # Edits during transport are replayed against the sent version.
        reconcile(d, m["tasks"], newer)
        d["unsent"] = {k: v for k, v in d["conflicts"].items() if k not in synced}
        d.pop("flight")
        refresh_daily(d)
        if reply["error"]:
            d["notice"] = reply["error"]
        if pending or d["unsent"] or d["tasks"] != d["base"] or d.get("decision"):
            wake.set()


def worker():
    while True:
        try:
            if remote:
                exchange()
            backup(root)
        except Exception as ex:
            with transaction(root) as d:
                d["error"] = (
                    str(ex) if type(ex) == ValueError else "同步失败 · " + type(ex).__name__
                )
        if wake.wait(60):
            wake.clear()
            time.sleep(1.5)


def serve():
    with Listener(PIPE, family="AF_PIPE") as listener:
        while True:
            try:
                with listener.accept() as conn:
                    try:
                        m = json.loads(conn.recv_bytes(500000))
                        with transaction(root) as d:
                            result = agent(d, m, "本地 Agent")
                        if m["cmd"] == "propose":
                            wake.set()
                        out = {"ok": True, "data": result}
                    except Exception as e:
                        out = {"ok": False, "error": str(e)}
                    conn.send_bytes(dump(out).encode())
            except OSError:
                pass


def ui(m):
    cmd = m["cmd"]
    with transaction(root) as d:
        if cmd == "save":
            save(d, m, True)
            wake.set()
        if not remote and cmd in ("decide", "resolve"):
            require(not d.get("decision") and not d.get("flight"), "尚有同步请求，请恢复原同步配置")
            if cmd == "decide":
                decide(d, m)
            else:
                resolve(d, m)
        elif cmd in ("decide", "resolve"):
            require(
                not d.get("decision") and not d.get("flight", {}).get("decision"),
                "上次确认等待服务器回执",
            )
            d["decision"] = m
            d.pop("notice", None)
            wake.set()
        if cmd == "sync":
            d.pop("notice", None)
            wake.set()
        if cmd == "view":
            refresh_daily(d)
        v = view(d)
        v["error"] = d.get("notice") or d.get("error", "")
        v["waiting"] = bool(d.get("decision") or d.get("flight", {}).get("decision"))
        v["local"] = not remote
        v["dirty"] = bool(remote) and (
            d["base"] != d["tasks"]
            or any(k not in d.get("remoteIds", []) for k in d["queue"])
        )
        return v


if __name__ == "__main__":
    root.mkdir(parents=True, exist_ok=True)
    remote = sync_command()
    with transaction(root) as d:
        initialize(d)
        refresh_daily(d)
    if "--offline" not in sys.argv:
        for fn in (serve, worker):
            threading.Thread(target=fn, daemon=True).start()
    for line in sys.stdin:
        try:
            out = ui(json.loads(line))
        except Exception as e:
            out = {"failed": str(e)}
        print(dump(out), flush=True)
