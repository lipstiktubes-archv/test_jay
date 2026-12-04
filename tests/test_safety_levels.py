# -*- coding: utf-8 -*-
"""안전 레벨 표시: 장비 질의표는 읽기 질의만 · 실패하면 그 장비는 멈춤 · 프로그램 쪽 값은 읽기만 (가짜 장비 · 가짜 화면 칸)"""
import socket

import pytest

import safety_levels as SL

pytestmark = pytest.mark.correctness


class Var:
    def __init__(self, v):
        self.v = v

    def get(self):
        return self.v

    def set(self, v):
        raise AssertionError("프로그램 값을 바꾸면 안 됨")


class Rec:
    def __init__(self, fail_at=None, exc=RuntimeError):
        self.sent, self.fail_at, self.exc = [], fail_at, exc

    def query(self, cmd):
        self.sent.append(cmd)
        if self.fail_at is not None and len(self.sent) == self.fail_at:
            raise self.exc("err")
        return "1.0"

    def write(self, cmd):
        raise AssertionError("쓰기 명령을 보내면 안 됨: %s" % cmd)


def test_all_queries_are_read_only():
    for model, qs in SL.QUERIES.items():
        assert qs
        for name, cmd, src in qs:
            assert SL.is_query_only(cmd), (model, cmd)
            assert src
    for bad in ("VOLT:PROT 10", "OUTP ON", "CURR?;OUTP ON", "SOUR1:POW:LIM 0", ""):
        assert not SL.is_query_only(bad)


@pytest.mark.parametrize("model", ["E36155A (DEMO)", "N6705C", "E3631A", "E3632A", "SMW200A", "FSW-26"])
def test_read_device_queries_only(model):
    r = Rec()
    rows = SL.read_device(r, model)
    assert len(rows) == len(SL.queries_for(model)) == len(r.sent)
    assert all(c.split()[0].endswith("?") for c in r.sent)


def test_read_device_stops_at_first_failure():
    r = Rec(fail_at=2)
    rows = SL.read_device(r, "E36155A")
    assert len(r.sent) == 2 and "읽기 실패" in rows[-1][1]


def test_read_device_reraises_timeout():
    r = Rec(fail_at=1, exc=socket.timeout)
    with pytest.raises(socket.timeout):
        SL.read_device(r, "SMW200A")
    assert len(r.sent) == 1


def test_unknown_model_sends_nothing():
    r = Rec()
    rows = SL.read_device(r, "34401A")
    assert r.sent == [] and "질의표 없음" in rows[0][1]


class FakeP:
    def __init__(self):
        self.lim = {k: Var(v) for k, v in dict(vdd_max="50", vdd_imax="2", g_min="2", g_max="6", g_imax="0.08").items()}
        self.sq = {"dpd_imax": Var("1.2"), "imax": Var("1.5")}

    def lim_prefix(self):
        return "dpd_"

    def sqf(self, k, d):
        try:
            return float(self.sq[k].get())
        except KeyError:
            return d


def test_psu_program_values():
    d = dict(SL.psu_program_values(FakeP()))
    assert d["Vdd 최대 (프로그램 한계)"] == "50 V"
    assert d["게이트 범위"] == "2 ~ 6 V"
    assert d["이상 감시 최대 Id (DPD)"] == "1.2 A"


class FakeApp:
    var_smw_max = Var("10")
    var_mod_max = Var("5")
    dpd = None


def test_smw_program_values_without_dpd():
    d = dict(SL.smw_program_values(FakeApp()))
    assert d["SG 최대 허용 (Pulse)"] == "10 dBm" and "DPD SG 최대 · Pout 상한" in d
