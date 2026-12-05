# -*- coding: utf-8 -*-
"""파워서플라이 화면 배치 바꾸기 (스위치 psu_layout, 기본 켬) - 주인 요청: 감시는 왼쪽, 설정은 오른쪽

  왼쪽 (감시): POWER SUPPLY 상태 칸 (램프 · ■ 긴급 정지 · 작은 [ON] [ON + 측정] [OFF] · 진행 글 · 지금 장비 상태 ·
              이상 글 · 단계 칩) 이 맨 위에 늘 보이고, 그 아래 E36155A · N6705C 화면 (전압 · 전류 · 출력) 과 Vdd 전류 추이
              (이 아래 칸만 따로 스크롤)
  오른쪽 (설정): 🛡 안전 설정 칸 · 바이어스 설정 (기본값 · 목표 전류 · 이상 판정) · 한 단계씩 (디버그) ·
              제어 잠금 · 안전 한계 · Site2 Vdd 2 대 (따로 스크롤)

원칙
- psu_panel.py · pa_bench_monitor.py · site2.py · ext_psu.py 는 고치지 않는다. 있는 위젯을 pack/grid 로 다시 놓기만 한다.
  (tkinter 는 위젯 부모를 바꿀 수 없으므로 '부모 또는 그 자손' 틀 안에 다시 놓음: pack(in_=…))
  위젯을 새로 만들어 값을 복사하지 않는다 → 전류 읽기 · 추이 · 이상 감시 · 바이어스 순서는 원래 객체 그대로 돈다.
- [ON] [OFF] [■ 긴급 정지] 는 원래 버튼 그대로 (같은 명령 → 바이어스 순서 그대로). 글씨만 작게, [OFF] 는 빨강.
- 실패하면 바꾼 것을 모두 되돌려 원래 배치로 뜬다 (feature_ui._do 처럼 로그만 남김).
- 스위치 psu_layout=false 면 부르지 않음 (원래 배치).

붙이는 곳: feature_ui.attach_extras → apply(app) (안전 설정 칸보다 먼저). safety_ui 는 app.psu_layout 이 있으면
그 칸을 오른쪽 맨 위에 둔다 (add_setting).
"""
import tkinter as tk
from tkinter import ttk

BG = "#263238"                     # 원래 POWER SUPPLY 칸 색 (psu_panel.build_power_menu)
OFF_BG, OFF_ACT = "#c62828", "#e53935"
SMALL_FONT = ("Arial", 10, "bold")
SMALL_FONT_KO = ("맑은 고딕", 9, "bold")
LEFT_MIN_W = 600                   # 왼쪽 (감시) 최소 폭 - E36155A · N6705C 화면이 안 잘리게
HINT_WRAP = 560
TREND_H = 96                       # Vdd 전류 추이 높이 (원래 140)
LOW_H = 60                        # 스크롤 칸이 요구하는 높이 (창 높이에 맞추고 넘치면 스크롤)


def _packs(master):
    out = []
    for w in master.pack_slaves():
        info = dict(w.pack_info())
        info.pop("in", None)
        out.append((w, info))
    return out


def _opts(info, **force):
    d = {k: info[k] for k in ("side", "fill", "expand", "padx", "pady", "ipadx", "ipady", "anchor") if k in info}
    d.update(force)
    return d


class Layout:
    def __init__(self, app):
        self.app = app
        self.undo = []             # 되돌리기 (거꾸로 부름)
        self.status = None         # 왼쪽 위 상태 칸 (긴급 정지 · ON/OFF · 상태)
        self.right_sf = self.right = None   # 오른쪽 설정 칸 (ScrollFrame, 그 body)
        self.settings_box = None   # 오른쪽 안 바이어스 설정 칸 (설정 제목 · 설정 · 한 단계씩)
        self.power_buttons = {}    # 'ON' · 'ON + 측정' · 'OFF' → 원래 버튼
        self.estop = None

    # ------------------------------------------------------------ 찾기 (모두 찾은 뒤에만 바꿈 - 못 찾으면 그대로)
    def find(self):
        app = self.app
        P = self.P = app.psu_panel
        self.pw, self.sfr = app.psu_pw, app.psu_sfr
        self.sfl = P.box_left.master.master          # ScrollFrame (body → canvas → ScrollFrame)
        if not (hasattr(self.sfl, "vsb") and getattr(self.sfl, "body", None) is P.box_left and hasattr(self.sfr, "vsb")):
            raise LookupError("파워서플라이 화면 스크롤 틀 모양이 다름")
        if str(self.sfr) not in [str(p) for p in self.pw.panes()]:
            raise LookupError("장비 화면 칸이 나눔 칸에 없음")
        top = self.top = P.lamp.master.master        # POWER SUPPLY 칸
        if top.master is not P.box_left:
            raise LookupError("POWER SUPPLY 칸 위치가 다름")
        row = P.lamp.master
        kids = top.winfo_children()
        row2 = [c for c in kids if c.winfo_class() == "Frame" and any(
            b.winfo_class() == "Button" and str(b.cget("text")) == "OFF" for b in c.winfo_children())]
        if len(row2) != 1:
            raise LookupError("[ON] [OFF] 줄 %d 개" % len(row2))
        for b in row2[0].winfo_children():
            if b.winfo_class() == "Button":
                self.power_buttons[str(b.cget("text"))] = b
        if "ON" not in self.power_buttons or "OFF" not in self.power_buttons:
            raise LookupError("[ON] · [OFF] 버튼 없음")
        es = [b for b in row.winfo_children() if b.winfo_class() == "Button" and "긴급 정지" in str(b.cget("text"))]
        if len(es) != 1:
            raise LookupError("[■ 긴급 정지] 버튼 %d 개" % len(es))
        self.estop = es[0]
        det, steps, dbg, g = P.lbl_det.master.master, P.step_lbls[0].master, P.btn_next.master.master, P.lbl_preset.master
        hdr = [c for c in kids if c.winfo_class() == "Label" and str(c.cget("text"))[2:4] == "설정"]
        if len(hdr) != 1:
            raise LookupError("설정 접기 제목 %d 개" % len(hdr))
        for w in (det, steps, dbg, g, P.lbl_seq):
            if w.master is not top:
                raise LookupError("POWER SUPPLY 칸 안 위젯 모양이 다름")
        self.g = g
        self.setting_ws = [hdr[0], g, dbg]
        known = {str(w) for w in self.setting_ws}
        # 나머지 (램프 줄 · ON/OFF 줄 · 진행 글 · 지금 장비 상태 · 단계 칩, 나중에 더해진 것도) 는 감시 칸에 원래 차례로
        self.status_ws = [w for w in top.pack_slaves() if str(w) not in known]
        if row not in self.status_ws or row2[0] not in self.status_ws:
            raise LookupError("긴급 정지 · ON/OFF 줄이 안 보이는 상태")
        hint = [c for c in self.sfr.body.winfo_children() if c.winfo_class() == "TLabel"
                and str(c.cget("text")).strip().startswith("다이얼")]
        self.hint = hint[0] if hint else None

    # ------------------------------------------------------------ 되돌리기
    def rollback(self):
        for fn in reversed(self.undo):
            try:
                fn()
            except Exception:
                pass
        self.undo = []

    def _keep_cfg(self, w, *keys):
        old = {k: w.cget(k) for k in keys}
        self.undo.append(lambda: w.configure(**old))

    # ------------------------------------------------------------ 바꾸기
    def build(self):
        app, P, top = self.app, self.P, self.top
        left_packs, top_packs = _packs(P.box_left), _packs(top)
        self.left_rest = [w for w, _i in left_packs if w is not top]   # 제어 잠금 · 안전 한계 · Site2 Vdd 2 대 …
        infos = dict((str(w), i) for w, i in left_packs + top_packs)

        def restore_packs():                         # 원래 pack 차례 그대로
            for w, _i in left_packs + top_packs:
                try:
                    w.grid_forget()
                    w.pack_forget()
                except tk.TclError:
                    pass
            for w, i in top_packs:
                w.pack(in_=top, **i)
            for w, i in left_packs:
                w.pack(in_=P.box_left, **i)
        self.undo.append(restore_packs)
        self._keep_cfg(top, "bg", "bd", "relief")
        for w, _i in left_packs + top_packs:
            w.pack_forget()
        top.configure(bg=ttk.Style().lookup("TFrame", "background") or top.cget("bg"), bd=0, relief="flat")
        top.pack(in_=P.box_left, side="top", fill="both", expand=True)
        # 새 틀 3 개 (모두 POWER SUPPLY 칸의 자식): 오른쪽 스크롤 칸 · 왼쪽 위 상태 칸 · 오른쪽 안 바이어스 설정 칸
        rs = app.scrollframe(top, bgkey="bg", horizontal=False)
        rs.max_h = LOW_H
        self.right_sf, self.right = rs, rs.body
        st = self.status = tk.Frame(top, bg=BG, bd=2, relief="ridge", name="psu_status")
        sb = self.settings_box = tk.Frame(top, bg=BG, bd=2, relief="ridge", name="psu_bias_settings")
        self.undo.append(lambda: [x.destroy() for x in (sb, st, rs)])
        self.undo.append(lambda: rs in app.__dict__.get("_scrollframes", []) and app._scrollframes.remove(rs))
        for w in self.status_ws:
            w.pack(in_=st, **_opts(infos[str(w)]))
        for w in self.setting_ws:
            if str(w) in infos:                       # 접혀 있던 설정은 그대로 (제목을 누르면 제목 다음에 펼침)
                w.pack(in_=sb, **_opts(infos[str(w)]))
        sb.pack(in_=self.right, side="top", fill="x", padx=8, pady=(6, 4))
        for w in self.left_rest:
            w.pack(in_=self.right, **_opts(infos[str(w)], fill="x", padx=8))
        # 같은 부모 안에서 새 틀이 나중에 만들어져 위에 쌓이므로 담는 틀 → 옮긴 위젯 차례로 위로 (접힌 설정도 펼칠 때 보이게)
        for w in [st, sb] + self.status_ws + self.setting_ws + self.left_rest:
            w.lift()
        # Vdd 전류 추이를 장비 화면 위 (상태 칸 바로 아래) 로: 스크롤하지 않아도 늘 보이게 (같은 부모 안 차례만 바꿈)
        tr = getattr(P, "trend_cv", None)
        tr = tr.master if tr is not None else None
        if tr is not None and tr.master is self.sfr.body and tr.winfo_manager() == "pack":
            sl = self.sfr.body.pack_slaves()
            if sl and sl[0] is not tr:
                body_packs = _packs(self.sfr.body)

                def restore_body():
                    for w, _i in body_packs:
                        w.pack_forget()
                    for w, i in body_packs:
                        w.pack(in_=self.sfr.body, **i)
                self.undo.append(restore_body)
                tr.pack_configure(before=sl[0])
            self.trend_frame = tr
            self._keep_cfg(P.trend_cv, "height")         # 조금 낮게 → 창이 낮아도 (1560 x 900) E36155A 전압 · 전류 숫자까지 보임
            P.trend_cv.configure(height=TREND_H)
        # N6705C 채널별 [On/Off] 줄 (다이얼 · 입력 칸 포함) 을 채널 숫자 칸 위로 (같은 장비 칸 안 차례만):
        # 창이 1920 x 1160 일 때 스크롤 없이 채널별 끄기가 보이게
        keys = P.n_leds[1].master
        npnl = keys.master
        scr = P.lbl_n_idn.master
        if scr.master is npnl and keys.winfo_manager() == "pack" and scr.winfo_manager() == "pack":
            n_packs = _packs(npnl)

            def restore_npnl():
                for w, _i in n_packs:
                    w.pack_forget()
                for w, i in n_packs:
                    w.pack(in_=npnl, **i)
            self.undo.append(restore_npnl)
            keys.pack_configure(before=scr, pady=(2, 4))
        # 왼쪽 아래: 장비 화면 칸 (E36155A · N6705C · 추이) 을 나눔 칸에서 빼서 상태 칸 아래로
        self.pw.forget(self.sfr)
        self.undo.append(self._readd_sfr)
        old_mh = getattr(self.sfr, "max_h", None)
        self.undo.append(lambda: setattr(self.sfr, "max_h", old_mh))
        self.sfr.max_h = LOW_H
        if self.hint is not None:
            self._keep_cfg(self.hint, "wraplength")
            self.hint.configure(wraplength=HINT_WRAP)
        # 작은 ON/OFF · 빨간 OFF (같은 버튼 · 같은 명령)
        for t, b in self.power_buttons.items():
            self._keep_cfg(b, "font", "bd", "bg", "activebackground")
            b.configure(font=SMALL_FONT if t in ("ON", "OFF") else SMALL_FONT_KO, bd=2)
        self.power_buttons["OFF"].configure(bg=OFF_BG, activebackground=OFF_ACT)
        top.columnconfigure(0, weight=1, minsize=LEFT_MIN_W)
        top.columnconfigure(1, weight=1)
        top.rowconfigure(1, weight=1)
        self.undo.append(lambda: (top.columnconfigure(0, weight=0, minsize=0), top.columnconfigure(1, weight=0),
                                  top.rowconfigure(1, weight=0)))
        st.grid(row=0, column=0, sticky="new", padx=(8, 4), pady=(8, 4))
        self.sfr.grid(in_=top, row=1, column=0, sticky="nsew", pady=(0, 4))
        rs.grid(row=0, column=1, rowspan=2, sticky="nsew", padx=(4, 0), pady=(2, 4))
        self.sfr.lift()
        # 휠: 마우스 아래 칸 (왼쪽 장비 화면 · 오른쪽 설정) 을 스크롤
        for sf in (self.sfl, self.sfr, rs):
            old = sf.__dict__.get("_wheel")
            sf._wheel = self._wheel
            self.undo.append(lambda sf=sf, old=old: sf.__dict__.pop("_wheel", None) if old is None
                             else setattr(sf, "_wheel", old))

    def _readd_sfr(self):
        try:
            self.sfr.grid_forget()
        except tk.TclError:
            pass
        if str(self.sfr) not in [str(p) for p in self.pw.panes()]:
            self.pw.add(self.sfr, weight=1)

    def _wheel(self, e):
        if isinstance(e.widget, (ttk.Combobox, ttk.Treeview, tk.Listbox)):
            return
        try:
            x, y = self.top.winfo_pointerxy()
        except tk.TclError:
            return
        n = -1 if (getattr(e, "delta", 0) > 0 or getattr(e, "num", 0) == 4) else 1
        for sf in (self.sfr, self.right_sf, self.sfl):
            try:
                x0, y0 = sf.winfo_rootx(), sf.winfo_rooty()
                if (sf.winfo_ismapped() and sf.vsb.winfo_ismapped() and x0 <= x < x0 + sf.winfo_width()
                        and y0 <= y < y0 + sf.winfo_height()):
                    sf.cv.yview_scroll(n * 2, "units")
                    return
            except tk.TclError:
                continue

    # ------------------------------------------------------------ 다른 칸을 오른쪽 설정 쪽에 (safety_ui)
    def add_setting(self, w, first=False):
        """w (부모가 P.box_left 또는 그 자손 쪽 위젯) 를 오른쪽 설정 칸에 놓음. first = 맨 위"""
        try:
            info = dict(w.pack_info())
        except tk.TclError:
            info = {}
        w.pack_forget()
        opts = _opts(info, fill="x", padx=8)
        kids = self.right.pack_slaves()
        if first and kids:
            opts["before"] = kids[0]
        w.pack(in_=self.right, **opts)
        w.lift()


def apply(app, log=None):
    """새 배치 적용 → Layout (app.psu_layout) 또는 None (실패 → 원래 배치로 되돌림, 이유는 log 로)"""
    L = Layout(app)
    try:
        L.find()
    except Exception as e:
        if log:
            log("배치 바꾸지 못함: 파워서플라이 화면 (%s: %s) → 원래 배치" % (type(e).__name__, e))
        return None
    try:
        L.build()
        app.root.update_idletasks()
    except Exception as e:
        L.rollback()
        if log:
            log("배치 바꾸지 못함: 파워서플라이 화면 (%s: %s) → 원래 배치로 되돌림" % (type(e).__name__, e))
        return None
    app.psu_layout = L
    if log:
        log("배치 바꿈: 파워서플라이 화면 (왼쪽 감시 · 오른쪽 설정)")
    return L
