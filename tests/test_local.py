"""A clean Linux user profile exercises the same CLI an agent invokes."""
from pathlib import Path
import sys, tempfile, subprocess, os, json

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent import local_call
from review import review
from unittest.mock import patch
from engine import transaction

with tempfile.TemporaryDirectory() as path:
    root = Path(path)
    env = dict(os.environ, WORKBOARD_HOME=path)

    def run(*args):
        proc = subprocess.run(
            [sys.executable, "agent.py", *args],
            env=env,
            capture_output=True,
            check=True,
        )
        return json.loads(proc.stdout)["data"]

    ops = json.loads(Path("examples/tasks.json").read_text("utf8"))
    if sys.platform == "win32":
        submit = lambda: local_call(dict(cmd="propose", ops=ops, request="demo"), root)[
            "data"
        ]
    else:
        submit = lambda: run(
            "propose", "--file", "examples/tasks.json", "--request", "demo"
        )
    first = submit()
    assert submit() == first
    with transaction(root) as d:
        assert len(d["queue"]) == len(ops) and not d["tasks"]
    with patch("builtins.input", side_effect=["all", "YES"]):
        review(root)
    rows = local_call(dict(cmd="list"), root)["data"]
    assert (
        len(rows) == 3
        and len(rows[0]["subs"]) == 2
        and not any(s["done"] for s in rows[0]["subs"].values())
    )
    assert "note" not in rows[0]
    if sys.platform != "win32":
        assert run("list") == rows
        assert run("get", rows[0]["id"])[0]["note"]
        assert all(i["state"] == "approved" for i in run("queue"))
        assert not run("history")
    # Call the one-shot sync entry with only a temporary database, without SSH.
    request = dict(rid="first", pair="example", serial=0, base={}, tasks={}, queue={}, schema=2)
    reply = subprocess.run(
        [sys.executable, "-X", "utf8", "server.py", "--data-dir", path],
        input=json.dumps(request).encode(), capture_output=True, check=True
    )
    synced = json.loads(reply.stdout)
    assert synced["serial"] == 1 and set(synced["tasks"]) == {row["id"] for row in rows}
    print("Standalone Agent, human review and sync entry OK")
