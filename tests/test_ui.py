import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_board import *
from playwright.sync_api import sync_playwright
from types import SimpleNamespace

sys.path.insert(0, str(Path("build").resolve()))
from plugins.workboard.plugin import Plugin

with tempfile.TemporaryDirectory() as tmp, sync_playwright() as browser:
    p = Plugin()
    p.root = Path(tmp)
    with transaction(tmp) as d:
        propose(d, ops, "测试 Agent", "a")
    edge = browser.chromium.launch(channel="msedge", headless=True)
    page = edge.new_page(viewport=dict(width=375, height=680))
    page.set_default_timeout(3500)
    page.on("pageerror", lambda e: print("JS ERROR", e))

    def route(r):
        name = r.request.url.split("/")[-1]
        if name == "session":
            return r.fulfill(json={"csrf": "test", "authenticated": True})
        if name == "data":
            data = p.data(SimpleNamespace(get_json=lambda: r.request.post_data_json))
            if isinstance(data, tuple):
                print(data)
                return r.fulfill(status=409, json=data[0])
            return r.fulfill(json=data)
        data, status, h = p.asset(SimpleNamespace(path=name))
        h[
            "Content-Security-Policy"
        ] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:"
        r.fulfill(status=status, headers=h, body=data)

    page.route("**/*", route)
    page.on("dialog", lambda dialog: dialog.accept())
    page.goto("https://wb.test/api/modules/workboard/board.html")
    assert not page.locator('input[type=password]').count()
    assert page.locator("#task,#note,#subDraft,#progressLabel").evaluate_all(
        "els=>els.length===4 && els.every(el=>el.autocomplete==='off' && el.inputMode==='text')"
    )
    page.click("#reviewBtn")
    boxes = page.locator("#requests input")
    assert boxes.count() == 4 and boxes.nth(1).is_disabled()
    page.click("#reviewBottom button")
    assert boxes.nth(2).is_checked()
    boxes.nth(0).uncheck()
    assert boxes.nth(2).is_disabled() and not boxes.nth(2).is_checked()
    page.click("#commitReview")
    page.wait_for_selector(".item")
    assert page.locator(".title").all_text_contents() == ["独立"]
    page.click("#add")
    page.fill("#task", "手动任务")
    page.click("#form .save")
    page.wait_for_function("document.querySelectorAll('.item').length===2")
    page.reload()
    page.wait_for_function("document.querySelectorAll('.item').length===2")
    page.locator(".titleSpace").first.evaluate("(el)=>el.click()")
    page.wait_for_selector(".subadd")
    page.reload()
    page.wait_for_selector(".subadd")
    page.locator(".titleSpace").first.evaluate("(el)=>el.click()")
    page.reload()
    page.wait_for_selector(".item")
    assert not page.locator(".subadd").count()
    print("expanded and collapsed reload OK")
    print("mobile web approval, cascading, direct edit and reload OK")
    page.click("#add")
    page.fill("#task", "每天健身")
    page.fill("#note", "先热身\n再拉伸")
    page.check("#daily")
    page.click("#newSubs summary")
    page.fill("#subDraft", "热身\n拉伸")
    assert not page.is_visible("#dateLine")
    page.click("#form .save")
    item = page.locator(".item").filter(has_text="每天健身")
    assert item.locator("time").inner_text() == "长期"
    assert item.locator("p").inner_text() == "先热身\n再拉伸"
    item.locator(".subcount").click()
    assert not item.locator(".sublist").count()
    item.locator("p").click()
    item.locator("p textarea").fill("更新后的备注")
    item.locator("p textarea").press("Enter")
    page.wait_for_timeout(250)
    page.reload()
    assert item.locator("p").inner_text() == "更新后的备注"
    assert not item.locator(".sublist").count()
    item.locator(".subcount").click()
    assert item.locator(".subrow").count() == 2
    assert item.locator("p").inner_text() == "更新后的备注"
    item.locator(".state").click()
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    assert item.locator(".slider").is_visible()
    bar = item.locator("input[type=range]").bounding_box()
    y = bar["y"] + bar["height"] / 2
    page.mouse.move(bar["x"] + bar["width"] * 0.21, y)
    page.mouse.down()
    page.mouse.move(bar["x"] + bar["width"] * 0.60, y, steps=8)
    page.mouse.up()
    page.wait_for_selector("#progressEditor[open]")
    page.click('#suggestions button:text("待验收")')
    honey = page.locator("#progressHive button").nth(22)
    color = honey.get_attribute("data-c")
    honey.click()
    page.click("#progressForm .save")
    assert item.locator(".progressTag").inner_text() == "[待验收]"
    page.wait_for_timeout(150)
    page.reload()
    assert item.locator(".state").inner_text() == "▶"
    assert item.locator(".progressTag").inner_text() == "[待验收]"

    def middle(sel):
        box = item.locator(sel).bounding_box()
        return box["y"] + box["height"] / 2

    assert item.locator(".state").evaluate(
        '(el,c)=>{const a=document.createElement("div");a.style.background=c;return a.style.backgroundColor===el.style.backgroundColor}',
        color,
    )
    for _ in range(2):
        assert abs(middle(".progressTag") - middle(".subcount")) < 1
        item.locator(".subcount").click()
    with transaction(tmp) as d:
        t = next(t for t in d["tasks"].values() if t["title"] == "每天健身")
        assert (
            t["progress"]["color"] == color
            and t["status"][0] == 2
            and t["daily"]
            and not t["date"]
        )
    item.locator(".state").click()
    assert item.locator(".labels .sel").inner_text() == "自定义"
    assert item.locator(".labels button").all_text_contents() == [
        "已取消",
        "未开始",
        "进行中",
        "自定义",
        "暂停",
        "已完成",
    ]
    item.locator('[data-s="4"]').click()
    assert not item.locator(".end").count()
    assert item.locator(".title.dailyDone").is_visible()
    assert item.locator(".state").get_attribute("title").startswith("已完成 · ")
    page.wait_for_timeout(160)
    page.reload()
    assert item.locator(".state.s4").is_visible()
    for _ in range(2):
        assert item.count() == 1
        assert item.evaluate("el=>el.previousElementSibling.textContent") == "正在进行1"
        page.click('[data-filter="0"]')
    item.locator(".state").click()
    item.locator('[data-s="3"]').click()
    assert not item.locator(".dailyDone").count()
    assert item.evaluate("el=>el.previousElementSibling.textContent") == "暂停1"
    print("long-term grouping, slider, blur, hive, progress reload, today completion OK")
    edge.close()
