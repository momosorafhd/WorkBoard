from pathlib import Path
import argparse, shutil, subprocess, sys

parser = argparse.ArgumentParser(description="Build WorkBoard")
parser.add_argument(
    "--publish", action="store_true", help="publish the Windows app to dist/"
)
parser.add_argument(
    "--plugin",
    action="store_true",
    help="build optional XiaoxiCore plugin under build/plugins/workboard",
)
args = parser.parse_args()
root = Path(__file__).resolve().parent
board = root / "Board"


def read(name):
    return (board / name).read_text("utf-8-sig")


html = (
    read("template.html")
    .replace("/* REVIEW_CSS */", read("review.css"))
    .replace("/* REVIEW_JS */", read("review.js"))
)
(board / "board.html").write_text(html, "utf8")
if args.publish:
    dist = root / "dist"
    subprocess.run(
        [
            "dotnet",
            "publish",
            str(board / "Board.csproj"),
            "-c",
            "Release",
            "-o",
            str(dist),
        ],
        check=True,
    )
    for name in ["desktop.py", "engine.py", "agent.py", "LICENSE", "THIRD_PARTY.md"]:
        shutil.copyfile(root / name, dist / name)
if not args.plugin:
    sys.exit(0)
plugin = root / "build/plugins/workboard"
plugin.mkdir(parents=True, exist_ok=True)
for name in ["plugin.json", "plugin.py"]:
    shutil.copyfile(root / "integrations/xiaoxicore" / name, plugin / name)
for name in ["engine.py", "server.py"]:
    shutil.copyfile(root / name, plugin / name)
pre, rest = html.split("<style>", 1)
css, rest = rest.split("</style>", 1)
middle, rest = rest.split("<script>", 1)
js, post = rest.split("</script>", 1)
middle = middle.replace(' style="', ' data-css="')
js = js.replace(' style="', ' data-css="')
js = (
    """function applyBoardStyle(){
 for(const el of document.querySelectorAll('[data-css]')){
  for(const kv of el.dataset.css.split(';')){
   const [k,v]=kv.split(':');if(k&&v)el.style.setProperty(k,v)
  }
  el.removeAttribute('data-css')
 }
}
new MutationObserver(applyBoardStyle).observe(document.body,{childList:true,subtree:true})
applyBoardStyle()
"""
    + js
)
(plugin / "board.html").write_text(
    pre
    + '<link rel="stylesheet" href="/api/modules/workboard/board.css">'
    + middle
    + '<script src="/api/modules/workboard/board.js"></script>'
    + post,
    "utf8",
)
(plugin / "board.css").write_text(css, "utf8")
(plugin / "board.js").write_text(js, "utf8")
