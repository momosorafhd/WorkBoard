import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge")
    page = browser.new_page(viewport=dict(width=420, height=600))
    page.set_default_timeout(2600)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    data = dict(
        version="1",
        tasks=[
            [
                "test",
                1,
                6,
                "",
                "",
                "",
                "",
                [dict(id=c, name=c, done=c == "B") for c in "ABC"],
                "one",
            ]
        ],
        history=[],
        conflicts={},
        queue={},
        last=0,
    )

    def route(r):
        if r.request.url.endswith("session"):
            return r.fulfill(json=dict(authenticated=True))
        if r.request.url.endswith("/data"):
            msg = r.request.post_data_json
            if msg["cmd"] == "save":
                data.update(tasks=msg["tasks"])
            return r.fulfill(json=data)
        r.fulfill(path=str(Path("Board/board.html").resolve()))

    page.route("**/*", route)
    page.goto("https://board.test/")
    names = page.locator(".subname")

    def move(i, j, cancel=False):
        x, y = [names.nth(k).bounding_box() for k in (i, j)]
        page.mouse.move(x["x"] + 3, x["y"] + 6)
        page.mouse.down()
        page.wait_for_selector(".moving")
        page.mouse.move(y["x"] + 3, y["y"] + 6, steps=5)
        if cancel:
            page.keyboard.press("Escape")
        page.mouse.up()
        assert not page.locator(".subname input").count()

    data["tasks"][0][1] = 3
    page.reload()
    assert page.locator("time").inner_text() == "今天"
    data["tasks"].append(
        [
            "暂停项目",
            3,
            6,
            "2035-01-02",
            "一行备注",
            "",
            "",
            [dict(id="D", name="这个子待办的名称会换行，测试图标对齐", done=False)],
            "two",
        ]
    )
    page.reload()
    assert page.locator("time").nth(1).inner_text() == "01/02"
    page.evaluate("document.body.classList.remove('browser')")
    panel = page.locator(".slider")
    first = page.locator('.item[data-id="0"]')
    first.locator(".state").click()
    panel.locator('[data-s="2"]').click()
    assert (
        not panel.count()
        and first.locator(".state.s2").count()
        and first.locator(".sublist").count()
    )
    first.locator(".state").click()
    bar = panel.locator("input").bounding_box()
    x, y = bar["x"] + bar["width"] / 2, bar["y"] + bar["height"] / 2
    page.mouse.move(x - bar["width"] * 0.10, y)
    page.mouse.down()
    page.mouse.move(x + bar["width"] * 0.30, y, steps=6)
    assert panel.count() == 1
    page.mouse.up()
    assert not panel.count() and first.locator(".state.s3").count()
    first.locator(".state").click()
    page.locator('.item[data-id="1"] .state').click()
    assert (
        page.locator('.item[data-id="1"] .slider').count() == 1 and panel.count() == 1
    )
    first.locator(".title").click()
    assert not panel.count()
    first.locator(".title input").press("Escape")
    first.locator(".state").click()
    page.locator("nav").first.click()
    assert not panel.count()
    first.locator(".state").click()
    panel.locator(".details").click()
    assert not panel.count() and page.locator("#editor").is_visible()
    page.click("#cancel")
    print("Status selection, switching panels, outside clicks and details OK")
    for width in (375, 480):
        page.set_viewport_size(dict(width=width, height=600))
        for el in page.locator(".item").all():

            def left(sel):
                return el.locator(sel).first.bounding_box()["x"]

            assert abs(left(".title") - left(".check")) < 1
            assert (
                el.locator(".sublist").evaluate(
                    "el=>getComputedStyle(el).borderLeftWidth"
                )
                == "2px"
            )
            assert abs(left(".folder") - left(".trash")) < 1
            assert abs(left(".subtools") - left(".row") - 26) < 1
            el.locator(".subcount").click()
            assert abs(left(".title") - left(".subcount.compact")) < 1
            el.locator(".subcount").click()
    page.locator(".trash svg").nth(1).click()
    assert names.all_text_contents()[:2] == ["A", "C"]
    page.wait_for_timeout(100)
    assert [s["name"] for s in data["tasks"][0][7]] == ["A", "C"]
    page.click("#restoreTask")
    assert names.nth(1).inner_text() == "B"
    assert page.locator(".check").nth(1).get_attribute("aria-checked") == "true"
    page.wait_for_timeout(100)
    data["tasks"].pop()
    page.reload()
    print("Paused dates, title and folder alignment, delete and undo OK")
    move(0, 2)
    assert names.all_text_contents() == list("BCA"), names.all_text_contents()
    page.reload()
    page.wait_for_selector(".subrow")
    assert names.all_text_contents() == list("BCA")
    assert page.locator(".check").first.get_attribute("aria-checked") == "true"
    move(2, 0, True)
    assert names.all_text_contents() == list("BCA")
    move(2, 0)
    assert names.all_text_contents() == list("ABC")
    names.first.click()
    page.locator(".subname input").press("Escape")
    page.locator(".check").first.click()
    assert page.locator(".check").first.get_attribute("aria-checked") == "true"
    page.wait_for_timeout(200)
    data["tasks"][0][7].extend(
        dict(id=str(i), name=str(i), done=False) for i in range(20)
    )
    page.reload()
    b = names.first.bounding_box()
    page.mouse.move(b["x"] + 3, b["y"] + 6)
    page.mouse.down()
    page.wait_for_selector(".moving")
    r = page.locator("#list").bounding_box()
    page.mouse.move(b["x"], r["y"] + r["height"] - 5)
    page.wait_for_function("document.querySelector('#list').scrollTop>80")
    page.mouse.up()
    assert names.all_text_contents().index("A") > 3
    assert not errors, errors
    print("Drag, reload, cancel, click, check and scroll OK")
    browser.close()
