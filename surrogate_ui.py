# -*- coding: utf-8 -*-
"""Surrogate PA 비교 창 (dpd-only 4단계) - 같은 보낸 신호에 대해 Surrogate 예측 vs 실측 (캡처) 을 나란히

붙이는 곳: dpd_model_ui.attach 가 model_io 버튼 줄에 [Surrogate 비교…] 를 붙이고, 누르면 open_window(dpd).
pa_dpd_tester.py 는 고치지 않는다 (그래프는 그 Plot 위젯을 빌려 씀).

창 안:
- [캡처 열기…] [Surrogate 학습] [Surrogate 열기…] [Surrogate 저장…] + 상태 줄
- 그래프 3 개: AM/AM · AM/PM · 스펙트럼. DPD 전 (OFF) 과 고른 DPD 후 쌍, 실측 = 실선 · 예측 = 점선
- 표: 쌍마다 ACLR L/U · EVM · Pout (실측 · 예측 · 차이) + 모델 오차 (NMSE · AM/AM · AM/PM).
  차이가 허용 (TOL) 보다 크면 그 줄을 빨갛게 · 차이 앞에 ▲.
DPD 후 쌍의 '예측' = 그 실행에서 SMW 로 보낸 신호 (같은 DPD 계수로 만든 신호) 를 Surrogate 에 넣은 출력.
"""
import os
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import numpy as np

import dpd_core as C
import dpd_capture_io as CIO
import surrogate_pa as S

APP = "PA DPD Tester"
WIN_NAME = "surrogate_cmp"
TITLE = "Surrogate PA 비교 (예측 vs 실측)"
TOL = {"ACLR L": 1.0, "ACLR U": 1.0, "EVM": 0.5, "Pout": 0.3, "NMSE": -30.0, "AM/AM": 0.3, "AM/PM": 2.0}
UNIT = {"ACLR L": "dBc", "ACLR U": "dBc", "EVM": "%", "Pout": "dBm", "NMSE": "dB", "AM/AM": "dB rms", "AM/PM": "° rms"}
COL_OFF, COL_DPD = "#e53935", "#1e88e5"
BIG_BG = "#ffcdd2"


def _plot_cls(dpd):
    m = sys.modules.get(type(dpd).__module__)
    P = getattr(m, "Plot", None)
    if P is None:
        import pa_dpd_tester
        P = pa_dpd_tester.Plot
    return P


def _finite(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    ok = np.isfinite(x) & np.isfinite(y)
    return x[ok].tolist(), y[ok].tolist()


def table_rows(cmp_list):
    """비교 결과 → 표 줄 [(구분, 쌍, 항목, 실측, 예측, 차이, 큼?)]"""
    out = []
    for r in cmp_list:
        kind = "DPD 전" if r["i"] == 0 or "OFF" in str(r.get("label")) else "DPD 후"
        lab = str(r.get("label") or r["i"])
        for nm, key, fmt in (("ACLR L", "aclr_l", "%.2f"), ("ACLR U", "aclr_u", "%.2f"),
                             ("EVM", "evm", "%.3f"), ("Pout", "pout", "%.2f")):
            m_, p_ = r["meas"][key], r["pred"][key]
            d = p_ - m_
            out.append((kind, lab, "%s (%s)" % (nm, UNIT[nm]), fmt % m_, fmt % p_, "%+.2f" % d, abs(d) > TOL[nm]))
        out.append((kind, lab, "NMSE (dB)", "", "", "%.1f" % r["nmse_db"], r["nmse_db"] > TOL["NMSE"]))
        out.append((kind, lab, "AM/AM 오차 (dB rms)", "", "", "%.3f" % r["amam_rms_db"], r["amam_rms_db"] > TOL["AM/AM"]))
        out.append((kind, lab, "AM/PM 오차 (° rms)", "", "", "%.2f" % r["ampm_rms_deg"], r["ampm_rms_deg"] > TOL["AM/PM"]))
    return out


class CompareWindow:
    def __init__(self, dpd):
        self.dpd = dpd
        self.cap = None
        self.sur = None
        self.cmp = []
        self.busy = None
        root = dpd.root.winfo_toplevel()
        self.top = tk.Toplevel(root, name=WIN_NAME)
        self.top.title(TITLE)
        self.top.geometry("1180x820")
        self.top.compare = self
        P = _plot_cls(dpd)
        bar = ttk.Frame(self.top, padding=(8, 6))
        bar.pack(side="top", fill="x")
        ttk.Button(bar, text="캡처 열기…", command=self.open_capture).pack(side="left")
        ttk.Button(bar, text="Surrogate 학습", command=self.train).pack(side="left", padx=(4, 0))
        ttk.Button(bar, text="Surrogate 열기…", command=self.open_surrogate).pack(side="left", padx=(4, 0))
        ttk.Button(bar, text="Surrogate 저장…", command=self.save_surrogate).pack(side="left", padx=(4, 0))
        ttk.Label(bar, text="  DPD 후 쌍:").pack(side="left")
        self.var_pair = tk.StringVar(value="")
        self.cb = ttk.Combobox(bar, textvariable=self.var_pair, state="readonly", width=14, values=[])
        self.cb.pack(side="left")
        self.cb.bind("<<ComboboxSelected>>", lambda e: self.draw())
        self.var_status = tk.StringVar(value="캡처 파일 (DPD 화면 [캡처 저장…]) 을 열고 Surrogate 를 학습하거나 저장한 Surrogate 를 여세요.")
        ttk.Label(self.top, textvariable=self.var_status, padding=(8, 0), anchor="w").pack(side="top", fill="x")
        self.var_info = tk.StringVar(value="")
        ttk.Label(self.top, textvariable=self.var_info, padding=(8, 0), anchor="w", foreground="#555555").pack(side="top", fill="x")
        pw = ttk.Frame(self.top, padding=(8, 4))
        pw.pack(side="top", fill="both", expand=True)
        self.p_amam = P(pw, "AM/AM (실선 실측 · 점선 예측)", "입력 (최고 기준 dB)", "이득 dB", height=260)
        self.p_ampm = P(pw, "AM/PM", "입력 (최고 기준 dB)", "위상 °", height=260)
        self.p_spec = P(pw, "스펙트럼", "MHz", "dB", height=260)
        for j, p in enumerate((self.p_amam, self.p_ampm, self.p_spec)):
            p.grid(row=0, column=j, sticky="nsew", padx=2)
            pw.columnconfigure(j, weight=1)
        pw.rowconfigure(0, weight=1)
        tf = ttk.Frame(self.top, padding=(8, 4, 8, 8))
        tf.pack(side="top", fill="both", expand=True)
        cols = ("kind", "pair", "item", "meas", "pred", "diff")
        self.tree = ttk.Treeview(tf, columns=cols, show="headings", height=12, name="table")
        for c, t, w in zip(cols, ("구분", "쌍", "항목", "실측", "Surrogate 예측", "차이 (예측−실측)"),
                           (70, 80, 170, 100, 110, 130)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="w" if c in ("kind", "pair", "item") else "e")
        self.tree.tag_configure("big", background=BIG_BG, foreground="#b71c1c")
        sb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.var_big = tk.StringVar(value="")
        ttk.Label(self.top, textvariable=self.var_big, padding=(8, 0, 8, 6), foreground="#b71c1c").pack(side="top", fill="x")
        self.top.protocol("WM_DELETE_WINDOW", self.close)

    # -------------------------------------------------------------- 파일
    def _initialdir(self):
        return (getattr(self.dpd, "s", None) or {}).get("save_dir") or None

    def open_capture(self, path=None):
        if path is None:
            path = filedialog.askopenfilename(parent=self.top, title="캡처 열기", initialdir=self._initialdir(),
                                              filetypes=[("DPD 캡처", "*" + CIO.FILE_EXT), ("모든 파일", "*.*")])
        if not path:
            return None
        try:
            self.cap = CIO.load(path)
        except CIO.CaptureFileError as e:
            messagebox.showerror(APP, "캡처 파일을 못 읽음:\n%s" % e, parent=self.top)
            return None
        self._log("Surrogate 비교: 캡처 %s · %s" % (os.path.basename(path), self.cap.summary()))
        self.var_status.set("캡처: %s" % self.cap.summary())
        labs = [str(q.get("label")) for _p, _y, q in self.cap.pairs]
        self.cb.configure(values=labs[1:] or labs)
        if labs:
            self.var_pair.set(labs[-1])
        self.refresh()
        return self.cap

    def open_surrogate(self, path=None):
        if path is None:
            path = filedialog.askopenfilename(parent=self.top, title="Surrogate 열기", initialdir=self._initialdir(),
                                              filetypes=[("Surrogate PA", "*" + S.FILE_EXT), ("모든 파일", "*.*")])
        if not path:
            return None
        try:
            self.sur = S.load(path)
        except S.SurrogateFileError as e:
            messagebox.showerror(APP, "Surrogate 파일을 못 읽음:\n%s" % e, parent=self.top)
            return None
        self._log("Surrogate 열기: %s · %s" % (os.path.basename(path), S.summary(self.sur)))
        if self.cap is not None:
            d = CIO.compare_conditions(self.sur.cond or {}, self.cap.cond, "Surrogate", "캡처")
            for s in d:
                self._log("  ⚠ 조건 다름: %s" % s)
        self.refresh()
        return self.sur

    def save_surrogate(self, path=None):
        if self.sur is None or self.sur.w is None:
            messagebox.showinfo(APP, "저장할 Surrogate 가 없습니다. 먼저 학습하세요.", parent=self.top)
            return None
        if path is None:
            ci = getattr(self.sur, "cap_info", None) or {}
            base = os.path.splitext(ci.get("name") or "capture")[0]
            path = filedialog.asksaveasfilename(parent=self.top, title="Surrogate 저장", defaultextension=S.FILE_EXT,
                                                filetypes=[("Surrogate PA", "*" + S.FILE_EXT)],
                                                initialfile="surrogate_" + base + S.FILE_EXT, initialdir=self._initialdir())
        if not path:
            return None
        try:
            path = S.save(path, self.sur)
        except Exception as e:
            messagebox.showerror(APP, "Surrogate 저장 실패: %s" % e, parent=self.top)
            return None
        self._log("Surrogate 저장: %s · %s" % (path, S.summary(self.sur)))
        self._log("  Simulation 하려면 장비 주소 칸에 sim:%s" % path)
        return path

    # -------------------------------------------------------------- 학습 (스레드 · 화면은 안 멈춤)
    def train(self, block=False, auto=True):
        if self.cap is None:
            messagebox.showinfo(APP, "먼저 캡처를 여세요.", parent=self.top)
            return None
        if self.busy is not None:
            return None
        self.var_status.set("Surrogate 학습 중… (모델 크기 후보 비교 → 전체 쌍으로 맞춤)")
        msgs = []
        res = {}

        def work():
            try:
                res["sur"] = S.train(self.cap, auto=auto, log=msgs.append)
            except Exception as e:
                res["err"] = "%s: %s" % (type(e).__name__, e)
        if block:
            work()
            return self._train_done(res, msgs)
        self.busy = threading.Thread(target=work, daemon=True)
        self.busy.start()
        self._poll(res, msgs)
        return None

    def _poll(self, res, msgs):
        while msgs:
            self._log(msgs.pop(0))
        if self.busy is not None and self.busy.is_alive():
            self.top.after(200, lambda: self._poll(res, msgs))
            return
        self._train_done(res, msgs)

    def _train_done(self, res, msgs):
        self.busy = None
        for m in msgs:
            self._log(m)
        if "err" in res:
            self.var_status.set("학습 실패: %s" % res["err"])
            return None
        self.sur = res["sur"]
        self.refresh()
        return self.sur

    # -------------------------------------------------------------- 비교 · 그리기
    def refresh(self):
        self.cmp = []
        if self.cap is None or self.sur is None:
            self.draw()
            return
        try:
            self.cmp = [S.pair_compare(self.sur, self.cap, i) for i in range(len(self.cap.pairs))]
        except Exception as e:
            self.var_status.set("비교 실패: %s: %s" % (type(e).__name__, e))
            self.cmp = []
        self.var_status.set("캡처 %s 쌍 · %s" % (len(self.cap.pairs), S.summary(self.sur)))
        q = (self.sur.meta or {}).get("choose") or []
        if q:
            self.var_info.set("모델 크기 고르기 (마지막 쌍 hold-out ACLR 예측 오차): " + " · ".join(
                "K%d M%d L%d %.2f dB" % (tuple(r["kml"]) + (r["holdout_aclr_err_db"] or float("nan"),)) for r in q))
        self.draw()

    def _pair_index(self):
        labs = [str(q.get("label")) for _p, _y, q in self.cap.pairs] if self.cap else []
        v = self.var_pair.get()
        return labs.index(v) if v in labs else len(labs) - 1

    def draw(self):
        for it in self.tree.get_children():
            self.tree.delete(it)
        if not self.cmp:
            for p in (self.p_amam, self.p_ampm, self.p_spec):
                p.set([])
            self.var_big.set("")
            return
        rows = table_rows(self.cmp)
        n_big = 0
        for kind, lab, item, m_, p_, d, big in rows:
            self.tree.insert("", "end", values=(kind, lab, item, m_, p_, ("▲ " if big else "") + d),
                             tags=("big",) if big else ())
            n_big += bool(big)
        self.var_big.set(("차이가 큰 곳 %d 줄 (빨강 · 허용: ACLR %.1f dB · EVM %.1f %%p · Pout %.1f dB · NMSE %.0f dB · AM/AM %.1f dB · AM/PM %.0f°)"
                          % (n_big, TOL["ACLR L"], TOL["EVM"], TOL["Pout"], TOL["NMSE"], TOL["AM/AM"], TOL["AM/PM"]))
                         if n_big else "차이가 허용 안 (빨간 줄 없음)")
        show = [(0, COL_OFF)]
        j = self._pair_index()
        if j > 0:
            show.append((j, COL_DPD))
        s_g, s_p, s_s = [], [], []
        fs = self.cap.fs
        for i, col in show:
            r = self.cmp[i]
            lab = str(r.get("label"))
            am = r["am"]
            for kind, dash, gk, pk in (("실측", None, "meas_g", "meas_p"), ("예측", (4, 3), "pred_g", "pred_p")):
                x, y = _finite(am["x"], am[gk])
                s_g.append(dict(x=x, y=y, color=col, width=2, dash=dash, label="%s %s" % (lab, kind)))
                x, y = _finite(am["x"], am[pk])
                s_p.append(dict(x=x, y=y, color=col, width=2, dash=dash, label="%s %s" % (lab, kind)))
            for kind, dash, key in (("실측", None, "_y"), ("예측", (4, 3), "_yp")):
                f, pdb = C.spectrum_db(r[key], fs)
                x, y = _finite(np.asarray(f) / 1e6, pdb)
                s_s.append(dict(x=x, y=y, color=col, width=1, dash=dash, label="%s %s" % (lab, kind)))
        self.p_amam.set(s_g)
        self.p_ampm.set(s_p)
        self.p_spec.set(s_s, yr=(-80, 5))

    # --------------------------------------------------------------
    def _log(self, s):
        try:
            self.dpd.log(s)
        except Exception:
            print(s)

    def close(self):
        try:
            self.top.destroy()
        except tk.TclError:
            pass


def open_window(dpd):
    """비교 창 (이미 열려 있으면 앞으로) → CompareWindow"""
    root = dpd.root.winfo_toplevel()
    old = root.children.get(WIN_NAME)
    if old is not None and getattr(old, "compare", None) is not None:
        try:
            old.deiconify()
            old.lift()
        except tk.TclError:
            pass
        return old.compare
    return CompareWindow(dpd)
