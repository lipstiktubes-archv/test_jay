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
    d["features_log"] = getattr(app, "features_log", [])
    d["title"] = app.root.title()
    # 숨김 안전 점검용: 부모 틀째 숨기는 곳의 자식 목록 (긴급 정지 · 전원 OFF · 경고가 같이 들어 있지 않은지)
    tp = app.psu_panel.trend_cv.master
    d["trend_parent_children"] = [[c.winfo_class(), str(c.cget("text")) if "text" in c.keys() else ""]
                                  for c in tp.winfo_children()]
    return d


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
