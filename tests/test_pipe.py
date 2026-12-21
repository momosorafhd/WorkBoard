import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import os, uuid

os.environ["WORKBOARD_PIPE_NAME"] = "WorkBoardTest" + uuid.uuid4().hex
import subprocess, tempfile, time, json

with tempfile.TemporaryDirectory() as root:
    proc = subprocess.Popen(
        [sys.executable, "-X", "utf8", "desktop.py", root],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    try:
        proc.stdin.write(b'{"cmd":"view"}\n')
        proc.stdin.flush()
        assert json.loads(proc.stdout.readline())["tasks"] == []
        time.sleep(0.5)

        def run(cmd, input=b""):
            res = subprocess.run(
                [sys.executable, "agent.py", cmd],
                input=input,
                capture_output=True,
                timeout=10,
            )
            return json.loads(res.stdout)["data"]

        run(
            "propose",
            b'[{"op":"add","title":"demo"},{"op":"sub","id":"@1","name":"check"}]',
        )
        assert run("list") == [] and len(run("queue")) == 2
        ids = [item["id"] for item in run("queue")]
        decision = (
            json.dumps(dict(cmd="decide", scope=ids, approve=ids)).encode() + b"\n"
        )
        proc.stdin.write(decision)
        proc.stdin.flush()
        snapshot = json.loads(proc.stdout.readline())
        assert snapshot["local"] and not snapshot["waiting"] and not snapshot["dirty"]
        rows = run("list")
        assert len(rows) == 1 and next(iter(rows[0]["subs"].values()))["done"] == False
        assert all(p["state"] == "approved" for p in run("queue"))
        print("pipe and desktop local approval OK")
    finally:
        proc.stdin.close()
        proc.wait(5)
