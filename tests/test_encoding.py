"""'لم يُنشأ الملف': yt-dlp على ويندوز يحذف الحروف العربية من المسار الذي يطبعه."""
import os, sys, time, json, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import pydm
tmp = tempfile.mkdtemp()
pydm.APP_DIR = os.path.join(tmp, ".pydm"); os.makedirs(pydm.APP_DIR)
pydm.CONF_FILE = os.path.join(pydm.APP_DIR, "config.json"); pydm.LIST_FILE = os.path.join(pydm.APP_DIR, "downloads.json")
fake = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_ytdlp.py")
os.environ["FAKE_LOG"] = os.path.join(tmp, "calls.log"); os.environ["FAKE_DELAY"] = "0.01"
pydm.find_ytdlp = lambda: [sys.executable, fake]
pydm.find_ffmpeg = lambda: None; pydm.find_js_runtime = lambda: None; pydm.update_ytdlp_once = lambda: None
ok = True
def check(n, c, e=""):
    global ok; print(("PASS " if c else "FAIL ") + n, e); ok &= bool(c)
def wait(d, t=20):
    t0 = time.time()
    while d.status in ("queued", "downloading") and time.time() - t0 < t: time.sleep(0.05)
    return d.status
out = os.path.join(tmp, "dl")
URL = "https://www.youtube.com/watch?v=abc"

os.environ["FAKE_GARBLE"] = "1"
d = pydm.YtdlpDownload(URL, out, {}, 4); d.start(); st = wait(d)
a = json.loads(open(os.environ["FAKE_LOG"]).read().splitlines()[-1])
check("yt-dlp is told to write UTF-8", a[:2] == ["--encoding", "utf-8"], a[:3])
check("Arabic title downloads fine", st == "done" and d.name == "عنوان abc.mp4" and os.path.isfile(d.path), f"{st} {d.error} {d.name}")

os.environ["FAKE_GARBLE"] = "always"          # حتى لو بقي المسار المطبوع تالفاً
d = pydm.YtdlpDownload(URL, out, {}, 4); d.start(); st = wait(d)
check("garbled path → file found in the work folder anyway", st == "done" and d.name.startswith("عنوان abc") and os.path.isfile(d.path), f"{st} {d.error} {d.name}")
check("no hidden work folders left", not [n for n in os.listdir(out) if n.startswith(".pydm-")], os.listdir(out))

# نسخة سابقة: فشل بـ"لم يُنشأ الملف" والملف كامل في مجلد العمل → يُستعاد عند تشغيل البرنامج
work = os.path.join(out, ".pydm-deadbeef"); os.makedirs(work)
open(os.path.join(work, "عنوان قديم.mp4"), "wb").write(b"v" * 5000)
open(os.path.join(work, "عنوان قديم.f137.mp4.part"), "wb").write(b"p")
old = pydm.YtdlpDownload(URL, out, {}, 4); old.status = "error"; old.error = "لم يُنشأ الملف"; old.work = work; old.name = ".mp4"
pydm.save_json(pydm.LIST_FILE, [old.to_dict()])
mgr = pydm.Manager(); r = mgr.items[0]
check("old failed item recovered at startup", r.status == "done" and r.name == "عنوان قديم.mp4" and os.path.getsize(r.path) == 5000 and not os.path.exists(work), f"{r.status} {r.name}")
check("partial files are never picked", pydm.YtdlpDownload.PARTIAL.search("x.f137.mp4.part") and pydm.YtdlpDownload.PARTIAL.search("x.f251.webm") and not pydm.YtdlpDownload.PARTIAL.search("x.mp4"))
print("\nALL OK" if ok else "\nSOME FAILED")
