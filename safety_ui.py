# -*- coding: utf-8 -*-
"""'안전 설정' 칸 (tkinter) - 파워서플라이 화면 · SMW 탭 · FSW 탭에 바깥에서 붙임 (site2.attach_* 와 같은 방식)

장비 쪽 값 (OVP · OCP · 전류 제한 · SMW 레벨 상한 · FSW 감쇠) 은 '연결할 때' 와 [새로 읽기] 때만 읽는다.
  - 파워서플라이 · 외부 전원: psu_panel 의 통신 스레드 (P.worker.tasks) 에 일을 넣어 그 세션으로 읽음 → 감시 읽기와 섞이지 않음
  - SMW · FSW: Bench 의 장비 통신 스레드 (smw_w / fsw_w.tasks 의 'call') 로 그 세션으로 읽음
  - 바이어스 순서 · 바이어스 켜짐 · 전원 이상 처리 · 자동 측정 · DPD 측정 중에는 장비 값을 읽지 않고 프로그램 쪽 값만 보임
    (질의가 늦거나 실패하면 그만큼 전류 감시 읽기가 밀리므로)
  - Site2 (site2.install 로 장비가 묶인 경우): 묶음 안의 각 장비 (E3632A 두 대 · N6705C · E3631A 두 대) 를
    site2 가 연 세션 그대로, 같은 psu_panel 통신 스레드에서 차례로 읽음 (psu_parts)
프로그램 쪽 값은 1 초마다 코드의 값 (화면 칸) 을 읽어 보여 주기만 한다.
"""
import queue
import tkinter as tk
from tkinter import ttk

import safety_levels as SL


def psu_parts(P):
    """파워서플라이 화면이 연 장비 → [(이름, 실제 장비 세션)].
    Site2 (site2.install): Vdd = DualPSU (E3632A 두 대, .d[0] 앞 · .d[1] 뒤), 게이트 = GateMux (.n N6705C · .drv · .pk E3631A)
    → 묶음 안의 각 장비 세션 (site2 가 이미 연 것) 을 그대로 씀. 새 세션은 열지 않음"""
    out = []
    e, n = P.inst.get("e"), P.inst.get("n")
    if e is not None:
        if type(e).__name__ == "DualPSU" and len(getattr(e, "d", [])) == 2:
            out += [("Vdd 앞 장비", e.d[0]), ("Vdd 뒤 장비", e.d[1])]
        else:
            out.append(("Vdd", e))
    if n is not None:
        if type(n).__name__ == "GateMux":
            out += [("게이트 N6705C (CA CH%s · 드라이버 앰프 CH%s)" % (getattr(n, "ca_ch", "?"), getattr(n, "da_ch", "?")), n.n),
                    ("DRV 게이트", n.drv), ("PK 게이트", n.pk)]
        else:
            out.append(("게이트", n))
    return out


def device_block_reason(app, kind="psu"):
    P = getattr(app, "psu_panel", None)
    if P is not None:
        if getattr(P, "seq_running", False):
            return "바이어스 순서 진행 중"
        if getattr(P, "fault_busy", False):
            return "전원 이상 처리 중"
        if kind == "psu" and getattr(P, "bias_state", "off") != "off":
            return "바이어스 켜짐 - 감시 우선 (바이어스 OFF 뒤 [새로 읽기])"
    try:
        if app.dpd_running():
            return "DPD 측정 중"
    except Exception:
        pass
    if getattr(app, "sweep", False) or getattr(app, "ramp", False):
        return "자동 측정 중"
    if kind != "psu":
        try:
            import pa_bench_monitor as bm
            if bm.dpd_busy():
                return "DPD Tester 측정 중"
        except Exception:
            pass
    return ""


class Box:
    """작은 칸 하나: 장비 쪽 | 프로그램 쪽 + [새로 읽기]"""

    def __init__(self, parent, name, title, on_read):
        self.frame = ttk.LabelFrame(parent, name=name, text=" 🛡 안전 설정 - %s " % title, padding=6)
        self.frame.pack(side="top", fill="x", padx=8, pady=(6, 4))
        top = ttk.Frame(self.frame)
        top.pack(fill="x")
        ttk.Button(top, text="새로 읽기", command=on_read).pack(side="left")
        self.lbl_state = ttk.Label(top, text="", foreground="#607d8b")
        self.lbl_state.pack(side="left", padx=8)
        body = ttk.Frame(self.frame)
        body.pack(fill="x")
        ttk.Label(body, text="장비 쪽 (읽기만)", font=("맑은 고딕", 9, "bold")).grid(row=0, column=0, sticky="nw")
        ttk.Label(body, text="프로그램 쪽 (코드 값 · 표시만)", font=("맑은 고딕", 9, "bold")).grid(row=0, column=1, sticky="nw", padx=(16, 0))
        self.lbl_dev = ttk.Label(body, text="(연결하면 읽음)", justify="left")
        self.lbl_dev.grid(row=1, column=0, sticky="nw")
        self.lbl_prog = ttk.Label(body, text="", justify="left")
        self.lbl_prog.grid(row=1, column=1, sticky="nw", padx=(16, 0))
        self.dev_rows = []
        self.prog_rows = []

    def set_dev(self, rows, state=""):
        self.dev_rows = list(rows)
        self.lbl_dev.configure(text=SL.fmt(rows) if rows else "-")
        if state:
            self.lbl_state.configure(text=state)

    def set_prog(self, rows):
        if rows != self.prog_rows:
            self.prog_rows = list(rows)
            self.lbl_prog.configure(text=SL.fmt(rows) if rows else "-")

    def state(self, text):
        self.lbl_state.configure(text=text)


class Safety:
    def __init__(self, app):
        self.app = app
        self.q = queue.Queue()
        self.boxes = {}
        self.seen = {}                                   # 연결 감지: 장비 객체 id
        self.reads = []                                  # 장비에 보낸 질의 기록 (테스트 · 진단, 질의 글자만)
        P = getattr(app, "psu_panel", None)
        if P is not None:
            L = getattr(app, "psu_layout", None)        # 새 배치 (psu_layout.py): 오른쪽 설정 쪽 맨 위
            parent = P.box_left if L is not None else P.box_right
            self.boxes["psu"] = Box(parent, "safety_psu", "파워서플라이 · 외부 전원", lambda: self.read("psu", force=True))
            if L is not None:
                try:
                    L.add_setting(self.boxes["psu"].frame, first=True)
                except Exception:                        # 못 옮겨도 칸은 왼쪽 틀 아래에 보임
                    pass
        for key, text in (("smw", "SMW200A"), ("fsw", "FSW")):
            f = self._tab(text)
            if f is not None:
                self.boxes[key] = Box(f, "safety_" + key, text, lambda k=key: self.read(k, force=True))
        app.root.after(300, self.tick)

    def _tab(self, text):
        nb = getattr(self.app, "nb", None)
        if nb is None:
            return None
        for tid in nb.tabs():
            if text in nb.tab(tid, "text"):
                return nb.nametowidget(tid)
        return None

    # --- 1 초마다: 프로그램 쪽 값 · 연결 감지 · 결과 받기
    def tick(self):
        app = self.app
        try:
            while True:
                k, rows, st = self.q.get_nowait()
                self.boxes[k].set_dev(rows, st)
        except queue.Empty:
            pass
        try:
            if "psu" in self.boxes:
                self.boxes["psu"].set_prog(SL.psu_program_values(app.psu_panel) + SL.ext_program_values(app)
                                           + SL.site2_program_values())
            if "smw" in self.boxes:
                self.boxes["smw"].set_prog(SL.smw_program_values(app))
            if "fsw" in self.boxes:
                self.boxes["fsw"].set_prog(SL.fsw_program_values(app))
            for k, obj in self.devices().items():         # 새로 연결된 장비 → 한 번 읽음
                oid = None if obj is None else (obj if isinstance(obj, tuple) else id(obj))
                if oid != self.seen.get(k):
                    self.seen[k] = oid
                    if obj is not None:
                        self.read("psu" if k in ("e", "n", "x") else k)
        except Exception as e:
            try:
                print("[safety] %s" % e)
            except Exception:
                pass
        try:
            app.root.after(1000, self.tick)
        except tk.TclError:
            pass

    def devices(self):
        app = self.app
        P = getattr(app, "psu_panel", None)
        d = {}
        if P is not None:
            d["e"], d["n"] = P.inst.get("e"), P.inst.get("n")
        ext = getattr(app, "ext_psu", None)
        d["x"] = tuple(sorted((getattr(ext, "dev", {}) or {}).keys())) or None
        d["smw"] = getattr(getattr(app, "smw_w", None), "inst", None)
        d["fsw"] = getattr(getattr(app, "fsw_w", None), "inst", None)
        return d

    # --- 장비 값 읽기
    def read(self, key, force=False):
        app = self.app
        box = self.boxes.get(key)
        if box is None:
            return
        why = device_block_reason(app, "psu" if key == "psu" else "rf")
        if why:
            box.state("장비 값 안 읽음: %s · 프로그램 쪽 값만" % why)
            return
        if key == "psu":
            self._read_psu(box)
        else:
            self._read_rf(key, box)

    def _query(self, inst, cmd):
        self.reads.append(cmd)
        return inst.query(cmd)

    def _rec(self, inst):
        me = self

        class Rec:
            def query(self, cmd):
                return me._query(inst, cmd)
        return Rec()

    def _read_psu(self, box):
        app = self.app
        P = app.psu_panel
        if P.inst.get("e") is None and P.inst.get("n") is None and not getattr(getattr(app, "ext_psu", None), "dev", None):
            box.set_dev([], "연결 안 됨 - 프로그램 쪽 값만")
            return
        box.state("읽는 중…")

        def job():                                       # psu_panel 통신 스레드에서 (감시 읽기와 차례로)
            if device_block_reason(app, "psu"):
                self.q.put(("psu", [], "장비 값 안 읽음: %s" % device_block_reason(app, "psu")))
                return
            rows = []
            for name, inst in psu_parts(P):
                try:
                    idn = self._query(inst, "*IDN?")
                except Exception as e:
                    rows.append((name, "읽기 실패 (%s)" % str(e)[:40]))
                    continue
                model = SL.short_model(idn)
                rows += [("%s %s · %s" % (name, model, a), b) for a, b in SL.read_device(self._rec(inst), model)]
            ext = getattr(app, "ext_psu", None)
            for addr, inst in list((getattr(ext, "dev", {}) or {}).items()):
                model = SL.short_model((getattr(ext, "idn", {}) or {}).get(addr, ""))
                try:
                    rows += [("외부 %s %s · %s" % (addr, model, a), b) for a, b in SL.read_device(self._rec(inst), model)]
                except Exception as e:
                    rows.append(("외부 %s" % addr, "읽기 실패 (%s)" % str(e)[:40]))
            self.q.put(("psu", rows, "장비 값: 연결 · [새로 읽기] 때 읽음"))
        P.worker.tasks.put(job)

    def _read_rf(self, key, box):
        app = self.app
        w = getattr(app, key + "_w", None)
        if w is None or w.inst is None:
            box.set_dev([], "연결 안 됨 - 프로그램 쪽 값만")
            return
        box.state("읽는 중…")
        model = "SMW200A" if key == "smw" else "FSW"

        def fn(worker):                                  # 그 장비 통신 스레드에서 (감시 읽기와 차례로)
            try:
                rows = SL.read_device(self._rec(worker.inst), model)
                self.q.put((key, rows, "장비 값: 연결 · [새로 읽기] 때 읽음"))
            except Exception:
                self.q.put((key, [("장비 값", "응답 없음")], "응답 없음 - 통신 스레드가 다시 맞춤"))
                raise                                    # 시간 초과는 통신 스레드가 남은 응답을 비우고 다시 맞춤
        w.tasks.put(("call", fn))


def attach(app):
    s = Safety(app)
    app.safety = s
    return s
