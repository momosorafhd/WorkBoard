"""Render a disposable board using only the bundled examples."""
import json
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import propose, decide, view, uid

d = dict(tasks={}, queue={}, conflicts={}, last=0)
ids = propose(
    d, json.loads(Path("examples/tasks.json").read_text("utf8")), "Demo", "example"
)
decide(d, dict(scope=ids, approve=ids))
demo = view(d)
demo.update(local=True, queue={})
slides, shopping, walk = demo["tasks"]
slides[1] = 2
slides[7][0]["done"] = True
slides[9]["progress"] = dict(icon="◐", label="准备试讲", color="#247C86")
shopping[7][0]["done"] = True
walk[9]["daily"] = "2030-01-01"
walk[4] = ""
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge")
    page = browser.new_page(viewport=dict(width=430, height=548), device_scale_factor=2)
    page.add_init_script(
        """
 const bridge=new EventTarget()
 window.chrome.webview=bridge
 bridge.postMessage=m=>{
  if(m.cmd==='ready')setTimeout(()=>bridge.dispatchEvent(new MessageEvent('message',{data:{cmd:'init',snapshot:SNAPSHOT}})),0)
 }
 """.replace(
            "SNAPSHOT", json.dumps(demo, ensure_ascii=False)
        )
    )
    page.route(
        "**/*", lambda r: r.fulfill(path=str(Path("Board/board.html").resolve()))
    )
    page.goto("https://preview.test/")
    page.wait_for_selector(".progressTag")
    assert page.locator(".item").count() == 3
    # Show both the collapsed summary with its note and an expanded checklist.
    first = page.locator(".item").first
    first.locator(".subcount").click()
    assert first.locator("p").inner_text() == slides[4]
    assert not first.locator(".sublist").count()
    page.screenshot(path="docs/preview.png")
    browser.close()
