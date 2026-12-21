"""Private SSH stdin transport for one paired desktop."""
if __package__:
    from .engine import *
else:
    from engine import *


def sync(d, m):
    require(m["pair"] == d.setdefault("pair", m["pair"]), "同步配对不同，请检查备份")
    require(m["serial"] <= d.get("serial", 0), "服务器已回退，禁止自动覆盖")
    if d.get("receipt") == m["rid"]:
        return d["reply"]
    require(m["serial"] == d.get("serial", 0), "同步基准不同，请检查备份")
    d["conflicts"].update(m.get("localConflicts", {}))
    if m.get("schema", 1) < 2:
        # Legacy desktops serialize only the original nine columns.
        for k, t in m["tasks"].items():
            for field in ("daily", "progress"):
                if field in m["base"].get(k, {}):
                    t[field] = m["base"][k][field]
            if t.get("daily"):
                t["date"] = ""
    reconcile(d, m["base"], m["tasks"])
    for k, p in m["queue"].items():
        if p["state"] == "pending" and k not in d["queue"]:
            d["queue"][k] = p
    error = ""
    if m.get("decision"):
        draft = copy.deepcopy(d)
        try:
            action = m["decision"]
            if action["cmd"] == "decide":
                decide(draft, action)
            elif action["cmd"] == "resolve":
                resolve(draft, action)
            else:
                raise ValueError("未知操作")
            d.update(draft)
        except (ValueError, KeyError) as e:
            error = str(e)
    d["last"] = int(time.time())
    d["serial"] = m["serial"] + 1
    d["receipt"] = m["rid"]
    d["reply"] = {k: d[k] for k in ["tasks", "queue", "conflicts", "last", "serial"]}
    d["reply"]["error"] = error
    return d["reply"]


if __name__ == "__main__":
    import sys, os

    os.umask(0o077)
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", required=True, type=Path)
    root = parser.parse_args().data_dir
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with transaction(root) as d:
        result = sync(d, json.load(sys.stdin))
    print(dump(result))
