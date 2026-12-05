# -*- coding: utf-8 -*-
"""GUI 확인용 도우미 (테스트가 새 프로세스로 실행함) - Site2 창을 데모 설정으로 띄워 화면 상태를 JSON 으로 냄

  python tests/gui_probe.py <APPDATA 폴더> <모드> <출력 json>
  모드: original = 기능 표시 스위치를 끈 원래 프로그램 (feature_ui.apply_bench · attach_extras 를 부르지 않음)
        switched = features.json (있으면 그것, 없으면 DPD 전용 기본값) 적용 + 장비 검색 탭 · 안전 설정 칸
        model_io_run · replay_run = switched + 모델 저장/불러오기 · 캡처 → 재생
        site2_exercise = switched + 장비 검색 (가짜 Site2 장비 · 식별) · 데모 전원 묶음 연결 뒤 안전 설정 읽기

장비에는 연결하지 않는다: 시작할 때 연결하는 코드가 없고 (연결은 버튼으로만), 설정 파일의 주소도 모두 demo 로 둔다.
창은 띄우고 DPD 화면을 연 뒤 닫는다. 아무 버튼도 누르지 않는다.
"""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def pump(root, sec):
    t = time.time()
    while time.time() - t < sec:
        root.update()
        time.sleep(0.02)


def walk(w, out):
    for c in w.winfo_children():
        try:
            out[str(c)] = [c.winfo_class(), bool(c.winfo_ismapped())]
        except Exception:
            pass
        walk(c, out)


def menus(root):
    import tkinter as tk
    out = []
    name = root.cget("menu")
    if not name:
        return out
    mb = root.nametowidget(name)
    end = mb.index("end")
    for i in range(0 if end is None else end + 1):
        if mb.type(i) != "cascade":
            continue
        sub = mb.nametowidget(mb.entrycget(i, "menu"))
        items = []
        e2 = sub.index("end")
        for j in range(0 if e2 is None else e2 + 1):
            t = sub.type(j)
            items.append("---" if t == "separator" else sub.entrycget(j, "label"))
        out.append([mb.entrycget(i, "label"), items])
    return out


def nb_tabs(nb):
    return [[nb.tab(t, "text").strip(), nb.tab(t, "state")] for t in nb.tabs()]


def _orig_row(dpd):
    """원래 기록 칸 버튼 줄 ([계수 CSV…] 가 든 줄)"""
    import dpd_model_ui
    return dpd_model_ui._anchor_row(dpd)


def _clip_rows(fr, row):
    """새 버튼 (model_io 틀) 과 원래 버튼 줄의 버튼마다: 그려졌는지 · 글자 다 들어가는 폭인지 · 줄 · 창 밖으로 나갔는지.
    → [[글, mapped, 폭, 필요 폭, 오른쪽 끝, 그 줄 오른쪽 끝, 창 오른쪽 끝]] - 화면이 그려진 뒤에만 뜻이 있음"""
    out = []
    try:
        fr.update_idletasks()
        top = fr.winfo_toplevel()
        win_r = top.winfo_rootx() + top.winfo_width()
        for parent, btns in ((fr.master, [c for c in fr.winfo_children() if c.winfo_manager()]),
                             (row, [c for c in row.winfo_children() if c.winfo_class() == "TButton" and c.winfo_manager()])):
            row_r = parent.winfo_rootx() + parent.winfo_width()
            for c in btns:
                out.append([str(c.cget("text")), bool(c.winfo_ismapped()), c.winfo_width(), c.winfo_reqwidth(),
                            c.winfo_rootx() + c.winfo_width(), row_r, win_r])
    except Exception as e:
        out.append(["오류", str(e)])
    return out


def snapshot(app):
    w = {}
    walk(app.root, w)
    d = dict(view=app.view, menus=menus(app.root), equip_tabs=nb_tabs(app.nb),
             view_btns={k: bool(b.winfo_ismapped()) for k, b in app.view_btns.items()},
             chips={k: bool(c.winfo_ismapped()) for k, c in app.chips.items()},
             btn_cur=bool(app.btn_cur.winfo_ismapped()),
             bias_box=bool(app.lbl_power_lamp.master.master.winfo_ismapped()),
             mini_trend=bool(app.mini_trend.winfo_ismapped()),
             psu_trend=bool(app.psu_panel.trend_cv.master.winfo_manager()),
             widgets=w)
    bt = app.lbl_power_lamp.master.master
    w2 = {}
    walk(bt, w2)
    d["bias_buttons"] = sorted(str(bt.nametowidget(p).cget("text")) for p, (cls, _m) in w2.items()
                               if cls == "Button" and bt.nametowidget(p).winfo_manager())
    dpd = getattr(app, "dpd", None)
    if dpd is not None:
        cards = getattr(dpd, "cards_num", {})
        d["dpd_cards"] = {str(k): bool(v[1].master.winfo_manager()) for k, v in cards.items()}
        if 9 in cards:
            body = cards[9][1]
            d["card9_rows"] = {str(r): [bool(x.winfo_manager()) for x in body.grid_slaves(row=r)] for r in range(0, 14)}
        fr = getattr(dpd, "model_io_frame", None)          # 2단계 [모델 저장…] [모델 불러오기…]
        d["model_io"] = None if fr is None else dict(
            mapped=bool(fr.winfo_ismapped()), path=str(fr),
            buttons=[str(c.cget("text")) for c in fr.winfo_children() if c.winfo_manager()],
            row_buttons=[str(c.cget("text")) for c in _orig_row(dpd).winfo_children()
                         if c.winfo_class() == "TButton" and c.winfo_manager()],
            own_row=str(fr.master).endswith("model_io_row"),
            clip=_clip_rows(fr, _orig_row(dpd)))
    d["estop"] = any(app.root.nametowidget(p).winfo_ismapped() for p, (cls, _m) in w.items()
                     if cls in ("Button", "TButton") and "긴급 정지" in str(app.root.nametowidget(p).cget("text")))
    d["features_log"] = getattr(app, "features_log", [])
    d["title"] = app.root.title()
    # 숨김 안전 점검용: 부모 틀째 숨기는 곳의 자식 목록 (긴급 정지 · 전원 OFF · 경고가 같이 들어 있지 않은지)
    tp = app.psu_panel.trend_cv.master
    d["trend_parent_children"] = [[c.winfo_class(), str(c.cget("text")) if "text" in c.keys() else ""]
                                  for c in tp.winfo_children()]
    return d


def wait_worker(dpd, root, sec=200):
    t = time.time()
    pump(root, 0.5)
    while getattr(dpd, "worker", None) and time.time() - t < sec:
        pump(root, 0.3)
    return not getattr(dpd, "worker", None)


def model_io_run(app, root, out_dir):
    """모드 model_io_run: 데모 장비로 DPD 한 번 → [모델 저장…] → (파워 스윕 칸으로 두고) [모델 불러오기…] 적용.
    파일 고르기 · 묻기 창은 정해 둔 답으로 바꿔 놓는다 (사람이 누르지 않음). 주소가 demo 가 아니면 아무것도 안 하고 멈춘다"""
    from tkinter import filedialog, messagebox
    import dpd_model_ui
    shown = []
    for nm in ("showinfo", "showwarning", "showerror"):
        setattr(messagebox, nm, lambda *a, _n=nm, **k: shown.append([_n, str(a[1] if len(a) > 1 else a)]))
    messagebox.askyesno = lambda *a, **k: True
    dpd = app.dpd
    p0 = dpd.params()
    hosts = [str(p0.get("smw_host")), str(p0.get("fsw_host"))]
    if any(h.lower() != "demo" for h in hosts):
        return dict(error="장비 주소가 demo 가 아님 - 멈춤", hosts=hosts)
    dpd.v["model"].set("gmp")
    pump(root, 0.3)
    for k, v in (("n_sym", "8"), ("iters", "2"), ("aclr_src", "iq"), ("run_mode", "one"),
                 ("sg_max_dbm", "20"), ("sg_dbm", "3")):            # 데모 PA 압축 영역 (tests/test_engine_demo.py 와 같은 SG)
        dpd.v[k].set(v)
    dpd.start(True)
    ok1 = wait_worker(dpd, root)
    rows1 = [dict(label=r["label"], worst=float(max(r["aclr_l"], r["aclr_u"]))) for r in dpd.results]
    path = os.path.join(out_dir, "gui_model.npz")
    filedialog.asksaveasfilename = lambda *a, **k: path
    saved = dpd_model_ui.save_model(dpd)
    dpd.v["run_mode"].set("sweep")                         # 파워 스윕으로 둬도 불러온 모델은 한 레벨로 적용되고 칸은 되돌아와야
    L = dpd_model_ui.load_model(dpd, saved, ask=False)
    ok2 = wait_worker(dpd, root)
    rows2 = [dict(label=r["label"], worst=float(max(r["aclr_l"], r["aclr_u"]))) for r in dpd.results]
    eng = dpd.engine or getattr(dpd, "_last_eng", None)
    return dict(ok1=ok1, ok2=ok2, rows1=rows1, rows2=rows2, saved=bool(saved and os.path.exists(saved)),
                loaded_cls=type(L.model).__name__ if L is not None else None,
                same_model=eng is not None and L is not None and eng.model is L.model,
                run_mode_after=dpd.v["run_mode"].get(), shown=shown,
                run_restored="run" not in getattr(eng, "__dict__", {}))


def replay_run(app, root, out_dir):
    """모드 replay_run: 데모로 DPD → [캡처 저장…] → Bench 장비 주소를 replay:<캡처> 로 → 재생 모드 표시 확인 → DPD (새 학습)
    → 주소를 demo 로 되돌림 → 표시가 꺼지는지. 그동안 소켓 연결 시도를 기록 (있으면 실패)"""
    import socket
    from tkinter import filedialog, messagebox
    import dpd_model_ui
    shown, sock_calls = [], []
    for nm in ("showinfo", "showwarning", "showerror"):
        setattr(messagebox, nm, lambda *a, _n=nm, **k: shown.append([_n, str(a[1] if len(a) > 1 else a)]))
    messagebox.askyesno = lambda *a, **k: True
    dpd = app.dpd
    p0 = dpd.params()
    if any(str(p0.get(k)).lower() != "demo" for k in ("smw_host", "fsw_host")):
        return dict(error="장비 주소가 demo 가 아님 - 멈춤")
    dpd.v["model"].set("gmp")
    pump(root, 0.3)
    for k, v in (("n_sym", "8"), ("iters", "2"), ("aclr_src", "iq"), ("run_mode", "one"), ("sg_max_dbm", "20"), ("sg_dbm", "3")):
        dpd.v[k].set(v)
    dpd.v["auto_model"].set(False)
    dpd.start(True)
    ok1 = wait_worker(dpd, root)
    rows1 = [dict(label=r["label"], worst=float(max(r["aclr_l"], r["aclr_u"]))) for r in dpd.results]
    path = os.path.join(out_dir, "gui_capture.npz")
    filedialog.asksaveasfilename = lambda *a, **k: path
    saved = dpd_model_ui.save_capture(dpd)
    title0 = app.root.title()
    orig_cc = socket.create_connection

    def rec(*a, **k):
        sock_calls.append(repr(a)[:80])
        raise OSError("테스트: 연결 막음")
    socket.create_connection = rec
    try:
        app.var_smw_host.set("replay:" + path)
        app.var_fsw_host.set("replay:" + path)
        pump(root, 1.5)
        title_r = app.root.title()
        mark = dict(mapped=bool(dpd.replay_mark.winfo_ismapped()), text=str(dpd.replay_mark.cget("text")))
        dpd.start(True)
        ok2 = wait_worker(dpd, root)
        rows2 = [dict(label=r["label"], worst=float(max(r["aclr_l"], r["aclr_u"]))) for r in dpd.results]
        eng = dpd.engine or getattr(dpd, "_last_eng", None)
        idn = [getattr(eng.smw, "idn", ""), getattr(eng.fsw, "idn", "")] if eng is not None and eng.smw is not None else []
    finally:
        app.var_smw_host.set("demo")
        app.var_fsw_host.set("demo")
        pump(root, 1.5)
        socket.create_connection = orig_cc
    return dict(ok1=ok1, ok2=ok2, rows1=rows1, rows2=rows2, saved=bool(saved and os.path.exists(saved)),
                title0=title0, title_replay=title_r, title_after=app.root.title(), mark=mark,
                mark_after=bool(dpd.replay_mark.winfo_ismapped()), idn=idn, sock_calls=sock_calls, shown=shown)


SITE2_IDN = {                                              # 이번 벤치 Site2 구성 (가짜 장비 - 실제 연결 없음)
    "GPIB0::4::INSTR": "Agilent Technologies,E3632A,MY40001111,1.1-5.0-1.0",
    "GPIB0::6::INSTR": "Agilent Technologies,E3632A,MY40002222,1.1-5.0-1.0",
    "GPIB0::5::INSTR": "Keysight Technologies,N6705C,MY56003333,D.03.06",
    "GPIB0::7::INSTR": "HEWLETT-PACKARD,E3631A,0,2.1-5.0-1.0",
    "GPIB0::8::INSTR": "HEWLETT-PACKARD,E3631A,0,2.1-5.0-1.0",
}
SITE2_ERR = {"GPIB0::8::INSTR": '-113,"Undefined header"'}   # 이 장비는 식별 명령을 모른다고 가정 (명령 미확인 대안 확인)


class Site2FakeInst:
    def __init__(self, addr, log):
        self.addr, self.log, self.pending = addr, log, False

    def query(self, cmd):
        self.log.append([self.addr, "query", cmd])
        if cmd == "*IDN?":
            return SITE2_IDN[self.addr]
        if cmd.startswith("SYST:ERR"):
            if self.pending:
                self.pending = False
                return SITE2_ERR[self.addr]
            return '+0,"No error"'
        return "0"

    def write(self, cmd):
        self.log.append([self.addr, "write", cmd])
        if self.addr in SITE2_ERR and cmd.startswith("DISP"):
            self.pending = True

    def close(self):
        self.log.append([self.addr, "close", ""])


class Site2FakeBackend:
    def __init__(self):
        self.log = []

    def list_resources(self):
        return list(SITE2_IDN)

    def open_visa(self, res, timeout_ms):
        return Site2FakeInst(res, self.log)

    def open_lan(self, host):
        raise OSError("LAN 없음 (테스트)")


def _wait(root, cond, sec=10.0):
    t = time.time()
    while time.time() - t < sec:
        root.update()
        if cond():
            return True
        time.sleep(0.02)
    return False


def site2_exercise(app, root):
    """모드 site2_exercise: Site2 진입점에서 장비 검색 (가짜 Site2 장비) · 식별 (명령 미확인 대안) · 데모 전원 연결 뒤 안전 설정 읽기"""
    out = {}
    P = app.psu_panel
    D = app.discovery
    app.set_view("discovery")
    pump(root, 0.5)
    D.backend = Site2FakeBackend()
    D.var_lan.set("")
    D.start_scan()
    _wait(root, lambda: not D.busy and D.rows)
    out["rows"] = [dict(addr=r["addr"], model=r["model"], sug=__import__("instrument_discovery").suggest_roles(r["model"], "Site2"))
                   for r in D.rows]
    out["role_opts"] = {r["addr"]: sorted(m.values()) for r, (_v, m) in zip(D.rows, D.role_vars)}
    out["id_btn"] = {r["addr"]: str(b.cget("state")) for r, b in zip(D.rows, D.id_btns)}
    out["id_note"] = {r["addr"]: str(n.cget("text")) for r, n in zip(D.rows, D.id_notes)}
    out["tails"] = sorted(str(w.cget("text")) for w in D.grid.grid_slaves(column=len(D.COLS) + 3) if int(w.grid_info()["row"]) > 0)
    out["log"] = list(D.log)
    D.hold_s = 0.1
    addrs = [r["addr"] for r in D.rows]
    for a in ("GPIB0::4::INSTR", "GPIB0::8::INSTR"):
        D.identify(addrs.index(a))
        _wait(root, lambda: not D.busy)
        pump(root, 0.3)
        out["ident_" + a] = D.log[-1]
    out["id_btn_after"] = {r["addr"]: str(b.cget("state")) for r, b in zip(D.rows, D.id_btns)}
    out["id_note_after"] = {r["addr"]: str(n.cget("text")) for r, n in zip(D.rows, D.id_notes)}
    out["backend_log"] = D.backend.log
    # 데모 전원 (Site2 묶음) 연결 → 안전 설정 읽기 (쓰기 명령이 없어야)
    app.set_view("psu")
    pump(root, 0.3)
    P.var_e.set("DEMO + DEMO")
    P.var_n.set("N6705C=DEMO, DRV=DEMO, PK=DEMO")
    P.connect("e")
    P.connect("n")
    _wait(root, lambda: P.inst["e"] is not None and P.inst["n"] is not None)
    import safety_ui
    parts = safety_ui.psu_parts(P)
    out["parts"] = [nm for nm, _i in parts]
    import traceback
    writes, writes_all = [], []

    def from_safety():                                      # 안전 칸 코드 (safety_ui · safety_levels) 에서 부른 쓰기인지
        return any(("safety_ui" in f.filename or "safety_levels" in f.filename) for f in traceback.extract_stack())

    for nm, inst in parts:                                  # 감시 읽기 (GateMux 의 INST:SEL 등) 쓰기는 따로 셈
        ow = inst.write
        inst.write = (lambda c, ow=ow, nm=nm: ((writes if from_safety() else writes_all).append([nm, c]), ow(c))[1])
    s = app.safety
    s.reads.clear()
    s.read("psu", force=True)
    _wait(root, lambda: s.boxes["psu"].dev_rows, 8)
    pump(root, 1.2)
    out["safety_writes"] = writes
    out["monitor_writes"] = len(writes_all)
    out["safety_reads"] = list(s.reads)
    out["safety_dev"] = s.boxes["psu"].dev_rows
    out["safety_prog"] = s.boxes["psu"].prog_rows
    out["safety_state"] = s.boxes["psu"].lbl_state.cget("text")
    return out


def sim_run(app, root, out_dir):
    """모드 sim_run (4단계): 데모로 DPD → [캡처 저장…] → [Surrogate 비교…] 창 (캡처 열기 · 학습 · 표 · 그래프 · 저장)
    → (환경 변수 SUR_SHOT 이 있으면 비교 창 화면을 그 PNG 로) → Bench 주소 sim:<Surrogate> → Simulation 표시 · DPD
    → 주소를 demo 로 되돌림 → 표시 꺼짐. 그동안 소켓 연결 시도를 기록 (있으면 실패)"""
    import socket
    from tkinter import filedialog, messagebox
    import dpd_model_ui
    shown, sock_calls = [], []
    for nm in ("showinfo", "showwarning", "showerror"):
        setattr(messagebox, nm, lambda *a, _n=nm, **k: shown.append([_n, str(a[1] if len(a) > 1 else a)]))
    messagebox.askyesno = lambda *a, **k: True
    dpd = app.dpd
    p0 = dpd.params()
    if any(str(p0.get(k)).lower() != "demo" for k in ("smw_host", "fsw_host")):
        return dict(error="장비 주소가 demo 가 아님 - 멈춤")
    dpd.v["model"].set("gmp")
    pump(root, 0.3)
    for k, v in (("n_sym", "8"), ("iters", "2"), ("aclr_src", "iq"), ("run_mode", "one"), ("sg_max_dbm", "20"), ("sg_dbm", "3")):
        dpd.v[k].set(v)
    dpd.v["auto_model"].set(False)
    dpd.start(True)
    ok1 = wait_worker(dpd, root)
    rows1 = [dict(label=r["label"], worst=float(max(r["aclr_l"], r["aclr_u"]))) for r in dpd.results]
    cap_path = os.path.join(out_dir, "gui_capture.npz")
    filedialog.asksaveasfilename = lambda *a, **k: cap_path
    dpd_model_ui.save_capture(dpd)
    btn = [w for w in walk_all(dpd.model_io_frame) if w.winfo_class() == "TButton"
           and str(w.cget("text")) == dpd_model_ui.SUR_TEXT]
    btn[0].invoke()                                                  # 버튼으로 창 열기
    pump(root, 0.5)
    win = root.children.get("surrogate_cmp")
    cw = win.compare
    win_title = win.title()
    cw.open_capture(cap_path)
    cw.train(block=False, auto=False)                                # 화면 스레드는 안 멈추고 학습 (K7 M4 L2)
    t0 = time.time()
    while cw.busy is not None and time.time() - t0 < 200:
        pump(root, 0.3)
    pump(root, 0.5)
    rows = [cw.tree.item(i, "values") for i in cw.tree.get_children()]
    tags = [cw.tree.item(i, "tags") for i in cw.tree.get_children()]
    plots = [len(p.series) for p in (cw.p_amam, cw.p_ampm, cw.p_spec)]
    sur_path = os.path.join(out_dir, "gui_surrogate.npz")
    filedialog.asksaveasfilename = lambda *a, **k: sur_path
    saved = cw.save_surrogate()
    shot = None
    if os.environ.get("SUR_SHOT"):
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import xshot
            win.geometry("1180x820+0+0")
            win.lift()
            pump(root, 1.0)
            shot = xshot.grab(win, os.environ["SUR_SHOT"])
        except Exception as e:
            shot = "실패: %s: %s" % (type(e).__name__, e)
    again = dpd_model_ui.open_compare(dpd) is cw                     # 두 번 눌러도 창 하나
    title0 = app.root.title()
    orig_cc = socket.create_connection

    def rec(*a, **k):
        sock_calls.append(repr(a)[:80])
        raise OSError("테스트: 연결 막음")
    socket.create_connection = rec
    try:
        app.var_smw_host.set("sim:" + sur_path)
        app.var_fsw_host.set("sim:" + sur_path)
        pump(root, 1.5)
        title_s = app.root.title()
        mark = dict(mapped=bool(dpd.replay_mark.winfo_ismapped()), text=str(dpd.replay_mark.cget("text")),
                    bg=str(dpd.replay_mark.cget("bg")))
        dpd.start(True)
        ok2 = wait_worker(dpd, root)
        rows2 = [dict(label=r["label"], worst=float(max(r["aclr_l"], r["aclr_u"]))) for r in dpd.results]
        eng = dpd.engine or getattr(dpd, "_last_eng", None)
        idn = [getattr(eng.smw, "idn", ""), getattr(eng.fsw, "idn", "")] if eng is not None and eng.smw is not None else []
        app.var_smw_host.set("replay:" + cap_path)                   # 재생으로 바꾸면 색 · 제목도 재생으로
        app.var_fsw_host.set("replay:" + cap_path)
        pump(root, 1.5)
        mark_replay = dict(bg=str(dpd.replay_mark.cget("bg")), title=app.root.title())
    finally:
        app.var_smw_host.set("demo")
        app.var_fsw_host.set("demo")
        pump(root, 1.5)
        socket.create_connection = orig_cc
    cw.close()
    return dict(ok1=ok1, ok2=ok2, rows1=rows1, rows2=rows2, table=[list(r) for r in rows], tags=[list(t) for t in tags],
                plots=plots, saved=bool(saved and os.path.exists(saved)), status=cw.var_status.get(), big=cw.var_big.get(),
                win_title=win_title, shot=shot, again=again,
                title0=title0, title_sim=title_s, title_after=app.root.title(), mark=mark, mark_replay=mark_replay,
                mark_after=bool(dpd.replay_mark.winfo_ismapped()), idn=idn, sock_calls=sock_calls, shown=shown)


def walk_all(w):
    for c in w.winfo_children():
        yield c
        yield from walk_all(c)


def fail_layout():
    """환경 변수 PSU_LAYOUT_FAIL 이 있으면 psu_layout 이 반쯤 바꾼 뒤 실패하게 함 (되돌리기 확인)"""
    if not os.environ.get("PSU_LAYOUT_FAIL"):
        return
    import psu_layout
    orig = psu_layout.Layout.build

    def build(self):
        orig(self)
        raise RuntimeError("시험: 배치 바꾸기 실패")
    psu_layout.Layout.build = build


def psu_shot(app, root):
    """환경 변수 PSU_SHOT 이 있으면 파워서플라이 화면을 그 PNG 로 (데모 주소 · 장비 연결 전 · PSU_GEOM 창 크기)"""
    if os.environ.get("PSU_GEOM"):                # 창 크기 (화면 찍기 없이도)
        root.geometry(os.environ["PSU_GEOM"])
        app.set_view("psu")
        pump(root, 1.5)
    if not os.environ.get("PSU_SHOT"):
        return None
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import xshot
        app.set_view("psu")
        pump(root, 1.5)
        return xshot.grab(app.root, os.environ["PSU_SHOT"])
    except Exception as e:
        return "실패: %s: %s" % (type(e).__name__, e)


def main():
    appdata, mode, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
    os.environ["APPDATA"] = appdata
    sys.path.insert(0, ROOT)
    os.chdir(ROOT)
    import tkinter as tk
    import feature_ui
    if mode == "original":
        feature_ui.apply_bench = lambda app, info=None: None
        feature_ui.attach_extras = lambda app, site: None
    fail_layout()
    import pa_bench_monitor_site2  # noqa: F401  (site2.install · BenchApp.__init__ 감싸기)
    import pa_bench_monitor as bm
    root = tk.Tk()
    app = bm.BenchApp(root)
    pump(root, 2.5)
    res = {"start": snapshot(app)}
    app.set_view("dpd")                   # DPD 화면 열기 (DPD 객체가 이때 만들어짐)
    pump(root, 2.0)
    res["dpd"] = snapshot(app)
    if mode == "model_io_run":
        res["model_io_run"] = model_io_run(app, root, os.path.dirname(out_path))
    if mode == "replay_run":
        res["replay_run"] = replay_run(app, root, os.path.dirname(out_path))
    if mode == "site2_exercise":
        res["site2_exercise"] = site2_exercise(app, root)
    if mode == "sim_run":
        res["sim_run"] = sim_run(app, root, os.path.dirname(out_path))
    res["start"]["discovery"] = bool(getattr(app, "discovery", None))
    res["start"]["safety"] = sorted(getattr(getattr(app, "safety", None), "boxes", {}) or {})
    if getattr(app, "safety", None) is not None:
        res["start"]["safety_parent"] = str(app.safety.boxes["psu"].frame.master)
    app.set_view("psu")
    pump(root, 1.0)
    res["psu"] = snapshot(app)
    res["psu_shot"] = psu_shot(app, root)
    if mode == "psu_layout":                  # 새 배치 확인 (데모 전원 연결 · [OFF] · [■ 긴급 정지] 누르기 - 전압 안 바꿈)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import psu_layout_probe
        res["psu_layout"] = psu_layout_probe.check(app, root, "DEMO + DEMO", "N6705C=DEMO, DRV=DEMO, PK=DEMO")
    app.set_view("pulse")                 # 숨긴 화면으로 가라는 요청 → 보이는 화면으로 바뀌어야 (switched)
    pump(root, 1.0)
    res["after_pulse_request"] = {"view": app.view}
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    try:
        root.destroy()
    except Exception:
        pass
    os._exit(0)                           # 장비 작업 스레드 (daemon) 를 기다리지 않음


if __name__ == "__main__":
    main()
