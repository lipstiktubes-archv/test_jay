# -*- coding: utf-8 -*-
"""DPD 화면의 [모델 저장…] [모델 불러오기…] 버튼 (dpd-only 2단계) - 저장 형식 · 신호 확인은 dpd_model_io.py

붙이는 곳: feature_ui.apply_bench 가 DPD 화면 (pa_dpd_tester.App) 을 처음 만들 때 attach(dpd) 를 부른다.
스위치 'model_io' (features.py) 가 false 면 붙이지 않는다. pa_dpd_tester.py 는 고치지 않는다.

버튼 자리: 아래 '측정 기록' 카드 제목 줄 오른쪽 (원래 비어 있음 · 기록 칸 높이 그대로).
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
SUR_TEXT = "Surrogate 비교…"        # 4단계: Surrogate PA 예측 vs 실측 창 (surrogate_ui)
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
    old = getattr(dpd, "model_io_frame", None)
    if old is not None:
        return old
    # 새 버튼은 '측정 기록' 카드 제목 줄 오른쪽 (비어 있음) 에 둔다.
    # - 원래 버튼 줄 (계수 CSV… …) 에 같이 두면 창 폭 1560 px 쯤에서 원래 버튼 8 개에 밀려 [모델 불러오기…] [모델 저장…] 이
    #   폭 1 px 로 사라지고 [캡처 저장…] 글자가 잘렸다 (4단계 GUI 테스트 _clip_rows)
    # - 원래 버튼 줄 위에 새 줄을 더하면 기록 칸이 높아져 위 그래프 칸 맨 아래 버튼 하나가 1200 px 화면에서 안 그려졌다
    rec = getattr(dpd, "rec_card", None)
    head = getattr(getattr(rec, "right", None), "master", None)
    if head is not None:
        holder = ttk.Frame(head, name=FRAME_NAME + "_row", style="Card.TFrame")
        holder.pack(side="right", padx=(8, 8), before=rec.right)
    else:                                             # 카드 모양이 다르면 원래 버튼 줄 위 새 줄
        holder = ttk.Frame(row.master, name=FRAME_NAME + "_row", style="Card.TFrame")
        holder.pack(side="top", fill="x", pady=(0, 4), before=row)
    fr = ttk.Frame(holder, name=FRAME_NAME, style="Card.TFrame")
    fr.pack(side="right", padx=(4, 0))
    ttk.Button(fr, text=SUR_TEXT, command=lambda: open_compare(dpd)).pack(side="right", padx=(4, 0))
    ttk.Button(fr, text=CAP_TEXT, command=lambda: save_capture(dpd)).pack(side="right", padx=(4, 0))
    ttk.Button(fr, text=LOAD_TEXT, command=lambda: load_model(dpd)).pack(side="right", padx=(4, 0))
    ttk.Button(fr, text=SAVE_TEXT, command=lambda: save_model(dpd)).pack(side="right", padx=(4, 0))
    # 3단계: 재생 모드 표시 (장비 주소가 replay:… 이면 보임) - 기록 칸 맨 위 빨간 띠 (버튼 줄 위, 창이 좁아도 안 밀림) + 창 제목 끝
    lbl = tk.Label(row.master, name=FRAME_NAME + "_replay", text="", fg="#ffffff", bg="#c62828",
                   font=("TkDefaultFont", 10, "bold"), padx=6, anchor="w")
    lbl._replay_before = holder if holder.master is row.master else row
    dpd.model_io_frame = fr
    dpd.replay_mark = lbl
    try:                                              # 캡처 모으기 · replay: · sim: 주소 연결 (instruments / dpd_engine 을 바깥에서 감쌈)
        import surrogate_pa
        surrogate_pa.install()                        # = replay_bench.install() + sim: 등록
    except Exception as e:
        _log(dpd, "⚠ 재생 · 캡처 준비 실패: %s: %s" % (type(e).__name__, e))
    _replay_tick(dpd)
    return fr


# ------------------------------------------------------------------ 3단계: 재생 모드 표시
REPLAY_TITLE = " · ⟲ 재생 모드 (실제 장비 아님)"
SIM_TITLE = " · ◆ Simulation 모드 (Surrogate PA · 실제 장비 아님)"     # 4단계
REPLAY_BG, SIM_BG = "#c62828", "#6a1b9a"                               # 재생 = 빨강 · Simulation = 보라
MODE_TITLES = (REPLAY_TITLE, SIM_TITLE)


def mode_state(dpd):
    """지금 장비 주소가 가상 장비면 ('replay' | 'sim', 파일 이름), 아니면 None"""
    import replay_bench
    for k in ("smw", "fsw"):
        try:
            h = dpd.dev_addr(k)[0]
        except Exception:
            h = ""
        t = replay_bench.target(h)
        if t:
            return ("sim" if t[0] == replay_bench.SIM_PREFIX else "replay"), (os.path.basename(t[1].replace("\\", "/")) or "?")
    return None


def replay_state(dpd):
    """지금 장비 주소가 replay:… 이면 캡처 파일 이름, 아니면 None"""
    st = mode_state(dpd)
    return st[1] if st and st[0] == "replay" else None


def _replay_tick(dpd, ms=1000):
    """1 초마다 (화면 스레드) 주소 칸을 보고 재생 · Simulation 모드 표시를 켜고 끔"""
    try:
        st = mode_state(dpd)
        lbl = dpd.replay_mark
        root = dpd.root.winfo_toplevel()
        t = root.title()
        if st:
            kind, name = st
            if kind == "sim":
                txt, bg, title = "◆ Simulation 모드: Surrogate %s 를 PA 자리에 둔 가상 장비 (실제 장비 아님)" % name, SIM_BG, SIM_TITLE
            else:
                txt, bg, title = "⟲ 재생 모드: 캡처 %s 로 만든 PA (실제 장비 아님)" % name, REPLAY_BG, REPLAY_TITLE
            if lbl.cget("text") != txt or lbl.cget("bg") != bg:
                lbl.configure(text=txt, bg=bg)
            if not lbl.winfo_manager():
                lbl.pack(side="top", fill="x", pady=(0, 4), before=lbl._replay_before)
            for o in MODE_TITLES:
                if o != title and o in t:
                    t = t.replace(o, "")
                    root.title(t)
            if title not in t:
                root.title(t + title)
            if not getattr(dpd, "_replay_logged", None) == st:
                dpd._replay_logged = st
                if kind == "sim":
                    _log(dpd, "◆ Simulation 모드: 장비 주소가 sim:%s → 실제 장비 없이 Surrogate PA 로 측정합니다" % name)
                else:
                    _log(dpd, "⟲ 재생 모드: 장비 주소가 replay:%s → 실제 장비 대신 캡처로 만든 PA 로 측정합니다" % name)
        else:
            if lbl.winfo_manager():
                lbl.pack_forget()
            for o in MODE_TITLES:
                if o in t:
                    t = t.replace(o, "")
                    root.title(t)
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
    try:                                                # 4단계: sim: 이면 Surrogate 의 학습 조건
        import replay_bench
        for h in (p.get("smw_host"), p.get("fsw_host")):
            t = replay_bench.target(h)
            if t and t[0] == replay_bench.SIM_PREFIX:
                import surrogate_pa
                sur = surrogate_pa.load(t[1])
                out += ["(Surrogate) " + d for d in CIO.model_vs_conditions(L, sur.cond or {}, "Surrogate")]
                break
    except Exception as e:
        out.append("Surrogate 조건을 못 읽음: %s" % e)
    return out


def open_compare(dpd):
    """4단계: Surrogate 비교 창"""
    try:
        import surrogate_ui
        return surrogate_ui.open_window(dpd)
    except Exception as e:
        messagebox.showerror(APP, "Surrogate 비교 창을 못 염: %s: %s" % (type(e).__name__, e), parent=_parent(dpd))
        return None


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
