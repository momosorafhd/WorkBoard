from pathlib import Path
from threading import Event, Thread
from .engine import transaction, backup, view, save, decide, resolve, agent


class Plugin:
    @staticmethod
    def validate_config(config):
        minutes = config.get("backup_minutes", 30)
        if (
            set(config) - {"backup_minutes"}
            or type(minutes) is not int
            or not 5 <= minutes <= 1440
        ):
            raise ValueError("自动备份间隔需为 5 到 1440 分钟的整数")

    def start(self, context):
        self.interval = context.config.get("backup_minutes", 30) * 60
        self.root = context.data_dir
        self.root.mkdir(exist_ok=True, parents=True)
        with transaction(self.root) as d:
            d["initialized"] = True
        self.end = Event()
        self.failed = False
        self.thread = Thread(target=self.snapshots, daemon=True)
        context.services.provide("workboard", self)
        for name in ("board.html", "board.css", "board.js"):
            context.http.register("GET", "/" + name, self.asset)
        context.http.register("POST", "/data", self.data)
        self.thread.start()

    def snapshots(self):
        while not self.end.is_set():
            try:
                backup(self.root)
                self.failed = False
            except Exception:
                self.failed = True
            self.end.wait(self.interval)

    def stop(self):
        self.end.set()
        self.thread.join(4)

    def status(self):
        with transaction(self.root) as d:
            return dict(
                lastSync=d["last"],
                backupError=self.failed,
                pending=sum(p["state"] == "pending" for p in d["queue"].values()),
            )

    def asset(self, request):
        name = request.path.rsplit("/", 1)[-1]
        mime = {
            "board.html": "text/html",
            "board.css": "text/css",
            "board.js": "application/javascript",
        }[name]
        return (
            (Path(__spec__.origin).parent / name).read_bytes(),
            200,
            {"Content-Type": mime + "; charset=utf-8"},
        )

    def data(self, request):
        m = request.get_json()
        try:
            with transaction(self.root) as d:
                cmd = m["cmd"]
                if cmd == "save":
                    save(d, m)
                elif cmd == "decide":
                    decide(d, m)
                elif cmd == "resolve":
                    resolve(d, m)
                elif cmd != "view":
                    raise ValueError("未知命令")
                return view(d)
        except (ValueError, TypeError, KeyError, IndexError) as e:
            return {"failed": str(e)}, 409

    def tool(self, m, kind):
        with transaction(self.root) as d:
            return agent(d, m, "Agent · " + kind)
