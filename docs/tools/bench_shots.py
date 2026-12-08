# -*- coding: utf-8 -*-
"""벤치 체크리스트 (docs/BENCH_CHECKLIST.md) 화면 그림 다시 찍기 - Linux 가상 화면 (Xvfb) 전용.

  xvfb-run -a -s "-screen 0 1920x1200x24" python docs/tools/bench_shots.py [출력 폴더 (기본 docs/img)]

- Site2 진입점 (pa_bench_monitor_site2.py) 을 **데모 주소만** 넣은 임시 설정 폴더 (APPDATA) 로 띄운다.
  실제 장비 주소 · 시리얼 · 측정값은 쓰지 않는다. 장비 검색 그림의 장비는 가짜 (주소 DEMO1 ~ DEMO5, 시리얼 DEMO…).
- 데모 PA 로 DPD 를 돌려 모델 저장/불러오기 · 캡처 · 재생 · Surrogate · Simulation 화면을 만든다 (몇 분).
- 화면의 이 PC 폴더 경로 (임시 폴더) 는 찍기 전에 중립 경로 C:\\bench\\work 로 바꾸고, 상태줄은 비운다.
- 찍은 뒤 빨간 테두리 · 번호 원을 Tk 캔버스로 그려 다시 찍는다 (새 패키지 없음: tests/xshot.py 의 libX11 + zlib).
- 한글이 네모로 나오면 이 PC 에 한글 글꼴이 없는 것이다 (docs/tools/README.md).
- 버튼은 화면 상태를 만드는 데만 누른다: 전원은 DEMO 로만 연결하고 [ON] · 바이어스는 누르지 않는다.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
TESTS = os.path.join(ROOT, "tests")
NEUTRAL = "C:\\bench\\work"
GEOM = (1920, 1080)        # 벤치 PC 화면 (1600 이면 맨 위 막대가 넘쳐 긴급 정지가 창 끝에 걸림)
DEMO_SETTINGS = {"smw_host": "demo", "fsw_host": "demo", "psu_host": "demo", "psu_e_addr": "DEMO", "psu_n_addr": "DEMO"}
RED = "#e53935"
KR_OK = False              # X 글꼴 경로에 나눔고딕이 있음 (add_font_path)

# 가짜 장비 (이번 Site2 벤치 모델 · 주소와 시리얼은 지어낸 것) - DEMO5 는 식별 명령을 모른다고 대답
FAKE_IDN = {
    "DEMO1": "Agilent Technologies,E3632A,DEMO000A11,1.1-5.0-1.0",
    "DEMO2": "Agilent Technologies,E3632A,DEMO000B22,1.1-5.0-1.0",
    "DEMO3": "Keysight Technologies,N6705C,DEMO000C33,D.03.06",
    "DEMO4": "HEWLETT-PACKARD,E3631A,0,2.1-5.0-1.0",
    "DEMO5": "HEWLETT-PACKARD,E3631A,0,2.1-5.0-1.0",
}
FAKE_ERR = {"DEMO5": '-113,"Undefined header"'}


class FakeInst:
    def __init__(self, addr):
        self.addr, self.pending = addr, False

    def query(self, cmd):
        if cmd == "*IDN?":
            return FAKE_IDN[self.addr]
        if cmd.startswith("SYST:ERR"):
            if self.pending:
                self.pending = False
                return FAKE_ERR[self.addr]
            return '+0,"No error"'
        return "0"

    def write(self, cmd):
        if self.addr in FAKE_ERR and cmd.startswith("DISP"):
            self.pending = True

    def close(self):
        pass


class FakeBackend:
    def list_resources(self):
        return list(FAKE_IDN)

    def open_visa(self, res, timeout_ms):
        return FakeInst(res)

    def open_lan(self, host):
        # DEMO 주소는 길이 'LAN 5025' 로 잡혀 식별이 여기로 옴 → 가짜 장비 (실제 연결 없음)
        if host in FAKE_IDN:
            return FakeInst(host)
        raise OSError("LAN 없음 (그림용)")


# ------------------------------------------------------------------ Tk 도우미
def pump(root, sec):
    t = time.time()
    while time.time() - t < sec:
        root.update()
        time.sleep(0.02)
    if KR_OK and getattr(root, "_kr_ready", False):     # 새로 생긴 위젯도 나눔고딕으로 (위치를 재기 전에)
        korean_fonts(root)
        root.update()


def wait(root, cond, sec):
    t = time.time()
    while time.time() - t < sec:
        root.update()
        try:
            if cond():
                return True
        except Exception:
            pass
        time.sleep(0.05)
    return False


def walk(w):
    for c in w.winfo_children():
        yield c
        yield from walk(c)


def text_of(w):
    try:
        return str(w.cget("text"))
    except Exception:
        return None


def find(base, text, cls=None, exact=False, nth=0):
    """보이는 위젯 중 글자가 text 를 포함 (exact 면 같음) 하는 nth 번째"""
    n = 0
    for w in walk(base):
        t = text_of(w)
        if t is None:
            continue
        ok = t.strip() == text if exact else text in t
        if ok and (cls is None or w.winfo_class() in cls) and w.winfo_ismapped():
            if n == nth:
                return w
            n += 1
    raise LookupError("화면에서 못 찾음: %r" % text)


def find_var_entry(base, var):
    name = str(var)
    for w in walk(base):
        try:
            if w.winfo_class() in ("Entry", "TEntry") and str(w.cget("textvariable")) == name and w.winfo_ismapped():
                return w
        except Exception:
            continue
    raise LookupError("입력 칸 못 찾음: %s" % name)


def rect(w, pad=0):
    """위젯 → 화면 좌표 (x0, y0, x1, y1)"""
    w.update_idletasks()
    x, y = w.winfo_rootx(), w.winfo_rooty()
    return (x - pad, y - pad, x + w.winfo_width() + pad, y + w.winfo_height() + pad)


def union(*rs):
    return (min(r[0] for r in rs), min(r[1] for r in rs), max(r[2] for r in rs), max(r[3] for r in rs))


def scrub(root, tmpdir):
    """화면 글자 안의 임시 폴더 경로 → 중립 경로 (그림에 이 PC 경로가 안 들어가게)"""
    variants = {tmpdir, tmpdir.replace("/", "\\"), os.path.realpath(tmpdir)}
    home = os.path.expanduser("~")

    def fix(s):
        for v in variants:
            s = s.replace(v + "/", NEUTRAL + "\\").replace(v, NEUTRAL)
        s = re.sub(r"\b[A-Z]{2}\d{8}\b", "********", s)           # 시리얼 모양 (데모 IDN 에도 있음) 가림
        return s.replace(home, "C:\\Users\\bench")

    tops = [root] + [w for w in walk(root) if w.winfo_class() == "Toplevel"]
    for top in tops:
        for w in [top] + list(walk(top)):
            cls = w.winfo_class()
            try:
                if cls in ("Entry", "TEntry"):
                    s = w.get()
                    if fix(s) != s:
                        st = str(w.cget("state"))
                        w.configure(state="normal")
                        w.delete(0, "end")
                        w.insert(0, fix(s))
                        w.configure(state=st)
                elif cls == "Text":
                    s = w.get("1.0", "end-1c")
                    if fix(s) != s:
                        st = str(w.cget("state"))
                        w.configure(state="normal")
                        w.delete("1.0", "end")
                        w.insert("1.0", fix(s))
                        w.configure(state=st)
                else:
                    s = text_of(w)
                    if s is not None and fix(s) != s:
                        w.configure(text=fix(s))
            except Exception:
                continue


def scroll_canvas(w):
    """w 를 담은 스크롤 캔버스 또는 None. psu_layout 은 pack(in_=…) 으로 다시 놓으므로 위젯 부모가 아니라
    배치 부모 (pack/grid 의 in) 를 따라 올라감. 캔버스 안 틀은 Canvas 의 창 항목이라 위젯 부모로 이어짐"""
    p, seen = w, 0
    while p is not None and seen < 60:
        seen += 1
        nxt = None
        try:
            mgr = p.winfo_manager()
            if mgr == "pack":
                nxt = p.nametowidget(str(p.pack_info()["in"]))
            elif mgr == "grid":
                nxt = p.nametowidget(str(p.grid_info()["in"]))
        except Exception:
            nxt = None
        nxt = nxt if nxt is not None else p.master
        if nxt is not None and nxt.winfo_class() == "Canvas":
            return nxt
        p = nxt
    return None


def close_popups(root, keep=("surrogate_cmp",)):
    """떠 있는 다른 창 (전원 '순서 이상' 빨간 창 등) 을 닫음 → 닫은 수"""
    n = 0
    for w in list(root.winfo_children()):
        if w.winfo_class() == "Toplevel" and w.winfo_name() not in keep:
            try:
                w.destroy()
                n += 1
            except Exception:
                pass
    root.update()
    return n


def add_font_path(path=None):
    """이 파이썬의 Tk 는 Xft 없이 X 서버 글꼴만 쓴다 → 나눔고딕 폴더 (fonts.dir 있음) 를 Xvfb 글꼴 경로 뒤에 더함.
    한글 글자는 Tk 가 iso10646 글꼴에서 찾아 그린다. 폴더 · fonts.dir 이 없으면 아무것도 안 함"""
    import ctypes
    import ctypes.util
    path = path or os.path.expanduser("~/.local/share/fonts")
    if not os.path.exists(os.path.join(path, "fonts.dir")):
        print("글꼴 경로 더하지 않음 (%s/fonts.dir 없음) - 한글이 네모로 나올 수 있음" % os.path.basename(path))
        return False
    X = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
    X.XOpenDisplay.restype = ctypes.c_void_p
    X.XOpenDisplay.argtypes = [ctypes.c_char_p]
    X.XGetFontPath.restype = ctypes.POINTER(ctypes.c_char_p)
    X.XGetFontPath.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]
    X.XSetFontPath.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_char_p), ctypes.c_int]
    X.XFreeFontPath.argtypes = [ctypes.POINTER(ctypes.c_char_p)]
    X.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
    X.XCloseDisplay.argtypes = [ctypes.c_void_p]
    d = X.XOpenDisplay(os.environ.get("DISPLAY", "").encode() or None)
    if not d:
        return False
    X.XListFonts.restype = ctypes.POINTER(ctypes.c_char_p)
    X.XListFonts.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int, ctypes.POINTER(ctypes.c_int)]

    def has_nanum():
        d = X.XOpenDisplay(os.environ.get("DISPLAY", "").encode() or None)
        if not d:
            return False
        try:
            m = ctypes.c_int(0)
            X.XListFonts(d, b"*nanumgothic*", 5, ctypes.byref(m))
            return m.value > 0
        finally:
            X.XCloseDisplay(d)
    if has_nanum():
        return True
    # XSetFontPath 를 ctypes 로 부르면 이 환경에서 반영되지 않았음 → xset (X 사용자 도구) 으로 더함
    try:
        subprocess.run(["xset", "+fp", path], check=False, capture_output=True, timeout=20)
        subprocess.run(["xset", "fp", "rehash"], check=False, capture_output=True, timeout=20)
    except Exception as e:
        print("xset 실패: %s" % e)
    ok = has_nanum()
    print("한글 글꼴 (X 글꼴 경로): %s" % ("나눔고딕 있음" if ok else "없음 - 한글이 네모로 나올 수 있음"))
    return ok


FONT_KR, FONT_KR_MONO = "nanumgothic", "nanumgothiccoding"
_MONO = ("mono", "courier", "consolas", "coding", "fixed", "terminal")


def _kr_font(spec, root):
    """글꼴 지정 → 같은 크기 · 굵기의 나눔고딕 (그림용). 못 읽으면 None"""
    key = str(spec)
    if not key or FONT_KR_MONO in key:
        return None                                    # 이미 바꿈 (또는 기본값)
    cache = root.__dict__.setdefault("_kr_cache", {})
    if key in cache:
        return cache[key]
    # 글꼴 객체를 만들지 않고 (Tk 이름 글꼴이 쌓이면 느려짐) 지정 값을 읽음: ("가족", 크기, "bold") 모양이면 그대로,
    # 이름 있는 글꼴이면 font configure, 그 밖은 font actual
    size, bold = None, False
    try:
        parts = root.tk.splitlist(spec)
        if len(parts) >= 2 and re.match(r"^-?\d+$", str(parts[1])):
            size, bold = int(parts[1]), "bold" in [str(p) for p in parts[2:]]
        elif key in root.tk.splitlist(root.tk.call("font", "names")):
            size = int(root.tk.call("font", "configure", key, "-size"))
            bold = str(root.tk.call("font", "configure", key, "-weight")) == "bold"
        else:
            size = int(root.tk.call("font", "actual", spec, "-size"))
            bold = str(root.tk.call("font", "actual", spec, "-weight")) == "bold"
    except Exception:
        cache[key] = None
        return None
    size = size or 10
    # 이 Tk 의 X 글꼴은 비례 글꼴 글자 사이를 넓게 그려서 고정폭 나눔고딕코딩 하나로 그림.
    # 크기는 90 % (Windows '맑은 고딕' 보다 넓어 맨 위 막대가 넘치지 않게)
    sz = int(round(abs(size) * 0.9)) or 9
    sz = max(7, sz) if size > 0 else -max(9, sz)
    cache[key] = (FONT_KR_MONO, sz, "bold" if bold else "normal")
    return cache[key]


def korean_fonts(root):
    """그림을 찍기 전에만: 이 Tk (Xft 없음) 는 '맑은 고딕' · Arial 을 못 찾아 한글 없는 'fixed' 로 그림
    → 위젯 · ttk 스타일 · 이름 있는 글꼴을 같은 크기의 나눔고딕으로 바꿈 (프로그램 코드는 그대로)"""
    import tkinter.font as tkfont
    from tkinter import ttk
    for nm in ("TkDefaultFont", "TkTextFont", "TkHeadingFont", "TkMenuFont", "TkCaptionFont", "TkSmallCaptionFont",
               "TkIconFont", "TkTooltipFont", "TkFixedFont"):
        try:
            f = tkfont.nametofont(nm, root=root)
            if f.actual().get("family") != FONT_KR_MONO:
                sz = f.configure().get("size", 10) or 10
                f.configure(family=FONT_KR_MONO, size=int(sz * 0.9) if sz > 0 else sz)
        except Exception:
            pass
    st = ttk.Style(root)
    styles = set()
    tops = [root] + [w for w in walk(root) if w.winfo_class() == "Toplevel"]
    for w in [x for t in tops for x in [t] + list(walk(t))]:
        try:
            if isinstance(w, ttk.Widget):
                styles.add(str(w.cget("style")) or w.winfo_class())
                if "font" not in w.keys() or not str(w.cget("font")):
                    continue
            if "font" in w.keys():
                nf = _kr_font(w.cget("font"), root)
                if nf:
                    w.configure(font=nf)
            if w.winfo_class() == "Canvas":
                for it in w.find_all():
                    if w.type(it) == "text":
                        nf = _kr_font(w.itemcget(it, "font"), root)
                        if nf:
                            w.itemconfigure(it, font=nf)
        except Exception:
            continue
    for s in styles | {".", "TLabel", "TButton", "TCheckbutton", "TRadiobutton", "TEntry", "TCombobox", "Treeview",
                       "Treeview.Heading", "TLabelframe.Label", "TNotebook.Tab"}:
        try:
            spec = st.lookup(s, "font")
            if spec:
                nf = _kr_font(spec, root)
                if nf:
                    st.configure(s, font=nf)
        except Exception:
            continue


def estop_first(root):
    """그림용: Linux 글꼴이 넓어 맨 위 막대가 넘치면 맨 나중에 pack 한 [■ 긴급 정지 (Esc)] 가 자리를 못 받아 안 그려짐
    → 그 버튼만 막대의 첫 pack 순서로 옮겨 자리를 먼저 받게 함 (side='right' 그대로라 보이는 위치는 Windows 와 같은
    오른쪽 끝. 대신 넘친 만큼 왼쪽 줄의 끝 (테마 버튼 등) 이 잘림). 프로그램 코드는 그대로"""
    try:
        b = find(root, "긴급 정지 (Esc)", cls=("Button",))
    except LookupError:
        b = next((w for w in walk(root) if "긴급 정지 (Esc)" in (text_of(w) or "") and w.winfo_class() == "Button"),
                 None)
    if b is None:
        print("  긴급 정지 버튼 못 찾음")
        return False
    bar = b.master
    first = [w for w in bar.pack_slaves() if w is not b]
    if not first:
        return False
    info = b.pack_info()
    info.pop("in", None)
    b.pack_forget()
    b.pack(before=first[0], **info)
    return True


# ------------------------------------------------------------------ 찍기 · 표시
def grab_rect(box, path):
    sys.path.insert(0, TESTS)
    import ctypes
    import ctypes.util
    import numpy as np
    import xshot
    x0, y0, x1, y1 = [int(v) for v in box]
    w, h = x1 - x0, y1 - y0
    X = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
    X.XOpenDisplay.restype = ctypes.c_void_p
    X.XOpenDisplay.argtypes = [ctypes.c_char_p]
    X.XDefaultRootWindow.restype = ctypes.c_ulong
    X.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
    X.XGetImage.restype = ctypes.POINTER(xshot._XImage)
    X.XGetImage.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint,
                            ctypes.c_ulong, ctypes.c_int]
    X.XCloseDisplay.argtypes = [ctypes.c_void_p]
    d = X.XOpenDisplay(os.environ.get("DISPLAY", "").encode() or None)
    if not d:
        raise RuntimeError("X 디스플레이를 못 엶 (xvfb-run 으로 실행)")
    try:
        im = X.XGetImage(d, X.XDefaultRootWindow(d), x0, y0, w, h, 0xffffffff, 2)
        r = im.contents
        buf = ctypes.string_at(r.data, r.bytes_per_line * r.height)
        a = np.frombuffer(buf, np.uint8).reshape(r.height, r.bytes_per_line)[:, :w * 4].reshape(h, w, 4)
        rgb = np.ascontiguousarray(a[:, :, [2, 1, 0]])
    finally:
        X.XCloseDisplay(d)
    xshot._png(path, rgb)
    return path


class Shooter:
    def __init__(self, root, out_dir, tmpdir):
        self.root, self.out, self.tmp = root, out_dir, tmpdir
        self.made = []
        self.kr = KR_OK

    def shot(self, name, area, marks=(), app=None):
        """area = 화면 좌표 상자 · marks = [(번호, 상자)] → out/name.png"""
        import tkinter as tk
        if app is not None:
            try:
                app.status("")
            except Exception:
                pass
        scrub(self.root, self.tmp)
        if self.kr:
            korean_fonts(self.root)
        pump(self.root, 0.8)
        if self.kr:
            # 0.5 초 타이머가 글꼴을 '맑은 고딕' 으로 되돌리는 칸 (지금 장비 상태 줄) 이 있어 찍기 바로 전에 한 번 더
            korean_fonts(self.root)
            self.root.update_idletasks()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        x0, y0, x1, y1 = [int(v) for v in area]
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(sw, x1), min(sh, y1)
        if x1 - x0 < 10 or y1 - y0 < 10:
            raise RuntimeError("%s: 찍을 곳이 화면 밖 (%s)" % (name, (x0, y0, x1, y1)))
        raw = grab_rect((x0, y0, x1, y1), os.path.join(self.tmp, "_raw.png"))
        w, h = x1 - x0, y1 - y0
        top = tk.Toplevel(self.root)
        top.overrideredirect(True)
        top.geometry("%dx%d+0+0" % (w, h))
        cv = tk.Canvas(top, width=w, height=h, highlightthickness=0, bd=0)
        cv.pack()
        img = tk.PhotoImage(file=raw)
        cv.create_image(0, 0, image=img, anchor="nw")
        for no, b in marks:
            if b is None:
                print("  %s: 표시 %d 번 빠짐 (화면에 안 보임)" % (name, no))
                continue
            bx0, by0, bx1, by1 = b[0] - x0, b[1] - y0, b[2] - x0, b[3] - y0
            cv.create_rectangle(bx0, by0, bx1, by1, outline=RED, width=3)
            cx = min(max(bx0 - 4, 15), w - 15)
            cy = min(max(by0 - 4, 15), h - 15)
            cv.create_oval(cx - 13, cy - 13, cx + 13, cy + 13, fill=RED, outline="white", width=2)
            cv.create_text(cx, cy, text=str(no), fill="white", font=(FONT_KR_MONO if KR_OK else "fixed", 12, "bold"))
        top.lift()
        pump(self.root, 0.6)
        path = os.path.join(self.out, name + ".png")
        grab_rect((0, 0, w, h), path)
        top.destroy()
        img = None
        self.made.append((name, w, h, os.path.getsize(path)))
        print("그림: %s.png  %dx%d  %d KB" % (name, w, h, os.path.getsize(path) // 1024))
        sys.stdout.flush()
        return path


# ------------------------------------------------------------------ 화면별
def patch_dialogs(out):
    from tkinter import messagebox
    import pa_bench_monitor as bm
    shown = []
    for mb in (messagebox, bm.messagebox):
        for nm in ("showinfo", "showwarning", "showerror"):
            try:
                setattr(mb, nm, lambda *a, _n=nm, **k: shown.append([_n, str(a[1] if len(a) > 1 else a)]))
            except Exception:
                pass
        for nm in ("askyesno", "askokcancel"):
            try:
                setattr(mb, nm, lambda *a, **k: True)
            except Exception:
                pass
    return shown


def shots_main(out_dir):
    tmpdir = tempfile.mkdtemp(prefix="pabm_shots_")
    appdata = os.path.join(tmpdir, "appdata")
    os.makedirs(os.path.join(appdata, "PABenchMonitor"))
    with open(os.path.join(appdata, "PABenchMonitor", "settings.json"), "w", encoding="utf-8") as f:
        json.dump(DEMO_SETTINGS, f)
    os.environ["APPDATA"] = appdata
    sys.path.insert(0, ROOT)
    os.chdir(ROOT)
    import tkinter as tk
    from tkinter import filedialog
    import pa_bench_monitor_site2  # noqa: F401
    import pa_bench_monitor as bm
    global KR_OK
    KR_OK = add_font_path()
    root = tk.Tk()
    app = bm.BenchApp(root)
    shown = patch_dialogs(tmpdir)
    root.geometry("%dx%d+0+0" % GEOM)
    root._kr_ready = True
    pump(root, 3.0)
    S = Shooter(root, out_dir, tmpdir)
    P = app.psu_panel
    if KR_OK:
        # '지금 장비 상태' 줄은 0.5 초마다 font=("맑은 고딕", 9, …) 로 다시 설정됨 → 그 줄만 그림용 글꼴로 고정
        # (안 하면 글꼴이 오가며 왼쪽 칸 폭이 바뀌어 찍을 자리가 어긋남)
        for row in getattr(P, "det_rows", {}).values():
            def _cfg(cnf=None, _orig=row.configure, **kw):
                if "font" in kw:
                    kw["font"] = _kr_font(kw["font"], root) or kw["font"]
                return _orig(cnf, **kw)
            row.configure = row.config = _cfg
    win = rect(root)

    # 1. 시작 화면 (DPD 측정) - 모드 탭 · 긴급 정지 · 바이어스 칸
    app.set_view("dpd")
    pump(root, 2.0)
    vb = app.view_btns
    disc = find(root, "🔎 장비 검색", exact=True)
    estop_first(root)
    pump(root, 0.8)
    try:
        r_estop = rect(find(root, "긴급 정지 (Esc)"), 2)
    except LookupError:
        r_estop = None                                 # 맨 위 막대가 넘쳐 안 그려짐
    b_on = find(root, "바이어스 ON")
    b_off = find(root, "바이어스 OFF")
    top_h = max(rect(b_off)[3], r_estop[3] if r_estop else 0) + 14
    S.shot("01_start_top", (win[0], win[1], win[2], top_h),
           [(1, rect(vb["dpd"], 2)), (2, rect(vb["equip"], 2)), (3, rect(vb["psu"], 2)), (4, rect(disc, 2)),
            (5, r_estop), (6, union(rect(b_on), rect(b_off)))], app)

    # 2. DPD '측정 기록' 카드 제목 줄의 버튼 4 개 + 원래 버튼 줄 (엑셀 저장)
    dpd = app.dpd
    fr = dpd.model_io_frame
    rec = dpd.rec_card
    btns = {str(c.cget("text")): c for c in fr.winfo_children()}
    xl = find(rec, "엑셀 저장…", exact=True)
    r_rec = rect(rec)
    S.shot("02_dpd_record_buttons", (r_rec[0], r_rec[1], r_rec[2], min(r_rec[3], r_rec[1] + 150)),
           [(1, rect(btns["모델 저장…"], 2)), (2, rect(btns["모델 불러오기…"], 2)), (3, rect(btns["캡처 저장…"], 2)),
            (4, rect(btns["Surrogate 비교…"], 2)), (5, rect(xl, 2))], app)

    # 3. 장비 탭 - SMW200A 주소 칸 (demo)
    app.set_view("equip")
    pump(root, 1.0)
    nb = app.nb
    tabs = {nb.tab(t, "text").strip(): t for t in nb.tabs()}
    smw_tab = [t for k, t in tabs.items() if "SMW" in k][0]
    nb.select(smw_tab)
    pump(root, 1.0)
    e_smw = find_var_entry(root, app.var_smw_host)
    page = root.nametowidget(smw_tab)
    r_pg = rect(page)
    marks = [(1, rect(nb, 0)[:3] + (rect(nb)[1] + 28,)), (2, rect(e_smw, 3))]
    try:
        sbox = app.safety.boxes["smw"].frame
        marks.append((3, rect(sbox, 2)))
    except Exception:
        pass
    S.shot("03_equip_smw", (r_pg[0] - 4, rect(nb)[1] - 4, min(r_pg[2], r_pg[0] + 1150), min(r_pg[3], rect(nb)[1] + 720)),
           marks, app)

    # 4. 장비 탭 - '파워서플라이 연결 · SCPI' 의 Site2 주소 칸 (DEMO)
    psu_tab = [t for k, t in tabs.items() if "파워서플라이" in k][0]
    nb.select(psu_tab)
    pump(root, 1.0)
    P.var_e.set("DEMO + DEMO")
    P.var_n.set("N6705C=DEMO, DRV=DEMO, PK=DEMO, CA_CH=1, DA_CH=3")
    lf = find(root, "Site2 주소 (직접 입력", cls=("TLabelframe",))
    find(lf, "되돌리기 (지금 주소 다시 읽기)").invoke()
    pump(root, 0.5)
    ents = [w for w in walk(lf) if w.winfo_class() == "TEntry"]
    labels = {t: find(lf, t, exact=True) for t in ("Vdd 앞 장비 (먼저 올림)", "Vdd 뒤 장비", "N6705C (CA · 드라이버 앰프)",
                                                   "E3631A - DRV 게이트", "E3631A - PK 게이트", "CA 채널", "드라이버 앰프 채널")}

    def row_of(lbl, ent):
        return union(rect(lbl, 2), rect(ent, 2))
    r_lf = rect(lf)
    S.shot("04_site2_address", (r_lf[0] - 6, r_lf[1] - 6, r_lf[2] + 6, r_lf[3] + 6),
           [(1, union(row_of(labels["Vdd 앞 장비 (먼저 올림)"], ents[0]), row_of(labels["Vdd 뒤 장비"], ents[1]))),
            (2, rect(find(lf, "직렬 (+)"), 2)),
            (3, row_of(labels["N6705C (CA · 드라이버 앰프)"], ents[2])),
            (4, union(row_of(labels["E3631A - DRV 게이트"], ents[3]), row_of(labels["E3631A - PK 게이트"], ents[4]))),
            (5, union(row_of(labels["CA 채널"], ents[5]), row_of(labels["드라이버 앰프 채널"], ents[6]))),
            (6, union(rect(find(lf, "Vdd 연결 / 해제"), 2), rect(find(lf, "게이트 연결 / 해제"), 2)))], app)

    # 5. 🔎 장비 검색 (가짜 장비) - 검색 · 식별 (명령 미확인 · 안 됨) · 시리얼 끝 4자리 · 역할
    D = app.discovery
    app.set_view("discovery")
    pump(root, 0.8)
    D.backend = FakeBackend()
    D.var_lan.set("")
    D.start_scan()
    wait(root, lambda: not D.busy and D.rows, 20)
    D.hold_s = 0.1
    addrs = [r["addr"] for r in D.rows]
    for a in ("DEMO1", "DEMO5"):
        D.identify(addrs.index(a))
        wait(root, lambda: not D.busy, 10)
        pump(root, 0.3)
    pump(root, 0.5)
    grid = D.grid
    if KR_OK:
        # Linux 고정폭 글꼴은 넓어서 표가 창 밖으로 나감 → 그림에서만 표 글자를 작게 (식별 버튼 · 끝 4자리 열이 보이게)
        for w in grid.winfo_children():
            try:
                w.configure(font=(FONT_KR_MONO, 7))
            except Exception:
                pass
            # 칸 폭 (글자 수) 이 글보다 넓으면 글 길이로 줄임 (긴 '제안 역할' 은 줄바꿈 그대로)
            try:
                if w.winfo_class() == "TLabel":
                    cw = int(str(w.cget("width")) or 0)
                    txt = str(w.cget("text"))
                    if cw and txt and len(txt) < cw:
                        w.configure(width=max(4, len(txt) + 1))
            except Exception:
                pass
        pump(root, 0.8)
    tail_col = len(D.COLS) + 3
    tails = [w for w in grid.grid_slaves(column=tail_col) if int(w.grid_info()["row"]) > 0]
    i1, i5 = addrs.index("DEMO1"), addrs.index("DEMO5")
    r_tab = rect(grid)
    btn_scan, btn_apply = D.btn_scan, D.btn_apply
    head = rect(find(root, "🔎 장비 검색 (", cls=("TLabel",)))
    area = (head[0] - 8, head[1] - 8, min(win[2], r_tab[2] + 12), r_tab[3] + 50)
    role0 = [w for w in grid.grid_slaves(row=i1 + 1) if w.winfo_class() in ("TCombobox", "TMenubutton", "Menubutton")]
    marks = [(1, rect(btn_scan, 2)),
             (2, union(rect(D.id_btns[i1], 2), rect(D.id_notes[i1], 2))),
             (3, union(rect(D.id_btns[i5], 2), rect(D.id_notes[i5], 2))),
             (4, union(*[rect(t, 2) for t in tails]))]
    if role0:
        marks.append((5, rect(role0[0], 2)))
    marks.append((6, rect(btn_apply, 2)))
    S.shot("05_discovery", area, marks, app)

    # 6. 파워서플라이 화면 (새 배치) - 연결 전 (데모 Vdd 는 처음에 켜진 것으로 흉내 내 '순서 이상' 창이 뜨고,
    #    장비 칸에 데모 IDN 이 나오므로 배치 그림은 연결 전에 찍음)
    app.set_view("psu")
    pump(root, 1.5)
    s = app.safety
    L = app.psu_layout
    p_top = rect(L.top) if hasattr(L, "top") else rect(P.frame)
    st_estop = find(L.top if hasattr(L, "top") else root, "긴급 정지", cls=("Button",))
    st_off = find(L.top if hasattr(L, "top") else root, "OFF", cls=("Button",), exact=True)
    trend = P.trend_cv
    sbox = s.boxes["psu"].frame
    vdd2 = find(root, "Site2 Vdd 2 대", cls=("TLabelframe",))
    e_title = find(root, "E36155A", cls=("Label",), exact=True)          # 보이는 것만 (파워서플라이 화면)
    lamp = find(L.top if hasattr(L, "top") else root, "POWER SUPPLY", cls=("Label",))
    S.shot("06_psu_layout", (p_top[0], p_top[1], p_top[2], min(p_top[3], win[3] - 26)),
           [(1, rect(lamp, 2)), (2, rect(st_estop, 2)), (3, rect(st_off, 2)), (4, rect(trend, 1)),
            (5, rect(e_title, 3)), (6, rect(sbox, 1)), (7, rect(vdd2, 1))], app)

    # 8. Site2 Vdd 2 대 칸 (오른쪽 칸 맨 아래 → 그 칸을 끝까지 내림)
    cv_r = scroll_canvas(vdd2)
    if cv_r is not None:
        cv_r.yview_moveto(1.0)
        pump(root, 0.8)
    v2 = rect(vdd2)
    ents = [w for w in walk(vdd2) if w.winfo_class() == "TEntry"]
    S.shot("08_site2_vdd", (v2[0] - 6, v2[1] - 6, v2[2] + 6, v2[3] + 6),
           [(1, rect(ents[0], 2)), (2, rect(ents[1], 2)), (3, rect(ents[2], 2)), (4, rect(find(vdd2, "적용", exact=True), 2))],
           app)
    if cv_r is not None:
        cv_r.yview_moveto(0.0)
        pump(root, 0.5)

    # 7. 안전 설정 칸 - DEMO 전원 연결 (ON 은 누르지 않음) → 읽기. '순서 이상' 창은 닫고 찍음
    P.connect("e")
    wait(root, lambda: P.inst["e"] is not None and P.polling, 15)
    P.connect("n")
    wait(root, lambda: P.inst["e"] is not None and P.inst["n"] is not None, 15)
    pump(root, 3.0)
    s.read("psu", force=True)
    wait(root, lambda: s.boxes["psu"].dev_rows, 10)
    pump(root, 1.5)
    n_pop = close_popups(root)
    if n_pop:
        print("닫은 창 (데모 연결 뒤 '순서 이상' 등): %d 개" % n_pop)
    pump(root, 0.5)
    sb = rect(sbox)
    # 읽은 장비 줄이 길어 '프로그램 쪽' 은 칸 오른쪽 밖으로 밀림 → 그 쪽은 06 그림 ⑥ 에서 봄. 여기는 ① 버튼 · ② 장비 쪽만
    S.shot("07_safety_box", (sb[0] - 6, sb[1] - 6, sb[2] + 6, sb[3] + 6),
           [(1, rect(find(sbox, "새로 읽기"), 2)), (2, rect(s.boxes["psu"].lbl_dev, 2))], app)

    # 전원 연결 끊기 (그림만 찍음)
    for k in ("n", "e"):
        try:
            if P.inst.get(k) is not None:
                P.connect(k)
        except Exception:
            pass
    pump(root, 1.5)

    # 9. 데모 DPD → [모델 저장…] → [모델 불러오기…] (측정 표 'DPD OFF' · '불러온 모델')
    import dpd_model_ui
    app.set_view("dpd")
    pump(root, 1.5)
    dpd.v["model"].set("gmp")
    pump(root, 0.3)
    for k, v in (("n_sym", "8"), ("iters", "2"), ("aclr_src", "iq"), ("run_mode", "one"), ("sg_max_dbm", "20"), ("sg_dbm", "3")):
        dpd.v[k].set(v)
    dpd.v["auto_model"].set(False)
    dpd.start(True)
    pump(root, 0.5)
    wait(root, lambda: not dpd.worker, 300)
    mpath = os.path.join(tmpdir, "DPD_model_gmp_demo.npz")
    filedialog.asksaveasfilename = lambda *a, **k: mpath
    dpd_model_ui.save_model(dpd)
    dpd_model_ui.load_model(dpd, mpath, ask=False)
    pump(root, 0.5)
    wait(root, lambda: not dpd.worker, 300)
    pump(root, 1.0)
    r_rec = rect(rec)
    tree = dpd.tree
    S.shot("09_model_load_result", (r_rec[0], r_rec[1], r_rec[2], r_rec[3]),
           [(1, rect(btns["모델 저장…"], 2)), (2, rect(btns["모델 불러오기…"], 2)), (3, rect(tree, 1))], app)

    # 10. [캡처 저장…] → 주소 replay:<캡처> → 빨간 띠
    cpath = os.path.join(tmpdir, "DPD_capture_gmp_demo.npz")
    filedialog.asksaveasfilename = lambda *a, **k: cpath
    dpd_model_ui.save_capture(dpd)
    app.var_smw_host.set("replay:" + cpath)
    app.var_fsw_host.set("replay:" + cpath)
    pump(root, 2.0)
    mark = dpd.replay_mark
    r_rec = rect(rec)
    S.shot("10_replay_band", (r_rec[0], r_rec[1], r_rec[2], min(r_rec[3], rect(mark)[3] + 60)),
           [(1, rect(mark, 1)), (2, rect(btns["캡처 저장…"], 2))], app)
    app.var_smw_host.set("demo")
    app.var_fsw_host.set("demo")
    pump(root, 1.5)

    # 11. [Surrogate 비교…] 창 - 캡처 열기 · 학습 · 표 · 저장
    btns["Surrogate 비교…"].invoke()
    pump(root, 0.8)
    swin = root.children.get("surrogate_cmp")
    cw = swin.compare
    cw.open_capture(cpath)
    cw.train(block=False, auto=False)
    wait(root, lambda: cw.busy is None, 300)
    pump(root, 0.5)
    spath = os.path.join(tmpdir, "surrogate_demo.npz")
    filedialog.asksaveasfilename = lambda *a, **k: spath
    cw.save_surrogate()
    swin.geometry("1180x820+0+0")
    swin.lift()
    pump(root, 1.5)
    S.shot("11_surrogate_window", rect(swin),
           [(1, rect(find(swin, "캡처 열기…", exact=True), 2)), (2, rect(find(swin, "Surrogate 학습", exact=True), 2)),
            (3, rect(find(swin, "Surrogate 저장…", exact=True), 2)), (4, rect(cw.tree, 1))], app)
    cw.close()
    pump(root, 0.8)

    # 12. 주소 sim:<Surrogate> → 보라 띠
    app.var_smw_host.set("sim:" + spath)
    app.var_fsw_host.set("sim:" + spath)
    pump(root, 2.0)
    r_rec = rect(rec)
    S.shot("12_sim_band", (r_rec[0], r_rec[1], r_rec[2], min(r_rec[3], rect(mark)[3] + 60)), [(1, rect(mark, 1))], app)
    app.var_smw_host.set("demo")
    app.var_fsw_host.set("demo")
    pump(root, 1.5)

    with open(os.path.join(tmpdir, "_shown.json"), "w", encoding="utf-8") as f:
        json.dump(shown, f, ensure_ascii=False)
    if shown:
        print("뜬 창 (자동 답): %d 개" % len(shown))
        for s_ in shown:
            print("  ", s_[0], s_[1][:120].replace(tmpdir, NEUTRAL))
    try:
        root.destroy()
    except Exception:
        pass
    shutil.rmtree(tmpdir, ignore_errors=True)
    sys.stdout.flush()
    os._exit(0)


def shots_original_layout(out_dir):
    """features.json psu_layout=false → 원래 파워서플라이 배치 (비교용)"""
    tmpdir = tempfile.mkdtemp(prefix="pabm_shots_")
    appdata = os.path.join(tmpdir, "appdata")
    os.makedirs(os.path.join(appdata, "PABenchMonitor"))
    with open(os.path.join(appdata, "PABenchMonitor", "settings.json"), "w", encoding="utf-8") as f:
        json.dump(DEMO_SETTINGS, f)
    with open(os.path.join(appdata, "PABenchMonitor", "features.json"), "w", encoding="utf-8") as f:
        json.dump({"psu_layout": False}, f)
    os.environ["APPDATA"] = appdata
    sys.path.insert(0, ROOT)
    os.chdir(ROOT)
    import tkinter as tk
    import pa_bench_monitor_site2  # noqa: F401
    import pa_bench_monitor as bm
    global KR_OK
    KR_OK = add_font_path()
    root = tk.Tk()
    app = bm.BenchApp(root)
    patch_dialogs(tmpdir)
    root.geometry("%dx%d+0+0" % GEOM)
    root._kr_ready = True
    pump(root, 3.0)
    app.set_view("psu")
    pump(root, 2.0)
    S = Shooter(root, out_dir, tmpdir)
    win = rect(root)
    pw = find(root, "POWER SUPPLY", cls=("Label",))
    top_y = rect(pw)[1] - 12
    S.shot("06b_psu_original", (win[0], top_y, win[2], win[3] - 26), [], app)
    try:
        root.destroy()
    except Exception:
        pass
    shutil.rmtree(tmpdir, ignore_errors=True)
    sys.stdout.flush()
    os._exit(0)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out_dir = os.path.abspath(args[0]) if args else os.path.join(ROOT, "docs", "img")
    os.makedirs(out_dir, exist_ok=True)
    if "--part=main" in sys.argv:
        return shots_main(out_dir)
    if "--part=orig" in sys.argv:
        return shots_original_layout(out_dir)
    if not os.environ.get("DISPLAY"):
        print("DISPLAY 없음 - xvfb-run -a -s \"-screen 0 1920x1200x24\" 로 실행")
        return 1
    rc = 0
    for part in ("main", "orig"):                       # 설정이 달라 따로 띄움 (한 프로세스에 창 하나)
        r = subprocess.run([sys.executable, os.path.abspath(__file__), out_dir, "--part=" + part], timeout=1500)
        rc = rc or r.returncode
    return rc


if __name__ == "__main__":
    sys.exit(main())
