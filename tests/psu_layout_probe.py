# -*- coding: utf-8 -*-
"""파워서플라이 화면 새 배치 (psu_layout) 확인 - gui_probe.py (Site2) · gui_probe_site1.py (Site1) 가 같이 씀

check(app, root, e_addr, n_addr) → dict (JSON 으로 낼 수 있는 값만)
- 왼쪽 위 상태 칸의 [■ 긴급 정지] · [OFF] · [ON] · 램프 · 진행 글 · 이상 글, 전류 추이, E36155A 전류 숫자가
  그려졌는지 · 창 안인지 · 다른 위젯에 안 가렸는지 (가운데 점의 winfo_containing) · 글자 폭만큼 넓은지 · 왼쪽 칸인지
- 누르기: 연결 전 [OFF] → '먼저 연결' 경고 (원래 명령), 데모 연결 뒤 [■ 긴급 정지] → 확인 창에 '아니오' (전압을 안 바꿈)
  [ON] 은 누르지 않는다 (전압을 올리는 시험 안 함)
- 데모 주소로 연결 → 계속 읽기 · 추이 점이 늘어나는지
"""
import time


def _pump(root, sec):
    t = time.time()
    while time.time() - t < sec:
        root.update()
        time.sleep(0.02)


def _wait(root, cond, sec):
    t = time.time()
    while time.time() - t < sec:
        root.update()
        if cond():
            return True
        time.sleep(0.02)
    return False


def _vis(w, right_x=None):
    """[그려짐, 창 안, 안 가림, 폭 >= 필요 폭, 왼쪽 칸 (오른쪽 칸 시작 x 보다 왼쪽), 글]"""
    try:
        w.update_idletasks()
        top = w.winfo_toplevel()
        x, y, ww, hh = w.winfo_rootx(), w.winfo_rooty(), w.winfo_width(), w.winfo_height()
        tx, ty = top.winfo_rootx(), top.winfo_rooty()
        inside = x >= tx and y >= ty and x + ww <= tx + top.winfo_width() + 1 and y + hh <= ty + top.winfo_height() + 1
        hit = w.winfo_containing(x + ww // 2, y + hh // 2)
        uncovered = hit is not None and (hit is w or str(hit).startswith(str(w) + "."))
        left = right_x is None or x + ww <= right_x + 1
        text = str(w.cget("text")) if "text" in w.keys() else ""
        return [bool(w.winfo_ismapped()), bool(inside), bool(uncovered), ww >= w.winfo_reqwidth(), bool(left), text]
    except Exception as e:
        return [False, False, False, False, False, "오류 %s" % e]


def check(app, root, e_addr, n_addr):
    from tkinter import messagebox
    out = {}
    L = getattr(app, "psu_layout", None)
    out["layout"] = L is not None
    P = app.psu_panel
    app.set_view("psu")
    _pump(root, 1.0)
    if L is None:
        return out
    rx = L.right_sf.winfo_rootx()
    out["right_x"] = rx
    out["outer_scroll"] = bool(L.sfl.vsb.winfo_ismapped())          # 바깥 칸이 스크롤되면 상태 칸이 밀려 올라감 (안 돼야)
    old = P.lbl_det_prob.cget("text")
    P.lbl_det_prob.configure(text="⚠ 시험 이상 글")                    # 이상 글이 나올 자리 (빈 글이면 높이 0 이라)
    _pump(root, 0.3)
    w = dict(estop=L.estop, off=L.power_buttons["OFF"], on=L.power_buttons["ON"], lamp=P.lamp, seq=P.lbl_seq,
             warn=P.lbl_det_prob, trend=P.trend_cv, e_im=P.e_vals["im"])
    out["vis"] = {k: _vis(v, rx) for k, v in w.items()}
    out["vis_n_leds"] = {str(c): _vis(b, rx) for c, b in P.n_leds.items()}    # N6705C 채널별 On/Off
    out["vis_e_led"] = _vis(P.e_led, rx)
    out["geometry"] = root.winfo_geometry()
    out["vis_safety"] = _vis(app.safety.boxes["psu"].frame) if getattr(app, "safety", None) else None
    out["safety_right"] = bool(getattr(app, "safety", None)) and app.safety.boxes["psu"].frame.winfo_rootx() >= rx - 1
    out["settings_right"] = L.settings_box.winfo_rootx() >= rx - 1
    out["off_color"] = str(L.power_buttons["OFF"].cget("bg")).lower()
    out["estop_color"] = str(L.estop.cget("bg")).lower()
    P.lbl_det_prob.configure(text=old)
    # 상태 칸 · 안전 칸 버튼 잘림 (글자 폭 · 칸 오른쪽 끝)
    clip = []
    boxes = [L.status] + ([app.safety.boxes["psu"].frame] if getattr(app, "safety", None) else [])
    for box in boxes:
        stack = list(box.winfo_children()) if box is not L.status else list(L.status_ws)
        bx = box.winfo_rootx() + box.winfo_width()
        while stack:
            c = stack.pop()
            stack.extend(c.winfo_children())
            if c.winfo_class() in ("Button", "TButton") and c.winfo_ismapped():
                clip.append([str(c.cget("text")), c.winfo_width(), c.winfo_reqwidth(), c.winfo_rootx() + c.winfo_width(), bx])
    out["clip"] = clip
    # 누르기 (원래 명령 그대로인지): 확인 · 경고 창은 기록만
    import psu_panel
    shown = []
    boxes = [messagebox] + ([psu_panel.messagebox] if psu_panel.messagebox is not messagebox else [])
    saved = [(b, nm, b.__dict__.get(nm)) for b in boxes for nm in ("showwarning", "showinfo", "showerror", "askyesno")]

    def rec(nm, a, k, ret=None):
        msg = k.get("message", a[1] if len(a) > 1 else (a[0] if a else ""))
        shown.append([nm, str(msg)])
        return ret
    for b in boxes:                       # 모듈 (tkinter.messagebox) · 객체 (Bench 의 CenteredMessageBox) 모두
        for nm in ("showwarning", "showinfo", "showerror"):
            setattr(b, nm, lambda *a, _n=nm, **k: rec(_n, a, k))
        b.askyesno = lambda *a, **k: rec("askyesno", a, k, False)
    try:
        L.power_buttons["OFF"].invoke()
        _pump(root, 0.3)
        out["off_pressed"] = list(shown)
        P.var_e.set(e_addr)
        P.var_n.set(n_addr)
        # 하나씩 연결 (둘을 한꺼번에 부르면 두 연결 작업이 각자 '계속 읽기' 켜기를 보내 서로 끌 수 있음 - 원래 동작, 사람은 하나씩 누름)
        P.connect("e")
        _wait(root, lambda: P.inst["e"] is not None and P.polling, 15)
        P.connect("n")
        out["connected"] = _wait(root, lambda: P.inst["e"] is not None and P.inst["n"] is not None, 15)
        _pump(root, 0.5)
        _wait(root, lambda: len(P.trend) > 3, 10)
        n0 = len(P.trend)
        _pump(root, 2.0)
        out["trend_n"] = [n0, len(P.trend)]
        out["polling"] = bool(P.polling)
        out["e_im"] = str(P.e_vals["im"].cget("text"))
        out["trend_items"] = len(P.trend_cv.find_all())
        n_shown = len(shown)
        L.estop.invoke()
        _pump(root, 0.3)
        out["estop_pressed"] = shown[n_shown:]
        out["seq_running"] = bool(P.seq_running)
        out["vis_after"] = {k: _vis(v, rx) for k, v in w.items() if k in ("estop", "off", "trend", "e_im")}
    finally:
        for b, nm, fn in saved:
            if fn is None:
                try:
                    delattr(b, nm)
                except AttributeError:
                    pass
            else:
                setattr(b, nm, fn)
    return out
