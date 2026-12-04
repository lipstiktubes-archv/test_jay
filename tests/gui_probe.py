# -*- coding: utf-8 -*-
"""GUI 확인용 도우미 (테스트가 새 프로세스로 실행함) - Site2 창을 데모 설정으로 띄워 화면 상태를 JSON 으로 냄

  python tests/gui_probe.py <APPDATA 폴더> <모드> <출력 json>
  모드: original = 기능 표시 스위치를 끈 원래 프로그램 (feature_ui.apply_bench 를 부르지 않음)
        switched = features.json (있으면 그것, 없으면 DPD 전용 기본값) 적용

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
            row_buttons=[str(c.cget("text")) for c in fr.master.winfo_children()
                         if c.winfo_class() == "TButton" and c.winfo_manager()])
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


def main():
    appdata, mode, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
    os.environ["APPDATA"] = appdata
    sys.path.insert(0, ROOT)
    os.chdir(ROOT)
    import tkinter as tk
    import feature_ui
    if mode == "original":
        feature_ui.apply_bench = lambda app, info=None: None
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
    if mode == "sim_run":
        res["sim_run"] = sim_run(app, root, os.path.dirname(out_path))
    app.set_view("psu")
    pump(root, 1.0)
    res["psu"] = snapshot(app)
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
