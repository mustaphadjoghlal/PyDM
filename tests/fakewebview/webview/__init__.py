"""بديل اختبار لـ pywebview: يسجّل النافذة ثم ينفّذ سيناريو FAKE_SCRIPT على واجهة js_api كما لو ضغط المستخدم."""
import os, json, time, types
FOLDER_DIALOG = 20
screens = [types.SimpleNamespace(width=1920, height=1080)]
_w = {}

class _Ev:
    def __init__(s): s.f = []
    def __iadd__(s, f): s.f.append(f); return s
    def fire(s): [f() for f in s.f]

class _Win:
    def __init__(s, title, html, js_api, kw):
        s.title, s.html, s.js_api, s.kw = title, html, js_api, kw
        s.events = types.SimpleNamespace(shown=_Ev(), closed=_Ev(), loaded=_Ev(), closing=_Ev())
    def create_file_dialog(s, kind, directory=""):
        return [os.environ.get("FAKE_PICK", "")] if os.environ.get("FAKE_PICK") else None

def create_window(title, url=None, html=None, js_api=None, **kw):
    w = _Win(title, html, js_api, kw); _w["w"] = w; return w

def start(**kw):
    w = _w["w"]
    log = os.environ["FAKE_WV_LOG"]
    json.dump({"title": w.title, "kw": {k: v for k, v in w.kw.items() if isinstance(v, (int, float, str, bool, type(None)))},
               "start": {k: v for k, v in kw.items() if isinstance(v, (str, bool, type(None)))},
               "html_has_data": "/*__DATA__*/null" not in (w.html or "")}, open(log, "w"), ensure_ascii=False)
    w.events.shown.fire()
    script = os.environ.get("FAKE_SCRIPT", "")
    api = w.js_api
    if script == "toast-close":
        api.close()
    elif script == "toast-wait":
        time.sleep(30)
    elif script.startswith("info:"):
        steps = json.loads(script[5:])
        for st in steps:
            if st[0] == "wait_probe":
                t0 = time.time()
                while api.get()["probing"] and time.time() - t0 < 10: time.sleep(0.05)
                open(log + ".get", "w").write(json.dumps(api.get(), ensure_ascii=False))
            elif st[0] == "category": api.category(st[1])
            elif st[0] == "browse": api.browse("")
            elif st[0] == "done": api.done(*st[1:])
    elif script == "close-window":
        w.events.closed.fire()
