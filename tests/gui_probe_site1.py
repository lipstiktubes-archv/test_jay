# -*- coding: utf-8 -*-
"""Site1 GUI 확인용 도우미 (테스트가 새 프로세스로 실행함) - Site1 창을 데모 설정으로 띄워 화면 상태를 JSON 으로 냄

  python tests/gui_probe_site1.py <APPDATA 폴더> <모드> <출력 json>
  모드: original = 원래 프로그램 (pa_bench_monitor 그대로 = 원래 Site1 실행, 진입점 안 씀)
        switched = Site1 진입점 (pa_bench_monitor_site1) · features.json (있으면 그것, 없으면 DPD 전용 기본값)
        model_io_run · replay_run = switched + Site2 와 같은 모델 저장/불러오기 · 캡처 저장 → 재생 모드 확인 (데모 장비)
        exercise = switched + 장비 검색 탭 (가짜 VISA · 가짜 *IDN?) · 식별 · 적용 · 데모 전원 연결 뒤 안전 설정 읽기

실제 장비에는 연결하지 않는다: 주소는 모두 demo / DEMO, 장비 검색은 가짜 장비 (FakeBackend) 로만.
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from gui_probe import fail_layout, model_io_run, psu_shot, pump, replay_run, snapshot  # noqa: E402

FAKE_IDN = {
    "GPIB0::6::INSTR": "Keysight Technologies,E36155A,MY11111111,1.0.3",
    "GPIB0::5::INSTR": "Keysight Technologies,N6705C,MY22222222,D.03.06",
    "GPIB0::7::INSTR": "HEWLETT-PACKARD,E3631A,0,2.1-5.0-1.0",
    "192.0.2.12": "Rohde&Schwarz,FSW-26,1331.5003K26/202020,4.80",       # 문서용 IP (실제 장비 아님)
}


class FakeInst:
    def __init__(self, addr, log):
        self.addr, self.log = addr, log

    def query(self, cmd):
        self.log.append([self.addr, "query", cmd])
        return FAKE_IDN[self.addr] if cmd == "*IDN?" else "0"

    def write(self, cmd):
        self.log.append([self.addr, "write", cmd])

    def close(self):
        self.log.append([self.addr, "close", ""])


class FakeBackend:
    def __init__(self):
        self.log = []

    def list_resources(self):
        return ["GPIB0::6::INSTR", "GPIB0::5::INSTR", "GPIB0::7::INSTR", "ASRL1::INSTR"]

    def open_visa(self, res, timeout_ms):
        return FakeInst(res, self.log)

    def open_lan(self, host):
        return FakeInst(host, self.log)


def wait(root, cond, sec=10.0):
    t = time.time()
    while time.time() - t < sec:
        root.update()
        if cond():
            return True
        time.sleep(0.02)
    return False


def disc_state(app):
    d = getattr(app, "discovery", None)
    if d is None:
        return {"attached": False}
    return dict(attached=True, shown=d.shown, host_mapped=bool(d.host.winfo_ismapped()),
                tab_mapped=bool(d.btn.winfo_ismapped()), view=app.view)


def safety_state(app):
    s = getattr(app, "safety", None)
    if s is None:
        return {"attached": False}
    return dict(attached=True, boxes={k: dict(dev=b.dev_rows, prog=b.prog_rows, state=b.lbl_state.cget("text"),
                                              parent=str(b.frame.master)) for k, b in s.boxes.items()},
                reads=list(s.reads))


def da_off_state(app):
    """외부 전원 칸의 [드라이버 앰프 OFF] 버튼: 있는지 · 그 버튼이 든 장비 탭 이름과 상태 (hidden 이면 사람이 못 누름)"""
    import feature_ui
    out = dict(found=False, tab=None, tab_state=None)
    for tid in app.nb.tabs():
        tab = app.nb.nametowidget(tid)
        if any("드라이버 앰프 OFF" in t for t in feature_ui._keep_buttons(tab)):
            out.update(found=True, tab=str(app.nb.tab(tid, "text")).strip(), tab_state=str(app.nb.tab(tid, "state")))
    return out


def exercise(app, root, res):
    P = app.psu_panel
    D = app.discovery
    app.set_view("discovery")
    pump(root, 0.5)
    res["disc_open"] = disc_state(app)
    D.backend = FakeBackend()
    D.var_lan.set("192.0.2.12, demo")
    # 바이어스가 켜져 있으면 검색 안 함
    P.bias_state = "on"
    D.start_scan()
    res["scan_refused"] = D.log[-1]
    P.bias_state = "off"
    D.start_scan()
    wait(root, lambda: not D.busy and D.rows)
    res["rows"] = [{k: r[k] for k in ("addr", "state", "model", "serial", "note")} for r in D.rows]
    res["id_btn"] = {r["addr"]: str(b.cget("state")) for r, b in zip(D.rows, D.id_btns)}
    res["status_log"] = list(D.log)
    # 식별 (E3631A 줄) - 글자 · 삐 → 지움
    D.hold_s = 0.2
    i = [r["addr"] for r in D.rows].index("GPIB0::7::INSTR")
    D.identify(i)
    wait(root, lambda: not D.busy)
    pump(root, 0.3)
    res["backend_log"] = D.backend.log
    # 역할 고르기 → 적용 미리보기 → 확인
    asked = []
    D.ask = lambda t: (asked.append(t), True)[1]
    for r, (v, m) in zip(D.rows, D.role_vars):
        if r["addr"] == "GPIB0::6::INSTR":
            v.set([k for k, x in m.items() if x == "s1_vdd"][0])
        if r["addr"] == "GPIB0::7::INSTR":
            v.set([k for k, x in m.items() if x == "s1_pk"][0])
    res["applied"] = D.apply()
    res["ask_text"] = asked
    res["after_apply"] = dict(psu_e=P.var_e.get(), pk_addr=app.ext_psu.cfg().get("pk_addr"))
    # 원래 데모 주소로 되돌림 (사람이 적용한 것처럼 - 미리보기 확인)
    for r, (v, m) in zip(D.rows, D.role_vars):
        v.set("")
    P.var_e.set("DEMO")
    app.ext_cfg["vars"]["pk_addr"].set("")
    app.ext_cfg["apply"](log=False)
    # 장비 검색 → 파워서플라이 화면
    app.set_view("psu")
    pump(root, 0.5)
    res["after_psu"] = disc_state(app)
    # 데모 전원 연결 → 연결됨 표시 · 안전 설정 읽기 (장비에 쓰기 명령이 없어야)
    P.var_n.set("DEMO::N6705C")                 # 데모 게이트 장비 (N6705C 가짜)
    P.connect("e")
    P.connect("n")
    wait(root, lambda: P.inst["e"] is not None and P.inst["n"] is not None)
    writes = []
    for k in ("e", "n"):
        inst = P.inst[k]
        ow = inst.write
        inst.write = (lambda c, ow=ow, k=k: (writes.append([k, c]), ow(c))[1])
    s = app.safety
    s.reads.clear()
    s.read("psu", force=True)
    wait(root, lambda: any(b for b in [s.boxes["psu"].dev_rows]), 8)
    pump(root, 1.2)
    res["safety_writes"] = writes
    res["connected"] = sorted(__import__("discovery_ui").connected_addresses(app))
    app.var_smw_host.set("demo")
    app.smw_connect()
    wait(root, lambda: s.boxes["smw"].dev_rows, 8)
    # 바이어스 켜짐 → 장비 값은 안 읽음 (프로그램 쪽 값만)
    P.bias_state = "on"
    n0 = len(s.reads)
    s.read("psu", force=True)
    pump(root, 0.5)
    res["safety_bias_on"] = dict(state=s.boxes["psu"].lbl_state.cget("text"), new_reads=s.reads[n0:])
    P.bias_state = "off"
    res["safety"] = safety_state(app)


def main():
    appdata, mode, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
    os.environ["APPDATA"] = appdata
    sys.path.insert(0, ROOT)
    os.chdir(ROOT)
    import tkinter as tk
    fail_layout()
    if mode == "original":
        import pa_bench_monitor as bm
    else:
        import pa_bench_monitor_site1  # noqa: F401  (BenchApp.__init__ 감싸기)
        import pa_bench_monitor as bm
    root = tk.Tk()
    app = bm.BenchApp(root)
    pump(root, 2.5)
    res = {"start": snapshot(app), "site2_installed": bool(getattr(__import__("psu_panel").Visa, "_site2", False)),
           "has_ext_psu": getattr(app, "ext_psu", None) is not None, "site2_loaded": "site2" in sys.modules}
    res["start"]["discovery"] = disc_state(app)
    res["start"]["safety"] = safety_state(app)
    res["start"]["da_off"] = da_off_state(app)
    if mode == "exercise":
        exercise(app, root, res)
    else:
        app.set_view("dpd")
        pump(root, 2.0)
        res["dpd"] = snapshot(app)
        if mode == "model_io_run":                     # Site2 와 같은 도우미 (tests/gui_probe.py)
            res["model_io_run"] = model_io_run(app, root, os.path.dirname(out_path))
        if mode == "replay_run":
            res["replay_run"] = replay_run(app, root, os.path.dirname(out_path))
        app.set_view("psu")
        pump(root, 1.0)
        res["psu"] = snapshot(app)
        res["psu_shot"] = psu_shot(app, root)
        if mode == "psu_layout":                       # 새 배치 확인 (데모 전원 연결 · [OFF] · [■ 긴급 정지] - 전압 안 바꿈)
            import psu_layout_probe
            res["psu_layout"] = psu_layout_probe.check(app, root, "DEMO", "DEMO")
        app.set_view("pulse")
        pump(root, 1.0)
        res["after_pulse_request"] = {"view": app.view}
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    try:
        root.destroy()
    except Exception:
        pass
    os._exit(0)


if __name__ == "__main__":
    main()
