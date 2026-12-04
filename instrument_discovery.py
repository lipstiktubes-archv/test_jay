# -*- coding: utf-8 -*-
"""장비 검색 (자동 인식) · 역할 제안 · 전압 없는 식별 - 화면 (tkinter) 없이 쓰는 부분

하는 일
- VISA 자원 목록 (GPIB · USB · TCPIP) 과 사람이 넣은 LAN 주소 (raw socket 5025) 에 *IDN? 만 보낸다.
- 이미 프로그램이 연결해 감시 중인 장비 (같은 주소 · 같은 IP) 에는 새 세션을 열지 않는다 → '연결됨' 으로만 표시.
- *IDN? 의 모델로 Site1 · Site2 구성에서 맡을 역할을 제안한다.
- [식별]: 장비 앞판에 짧은 글자 + 삐 소리 → 몇 초 뒤 글자 지움. 출력 · 전압 · 전류 · 보호 설정 명령은 절대 보내지 않는다
  (send_identify 가 보내기 전에 명령마다 is_identify_safe 로 검사 · 하나라도 아니면 아무것도 안 보냄).
- [적용] 미리보기: 바뀌는 설정 칸 (이전 → 새 값) 목록만 만든다. 실제로 바꾸는 일은 discovery_ui 가 사람 확인 뒤에.

시리얼 번호는 결과 dict 에만 두고 로그 · 파일로 내보내지 않는다 (row_log_text 는 시리얼을 뺌).
psu_panel · site2 · ext_psu · visa_reconnect 를 import 하지 않는다 (Site1 실행에 Site2 코드가 끼지 않게, 바이어스 코드와 분리).
"""
import re
import socket
import time

LAN_PORT = 5025
IDN_TIMEOUT_MS = 1500

# ------------------------------------------------------------------ *IDN? 풀기


def parse_idn(idn):
    """'제조사,모델,시리얼,펌웨어' → dict(maker, model, serial, fw). 모자라면 빈칸"""
    parts = [p.strip() for p in str(idn or "").strip().split(",")]
    parts += [""] * (4 - len(parts))
    return dict(maker=parts[0], model=parts[1], serial=parts[2], fw=",".join(parts[3:]).strip(","))


def model_key(model):
    """모델 글자 → 표의 열쇠 (E36155A · N6705C · E3631A · E3632A · SMW200A · FSW · RTO). 모르면 ''"""
    m = re.sub(r"\s*\(.*?\)\s*", "", str(model or "")).strip().upper()   # 'E36155A (DEMO)' → 'E36155A'
    for k in ("E36155A", "N6705C", "E3631A", "E3632A", "SMW200A"):
        if m.startswith(k):
            return k
    if m.startswith("FSW"):
        return "FSW"
    if m.startswith("RTO"):
        return "RTO"
    return ""


# ------------------------------------------------------------------ 주소 비교


def addr_key(addr):
    """같은 장비인지 비교하는 열쇠.
    GPIB0::6::INSTR → GPIB0::6 · TCPIP0::192.168.0.11::inst0::INSTR / ::5025::SOCKET / 192.168.0.11 → LAN:192.168.0.11
    USB0::0x2A8D::0x1202::MY123::INSTR → USB::0X2A8D::0X1202::MY123 · DEMO... → 그대로 (대문자)"""
    a = str(addr or "").strip()
    if not a:
        return ""
    u = a.upper().replace(" ", "")
    if u.startswith("DEMO"):
        return u
    m = re.match(r"^GPIB(\d*)::(\d+)", u)
    if m:
        return "GPIB%s::%s" % (m.group(1) or "0", m.group(2))
    m = re.match(r"^TCPIP\d*::([^:]+)::", u + "::")
    if m:
        return "LAN:" + m.group(1).lower()
    m = re.match(r"^USB\d*::([^:]+)::([^:]+)::([^:]+)", u)
    if m:
        return "USB::%s::%s::%s" % m.groups()
    if "::" not in u:
        return "LAN:" + a.strip().lower()
    return u


def lan_host(addr):
    """LAN 주소 열쇠 → IP (SMW · FSW · RTO 칸에 넣을 값). LAN 이 아니면 ''"""
    k = addr_key(addr)
    return k[4:] if k.startswith("LAN:") else ""


# ------------------------------------------------------------------ 사이트 구성 (역할)
#   field = 설정 칸 이름 (discovery_ui 가 화면 칸에 연결) · models = 맡을 수 있는 모델 열쇠 (앞이 더 맞음)
ROLES = [
    # Site1 = 원래 PA Bench Monitor (pa_bench_monitor.py) + ext_psu (외부 전원)
    dict(id="s1_vdd", site="Site1", label="Vdd 드레인 전원 (E36155A)", field="psu_e", models=["E36155A"]),
    dict(id="s1_gate", site="Site1", label="게이트 바이어스 N6705C (CH1 DRV · CH2 CA · CH3 PK)", field="psu_n", models=["N6705C"]),
    dict(id="s1_pk", site="Site1", label="외부 PK 게이트 전원 (기본 출력 +25V)", field="pk_addr", models=["E3631A", "E3632A", "N6705C"]),
    dict(id="s1_da", site="Site1", label="드라이버 앰프 전원 (ON/OFF 만)", field="da_addr", models=["E3632A", "E3631A", "N6705C", "E36155A"]),
    dict(id="s1_sg", site="Site1", label="신호발생기 SMW200A", field="smw_host", models=["SMW200A"], lan=True),
    dict(id="s1_sa", site="Site1", label="스펙트럼 분석기 FSW", field="fsw_host", models=["FSW"], lan=True),
    dict(id="s1_scope", site="Site1", label="오실로스코프 RTO (전류)", field="rto_host", models=["RTO"], lan=True),
    # Site2 = site2.py (Vdd E3632A × 2 · 게이트 N6705C + E3631A × 2)
    dict(id="s2_vdd_a", site="Site2", label="Vdd 앞 장비 (먼저 올림, E3632A)", field="psu_e_a", models=["E3632A"]),
    dict(id="s2_vdd_b", site="Site2", label="Vdd 뒤 장비 (E3632A)", field="psu_e_b", models=["E3632A"]),
    dict(id="s2_n", site="Site2", label="N6705C (CA 게이트 · 드라이버 앰프 CH3)", field="psu_n_n", models=["N6705C"]),
    dict(id="s2_drv", site="Site2", label="E3631A (1) DRV 게이트 +6V", field="psu_n_drv", models=["E3631A"]),
    dict(id="s2_pk", site="Site2", label="E3631A (2) PK 게이트 +6V/+25V", field="psu_n_pk", models=["E3631A"]),
    dict(id="s2_sg", site="Site2", label="신호발생기 SMW200A", field="smw_host", models=["SMW200A"], lan=True),
    dict(id="s2_sa", site="Site2", label="스펙트럼 분석기 FSW", field="fsw_host", models=["FSW"], lan=True),
    dict(id="s2_scope", site="Site2", label="오실로스코프 RTO (전류)", field="rto_host", models=["RTO"], lan=True),
]
ROLE = {r["id"]: r for r in ROLES}

FIELD_LABEL = {
    "psu_e": "Vdd 전원 주소 (E36155A 칸)", "psu_n": "게이트 N6705C 주소 칸",
    "da_addr": "외부 전원: 드라이버 앰프 주소", "pk_addr": "외부 전원: PK 게이트 주소",
    "smw_host": "SMW200A IP", "fsw_host": "FSW IP", "rto_host": "RTO2044 IP",
}


def suggest_roles(model, site="Site1"):
    """모델 → 제안 역할 id 목록. 지금 사이트 역할이 먼저, 그 안에서는 모델이 더 맞는 (models 앞쪽) 역할이 먼저"""
    k = model_key(model)
    if not k:
        return []
    hits = [r for r in ROLES if k in r["models"]]
    return [r["id"] for r in sorted(hits, key=lambda r: (r["site"] != site, r["models"].index(k)))]


def split_site2_vdd(text):
    """'A + B' (직렬) · 'A || B' (병렬) · 'A' → ([A, B], 'series'|'parallel')"""
    t = str(text or "").strip()
    if "||" in t:
        a, b = t.split("||", 1)
        return [a.strip(), b.strip()], "parallel"
    if "+" in t:
        a, b = t.split("+", 1)
        return [a.strip(), b.strip()], "series"
    return [t, ""], "series"


def split_site2_gate(text):
    """'N6705C=…, DRV=…, PK=…, CA_CH=1, DA_CH=3' → dict. 형식이 아니면 {'N6705C': text}"""
    t = str(text or "").strip()
    if "=" not in t:
        return {"N6705C": t}
    out = {}
    for part in t.split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip().upper()] = v.strip()
    return out


def config_roles(site, cfg):
    """지금 설정 dict (psu_e · psu_n · da_addr · da_use · pk_addr · smw_host · fsw_host · rto_host) → {역할 id: 주소}"""
    out = {}
    lan = {"sg": cfg.get("smw_host"), "sa": cfg.get("fsw_host"), "scope": cfg.get("rto_host")}
    if site == "Site2":
        (va, vb), _md = split_site2_vdd(cfg.get("psu_e"))
        g = split_site2_gate(cfg.get("psu_n"))
        out.update(s2_vdd_a=va, s2_vdd_b=vb, s2_n=g.get("N6705C", ""), s2_drv=g.get("DRV", ""), s2_pk=g.get("PK", ""))
        pre = "s2_"
    else:
        out.update(s1_vdd=cfg.get("psu_e", ""), s1_gate=cfg.get("psu_n", ""), s1_pk=cfg.get("pk_addr", ""),
                   s1_da=cfg.get("da_addr", "") if cfg.get("da_use", True) else "")
        pre = "s1_"
    for k, v in lan.items():
        out[pre + k] = v or ""
    return {k: (v or "").strip() for k, v in out.items() if (v or "").strip()}


def match_config(addr, roles_map):
    """주소가 지금 설정의 어느 역할 주소와 같은지 → 역할 id 목록"""
    k = addr_key(addr)
    return [rid for rid, a in roles_map.items() if k and addr_key(a) == k]


# ------------------------------------------------------------------ 검색 (*IDN? 만)


class LanSocket:
    """raw socket (TCP 5025) *IDN? 전용 - SMW · FSW 는 VISA 목록에 안 나올 수 있음"""

    def __init__(self, host, port=LAN_PORT, timeout=2.0):
        self.sock = socket.create_connection((host, int(port)), timeout=timeout)
        self.sock.settimeout(timeout)
        self.buf = b""

    def write(self, cmd):
        self.sock.sendall((cmd + "\n").encode("ascii"))

    def query(self, cmd):
        self.write(cmd)
        t0 = time.time()
        while b"\n" not in self.buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("연결이 끊김")
            self.buf += chunk
            if time.time() - t0 > 5:
                raise TimeoutError("응답 없음")
        line, self.buf = self.buf.split(b"\n", 1)
        return line.decode("ascii", "replace").strip()

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass


def _via(addr):
    u = str(addr).upper()
    for p in ("GPIB", "USB", "TCPIP", "ASRL"):
        if u.startswith(p):
            return "LAN (VISA)" if p == "TCPIP" else p
    return "LAN 5025"


def scan(resources, open_visa, lan_hosts=(), open_lan=None, connected=None, timeout_ms=IDN_TIMEOUT_MS, progress=None):
    """resources: VISA 자원 이름 목록 · open_visa(res, timeout_ms) → 장비 (query · close)
    lan_hosts: 사람이 넣은 IP 목록 · open_lan(host) → 장비 (query · close)
    connected: {주소 열쇠: 설명} - 프로그램이 연결해 감시 중인 장비 (새 세션 안 엶)
    → 줄 dict 목록 (addr, via, key, state='ok'|'connected'|'skip'|'error', idn, maker, model, serial, fw, note)
    보내는 명령은 *IDN? 하나뿐."""
    connected = connected or {}
    rows, seen = [], set()
    items = [(r, "visa") for r in resources or []] + [(h, "lan") for h in lan_hosts or [] if str(h).strip()]
    for addr, how in items:
        addr = str(addr).strip()
        key = addr_key(addr)
        if key in seen:
            continue
        seen.add(key)
        row = dict(addr=addr, via=_via(addr) if how == "visa" else "LAN 5025", key=key, state="", idn="",
                   maker="", model="", serial="", fw="", note="")
        rows.append(row)
        if progress:
            progress(addr)
        if addr.upper().startswith("ASRL"):
            row.update(state="skip", note="시리얼 포트 - 건너뜀")
            continue
        if key in connected:
            row.update(state="connected", note="연결됨 (%s) - 감시 중이라 건너뜀" % connected[key])
            continue
        if how == "lan" and open_lan is None:
            row.update(state="skip", note="LAN 열기 없음")
            continue
        inst = None
        try:
            inst = open_visa(addr, timeout_ms) if how == "visa" else open_lan(addr)
            idn = inst.query("*IDN?").strip()
            row.update(state="ok", idn=idn, **parse_idn(idn))
        except Exception as e:
            row.update(state="error", note="응답 없음 (%s)" % str(e)[:60])
        finally:
            if inst is not None:
                try:
                    inst.close()
                except Exception:
                    pass
    return rows


def row_log_text(row):
    """로그 · 상태줄용 한 줄 - 시리얼 번호는 넣지 않음"""
    if row.get("state") == "ok":
        return "%s → %s %s" % (row["addr"], row.get("maker", ""), row.get("model", ""))
    return "%s → %s" % (row["addr"], row.get("note", row.get("state", "")))


# ------------------------------------------------------------------ 식별 (글자 · 삐 소리) - 전압 · 출력 명령 없음
#   verified=True  = 매뉴얼 원문으로 명령을 확인함 → [식별] 버튼
#   verified=False + candidate=True = 원문 확인 못 한 후보 명령 → [식별] 버튼은 켜되 '(명령 미확인)' 표시,
#       보낸 뒤 SYST:ERR? 로 오류를 보고 오류면 '이 모델은 소리/글자 식별 안 됨' (주인 결정 · 2차 지시)
#   candidate 도 아니면 버튼 끔. 어느 경우든 보내기 전에 허용 모양 검사 (출력 · 전압 · 전류 · 보호 금지)
#   2026-12-04: 이 환경에서는 Keysight 매뉴얼 원문 (PDF) 을 받아 읽지 못함 → 전원 4 종 모두 '명령 미확인' 후보
IDENTIFY = {
    "E3632A": dict(
        verified=False, candidate=True, max_len=11,
        show=['DISP:TEXT "{text}"', "SYST:BEEP"], clear=["DISP:TEXT:CLE"],
        source="후보: Keysight E3632A User's Guide (9018-01309) 4장 Display Control · System-Related Commands "
               "- 원문 못 읽음 (Keysight 링크가 목록 화면만 줌)"),
    "E3631A": dict(
        verified=False, candidate=True, max_len=11,
        show=['DISP:TEXT "{text}"', "SYST:BEEP"], clear=["DISP:TEXT:CLE"],
        source="후보: Keysight E3631A User's Guide (9018-01308) 4장 Display Control · System-Related Commands "
               "- 원문 못 읽음 (Keysight 링크가 목록 화면만 줌)"),
    "N6705C": dict(
        verified=False, candidate=True, max_len=11,
        show=["SYST:BEEP"], clear=[],
        source="후보: Keysight N6705 Programmer's Reference (9018-03616) SYSTem 하위 명령 - 원문 못 읽음. "
               "앞판 글자 명령은 넣지 않음 (삐 소리만)"),
    "E36155A": dict(
        verified=False, candidate=True, max_len=11,
        show=['DISP:TEXT "{text}"', "SYST:BEEP"], clear=["DISP:TEXT:CLE"],
        source="후보: Keysight E36150 Series Programming Guide (9922-02325) DISPlay:TEXT · SYSTem:BEEPer "
               "- 검색 결과 목차에 이름만 보임, 본문 원문 못 읽음"),
    "SMW200A": dict(verified=False, show=[], clear=[],
                    source="R&S SMW200A 는 LAN - 앞판 Setup > Network 의 IP 로 확인 (식별 명령 확인 전 - 꺼둠)"),
    "FSW": dict(verified=False, show=[], clear=[],
                source="R&S FSW 는 LAN - 앞판 Setup > Network 의 IP 로 확인 (식별 명령 확인 전 - 꺼둠)"),
    "RTO": dict(verified=False, show=[], clear=[],
                source="R&S RTO 는 LAN - 앞판 Setup 의 IP 로 확인 (식별 명령 확인 전 - 꺼둠)"),
}

# 식별에서 허용하는 명령 모양 (이것 말고는 보내지 않음)
_SAFE = [
    re.compile(r'^DISP(LAY)?(:WIND(OW)?)?:TEXT(:DATA)? "[A-Z0-9 #\-]{0,12}"$'),
    re.compile(r"^DISP(LAY)?(:WIND(OW)?)?:TEXT:CLE(AR)?$"),
    re.compile(r"^SYST(EM)?:BEEP(ER)?(:IMM(EDIATE)?)?$"),
    re.compile(r"^\*IDN\?$"),
    re.compile(r"^SYST(EM)?:ERR(OR)?(:NEXT)?\?$"),                   # 오류 읽기 (명령 미확인 모델 확인용)
]
ERR_QUERY = "SYST:ERR?"
UNVERIFIED_MARK = "(명령 미확인)"
NOT_SUPPORTED = "이 모델은 소리/글자 식별 안 됨"
SERIAL_HINT = "장비 뒷면/앞판 시리얼과 비교"
# 이 낱말이 들어가면 무조건 거절 (출력 · 전압 · 전류 · 보호 · 초기화 · 저장 · 트리거)
FORBIDDEN = ("OUTP", "VOLT", "CURR", "POW", "SOUR", "APPL", "PROT", "INST", "OVP", "OCP", "RST", "RCL", "SAV",
             "TRG", "TRIG", "INIT", "CAL", "MEM", "LEV", "AMPL", "FREQ", "RF", "STAT")


def is_identify_safe(cmd):
    c = str(cmd).strip().upper()
    body = c.split('"')[0]                          # 따옴표 안 (화면 글자) 은 낱말 검사에서 뺌 - 모양 검사가 따로 막음
    if any(w in body for w in FORBIDDEN):
        return False
    return any(p.match(c) for p in _SAFE)


def identify_info(model):
    """모델 → (켤 수 있나, 명령표 dict 또는 None, 이유). 명령 미확인 후보는 켜되 이유에 '(명령 미확인)'"""
    k = model_key(model)
    t = IDENTIFY.get(k)
    if t is None:
        return False, None, "명령표에 없는 모델 - 식별 끔"
    if not t["show"]:
        return False, t, "식별 명령 없음 - 식별 끔"
    if t["verified"]:
        return True, t, ""
    if t.get("candidate"):
        return True, t, UNVERIFIED_MARK
    return False, t, "매뉴얼 확인 전 - 식별 끔"


def is_unverified(model):
    t = IDENTIFY.get(model_key(model))
    return bool(t and not t["verified"])


def err_is_none(resp):
    """SYST:ERR? 응답이 '오류 없음' (+0,"No error") 인지"""
    s = str(resp or "").strip()
    m = re.match(r'^([+-]?\d+)', s)
    return bool(m) and int(m.group(1)) == 0


def serial_tail(serial, n=4):
    """시리얼 끝 n 자리 (화면에만 - 파일 · 로그로 내보내지 않음). 없거나 '0' 이면 ''"""
    s = re.sub(r"[^0-9A-Za-z]", "", str(serial or ""))
    if not s or set(s) == {"0"}:
        return ""
    return s[-n:]


def safe_text(text, max_len=11):
    t = re.sub(r"[^A-Z0-9 #\-]", "", str(text or "").upper())
    return t[:max_len] or "FOUND"


def identify_commands(model, text="FOUND"):
    """→ (보여 줄 명령 목록, 지울 명령 목록). 확인 안 된 모델이면 ValueError"""
    ok, t, why = identify_info(model)
    if not ok:
        raise ValueError(why)
    txt = safe_text(text, t.get("max_len", 11))
    show = [c.replace("{text}", txt) for c in t["show"]]
    return show, list(t["clear"])


def _read_errors(inst, sent, limit=10):
    """SYST:ERR? 를 '오류 없음' 이 나올 때까지 (최대 limit 번) → 오류 응답 목록"""
    errs = []
    for _ in range(limit):
        sent.append(ERR_QUERY)
        r = str(inst.query(ERR_QUERY)).strip()
        if err_is_none(r):
            break
        errs.append(r[:60])
    return errs


def send_identify(inst, model, text="FOUND", hold_s=3.0, sleep=time.sleep, result=None):
    """식별: 글자 · 삐 → hold_s 초 기다림 → 글자 지움. 보내기 전에 모든 명령을 검사 (하나라도 아니면 아무것도 안 보냄)
    명령 미확인 모델: 보내기 전에 남은 오류를 비우고 (SYST:ERR? 만), 보낸 뒤 SYST:ERR? 로 오류 확인 → result['errors']
    → 보낸 명령 목록 (질의 포함)"""
    show, clear = identify_commands(model, text)
    check = is_unverified(model)
    cmds = show + clear + ([ERR_QUERY] if check else [])
    bad = [c for c in cmds if not is_identify_safe(c)]
    if bad:
        raise ValueError("허용하지 않는 명령: %s" % ", ".join(bad))
    res = result if result is not None else {}
    res.update(errors=[], checked=check)
    sent = []
    if check:
        _read_errors(inst, sent)                         # 이전 오류는 버림 (이 식별과 상관없음)
    try:
        for c in show:
            inst.write(c)
            sent.append(c)
        if check:
            res["errors"] += _read_errors(inst, sent)
        sleep(hold_s)
    finally:
        for c in clear:
            try:
                inst.write(c)
                sent.append(c)
            except Exception:
                pass
        if check and clear:
            try:
                res["errors"] += _read_errors(inst, sent)
            except Exception:
                pass
    return sent


# ------------------------------------------------------------------ 역할 적용 미리보기


def value_for(role_id, addr):
    """역할 칸에 넣을 값: LAN 역할 → IP, 그 밖 → 주소 그대로"""
    r = ROLE[role_id]
    if r.get("lan"):
        return lan_host(addr) or str(addr).strip()
    return str(addr).strip()


def _same_value(a, b):
    """설정 칸 값이 같은지: 주소 하나면 주소 열쇠로, 여러 장비를 묶은 글자 (Site2 'A + B' · 'N6705C=…') 면 글자 그대로"""
    if any(t in a + b for t in ("+", "|", "=")):
        return a.upper().replace(" ", "") == b.upper().replace(" ", "")
    return addr_key(a) == addr_key(b)


def plan_apply(site, cfg, choices, connected_fields=()):
    """choices: [(주소, 역할 id)] → (바뀌는 칸 목록, 문제 목록)
    바뀌는 칸 = dict(field, label, old, new, note). Site2 의 Vdd · 게이트 칸은 원래 형식 ('A + B' · 'N6705C=…') 으로 합침.
    connected_fields: 지금 연결 중인 설정 칸 → 바꾸지 않고 문제 목록에 (연결 해제 뒤 다시)"""
    probs = []
    by_role = {}
    for addr, rid in choices:
        if not rid:
            continue
        if rid not in ROLE:
            probs.append("모르는 역할 %s" % rid)
            continue
        if ROLE[rid]["site"] != site:
            probs.append("%s 는 %s 역할 - 지금 실행 중인 %s 에는 적용 안 함" % (ROLE[rid]["label"], ROLE[rid]["site"], site))
            continue
        if rid in by_role and addr_key(by_role[rid]) != addr_key(addr):
            probs.append("같은 역할 (%s) 에 주소 두 개: %s · %s" % (ROLE[rid]["label"], by_role[rid], addr))
            continue
        by_role[rid] = addr
    keys = {}
    for rid, addr in by_role.items():
        k = addr_key(addr)
        if k in keys and ROLE[keys[k]]["field"] != ROLE[rid]["field"] and not {rid, keys[k]} <= {"s1_pk", "s1_da"}:
            probs.append("한 장비 (%s) 에 역할 두 개: %s · %s" % (addr, ROLE[keys[k]]["label"], ROLE[rid]["label"]))
        keys[k] = rid
    new = {}
    for rid, addr in by_role.items():
        new[ROLE[rid]["field"]] = value_for(rid, addr)
    if site == "Site2":
        (va, vb), md = split_site2_vdd(cfg.get("psu_e"))
        if "psu_e_a" in new or "psu_e_b" in new:
            a, b = new.pop("psu_e_a", va), new.pop("psu_e_b", vb)
            new["psu_e"] = (a + (" + " if md == "series" else " || ") + b) if (a and b) else (a or b)
        g = split_site2_gate(cfg.get("psu_n"))
        if any(k in new for k in ("psu_n_n", "psu_n_drv", "psu_n_pk")):
            n, d, p = new.pop("psu_n_n", g.get("N6705C", "")), new.pop("psu_n_drv", g.get("DRV", "")), new.pop("psu_n_pk", g.get("PK", ""))
            if n and d and p:
                new["psu_n"] = "N6705C=%s, DRV=%s, PK=%s, CA_CH=%s, DA_CH=%s" % (n, d, p, g.get("CA_CH", "1"), g.get("DA_CH", "3"))
            elif n and not (d or p):
                new["psu_n"] = n
            else:
                probs.append("Site2 게이트는 N6705C · DRV · PK 세 주소가 다 있어야 함 (지금 설정과 합쳐도 모자람)")
    changes = []
    for f, v in new.items():
        old = str(cfg.get(f, "") or "").strip()
        if old and _same_value(old, v):
            continue
        if f in connected_fields:
            probs.append("%s: 지금 연결 중이라 안 바꿈 (연결 해제 뒤 다시 [적용])" % FIELD_LABEL.get(f, f))
            continue
        note = ""
        if f == "da_addr" and not cfg.get("da_use"):
            note = "'드라이버 앰프 전원 사용' 체크는 그대로 (꺼져 있음)"
        changes.append(dict(field=f, label=FIELD_LABEL.get(f, f), old=old, new=v, note=note))
    return changes, probs
