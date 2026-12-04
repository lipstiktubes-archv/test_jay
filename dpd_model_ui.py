# -*- coding: utf-8 -*-
"""DPD 화면의 [모델 저장…] [모델 불러오기…] 버튼 (dpd-only 2단계) - 저장 형식 · 신호 확인은 dpd_model_io.py

붙이는 곳: feature_ui.apply_bench 가 DPD 화면 (pa_dpd_tester.App) 을 처음 만들 때 attach(dpd) 를 부른다.
스위치 'model_io' (features.py) 가 false 면 붙이지 않는다. pa_dpd_tester.py 는 고치지 않는다.

버튼 자리: 아래 기록 칸 맨 윗줄 (계수 CSV… · 엑셀 저장… 버튼들과 같은 줄).
- [모델 저장…]   마지막 DPD 결과의 모델 (계수 포함) 을 .npz 로 저장. 측정 중에는 안 됨.
- [모델 불러오기…] 파일을 읽어 요약 · 신호 확인을 보여 주고, 예를 고르면 지금 신호에 그대로 적용해 측정
                  (DPD OFF → 불러온 모델, SG = 저장 때 레벨). 실행 줄 · 중지 · Bench 알림은 [DPD 실행] 과 같은 길 (App.start).
"""
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import dpd_model_io as MIO

APP = "PA DPD Tester"
FRAME_NAME = "model_io"            # 위젯 이름 (테스트가 이 이름으로 새 버튼을 찾음)
SAVE_TEXT = "모델 저장…"
LOAD_TEXT = "모델 불러오기…"
CAP_TEXT = "캡처 저장…"             # 3단계: 마지막 실행의 PA 입력 · 출력 쌍 (dpd_capture_io)
ANCHOR_TEXT = "계수 CSV…"           # 이 버튼이 있는 줄에 붙임


def _descendants(w):
    for c in w.winfo_children():
        yield c
        yield from _descendants(c)


def _anchor_row(dpd):
    rec = getattr(dpd, "rec_card", None)
    base = getattr(rec, "body", None) or getattr(dpd, "root", None)
    for w in _descendants(base):
        try:
            if w.winfo_class() in ("TButton", "Button") and str(w.cget("text")) == ANCHOR_TEXT:
                return w.master
        except tk.TclError:
            continue
    raise LookupError("'%s' 버튼 줄을 못 찾음" % ANCHOR_TEXT)


def attach(dpd):
    """DPD 화면에 버튼 두 개를 붙임 → 만든 틀 (이미 있으면 그것)"""
    row = _anchor_row(dpd)
    old = row.children.get(FRAME_NAME)
    if old is not None:
        return old
    fr = ttk.Frame(row, name=FRAME_NAME, style="Card.TFrame")
    fr.pack(side="right", padx=(4, 0))
    ttk.Button(fr, text=CAP_TEXT, command=lambda: save_capture(dpd)).pack(side="right", padx=(4, 0))
    ttk.Button(fr, text=LOAD_TEXT, command=lambda: load_model(dpd)).pack(side="right", padx=(4, 0))
    ttk.Button(fr, text=SAVE_TEXT, command=lambda: save_model(dpd)).pack(side="right", padx=(4, 0))
    # 3단계: 재생 모드 표시 (장비 주소가 replay:… 이면 보임) - 기록 칸 맨 위 빨간 띠 (버튼 줄 위, 창이 좁아도 안 밀림) + 창 제목 끝
    lbl = tk.Label(row.master, name=FRAME_NAME + "_replay", text="", fg="#ffffff", bg="#c62828",
                   font=("TkDefaultFont", 10, "bold"), padx=6, anchor="w")
    lbl._replay_before = row
    dpd.model_io_frame = fr
    dpd.replay_mark = lbl
    try:                                              # 캡처 모으기 · replay: 주소 연결 (instruments / dpd_engine 을 바깥에서 감쌈)
        import replay_bench
        replay_bench.install()
    except Exception as e:
        _log(dpd, "⚠ 재생 · 캡처 준비 실패: %s: %s" % (type(e).__name__, e))
    _replay_tick(dpd)
    return fr


# ------------------------------------------------------------------ 3단계: 재생 모드 표시
REPLAY_TITLE = " · ⟲ 재생 모드 (실제 장비 아님)"


def replay_state(dpd):
    """지금 장비 주소가 replay:… 이면 캡처 파일 이름, 아니면 None"""
    import replay_bench
    for k in ("smw", "fsw"):
        try:
            h = dpd.dev_addr(k)[0]
        except Exception:
            h = ""
        pth = replay_bench.replay_path(h)
        if pth:
            return os.path.basename(pth.replace("\\", "/")) or "?"
    return None


def _replay_tick(dpd, ms=1000):
    """1 초마다 (화면 스레드) 주소 칸을 보고 재생 모드 표시를 켜고 끔"""
    try:
        name = replay_state(dpd)
        lbl = dpd.replay_mark
        root = dpd.root.winfo_toplevel()
        t = root.title()
        if name:
            txt = "⟲ 재생 모드: 캡처 %s 로 만든 PA (실제 장비 아님)" % name
            if lbl.cget("text") != txt:
                lbl.configure(text=txt)
            if not lbl.winfo_manager():
                lbl.pack(side="top", fill="x", pady=(0, 4), before=lbl._replay_before)
            if REPLAY_TITLE not in t:
                root.title(t + REPLAY_TITLE)
            if not getattr(dpd, "_replay_logged", None) == name:
                dpd._replay_logged = name
                _log(dpd, "⟲ 재생 모드: 장비 주소가 replay:%s → 실제 장비 대신 캡처로 만든 PA 로 측정합니다" % name)
        else:
            if lbl.winfo_manager():
                lbl.pack_forget()
            if REPLAY_TITLE in t:
                root.title(t.replace(REPLAY_TITLE, ""))
            dpd._replay_logged = None
    except Exception:
        pass
    try:
        dpd.root.after(ms, lambda: _replay_tick(dpd, ms))
    except Exception:
        pass


# ------------------------------------------------------------------ 3단계: 캡처 저장
def save_capture(dpd):
    import dpd_capture_io as CIO
    if getattr(dpd, "worker", None):
        messagebox.showinfo(APP, "측정 중에는 저장할 수 없습니다. 끝난 뒤에 저장하세요.", parent=_parent(dpd))
        return None
    eng = None
    for e_ in (getattr(dpd, "engine", None), getattr(dpd, "_last_eng", None)):
        if e_ is not None and CIO.pairs_of(e_):
            eng = e_
            break
    if eng is None:
        messagebox.showinfo(APP, "저장할 캡처가 없습니다. DPD 측정을 실행한 뒤에 저장하세요.", parent=_parent(dpd))
        return None
    path = filedialog.asksaveasfilename(parent=_parent(dpd), title="측정 캡처 저장", defaultextension=CIO.FILE_EXT,
                                        filetypes=[("DPD 캡처", "*" + CIO.FILE_EXT)], initialfile=CIO.default_name(eng),
                                        initialdir=(getattr(dpd, "s", None) or {}).get("save_dir") or None)
    if not path:
        return None
    try:
        path = CIO.save_engine(path, eng)
    except Exception as e:
        messagebox.showerror(APP, "캡처 저장 실패: %s" % e, parent=_parent(dpd))
        return None
    try:
        dpd.remember_dir(path)
    except Exception:
        pass
    _log(dpd, "캡처 저장: %s · %s" % (path, CIO.load(path).summary()))
    _log(dpd, "  재생하려면 장비 주소 칸에 replay:%s" % path)
    return path


def _parent(dpd):
    return getattr(dpd, "root", None)


def _engine(dpd):
    e = getattr(dpd, "engine", None)
    if e is not None and getattr(getattr(e, "model", None), "w", None) is not None:
        return e
    e2 = getattr(dpd, "_last_eng", None)                    # 중지 뒤에는 engine 이 비고 마지막 엔진이 여기
    if e2 is not None and getattr(getattr(e2, "model", None), "w", None) is not None:
        return e2
    return None


def _log(dpd, s):
    try:
        dpd.log(s)
    except Exception:
        print(s)


def save_model(dpd):
    if getattr(dpd, "worker", None):
        messagebox.showinfo(APP, "측정 중에는 저장할 수 없습니다. 끝난 뒤에 저장하세요.", parent=_parent(dpd))
        return None
    eng = _engine(dpd)
    if eng is None or getattr(eng, "sig", None) is None:
        messagebox.showinfo(APP, "DPD 를 실행한 뒤에 모델을 저장할 수 있습니다.", parent=_parent(dpd))
        return None
    path = filedialog.asksaveasfilename(parent=_parent(dpd), title="DPD 모델 저장", defaultextension=MIO.FILE_EXT,
                                        filetypes=[("DPD 모델", "*" + MIO.FILE_EXT)], initialfile=MIO.default_name(eng),
                                        initialdir=(getattr(dpd, "s", None) or {}).get("save_dir") or None)
    if not path:
        return None
    try:
        path = MIO.save_engine(path, eng)
    except Exception as e:
        messagebox.showerror(APP, "모델 저장 실패: %s" % e, parent=_parent(dpd))
        return None
    try:
        dpd.remember_dir(path)
    except Exception:
        pass
    _log(dpd, "모델 저장: %s · %s" % (path, MIO.load(path).summary()))
    return path


def load_model(dpd, path=None, ask=True):
    """파일 → 요약 · 신호 확인 → (예) 지금 신호에 적용해 측정. ask=False 는 테스트용 (묻지 않고 적용)"""
    if getattr(dpd, "worker", None):
        messagebox.showinfo(APP, "측정 중에는 불러올 수 없습니다.", parent=_parent(dpd))
        return None
    if path is None:
        path = filedialog.askopenfilename(parent=_parent(dpd), title="DPD 모델 불러오기",
                                          filetypes=[("DPD 모델", "*" + MIO.FILE_EXT), ("모든 파일", "*.*")],
                                          initialdir=(getattr(dpd, "s", None) or {}).get("save_dir") or None)
    if not path:
        return None
    try:
        L = MIO.load(path)
    except MIO.ModelFileError as e:
        messagebox.showerror(APP, "모델 파일을 못 읽음:\n%s" % e, parent=_parent(dpd))
        return None
    try:
        p = dpd.params()
    except ValueError as e:
        messagebox.showwarning(APP, str(e), parent=_parent(dpd))
        return None
    eng0 = getattr(dpd, "engine", None)
    keys = getattr(dpd, "SIG_KEYS", ())
    sig = eng0.sig if (eng0 is not None and getattr(eng0, "sig", None) is not None
                       and all(eng0.p.get(k) == p.get(k) for k in keys)) else None
    diff = MIO.check_signal(L, sig, p)
    _log(dpd, "모델 불러옴: %s · %s" % (os.path.basename(path), L.summary()))
    for d in diff:
        _log(dpd, "  ⚠ 신호 다름: %s" % d)
    cdiff = condition_diffs(L, p)                       # 3단계: 주파수 · 손실 · ACLR 읽기 등 '조건 다름' (경고만 · 막지 않음)
    for d in cdiff:
        _log(dpd, "  ⚠ 조건 다름: %s" % d)
    ex = L.extra()
    sg = ex.get("sg_dbm")
    q = "%s\n\n" % L.summary()
    if cdiff:
        q += "⚠ 저장 때 조건과 다릅니다 (ACLR 이 저장 때와 다를 수 있음):\n- " + "\n- ".join(cdiff) + "\n\n"
    if diff:
        q += "⚠ 저장 때 신호와 지금 신호가 다릅니다:\n- " + "\n- ".join(diff) + "\n\n그래도 이 모델을 지금 신호에 적용해 측정할까요?"
    else:
        q += "지금 신호에 그대로 적용해 측정할까요? (DPD OFF → 불러온 모델%s)" % (
            (", SG %.2f dBm = 저장 때 레벨" % sg) if sg is not None else "")
    if ask and not messagebox.askyesno(APP, q, parent=_parent(dpd)):
        return L
    start_loaded(dpd, L, allow_other_signal=bool(diff))
    return L


def condition_diffs(L, p):
    """불러온 모델 vs 지금 설정 (재생 모드면 + 재생 캡처 조건) → '조건 다름' 문장 목록"""
    import dpd_capture_io as CIO
    out = CIO.model_vs_conditions(L, p, "지금")
    try:
        import replay_bench
        pth = replay_bench.replay_path(p.get("smw_host")) or replay_bench.replay_path(p.get("fsw_host"))
        if pth:
            cap, _pa = replay_bench.pa_for(pth)
            out += ["(재생 캡처) " + d for d in CIO.model_vs_conditions(L, cap.cond, "캡처")]
    except Exception as e:
        out.append("재생 캡처 조건을 못 읽음: %s" % e)
    return out


def start_loaded(dpd, L, allow_other_signal=False):
    """App.start 의 실행 길 (Bench 알림 · 중지 · 끝 처리 · 표) 을 그대로 쓰고, 엔진의 run 한 번만 불러온 모델 적용으로 바꿈"""
    try:
        p = dpd.params()
    except ValueError as e:
        messagebox.showwarning(APP, str(e), parent=_parent(dpd))
        return False
    eng = dpd.get_engine(p)

    def once(do_dpd=True):
        eng.__dict__.pop("run", None)                         # 한 번만 (다음 [DPD 실행] 은 원래 run)
        return MIO.run_loaded(eng, L, allow_other_signal=allow_other_signal)
    eng.run = once
    rm = dpd.v.get("run_mode") if hasattr(dpd, "v") else None
    rm0 = rm.get() if rm is not None else None
    s0 = (getattr(dpd, "s", None) or {}).get("run_mode")
    try:
        if rm is not None and rm0 == "sweep":
            rm.set("one")                                     # 이번 한 번만 '한 레벨' 실행 길 (파워 스윕이면 run 대신 run_sweep 을 부름)
        dpd.start(True)
    finally:
        if rm is not None and rm.get() != rm0:
            rm.set(rm0)                                       # 4 카드 실행 방식 칸은 원래대로
            if s0 is not None:
                dpd.s["run_mode"] = s0
        if not getattr(dpd, "worker", None):                  # 시작 못 함 (칸 값 오류 등) → 바꾼 것 되돌림
            eng.__dict__.pop("run", None)
    return bool(getattr(dpd, "worker", None))
