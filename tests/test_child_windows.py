"""الإشعار ونافذة معلومات الملف كعمليات مستقلة: نشغّل pydm.py --toast / --info فعلاً مع webview بديل."""
import os, sys, json, time, tempfile, threading, subprocess
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import pydm
home = tempfile.mkdtemp()
ok = True
def check(n, c, e=""):
    global ok; print(("PASS " if c else "FAIL ") + n, e); ok &= bool(c)
class H(SimpleHTTPRequestHandler):
    def __init__(s, *a, **k): super().__init__(*a, directory="/home/claude/t/www", **k)
    def log_message(s, *a): pass
srv = ThreadingHTTPServer(("127.0.0.1", 8772), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
B = "http://127.0.0.1:8772/"

def run(args, script, extra_env=None, timeout=25):
    log = os.path.join(home, "wv.json")
    for f in (log, log + ".get"):
        if os.path.exists(f): os.remove(f)
    env = dict(os.environ, PYTHONPATH=os.path.join(HERE, "fakewebview"), HOME=home, USERPROFILE=home,
               FAKE_WV_LOG=log, FAKE_SCRIPT=script, **(extra_env or {}))
    t0 = time.time()
    r = subprocess.run([sys.executable, os.path.join(ROOT, "pydm.py")] + args, env=env, timeout=timeout, capture_output=True)
    info = json.load(open(log)) if os.path.exists(log) else None
    got = json.load(open(log + ".get")) if os.path.exists(log + ".get") else None
    return r, info, got, time.time() - t0

app = os.path.join(home, ".pydm"); os.makedirs(app, exist_ok=True)
# ---- toast
tj = os.path.join(app, "toast-x.json")
json.dump({"event": "done", "name": "مصطفى.mp4", "path": "C:/x.mp4", "error": "", "size": 5, "source": "youtube.com"}, open(tj, "w"), ensure_ascii=False)
r, info, _, el = run(["--toast", tj], "toast-close")
check("toast process: window created, exits cleanly on close", r.returncode == 0 and info and info["title"] == "PyDM-Toast", (r.returncode, r.stderr[-300:]))
check("toast: frameless, on top, no focus, bottom-right, data injected", info["kw"]["frameless"] and info["kw"]["on_top"] and info["kw"]["focus"] is False
      and info["kw"]["x"] == 1920 - 440 - 16 and info["kw"]["y"] == 1080 - 128 - 64 and info["html_has_data"], info["kw"])
check("toast: own WebView2 data folder (not the main window's)", info["start"]["storage_path"].endswith("webview-toast"))
check("toast json removed after reading", not os.path.exists(tj))
json.dump({"event": "start", "name": "a", "path": "", "error": "", "size": 0, "source": ""}, open(tj, "w"))
r, info, _, el = run(["--toast", tj], "toast-wait", timeout=40)
check("toast closes itself after its time even if nothing happens (start = 8s)", r.returncode == 0 and 7.5 <= el < 15, f"{el:.1f}s")

# ---- info dialog: file, probe, category, browse, start
cats = {c: os.path.join(home, "dl", c) for c, _ in pydm.CATEGORY_LABELS}
def info_job(url, kind="file", name="file", steps=(), pick=""):
    dj, rj = os.path.join(app, "info-1.json"), os.path.join(app, "info-1.result")
    if os.path.exists(rj): os.remove(rj)
    json.dump({"id": "p1", "url": url, "kind": kind, "name": name, "ext": "", "total": 0, "category": "other",
               "folder": cats["other"], "probing": kind == "file", "headers": {}, "categories": pydm.CATEGORY_LABELS,
               "cat_folders": cats}, open(dj, "w"), ensure_ascii=False)
    r, info, got, el = run(["--info", dj, rj], "info:" + json.dumps(list(steps), ensure_ascii=False), {"FAKE_PICK": pick} if pick else None)
    res = json.load(open(rj, encoding="utf-8")) if os.path.exists(rj) else None
    return r, info, got, res
r, info, got, res = info_job(B + "direct.mp4", steps=[["wait_probe"], ["done", "start", "مصطفى.mp4", "D:/x", True]])
check("info: window titled, on top", r.returncode == 0 and info["title"] == pydm.INFO_TITLE and info["kw"]["on_top"], (r.returncode, r.stderr[-300:]))
check("info: the dialog probes size and real name itself", got and got["total"] == os.path.getsize("/home/claude/t/www/direct.mp4") and got["name"] == "direct.mp4" and got["category"] == "video" and got["folder"] == cats["video"], got)
check("info: decision written for the main program", res == {"action": "start", "name": "مصطفى.mp4", "folder": "D:/x", "never": True}, res)
r, info, got, res = info_job(B + "direct.mp4", steps=[["category", "doc"], ["browse"], ["wait_probe"], ["done", "later", "", "", False]], pick="E:/picked")
check("info: user's category survives the probe; browse picks a folder", got["category"] == "doc" and got["folder"] == "E:/picked" and res["action"] == "later", got)
r, info, got, res = info_job(B + "nope.zip", steps=[["wait_probe"], ["done", "cancel", "", "", False]])
check("info: unreachable file → error shown, cancel recorded", "404" in got["error"] and res["action"] == "cancel", got)
r, info, got, res = info_job(B + "x", steps=[])
check("info: closed with × → no decision file", r.returncode == 0 and res is None)

# ---- main side: waits for the child and acts on the result
class FakeMgr:
    def __init__(s): s.calls = []; s.pending = {"p9": 1}
    def category_folder(s, c): return cats[c]
    def resolve(s, *a): s.calls.append(("resolve",) + a)
    def add(s, *a): s.calls.append(("add",) + a)
pydm.APP_DIR = app
def fake_child(code, result):
    def spawn(*args):
        if result is not None: json.dump(result, open(args[2], "w"))
        return subprocess.Popen([sys.executable, "-c", f"import sys; sys.exit({code})"])
    return spawn
p = {"id": "p9", "url": B + "song.mp3", "kind": "file", "name": "song.mp3", "ext": "", "total": 0, "category": "audio", "folder": cats["audio"], "headers": {}, "meta": {}}
for code, result, want in [(0, {"action": "start", "name": "n", "folder": "f", "never": False}, ("resolve", "p9", "start", "n", "f", False)),
                           (0, None, ("resolve", "p9", "cancel")),
                           (3, None, ("add", B + "song.mp3", {}, {}))]:
    m = FakeMgr(); pydm.spawn_self = fake_child(code, result); dlg = pydm.InfoDialogs(m); dlg.open(dict(p))
    t0 = time.time()
    while not m.calls and time.time() - t0 < 5: time.sleep(0.05)
    check(f"main reacts to child exit={code} result={'yes' if result else 'no'}", m.calls == [want], m.calls)
check("temporary dialog files cleaned", not [n for n in os.listdir(app) if n.startswith(f"info-{os.getpid()}")])
print("\nALL OK" if ok else "\nSOME FAILED")
