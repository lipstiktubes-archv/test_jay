# -*- coding: utf-8 -*-
"""'🔎 장비 검색' 모드 탭 (tkinter) - instrument_discovery 의 검색 · 역할 제안 · 식별 · 적용 미리보기를 화면에

붙이는 곳: pa_bench_monitor_site1.py 의 BenchApp.__init__ 끝 (feature_ui.apply_bench 다음) 에서 attach(app, "Site1").
기존 화면 코드는 고치지 않는다: 맨 위 모드 탭 줄에 버튼 하나 · 창에 화면 틀 하나를 더하고 app.set_view 를 바깥에서 감쌈.
  - 이 화면은 '장비' 화면 (aux) 자리에 대신 보임 → app.view 는 'equip' 그대로 (측정 종류 · 감시 한계 판단이 바뀌지 않게)
  - 전원 이상 때 on_fault → show_right('psu') → set_view('psu') 는 그대로 파워서플라이 화면으로 감

장비와의 충돌을 막는 규칙 (docs/FEATURES.md 6절)
  - 프로그램이 연결해 감시 중인 장비 (파워서플라이 · 외부 전원 · SMW · FSW · RTO · DPD 연결) 는 새 세션을 열지 않고 '연결됨' 으로만
  - 바이어스 순서 · 바이어스 켜짐 · 자동 측정 · DPD 측정 중에는 검색 · 식별을 하지 않음 (같은 GPIB 줄을 쓰면 전류 감시가 늦어질 수 있음)
"""
import queue
import threading
import tkinter as tk
from tkinter import ttk

import instrument_discovery as ID

TAB_KEY = "discovery"


# ------------------------------------------------------------------ 장비 쪽 (실제 VISA · LAN)
class RealBackend:
    """VISA 자원 관리자 (파워서플라이 화면이 연 것이 있으면 그것) 로 목록 · 열기. 감싸는 함수 (ext_psu · visa_reconnect) 를 거치지 않음"""

    def __init__(self, app):
        self.app = app
        self.rm = None

    def _rm(self):
        P = getattr(self.app, "psu_panel", None)
        rm = getattr(getattr(P, "visa", None), "rm", None)
        if rm is not None:
            return rm
        if self.rm is None:
            import pyvisa
            self.rm = pyvisa.ResourceManager()
        return self.rm

    def list_resources(self):
        rm = self._rm()
        try:
            return list(rm.list_resources("?*::INSTR"))
        except Exception:
            return list(rm.list_resources())

    def open_visa(self, res, timeout_ms):
        inst = self._rm().open_resource(res)
        inst.timeout = timeout_ms
        inst.read_termination = "\n"
        inst.write_termination = "\n"
        return inst

    def open_lan(self, host):
        return ID.LanSocket(host, ID.LAN_PORT, timeout=2.0)


# ------------------------------------------------------------------ 지금 상태 읽기
def busy_reason(app):
    """검색 · 식별을 하면 안 되는 이유 (없으면 '')"""
    P = getattr(app, "psu_panel", None)
    if P is not None:
        if getattr(P, "seq_running", False):
            return "바이어스 순서가 진행 중"
        if getattr(P, "bias_state", "off") != "off":
            return "바이어스가 켜져 있음 (같은 GPIB 줄을 쓰면 전류 감시가 늦어질 수 있음 - 바이어스 OFF 뒤에)"
        if getattr(P, "fault_busy", False):
            return "전원 이상 처리 중"
    try:
        if app.dpd_running():
            return "DPD 측정 중"
    except Exception:
        pass
    if getattr(app, "sweep", False) or getattr(app, "ramp", False):
        return "자동 측정 · 천천히 내리기 중"
    return ""


def _get(v):
    try:
        return str(v.get()).strip()
    except Exception:
        return ""


def current_config(app):
    P = getattr(app, "psu_panel", None)
    cfg = dict(psu_e=_get(getattr(P, "var_e", None)), psu_n=_get(getattr(P, "var_n", None)),
               smw_host=_get(getattr(app, "var_smw_host", None)), fsw_host=_get(getattr(app, "var_fsw_host", None)),
               rto_host=_get(getattr(getattr(app, "scope", None), "var_host", None)))
    ext = getattr(app, "ext_psu", None)
    if ext is not None:
        try:
            c = ext.cfg()
            cfg.update(da_addr=c.get("da_addr", ""), pk_addr=c.get("pk_addr", ""), da_use=bool(c.get("da_use")))
        except Exception:
            pass
    return cfg


def _parts(field, text):
    """설정 칸 글자 → 장비 주소 목록 (Site2 의 'A + B' · 'N6705C=…, DRV=…' 도 나눔)"""
    t = (text or "").strip()
    if not t:
        return []
    if field == "psu_e":
        return [x for x in ID.split_site2_vdd(t)[0] if x]
    if field == "psu_n":
        g = ID.split_site2_gate(t)
        return [g[k] for k in ("N6705C", "DRV", "PK") if g.get(k)]
    return [t]


def connected_addresses(app):
    """프로그램이 지금 열어 둔 장비 → {주소 열쇠: 설명}. 이 주소에는 검색 · 식별이 새 세션을 열지 않음"""
    out = {}
    cfg = current_config(app)

    def add(field, text, why):
        for a in _parts(field, text):
            k = ID.addr_key(a)
            if k:
                out.setdefault(k, why)
    P = getattr(app, "psu_panel", None)
    if P is not None:
        if P.inst.get("e") is not None:
            add("psu_e", cfg["psu_e"], "Vdd 전원")
        if P.inst.get("n") is not None:
            add("psu_n", cfg["psu_n"], "게이트 전원")
    ext = getattr(app, "ext_psu", None)
    for a in list(getattr(ext, "dev", {}) or {}):
        add("x", a, "외부 전원")
    if getattr(getattr(app, "smw_w", None), "inst", None) is not None:
        add("smw_host", cfg["smw_host"], "SMW 감시")
    if getattr(getattr(app, "fsw_w", None), "inst", None) is not None:
        add("fsw_host", cfg["fsw_host"], "FSW 감시")
    sc = getattr(app, "scope", None)
    if getattr(getattr(sc, "worker", None), "inst", None) is not None:
        add("rto_host", cfg["rto_host"], "RTO 전류")
    eng = getattr(getattr(app, "dpd", None), "engine", None)
    if eng is not None:
        p = getattr(eng, "p", {}) or {}
        if getattr(eng, "smw", None) is not None:
            add("x", p.get("smw_host", ""), "DPD SMW")
        if getattr(eng, "fsw", None) is not None:
            add("x", p.get("fsw_host", ""), "DPD FSW")
    try:                                                   # 따로 띄운 DPD Tester 가 측정 중이면 SMW · FSW 는 쓰는 중으로
        import pa_bench_monitor as bm
        if bm.dpd_busy():
            add("smw_host", cfg["smw_host"], "DPD Tester 측정 중")
            add("fsw_host", cfg["fsw_host"], "DPD Tester 측정 중")
    except Exception:
        pass
    return out


def connected_fields(app, site):
    """지금 연결 중인 설정 칸 (적용 미리보기에서 바꾸지 않음)"""
    f = set()
    P = getattr(app, "psu_panel", None)
    if P is not None:
        if P.inst.get("e") is not None:
            f.update(("psu_e", "psu_e_a", "psu_e_b"))
        if P.inst.get("n") is not None:
            f.update(("psu_n", "psu_n_n", "psu_n_drv", "psu_n_pk"))
    if getattr(getattr(app, "smw_w", None), "inst", None) is not None:
        f.add("smw_host")
    if getattr(getattr(app, "fsw_w", None), "inst", None) is not None:
        f.add("fsw_host")
    if getattr(getattr(getattr(app, "scope", None), "worker", None), "inst", None) is not None:
        f.add("rto_host")
    ext = getattr(app, "ext_psu", None)
    if ext is not None:
        devs = {ID.addr_key(a) for a in getattr(ext, "dev", {}) or {}}
        cfg = current_config(app)
        for k in ("da_addr", "pk_addr"):
            if ID.addr_key(cfg.get(k, "")) in devs:
                f.add(k)
    return f


def set_field(app, field, value):
    """설정 칸 하나 바꾸기 - 기존 화면 칸 (tk 변수) 에 넣음 → 기존 30 초 자동 저장 · 닫을 때 저장으로 settings.json 에 들어감"""
    P = getattr(app, "psu_panel", None)
    if field == "psu_e":
        P.var_e.set(value)
        app.s["psu_e_addr"] = value
    elif field == "psu_n":
        P.var_n.set(value)
        app.s["psu_n_addr"] = value
    elif field in ("da_addr", "pk_addr"):
        ec = getattr(app, "ext_cfg", None)
        if not ec:
            raise RuntimeError("외부 전원 설정 칸이 없음")
        ec["vars"][field].set(value)
        if not ec["apply"](log=True):
            raise RuntimeError("외부 전원 적용 실패 (파워서플라이 로그 확인)")
    elif field == "smw_host":
        app.var_smw_host.set(value)
    elif field == "fsw_host":
        app.var_fsw_host.set(value)
    elif field == "rto_host":
        app.scope.var_host.set(value)
    else:
        raise KeyError(field)


# ------------------------------------------------------------------ 화면
class DiscoveryView:
    COLS = [("addr", "주소", 30), ("via", "경로", 9), ("maker", "제조사", 16), ("model", "모델", 12), ("serial", "시리얼", 14),
            ("state", "상태", 26), ("suggest", "제안 역할 (지금 사이트 먼저)", 34), ("match", "지금 설정", 22)]

    def __init__(self, app, site, host, backend=None):
        self.app, self.site, self.host = app, site, host
        self.backend = backend or RealBackend(app)
        self.q = queue.Queue()
        self.rows = []
        self.role_vars = []
        self.id_btns = []
        self.id_notes = []
        self.no_ident = set()                           # 명령 미확인 모델 중 SYST:ERR? 로 오류가 난 장비 (주소 열쇠)
        self.busy = False
        self.shown = False
        self.log = []                                   # 화면 상태 기록 (시리얼 없음) - 테스트 · 진단용
        self.ask = None                                 # 적용 확인 창 (테스트에서 바꿔 끼움)
        self.hold_s = 3.0
        self.build()
        app.root.after(100, self.pump)

    # --- 화면 만들기
    def build(self):
        h = self.host
        top = ttk.Frame(h)
        top.pack(fill="x")
        ttk.Label(top, text="🔎 장비 검색 (%s 실행 중)" % self.site, font=("맑은 고딕", 12, "bold")).pack(anchor="w")
        ttk.Label(top, text="VISA 목록 (GPIB · USB · LAN) 과 아래 LAN 주소에 *IDN? 만 보냅니다. 출력 · 전압 · 전류 · 보호 설정은 보내지 않습니다.\n"
                            "이미 연결해 감시 중인 장비는 '연결됨' 으로만 보이고 건너뜁니다. 바이어스가 켜져 있거나 측정 중이면 검색하지 않습니다.\n"
                            "시리얼 번호는 이 화면에만 보이고 파일 · 로그로 내보내지 않습니다.",
                  foreground="#607d8b", justify="left").pack(anchor="w", pady=(2, 6))
        bar = ttk.Frame(h)
        bar.pack(fill="x")
        ttk.Label(bar, text="LAN 주소 (SMW · FSW 등, 쉼표로)").pack(side="left")
        cfg = current_config(self.app)
        hosts = [x for x in (cfg.get("smw_host"), cfg.get("fsw_host"), cfg.get("rto_host")) if x and x.lower() != "demo"]
        self.var_lan = tk.StringVar(value=", ".join(hosts))
        ttk.Entry(bar, textvariable=self.var_lan, width=46).pack(side="left", padx=6)
        self.btn_scan = ttk.Button(bar, text="🔎 검색", command=self.start_scan)
        self.btn_scan.pack(side="left")
        self.btn_apply = ttk.Button(bar, text="고른 역할 적용…", command=self.apply)
        self.btn_apply.pack(side="left", padx=(12, 0))
        self.lbl = ttk.Label(h, text="[🔎 검색] 을 누르세요", foreground="#1f4f8f")
        self.lbl.pack(anchor="w", pady=4)
        self.grid = ttk.Frame(h)
        self.grid.pack(fill="both", expand=True)
        self.render()

    def say(self, text, color="#1f4f8f"):
        self.log.append(text)
        try:
            self.lbl.configure(text=text, foreground=color)
        except tk.TclError:
            pass

    # --- 검색
    def lan_hosts(self):
        out = []
        for x in self.var_lan.get().replace(";", ",").split(","):
            x = x.strip()
            if x and x.lower() != "demo":
                out.append(x)
        return out

    def start_scan(self):
        if self.busy:
            return
        why = busy_reason(self.app)
        if why:
            self.say("검색 안 함: %s" % why, "#c62828")
            return
        connected = connected_addresses(self.app)
        lan = self.lan_hosts()
        self.busy = True
        self.btn_scan.configure(state="disabled")
        self.say("검색 중… (GPIB 는 주소마다 몇 초 걸릴 수 있음)")
        be = self.backend

        def job():
            try:
                try:
                    res = be.list_resources()
                except Exception as e:
                    res = []
                    self.q.put(("say", "VISA 목록 못 읽음 (%s) - LAN 주소만" % str(e)[:60]))
                rows = ID.scan(res, be.open_visa, lan, be.open_lan, connected,
                               progress=lambda a: self.q.put(("say", "검색 중… %s" % a)))
                self.q.put(("rows", rows))
            except Exception as e:
                self.q.put(("say", "검색 실패: %s" % e))
                self.q.put(("rows", None))
        threading.Thread(target=job, daemon=True).start()

    def pump(self):
        try:
            while True:
                m = self.q.get_nowait()
                if m[0] == "say":
                    self.say(m[1])
                elif m[0] == "rows":
                    self.busy = False
                    self.btn_scan.configure(state="normal")
                    if m[1] is not None:
                        self.rows = m[1]
                        self.render()
                        n_ok = sum(r["state"] == "ok" for r in self.rows)
                        n_c = sum(r["state"] == "connected" for r in self.rows)
                        self.say("검색 끝: 응답 %d · 연결됨 (건너뜀) %d · 전체 %d" % (n_ok, n_c, len(self.rows)))
                elif m[0] == "ident_done":
                    self.busy = False
                    self.say(m[1], m[2])
                    self.render_buttons()
        except queue.Empty:
            pass
        try:
            self.app.root.after(100, self.pump)
        except tk.TclError:
            pass

    # --- 표
    def role_text(self, rid):
        r = ID.ROLE[rid]
        return "%s · %s" % (r["site"], r["label"])

    def render(self):
        for w in self.grid.winfo_children():
            w.destroy()
        heads = self.COLS + [("role", "적용할 역할", 30), ("id", "", 8), ("idnote", "", 22),
                             ("tail", "시리얼 끝 4자리\n(%s)" % ID.SERIAL_HINT, 14)]
        for c, (_k, t, w) in enumerate(heads):
            ttk.Label(self.grid, text=t, font=("맑은 고딕", 9, "bold"), justify="left").grid(row=0, column=c, sticky="w", padx=3)
        roles_now = ID.config_roles(self.site, current_config(self.app))
        self.role_vars, self.id_btns, self.id_notes = [], [], []
        for i, r in enumerate(self.rows, start=1):
            sug = ID.suggest_roles(r.get("model"), self.site) if r["state"] == "ok" else []
            mine = [x for x in sug if ID.ROLE[x]["site"] == self.site]
            other = [x for x in sug if ID.ROLE[x]["site"] != self.site]
            sug_t = " / ".join(filter(None, [
                ("%s: %s" % (self.site, ", ".join(ID.ROLE[x]["label"] for x in mine[:2]))) if mine else "",
                ("%s: %s" % (ID.ROLE[other[0]]["site"], ", ".join(ID.ROLE[x]["label"] for x in other[:2]))) if other else ""]))
            match = ID.match_config(r["addr"], roles_now)
            vals = dict(r, state={"ok": "응답", "connected": r["note"], "skip": r["note"], "error": r["note"]}.get(r["state"], r["state"]),
                        suggest=sug_t or "-", match=(", ".join(ID.ROLE[x]["label"].split(" (")[0] for x in match) + " ✔") if match else "아님")
            for c, (k, _t, w) in enumerate(self.COLS):
                ttk.Label(self.grid, text=str(vals.get(k, "")), width=w, wraplength=w * 8).grid(row=i, column=c, sticky="w", padx=3, pady=1)
            v = tk.StringVar(value="")
            opts = [""] + [self.role_text(x) for x in mine]
            cb = ttk.Combobox(self.grid, textvariable=v, values=opts, state="readonly" if mine else "disabled", width=30)
            cb.grid(row=i, column=len(self.COLS), sticky="w", padx=3)
            self.role_vars.append((v, {self.role_text(x): x for x in mine}))
            b = ttk.Button(self.grid, text="식별", width=6, command=lambda i=i - 1: self.identify(i))
            b.grid(row=i, column=len(self.COLS) + 1, padx=3)
            self.id_btns.append(b)
            note = ttk.Label(self.grid, text="", foreground="#b26a00")
            note.grid(row=i, column=len(self.COLS) + 2, sticky="w", padx=3)
            self.id_notes.append(note)
            # 명령 없이 맞추는 방법: *IDN? 시리얼 끝 4자리를 크게 (화면에만 - 파일 · 로그 · self.log 에 넣지 않음)
            tail = ID.serial_tail(r.get("serial")) if r["state"] == "ok" else ""
            ttk.Label(self.grid, text=tail or "-", font=("Consolas", 16, "bold"),
                      foreground="#0d47a1").grid(row=i, column=len(self.COLS) + 3, sticky="w", padx=3)
        self.render_buttons()

    def can_identify(self, row):
        if row["state"] == "connected":
            return False, "연결됨 - 감시 중이라 식별 안 함"
        if row["state"] != "ok":
            return False, "응답 없음"
        if ID.addr_key(row["addr"]) in self.no_ident:
            return False, ID.NOT_SUPPORTED
        ok, _t, why = ID.identify_info(row.get("model"))
        return ok, why

    def render_buttons(self):
        notes = getattr(self, "id_notes", [None] * len(self.id_btns))
        for r, b, n in zip(self.rows, self.id_btns, notes):
            ok, why = self.can_identify(r)
            try:
                b.configure(state="normal" if (ok and not self.busy) else "disabled")
                if n is not None:                        # 버튼 옆: '(명령 미확인)' · '이 모델은 소리/글자 식별 안 됨'
                    show = why if (why in (ID.UNVERIFIED_MARK, ID.NOT_SUPPORTED)) else ""
                    n.configure(text=show, foreground="#c62828" if why == ID.NOT_SUPPORTED else "#b26a00")
            except tk.TclError:
                pass

    # --- 식별
    def identify(self, i):
        r = self.rows[i]
        ok, why = self.can_identify(r)
        if not ok:
            self.say("식별 안 함: %s" % why, "#c62828")
            return
        why = busy_reason(self.app)
        if why:
            self.say("식별 안 함: %s" % why, "#c62828")
            return
        if ID.addr_key(r["addr"]) in connected_addresses(self.app):
            self.say("식별 안 함: 그 사이 연결됨 (감시 중)", "#c62828")
            return
        text = "ID %d" % (i + 1)
        self.busy = True
        self.render_buttons()
        self.say("식별: %s 앞판에 '%s' · 삐 소리 → %g 초 뒤 지움" % (r["addr"], text, self.hold_s))
        be = self.backend

        def job():
            inst = None
            try:
                inst = be.open_visa(r["addr"], ID.IDN_TIMEOUT_MS) if r["via"] != "LAN 5025" else be.open_lan(r["addr"])
                res = {}
                ID.send_identify(inst, r["model"], text, hold_s=self.hold_s, result=res)
                if res.get("errors"):
                    self.no_ident.add(ID.addr_key(r["addr"]))
                    self.q.put(("ident_done", "식별: %s - %s (명령 오류 %s) · 시리얼 끝 4자리로 맞추세요"
                                % (r["addr"], ID.NOT_SUPPORTED, res["errors"][0]), "#c62828"))
                else:
                    self.q.put(("ident_done", "식별 끝: %s (글자 지움)%s" % (
                        r["addr"], " · 명령 오류 없음 (명령 미확인 모델)" if res.get("checked") else ""), "#2e7d32"))
            except Exception as e:
                self.q.put(("ident_done", "식별 실패: %s (%s)" % (r["addr"], str(e)[:60]), "#c62828"))
            finally:
                if inst is not None:
                    try:
                        inst.close()
                    except Exception:
                        pass
        threading.Thread(target=job, daemon=True).start()

    # --- 적용
    def choices(self):
        out = []
        for r, (v, m) in zip(self.rows, self.role_vars):
            rid = m.get(v.get())
            if rid:
                out.append((r["addr"], rid))
        return out

    def preview(self):
        return ID.plan_apply(self.site, current_config(self.app), self.choices(), connected_fields(self.app, self.site))

    def apply(self):
        changes, probs = self.preview()
        if not changes:
            self.say("바뀌는 칸 없음" + ((" · " + " · ".join(probs)) if probs else " (적용할 역할을 고르세요)"), "#b26a00")
            return False
        lines = ["%s\n    %s  →  %s%s" % (c["label"], c["old"] or "(빈칸)", c["new"], ("\n    ※ " + c["note"]) if c["note"] else "")
                 for c in changes]
        txt = "아래 설정 칸을 바꿉니다 (장비에는 아무것도 보내지 않음 · 연결은 [연결] 을 눌러야):\n\n" + "\n".join(lines)
        if probs:
            txt += "\n\n바꾸지 않는 것:\n  " + "\n  ".join(probs)
        ask = self.ask
        if ask is None:
            import pa_bench_monitor as bm
            ask = lambda t: bm.messagebox.askyesno(bm.APP_NAME, t)
        if not ask(txt + "\n\n적용할까요?"):
            self.say("적용 안 함 (취소)")
            return False
        done = []
        for c in changes:
            try:
                set_field(self.app, c["field"], c["new"])
                done.append(c["label"])
            except Exception as e:
                self.say("적용 실패: %s (%s)" % (c["label"], e), "#c62828")
                return False
        try:
            self.app._autosave_t = 0
            self.app.autosave_settings()                  # 기존 자동 저장 (settings.json)
        except Exception:
            pass
        self.say("적용함: %s - 장비는 [연결] 을 눌러 연결하세요" % ", ".join(done), "#2e7d32")
        self.render()
        return True


def attach(app, site="Site1", backend=None):
    """모드 탭 줄에 '🔎 장비 검색' 버튼 + 화면. 기능 스위치 discovery=false 면 아무것도 안 함"""
    flags = getattr(app, "features", None) or {}
    if not flags.get("discovery", True):
        return None
    btns = getattr(app, "view_btns", {})
    ref = btns.get("psu")
    if ref is None:
        return None
    bar = ref.master
    btn = tk.Label(bar, name="disc_tab", text="🔎 장비 검색", font=("맑은 고딕", 10, "bold"), padx=14, pady=3, cursor="hand2",
                   highlightthickness=1, highlightbackground="#5c6bc0", bg="#1f2b36", fg="#90a4ae")
    btn.pack(side="left", padx=(2, 0), pady=(6, 2), anchor="s", after=ref)
    host = ttk.Frame(app.root, name="discovery_host", padding=6)
    view = DiscoveryView(app, site, host, backend)
    view.btn = btn
    app.discovery = view

    orig_set_view = app.set_view
    orig_paint = app.paint_view_tabs

    def paint():
        orig_paint()
        if view.shown:
            btns["equip"].configure(bg="#1f2b36", fg="#90a4ae")
        btn.configure(bg="#5c6bc0" if view.shown else "#1f2b36", fg="white" if view.shown else "#90a4ae")

    def set_view(key, *a, **k):
        if key == TAB_KEY:
            if view.shown:
                return None
            if app.view != "equip":
                orig_set_view("equip")             # 장비 화면 (aux) 상태로 → 측정 중에도 갈 수 있음
            if app.view != "equip":
                return None
            app.equip_host.pack_forget()
            host.pack(side="top", fill="both", expand=True, padx=8, pady=8)
            view.shown = True
            paint()
            return None
        if view.shown:                             # 이 화면에서 나감 → 장비 화면 상태로 돌린 뒤 원래 동작
            host.pack_forget()
            view.shown = False
            app.equip_host.pack(side="top", fill="both", expand=True, padx=8, pady=8)
            if key == "equip":
                paint()
                return None
        return orig_set_view(key, *a, **k)

    app.set_view = set_view
    app.paint_view_tabs = paint
    btn.bind("<Button-1>", lambda e: app.set_view(TAB_KEY))
    paint()
    return view
