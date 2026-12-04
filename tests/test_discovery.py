# -*- coding: utf-8 -*-
"""장비 검색 · 역할 제안 · 식별 명령표 · 적용 미리보기 (가짜 VISA 목록 · 가짜 *IDN? · 보낸 명령을 기록하는 가짜 장비)

실제 장비 · VISA 에는 연결하지 않는다."""
import socket

import pytest

import instrument_discovery as ID

pytestmark = pytest.mark.correctness

IDNS = {
    "GPIB0::6::INSTR": "Keysight Technologies,E36155A,MY11111111,1.0.3",
    "GPIB0::5::INSTR": "Keysight Technologies,N6705C,MY22222222,D.03.06",
    "GPIB0::7::INSTR": "HEWLETT-PACKARD,E3631A,0,2.1-5.0-1.0",
    "GPIB0::8::INSTR": "Agilent Technologies,E3632A,0,1.6-5.0-1.0",
    "TCPIP0::192.168.0.11::inst0::INSTR": "Rohde&Schwarz,SMW200A,1412.0000K02/101010,4.70.026",
    "192.168.0.12": "Rohde&Schwarz,FSW-26,1331.5003K26/202020,4.80",
}


class FakeInst:
    """보낸 명령을 모두 기록 (query · write)"""

    def __init__(self, addr, log, idn=None, fail=False):
        self.addr, self.log, self.idn, self.fail = addr, log, idn, fail
        self.closed = False

    def query(self, cmd):
        self.log.append((self.addr, "query", cmd))
        if self.fail:
            raise TimeoutError("VI_ERROR_TMO")
        if cmd == "*IDN?":
            return self.idn
        return "0"

    def write(self, cmd):
        self.log.append((self.addr, "write", cmd))

    def close(self):
        self.closed = True
        self.log.append((self.addr, "close", ""))


class FakeBackend:
    def __init__(self, idns, resources):
        self.idns, self.res, self.log, self.opened = idns, resources, [], []

    def list_resources(self):
        return list(self.res)

    def open_visa(self, res, timeout_ms):
        self.opened.append(res)
        if res not in self.idns:
            return FakeInst(res, self.log, fail=True)
        return FakeInst(res, self.log, self.idns[res])

    def open_lan(self, host):
        self.opened.append(host)
        if host not in self.idns:
            raise socket.timeout("timed out")
        return FakeInst(host, self.log, self.idns[host])


RES = ["GPIB0::6::INSTR", "GPIB0::5::INSTR", "GPIB0::7::INSTR", "GPIB0::8::INSTR", "GPIB0::20::INSTR",
       "ASRL1::INSTR", "TCPIP0::192.168.0.11::inst0::INSTR"]


def test_parse_idn_and_model_key():
    d = ID.parse_idn("Keysight Technologies,E36155A (DEMO),MY00000000,1.0.0")
    assert d["maker"] == "Keysight Technologies" and d["serial"] == "MY00000000"
    assert ID.model_key(d["model"]) == "E36155A"
    assert ID.model_key("FSW-26") == "FSW" and ID.model_key("RTO2044") == "RTO" and ID.model_key("34401A") == ""
    assert ID.parse_idn("")["model"] == ""


@pytest.mark.parametrize("a,b", [
    ("GPIB0::6::INSTR", "gpib0::6"), ("GPIB::6::INSTR", "GPIB0::6::INSTR"),
    ("TCPIP0::192.168.0.11::inst0::INSTR", "192.168.0.11"), ("TCPIP::192.168.0.11::5025::SOCKET", " 192.168.0.11 "),
    ("USB0::0x2A8D::0x1202::MY123::INSTR", "usb0::0x2a8d::0x1202::my123::0::INSTR"),
])
def test_addr_key_same(a, b):
    assert ID.addr_key(a) == ID.addr_key(b)


def test_addr_key_different():
    assert ID.addr_key("GPIB0::6::INSTR") != ID.addr_key("GPIB0::16::INSTR")
    assert ID.addr_key("GPIB0::6::INSTR") != ID.addr_key("GPIB1::6::INSTR")
    assert ID.lan_host("TCPIP0::192.168.0.11::inst0::INSTR") == "192.168.0.11"
    assert ID.lan_host("GPIB0::6::INSTR") == ""


def test_scan_sends_only_idn_and_skips_connected():
    be = FakeBackend(IDNS, RES)
    connected = {ID.addr_key("GPIB0::6::INSTR"): "Vdd 전원", ID.addr_key("192.168.0.11"): "SMW 감시"}
    rows = ID.scan(be.list_resources(), be.open_visa, ["192.168.0.12", "192.168.0.11", "192.168.0.99"], be.open_lan, connected)
    by = {r["addr"]: r for r in rows}
    # 감시 중인 장비는 열지 않음 (VISA TCPIP 이름이 달라도 같은 IP 면 같은 장비)
    assert by["GPIB0::6::INSTR"]["state"] == "connected"
    assert by["TCPIP0::192.168.0.11::inst0::INSTR"]["state"] == "connected"
    assert "GPIB0::6::INSTR" not in be.opened and not any("192.168.0.11" in x for x in be.opened)
    assert "192.168.0.11" not in by                                # LAN 칸의 같은 IP 는 한 줄로
    assert by["ASRL1::INSTR"]["state"] == "skip" and "ASRL1::INSTR" not in be.opened
    assert by["GPIB0::5::INSTR"]["model"] == "N6705C" and by["GPIB0::5::INSTR"]["state"] == "ok"
    assert by["192.168.0.12"]["model"] == "FSW-26" and by["192.168.0.12"]["via"] == "LAN 5025"
    assert by["GPIB0::20::INSTR"]["state"] == "error"
    assert by["192.168.0.99"]["state"] == "error"
    # 보낸 명령은 *IDN? 하나뿐 · 연 장비는 모두 닫음
    sent = [c for _a, kind, c in be.log if kind in ("query", "write")]
    assert set(sent) == {"*IDN?"}
    assert not any(kind == "write" for _a, kind, _c in be.log)
    opened_ok = [a for a in be.opened if a in IDNS or a.startswith("GPIB")]
    closed = {a for a, kind, _c in be.log if kind == "close"}
    assert set(opened_ok) <= closed


def test_row_log_text_has_no_serial():
    rows = ID.scan(["GPIB0::5::INSTR"], FakeBackend(IDNS, []).open_visa)
    t = ID.row_log_text(rows[0])
    assert "MY22222222" not in t and "N6705C" in t


def test_suggest_roles_site_order():
    assert ID.suggest_roles("E36155A", "Site1")[0] == "s1_vdd"
    assert ID.suggest_roles("N6705C", "Site1")[0] == "s1_gate"
    s = ID.suggest_roles("E3631A", "Site1")
    assert s[:2] == ["s1_pk", "s1_da"] and set(s[2:]) == {"s2_drv", "s2_pk"}
    s2 = ID.suggest_roles("E3631A", "Site2")
    assert s2[:2] == ["s2_drv", "s2_pk"]
    assert ID.suggest_roles("E3632A", "Site2")[:2] == ["s2_vdd_a", "s2_vdd_b"]
    assert ID.suggest_roles("SMW200A (DEMO)", "Site1")[0] == "s1_sg"
    assert ID.suggest_roles("FSW-26", "Site2")[0] == "s2_sa"
    assert ID.suggest_roles("34401A", "Site1") == []


def test_config_roles_and_match():
    cfg1 = dict(psu_e="GPIB0::6::INSTR", psu_n="GPIB0::5::INSTR", pk_addr="GPIB0::7::INSTR", da_addr="GPIB0::8::INSTR",
                da_use=False, smw_host="192.168.0.11", fsw_host="demo", rto_host="")
    r1 = ID.config_roles("Site1", cfg1)
    assert r1["s1_vdd"] == "GPIB0::6::INSTR" and "s1_da" not in r1          # 드라이버 앰프 '사용' 꺼짐
    assert ID.match_config("TCPIP0::192.168.0.11::inst0::INSTR", r1) == ["s1_sg"]
    assert ID.match_config("GPIB0::9::INSTR", r1) == []
    cfg2 = dict(psu_e="GPIB0::8::INSTR + GPIB0::9::INSTR",
                psu_n="N6705C=GPIB0::5::INSTR, DRV=GPIB0::6::INSTR, PK=GPIB0::7::INSTR, CA_CH=1, DA_CH=3")
    r2 = ID.config_roles("Site2", cfg2)
    assert r2["s2_vdd_b"] == "GPIB0::9::INSTR" and r2["s2_pk"] == "GPIB0::7::INSTR"
    assert ID.match_config("GPIB0::6::INSTR", r2) == ["s2_drv"]


# ------------------------------------------------------------------ 식별: 출력 · 전압 · 전류 · 보호 명령을 절대 보내지 않음
DANGEROUS = ["OUTP ON", "OUTP:STAT ON", "OUTP ON,(@1)", "VOLT 5", "VOLT 5,(@3)", "CURR 0.1", "VOLT:PROT 10", "CURR:PROT:STAT OFF",
             "*RST", "*RCL 1", "APPL P6V,1,0.1", "INST:SEL P25V", "SOUR1:POW -10", "OUTP1 ON", "SOUR:POW:LIM 0",
             "INP:ATT 0", "SYST:BEEP;OUTP ON", 'DISP:TEXT "A";OUTP ON', 'DISP:TEXT "A"\nOUTP ON', "TRIG", "INIT", "CAL:VOLT 1"]


@pytest.mark.parametrize("cmd", DANGEROUS)
def test_identify_safe_rejects(cmd):
    assert not ID.is_identify_safe(cmd)


def test_identify_table_all_commands_safe():
    for model, t in ID.IDENTIFY.items():
        for c in t["show"] + t["clear"]:
            assert ID.is_identify_safe(c.replace("{text}", "ID 1")), (model, c)
        assert t["source"]


def test_identify_power_supplies_on_as_unverified():
    """2차: 원문 확인 못 한 전원 4 종은 '(명령 미확인)' 후보로 켬. RF 장비 · 모르는 모델은 끔"""
    for m in ("E3632A", "E3631A", "N6705C", "E36155A"):
        ok, t, why = ID.identify_info(m)
        assert ok and why == ID.UNVERIFIED_MARK and not t["verified"] and ID.is_unverified(m)
    for m in ("SMW200A", "FSW-26", "RTO2044", "34401A", ""):
        ok, _t, why = ID.identify_info(m)
        assert not ok and why
        with pytest.raises(ValueError):
            ID.identify_commands(m)


def test_identify_verified_flag_has_no_check(monkeypatch):
    """확인된 모델 (verified=True) 이면 SYST:ERR? 없이 글자 · 삐 · 지움만"""
    monkeypatch.setitem(ID.IDENTIFY, "E3631A", dict(ID.IDENTIFY["E3631A"], verified=True))
    log = []
    res = {}
    sent = ID.send_identify(FakeInst("a", log, "x"), "E3631A", "ID 1", sleep=lambda s: None, result=res)
    assert sent == ['DISP:TEXT "ID 1"', "SYST:BEEP", "DISP:TEXT:CLE"] and res == {"errors": [], "checked": False}


@pytest.mark.parametrize("r,none", [('+0,"No error"', True), ("0", True), ('-113,"Undefined header"', False),
                                    ('+101,"x"', False), ("", False)])
def test_err_is_none(r, none):
    assert ID.err_is_none(r) is none


def test_serial_tail():
    assert ID.serial_tail("MY40001234") == "1234" and ID.serial_tail("1331.5003K26/202020") == "2020"
    assert ID.serial_tail("0") == "" and ID.serial_tail("") == "" and ID.serial_tail(None) == ""


@pytest.mark.parametrize("model", ["E3631A", "E3632A", "E36155A"])
def test_send_identify_records_only_display_and_beep(model):
    log = []
    inst = FakeInst("GPIB0::7::INSTR", log, "x")
    waits = []
    res = {}
    sent = ID.send_identify(inst, model, 'id 1";OUTP ON', hold_s=2.5, sleep=waits.append, result=res)
    cmds = [c for _a, kind, c in log if kind == "write"]
    txt = ID.safe_text('id 1";OUTP ON')
    assert '"' not in txt and ";" not in txt and len(txt) <= 11            # 화면 글자의 따옴표 · ; 는 지워짐
    assert cmds == ['DISP:TEXT "%s"' % txt, "SYST:BEEP", "DISP:TEXT:CLE"]
    assert sent == ["SYST:ERR?", 'DISP:TEXT "%s"' % txt, "SYST:BEEP", "SYST:ERR?", "DISP:TEXT:CLE", "SYST:ERR?"]
    assert res == {"errors": [], "checked": True}
    assert waits == [2.5]
    assert {c for _a, kind, c in log if kind == "query"} == {"SYST:ERR?"}  # 질의는 오류 읽기뿐
    for c in cmds + ["SYST:ERR?"]:
        assert ID.is_identify_safe(c)
        body = c.split('"')[0]
        for w in ("OUTP", "VOLT", "CURR", "PROT", "APPL", "INST", "RST", "POW"):
            assert w not in body


def test_send_identify_clears_even_if_wait_fails():
    log = []
    inst = FakeInst("a", log, "x")

    def boom(_s):
        raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        ID.send_identify(inst, "E3631A", "ID 2", sleep=boom)
    assert [c for _a, k, c in log if k == "write"][-1] == "DISP:TEXT:CLE"


def test_send_identify_refuses_bad_table(monkeypatch):
    bad = dict(ID.IDENTIFY["E3631A"], show=['DISP:TEXT "{text}"', "OUTP ON"])
    monkeypatch.setitem(ID.IDENTIFY, "E3631A", bad)
    log = []
    with pytest.raises(ValueError):
        ID.send_identify(FakeInst("a", log, "x"), "E3631A", "ID 1", sleep=lambda s: None)
    assert log == []                                   # 하나라도 아니면 아무것도 안 보냄


def test_send_identify_unknown_model_sends_nothing():
    log = []
    for m in ("SMW200A", "34401A"):
        with pytest.raises(ValueError):
            ID.send_identify(FakeInst("a", log, "x"), m, "ID 1", sleep=lambda s: None)
    assert log == []


def test_send_identify_n6705c_beep_only():
    log = []
    res = {}
    ID.send_identify(FakeInst("a", log, "x"), "N6705C", "ID 1", sleep=lambda s: None, result=res)
    assert [c for _a, k, c in log if k == "write"] == ["SYST:BEEP"] and res["checked"]


class ErrInst(FakeInst):
    """식별 명령을 모르는 장비: 쓰기 뒤 SYST:ERR? 가 오류 하나, 그다음 '오류 없음'"""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.errs = ['-100,"Old error"']                       # 식별 전에 남아 있던 오류 (버려야 함)

    def write(self, cmd):
        super().write(cmd)
        if cmd.startswith("DISP"):
            self.errs.append('-113,"Undefined header"')

    def query(self, cmd):
        self.log.append((self.addr, "query", cmd))
        return self.errs.pop(0) if self.errs else '+0,"No error"'


def test_send_identify_unverified_reports_error():
    log = []
    res = {}
    ID.send_identify(ErrInst("a", log, "x"), "E3632A", "ID 1", sleep=lambda s: None, result=res)
    assert res["checked"] and res["errors"] == ['-113,"Undefined header"', '-113,"Undefined header"']
    assert '-100,"Old error"' not in res["errors"]
    assert [c for _a, k, c in log if k == "write"][-1] == "DISP:TEXT:CLE"


# ------------------------------------------------------------------ 적용 미리보기
CFG1 = dict(psu_e="DEMO", psu_n="DEMO", pk_addr="", da_addr="", da_use=False, smw_host="demo", fsw_host="demo", rto_host="demo")


def test_plan_apply_site1():
    ch, probs = ID.plan_apply("Site1", CFG1, [("GPIB0::6::INSTR", "s1_vdd"), ("GPIB0::5::INSTR", "s1_gate"),
                                              ("GPIB0::7::INSTR", "s1_pk"), ("TCPIP0::192.168.0.11::inst0::INSTR", "s1_sg")])
    d = {c["field"]: c for c in ch}
    assert d["psu_e"]["old"] == "DEMO" and d["psu_e"]["new"] == "GPIB0::6::INSTR"
    assert d["pk_addr"]["new"] == "GPIB0::7::INSTR" and d["pk_addr"]["old"] == ""
    assert d["smw_host"]["new"] == "192.168.0.11"                         # LAN 역할 칸에는 IP 만
    assert not probs


def test_plan_apply_unchanged_connected_and_conflicts():
    cfg = dict(CFG1, psu_e="GPIB0::6::INSTR")
    ch, probs = ID.plan_apply("Site1", cfg, [("gpib0::6::INSTR", "s1_vdd")])
    assert ch == [] and probs == []                                       # 같은 주소 → 바뀌는 칸 없음
    ch, probs = ID.plan_apply("Site1", CFG1, [("GPIB0::6::INSTR", "s1_vdd")], connected_fields={"psu_e"})
    assert ch == [] and any("연결 중" in p for p in probs)
    ch, probs = ID.plan_apply("Site1", CFG1, [("GPIB0::6::INSTR", "s1_vdd"), ("GPIB0::9::INSTR", "s1_vdd")])
    assert any("주소 두 개" in p for p in probs)
    ch, probs = ID.plan_apply("Site1", CFG1, [("GPIB0::7::INSTR", "s2_drv")])
    assert ch == [] and any("Site2" in p for p in probs)
    ch, probs = ID.plan_apply("Site1", CFG1, [("GPIB0::8::INSTR", "s1_da")])
    assert ch[0]["note"]                                                  # 드라이버 앰프 사용 체크는 그대로 알림


def test_plan_apply_site2_keeps_format():
    cfg = dict(psu_e="GPIB0::8::INSTR || GPIB0::9::INSTR",
               psu_n="N6705C=GPIB0::5::INSTR, DRV=GPIB0::6::INSTR, PK=GPIB0::7::INSTR, CA_CH=2, DA_CH=4")
    ch, probs = ID.plan_apply("Site2", cfg, [("GPIB0::10::INSTR", "s2_vdd_b"), ("GPIB0::11::INSTR", "s2_pk")])
    d = {c["field"]: c["new"] for c in ch}
    assert d["psu_e"] == "GPIB0::8::INSTR || GPIB0::10::INSTR"
    assert d["psu_n"] == "N6705C=GPIB0::5::INSTR, DRV=GPIB0::6::INSTR, PK=GPIB0::11::INSTR, CA_CH=2, DA_CH=4"
    assert not probs
