"""Shared workboard schema, merge and approval rules. No clipboard or folder transport."""
import copy, hashlib, json, re, sqlite3, time, uuid
from datetime import timedelta, date
from contextlib import contextmanager, closing
from pathlib import Path


def today():
    return date.today()


def uid():
    return uuid.uuid4().hex


def dump(x):
    return json.dumps(x, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def digest(x):
    return hashlib.sha256(
        json.dumps(x, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def require(ok, msg="操作参数不正确"):
    if not ok:
        raise ValueError(msg)


@contextmanager
def transaction(root):
    with closing(sqlite3.connect(Path(root) / "workboard.db", timeout=3)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "CREATE TABLE IF NOT EXISTS board(id INTEGER PRIMARY KEY, body TEXT NOT NULL)"
        )
        row = db.execute("SELECT body FROM board WHERE id=1").fetchone()
        data = (
            json.loads(row[0])
            if row
            else dict(tasks={}, queue={}, conflicts={}, last=0)
        )
        yield data
        body = dump(data)
        if not row or row[0] != body:
            db.execute("REPLACE INTO board VALUES(1,?)", (body,))


def backup(root):
    path = Path(root) / "Backups"
    path.mkdir(exist_ok=True)
    dst = path / (today().isoformat() + ".db")
    if dst.exists():
        return
    with closing(sqlite3.connect(Path(root) / "workboard.db")) as db, closing(
        sqlite3.connect(dst.with_suffix(".tmp"))
    ) as out:
        db.backup(out)
    dst.with_suffix(".tmp").replace(dst)
    for old in sorted(path.glob("????-??-??.db"))[:-30]:
        old.unlink()


def text(v):
    require(isinstance(v, str) and v.strip() and len(v) <= 20000, "文字为空或过长")
    return v


def valid_id(x):
    return isinstance(x, str) and re.fullmatch("[a-f0-9]{32}", x)


def make(row):
    require(len(row) in (9, 10))
    title, status, score, day, note, end, folder, subs, key = row[:9]
    meta = row[9] if len(row) == 10 else {}
    require(isinstance(meta, dict))
    require(
        valid_id(key)
        and type(status) == int
        and 0 <= status <= 4
        and type(score) == int
        and 1 <= score <= 10
    )
    for v in (day, end):
        if v:
            require(date.fromisoformat(v).isoformat() == v)
        else:
            require(v == "")
    require(isinstance(note, str))
    children = {}
    for sub in subs or []:
        k = sub["id"]
        require(valid_id(k) and k not in children and type(sub["done"]) == bool)
        children[k] = dict(name=text(sub["name"]), done=sub["done"])
    task = dict(
        title=text(title),
        status=[status, end],
        stars=score / 2,
        date=day,
        note=note,
        subs=children,
    )
    if meta.get("daily"):
        cycle = meta["daily"]
        require(
            isinstance(cycle, str) and date.fromisoformat(cycle).isoformat() == cycle
        )
        task.update(daily=cycle, date="")
    if meta.get("progress"):
        p = meta["progress"]
        require(isinstance(p, dict) and set(p) == {"label", "icon", "color"})
        require(len(text(p["label"])) <= 32 and len(text(p["icon"])) <= 8)
        require(
            isinstance(p["color"], str) and re.fullmatch("#[0-9a-fA-F]{6}", p["color"])
        )
        task["progress"] = p
    return task


def row(k, t, folders):
    return [
        t["title"],
        t["status"][0],
        int(t["stars"] * 2),
        t["date"],
        t["note"],
        t["status"][1],
        folders.get(k, ""),
        [dict(id=i, **s) for i, s in t["subs"].items()],
        k,
        {key: t[key] for key in ("daily", "progress") if key in t},
    ]


def archived(t):
    if t.get("daily"):
        return False
    s, end = t["status"]
    return t.get("archived") or (
        s in (0, 4) and end and date.fromisoformat(end) <= today() - timedelta(days=7)
    )


def version(d):
    return digest(d["tasks"])


def view(d):
    out = dict(
        tasks=[],
        history=[],
        version=version(d),
        queue=d["queue"],
        last=d["last"],
        conflicts=d["conflicts"],
        error=d.get("error", ""),
    )
    for k, t in d["tasks"].items():
        out["history" if archived(t) else "tasks"].append(
            row(k, t, d.get("folders", {}))
        )
    return out


def save(d, m, local=False):
    require(m["version"] == version(d), "清单有新改动，草稿已保留，请刷新核对")
    tasks = {k: v for k, v in d["tasks"].items() if archived(v)}
    for r in m["tasks"]:
        k = r[8]
        # Older open browser tabs must not erase daily/progress metadata.
        previous = d["tasks"].get(k, {})
        if len(r) == 9 and ("daily" in previous or "progress" in previous):
            raise ValueError("工作板已更新，请刷新页面后再保存")
        if k in tasks and tasks[k] == make(r):
            continue
        require(k not in tasks)
        tasks[k] = make(r)
        if "daily" in tasks[k]:
            current = tasks[k]
            cycle = previous.get("daily", today().isoformat())
            # A deliberate check-in or progress update counts for its own day.
            if current["status"] != previous.get("status") or current.get(
                "progress"
            ) != previous.get("progress"):
                cycle = today().isoformat()
            current["daily"] = cycle
            if tasks[k]["status"][0] in (0, 4) and not tasks[k]["status"][1]:
                tasks[k]["status"][1] = today().isoformat()
        if local:
            d.setdefault("folders", {})[k] = r[6]
    d["tasks"] = tasks


def merge(b, l, s):
    # Missing keys are deletions relative to the shared baseline.
    if l == s or l == b:
        return s, False
    if s == b:
        return l, False
    if all(isinstance(x, dict) for x in (b, l, s)):
        result = {}
        for k in dict.fromkeys([*s, *l, *b]):
            v, bad = merge(b.get(k), l.get(k), s.get(k))
            if bad:
                return s, True
            if v is not None:
                result[k] = v
        return result, False
    return s, True


def reconcile(d, base, local):
    server = d["tasks"]
    for k in dict.fromkeys([*server, *local, *base]):
        old, mine, theirs = base.get(k), local.get(k), server.get(k)
        # The server may already have today's check-in when the PC reconnects.
        # Prefer that explicit action to an automatic reset of yesterday's state.
        if (
            old
            and mine
            and theirs
            and old.get("daily")
            and mine.get("daily") == theirs.get("daily")
            and mine.get("daily", "") > old["daily"]
            and mine["status"] in ([1, ""], [2, ""])
            and not mine.get("progress")
            and theirs["status"] == [4, theirs["daily"]]
        ):
            mine = {
                **mine,
                "status": theirs["status"],
                "subs": {
                    i: dict(sub, done=theirs["subs"].get(i, sub)["done"])
                    for i, sub in mine["subs"].items()
                },
            }
        t, bad = merge(old, mine, theirs)
        if bad:
            d["conflicts"][uid()] = dict(
                id=k, local=local.get(k), remote=server.get(k), base=base.get(k)
            )
        elif t is None:
            server.pop(k, None)
        else:
            server[k] = t


def resolve(d, m):
    c = d["conflicts"][m["key"]]
    k = c["id"]
    require(m["version"] == version(d), "清单已变化，请刷新")
    if m["side"] == "local":
        if c["local"] is None:
            d["tasks"].pop(k, None)
        else:
            d["tasks"][k] = c["local"]
    else:
        require(m["side"] == "remote")
    del d["conflicts"][m["key"]]


states = ["已取消", "未开始", "进行中", "暂停", "已完成"]
labels = {"title": "标题", "status": "状态", "stars": "星级", "date": "日期", "note": "备注"}


def display(k, v):
    if k == "status":
        return states[v[0]]
    if k == "stars":
        return f"{v:g} 星"
    return v or "（空）"


def propose(d, ops, source, request):
    require(isinstance(ops, list) and 0 < len(ops) <= 100, "请提交 1 至 100 条操作")
    batch = digest([source, text(request)])
    existing = [k for k, p in d["queue"].items() if p["batch"] == batch]
    if existing:
        require(d["queue"][existing[0]]["hash"] == digest(ops), "请求编号已使用")
        return existing
    ids = []
    temp = copy.deepcopy(d["tasks"])
    refs = {}
    for i, o in enumerate(ops, 1):
        action = o["op"]
        allowed = {
            "delete": {"id"},
            "add": {"title", "stars", "date", "note"},
            "set": {"id", "field", "value"},
            "sub": {"id", "name"},
            "check": {"id", "sub", "done"},
        }
        require(
            action in allowed and not set(o) - allowed[action] - {"op", "depends"},
            "存在不支持的操作或字段",
        )
        deps = o.get("depends", [])
        require(
            isinstance(deps, list) and all(type(j) == int and 1 <= j < i for j in deps),
            "依赖必须指向本批较早的序号",
        )
        parents = [ids[j - 1] for j in deps]
        key = uid()
        if action == "add":
            k = uid()
            refs["@" + str(i)] = (k, key)
            stars = o.get("stars", 3)
            require(type(stars) in (float, int) and stars * 2 in range(1, 11))
            t = make(
                [
                    o["title"],
                    1,
                    int(stars * 2),
                    o.get("date", ""),
                    o.get("note", ""),
                    "",
                    "",
                    [],
                    k,
                ]
            )
            temp[k] = t
            desc = "新增任务「" + t["title"] + "」 · " + display("stars", stars)
            if t["date"]:
                desc += " · " + t["date"]
            if t["note"]:
                desc += "\n备注：" + t["note"]
            change = {"new": t}
        else:
            k = o["id"]
            if k in refs:
                k, parent = refs[k]
                if parent not in parents:
                    parents.append(parent)
            require(k in temp and not archived(temp[k]), "找不到当前任务")
            t = temp[k]
            desc = "「" + t["title"] + "」"
            if action == "delete":
                change = {"remove": True}
                desc = "删除任务" + desc + "（含 " + str(len(t["subs"])) + " 个子项）"
            elif action == "set":
                f, v = o["field"], o["value"]
                require(f in labels)
                if f == "status":
                    require(v in states, "状态须使用中文名称")
                    v = [states.index(v), ""]
                if f == "stars":
                    require(type(v) in (float, int) and v * 2 in range(1, 11))
                if f == "date":
                    require(not t.get("daily"), "长期日程不指定日期")
                    require(v == "" or date.fromisoformat(v).isoformat() == v)
                if f == "title":
                    text(v)
                if f == "note":
                    require(isinstance(v, str))
                desc += (
                    " · " + labels[f] + "：" + display(f, t[f]) + " → " + display(f, v)
                )
                change = {f: v}
            elif action == "sub":
                change = {"child": uid(), "name": text(o["name"])}
                desc += " · 新增子项「" + o["name"] + "」"
            else:
                sub = t["subs"][o["sub"]]
                require(type(o["done"]) == bool)
                change = {"child": o["sub"], "done": o["done"]}
                desc += (
                    " · " + ("完成" if o["done"] else "取消勾选") + "「" + sub["name"] + "」"
                )
        ids.append(key)
        d["queue"][key] = dict(
            batch=batch,
            hash=digest(ops),
            source=source,
            at=int(time.time()),
            number=i,
            title=desc,
            target=k,
            parents=parents,
            change=change,
            base=digest(d["tasks"].get(k)),
            state="pending",
        )
    return ids


def decide(d, m):
    q = d["queue"]
    chosen = set(m["approve"])
    scope = set(m["scope"])
    require(
        scope and chosen <= scope and all(q[k]["state"] == "pending" for k in scope),
        "审批已过期，请刷新",
    )
    require(all(set(q[k]["parents"]) <= chosen for k in chosen), "缺少依赖，不能单独批准子项")
    require(
        all(
            p["state"] != "pending" or not set(p["parents"]) & scope or k in scope
            for k, p in q.items()
        ),
        "请一并处理关联子项",
    )
    tasks = copy.deepcopy(d["tasks"])
    removed = {q[k]["target"] for k in chosen if q[k]["change"].get("remove")}
    require(
        not any(
            q[k]["target"] in removed
            and not ("new" in q[k]["change"] or "remove" in q[k]["change"])
            for k in chosen
        ),
        "同一任务不能同时删除和修改",
    )
    changed = set()
    for k, p in q.items():
        if k not in scope:
            continue
        p["state"] = "rejected"
        if k not in chosen:
            continue
        target = p["target"]
        require(
            p["base"] == digest(d["tasks"].get(target))
            and not any(c["id"] == target for c in d["conflicts"].values()),
            "任务已修改或存在冲突，请拒绝过期提案并重新提交",
        )
        c = p["change"]
        field = c.get("child", next(iter(c)))
        require((target, field) not in changed, "同一字段有多条修改，请只选一条")
        changed.add((target, field))
        if "new" in c:
            tasks[target] = copy.deepcopy(c["new"])
        elif c.get("remove"):
            require(target in tasks, "任务已不存在")
            d.setdefault("trash", {})[k] = tasks.pop(target)
        elif "child" in c:
            subs = tasks[target]["subs"]
            if "name" in c:
                subs[c["child"]] = dict(name=c["name"], done=False)
            else:
                subs[c["child"]]["done"] = c["done"]
        else:
            tasks[target].update(copy.deepcopy(c))
            if "status" in c:
                if tasks[target].get("daily"):
                    tasks[target]["daily"] = today().isoformat()
                if c["status"][0] in (0, 4):
                    tasks[target]["status"][1] = today().isoformat()
        p["state"] = "approved"
    d["tasks"] = tasks


def agent(d, m, source):
    cmd = m.get("cmd")
    if cmd == "propose":
        ids = propose(d, m["ops"], source, m["request"])
        return dict(
            result="已登记，实际状态见各条，待确认不代表已执行",
            items={k: d["queue"][k]["state"] for k in ids},
        )
    if cmd == "queue":
        return [
            dict(id=k, title=p["title"], state=p["state"])
            for k, p in d["queue"].items()
        ]
    require(cmd in ("list", "get", "history"), "Agent 只可查询或提交提案")
    out = []
    for k, t in d["tasks"].items():
        if cmd == "get":
            if k != m["id"]:
                continue
        elif bool(archived(t)) != (cmd == "history"):
            continue
        out.append(
            dict(
                id=k,
                title=t["title"],
                status=states[t["status"][0]],
                stars=t["stars"],
                date=t["date"],
                subs=t["subs"],
                daily=bool(t.get("daily")),
                completedOn=t["status"][1] if t["status"][0] == 4 else "",
                progress=t.get("progress") if t["status"][0] == 2 else None,
                **(dict(note=t["note"]) if cmd == "get" else {}),
            )
        )
    return out
