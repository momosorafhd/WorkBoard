import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
"""Isolated two-node round trip. No live transport or real task data."""
import tempfile, json
from unittest.mock import patch
from types import SimpleNamespace
from engine import *
from server import sync
from test_board import empty, ops

with tempfile.TemporaryDirectory() as temp, patch.object(
    sys, "argv", ["desktop.py", temp]
):
    import desktop

    root = Path(temp)
    desktop.remote = ["mock-ssh"]
    server = empty()

    def transport(*a, **kw):
        reply = sync(server, json.loads(kw["input"]))
        return SimpleNamespace(returncode=0, stdout=dump(reply).encode())

    with patch.object(desktop.subprocess, "run", transport):
        with transaction(root) as d:
            desktop.initialize(d)
            ids = propose(d, ops, "本地 Agent", "first")
        desktop.exchange()
        assert not server["tasks"]
        desktop.ui(dict(cmd="decide", scope=ids, approve=ids[:2]))
        desktop.exchange()
        assert len(server["tasks"]) == 1
        k = next(iter(server["tasks"]))
        assert len(server["tasks"][k]["subs"]) == 1
        local = desktop.ui(dict(cmd="view"))
        local["tasks"][0][0] = "本机改名"
        server["tasks"][k]["note"] = "网页备注"
        desktop.ui(dict(cmd="save", tasks=local["tasks"], version=local["version"]))
        desktop.exchange()
        assert server["tasks"][k]["title"] == "本机改名"
        assert desktop.ui(dict(cmd="view"))["tasks"][0][4] == "网页备注"
        ids = propose(
            server,
            [dict(op="set", id=k, field="status", value="已完成")],
            "Agent",
            "second",
        )
        decide(server, dict(scope=ids, approve=ids))
        desktop.exchange()
        assert desktop.ui(dict(cmd="view"))["tasks"][0][1] == 4
        print("isolated two-way exchange OK")

        # Round-trip additional fields without changing the stable task or child IDs.
        local = desktop.ui(dict(cmd="view"))
        r = local["tasks"][0]
        r[1], r[3], r[5] = 2, "2035-01-02", ""
        r[7][0]["done"] = True
        r[9] = dict(
            daily=today().isoformat(),
            progress=dict(icon="★", label="待验收", color="#2277AA"),
        )
        desktop.ui(dict(cmd="save", tasks=local["tasks"], version=local["version"]))
        desktop.exchange()
        entry = agent(server, dict(cmd="list"), "Agent · daily")[0]
        assert (
            not entry["date"] and entry["daily"] and entry["progress"]["label"] == "待验收"
        )
        assert next(iter(entry["subs"].values()))["done"] and "note" not in entry
        past = (today() - timedelta(days=12)).isoformat()
        task = server["tasks"][k]
        task.update(status=[4, past], daily=past)
        assert len(view(server)["tasks"]) == 1 and not view(server)["history"]
        assert agent(server, dict(cmd="list"), "Agent · work")[0]["completedOn"] == past
        assert task["status"] == [4, past]
        desktop.exchange()
        v = desktop.ui(dict(cmd="view"))["tasks"][0]
        assert v[1] == 2 and not v[5] and not v[7][0]["done"] and "progress" not in v[9]
        desktop.exchange()
        assert server["tasks"][k]["status"] == [2, ""]
        assert not server["conflicts"]
        t = server["tasks"][k]
        t.update(status=[4, today().isoformat()])
        desktop.exchange()
        assert desktop.ui(dict(cmd="view"))["tasks"][0][1] == 4
        baseline = copy.deepcopy(server["tasks"])
        baseline[k].update(status=[4, past], daily=past)
        reset = copy.deepcopy(baseline)
        desktop.refresh_daily(dict(tasks=reset))
        reconcile(server, baseline, reset)
        assert (
            server["tasks"][k]["status"] == [4, today().isoformat()]
            and not server["conflicts"]
        )
        print("daily reset, server skip, same-day completion, default Agent subs OK")
