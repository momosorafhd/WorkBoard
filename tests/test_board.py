import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sys, unittest, tempfile
from engine import *
from server import sync

ops = [
    {"op": "add", "title": "部署项目", "stars": 5},
    {"op": "sub", "id": "@1", "name": "安装"},
    {"op": "sub", "id": "@1", "name": "配置", "depends": [2]},
    {"op": "add", "title": "独立"},
]


def empty():
    return dict(tasks={}, queue={}, conflicts={}, last=0)


class Tests(unittest.TestCase):
    def setUp(self):
        self.d = empty()
        self.ids = propose(self.d, ops, "test", "abc")

    def vote(self, *a):
        decide(self.d, dict(scope=self.ids, approve=[self.ids[i] for i in a]))

    def test_reject(self):
        self.assertFalse(self.d["tasks"])
        self.vote(3)
        self.assertEqual([t["title"] for t in self.d["tasks"].values()], ["独立"])

    def test_partial(self):
        self.vote(0, 1)
        self.assertEqual(len(next(iter(self.d["tasks"].values()))["subs"]), 1)

    def test_orphan(self):
        with self.assertRaises(ValueError):
            self.vote(0, 2)

    def test_repeat(self):
        self.assertEqual(propose(self.d, ops, "test", "abc"), self.ids)
        self.vote(0, 1, 2)
        with self.assertRaises(ValueError):
            self.vote(0, 1, 2)

    def test_agent(self):
        for cmd in ["save", "resolve", "decide", "delete"]:
            with self.assertRaises(ValueError):
                agent(self.d, dict(cmd=cmd), "test")

    def test_stale(self):
        self.vote(0)
        k = next(iter(self.d["tasks"]))
        self.ids = propose(
            self.d, [dict(op="set", id=k, field="status", value="已完成")], "test", "z"
        )
        self.d["tasks"][k]["title"] = "新标题"
        with self.assertRaises(ValueError):
            self.vote(0)

    def test_rollback(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ValueError):
                with transaction(root) as d:
                    propose(d, ops + [dict(op="bad")], "test", "z")
            with transaction(root) as d:
                self.assertFalse(d["queue"])
            backup(root)

    def test_sync(self):
        self.vote(0)
        tasks = self.d["tasks"]
        k = next(iter(tasks))
        remote = empty()
        msg = dict(rid=uid(), serial=0, pair="test", tasks=tasks, base={}, queue={})
        sync(remote, msg)
        self.assertEqual(sync(remote, msg)["serial"], 1)
        b = copy.deepcopy(tasks)
        remote["tasks"] = copy.deepcopy(tasks)
        remote["tasks"][k]["note"] = "网页"
        tasks[k]["title"] = "本机"
        reconcile(remote, b, tasks)
        self.assertEqual(remote["tasks"][k]["note"], "网页")
        self.assertEqual(remote["tasks"][k]["title"], "本机")
        reconcile(remote, b, {})
        self.assertEqual(len(remote["conflicts"]), 1)
        self.assertTrue(merge("旧", "本机", "服务器")[1])

    def test_private(self):
        self.vote(0)
        v = view(self.d)
        v["tasks"][0][6] = "hiddenfolder"
        save(self.d, v, True)
        self.assertNotIn("hiddenfolder", dump(self.d["tasks"]))


if __name__ == "__main__":
    unittest.main()
