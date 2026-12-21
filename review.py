"""Interactive owner console for a standalone Linux installation."""
import os
import sys
from agent import linux_root
from engine import transaction, decide, backup


def review(root):
    if not (root / "workboard.db").is_file():
        print("No board found. Run agent.py first.")
        return
    with transaction(root) as d:
        pending = [(key, p) for key, p in d["queue"].items() if p["state"] == "pending"]
    if not pending:
        print("没有待处理的提案。")
        return
    keys = [key for key, _ in pending]
    for i, (key, proposal) in enumerate(pending, 1):
        parents = [keys.index(k) + 1 for k in proposal["parents"] if k in keys]
        description = "".join(c if c.isprintable() else " " for c in proposal["title"])
        print(f"{i}. {description}", f"依赖 {parents}" if parents else "")
    choice = input("输入批准的序号（空格分隔），all 全选，none 全拒，回车退出：").strip()
    if not choice:
        return
    numbers = (
        set(range(1, len(keys) + 1))
        if choice == "all"
        else set()
        if choice == "none"
        else set(map(int, choice.split()))
    )
    if not all(1 <= i <= len(keys) for i in numbers):
        raise ValueError("序号越界")
    approved = [keys[i - 1] for i in sorted(numbers)]
    if (
        input(f"批准 {len(approved)} 项，拒绝其余 {len(keys)-len(approved)} 项。输入 YES 确认：")
        != "YES"
    ):
        return
    backup(root)
    with transaction(root) as d:
        decide(d, dict(scope=keys, approve=approved))
    print("已保存审核结果。")


if __name__ == "__main__":
    if sys.platform == "win32":
        sys.exit("请在 Windows 桌面工作板中审核。")
    os.umask(0o077)
    try:
        review(linux_root())
    except (ValueError, KeyError, EOFError) as e:
        sys.exit(str(e))
