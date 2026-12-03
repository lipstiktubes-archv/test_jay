# -*- coding: utf-8 -*-
"""dpd_engine.Engine 엔드투엔드 테스트 - 데모 장비 (DemoBench: DemoSMW → DemoPA → DemoFSW) 만 쓴다.

실제 장비 주소는 쓰지 않는다 (smw_host / fsw_host = "demo").
마커 뜻은 test_dpd_core.py 머리말과 같다 (correctness = 올바름 검증, characterization = 현재 동작 고정).

설정 BASE: NR 100 MHz · n_sym 8 · SG +3 dBm (데모 PA 압축 영역) · GMP K7 M4 L1 · ILA · 3 회 · 모델 크기 자동 끔.

허용 오차의 근거 (2026-12-03, 커밋 47e171f, 이 Linux 환경에서 잼):
 (가) 같은 설정 6 회: 결과가 비트 단위로 같았다 (DemoBench rng=7 · DemoPA rng=3 시드 고정, 시간 의존 없음).
      ACLR 읽기 I/Q:      OFF 최악 -32.983 dBc · DPD 최고 -45.318 dBc · 개선 12.335 dB · EVM OFF 4.588 % → DPD1 2.026 %
      ACLR 읽기 FSW(데모): OFF 최악 -36.044 dBc · DPD 최고 -48.396 dBc · 개선 12.352 dB
 (나) 시드만 바꿔 8 회 (DemoBench 캡처 지연 · 위상 · 시작점 시드 100~107, DemoPA 잡음 시드 200~207):
      I/Q:  OFF -32.984 ~ -32.979 · 최고 -45.491 ~ -45.015 · 개선 12.04 ~ 12.51 dB · EVM DPD1 2.015 ~ 2.031 % · NMSE 최악 -45.58 ~ -45.24 dB
      FSW:  OFF -36.039 ~ -36.002 · 최고 -48.586 ~ -48.065 · 개선 12.05 ~ 12.58 dB
      Pout (OFF) 는 모두 40.820 dBm.
 → 기준: (나) 범위 바깥으로 약 0.5 dB (OFF 처럼 범위가 아주 좁으면 0.3 dB) 여유를 둔다.
   시드 고정이라 지금은 (가) 처럼 늘 같은 값이 나오지만, numpy 버전 · CPU 에 따라 소수점이 달라질 수 있어 (나) 범위로 잡았다.
"""
import math

import pytest

import dpd_core as C
import dpd_engine as E
import instruments as I

correctness = pytest.mark.correctness
characterization = pytest.mark.characterization

BASE = dict(smw_host="demo", fsw_host="demo", n_sym=8, auto_model=False, iters=3,
            sg_dbm=3.0, sg_max_dbm=20.0)


def run_engine(**kw):
    p = dict(BASE)
    p.update(kw)
    logs, results = [], []
    e = E.Engine(p, log=logs.append, on_result=results.append)
    rs = e.run(do_dpd=True)
    return e, rs, logs, results


@pytest.fixture(scope="module")
def iq_run():
    return run_engine(aclr_src="iq")


def worst(r):
    return C.aclr_worst(r)


@correctness
def test_open_pair_demo_is_virtual():
    smw, fsw = I.open_pair("demo", "DEMO")
    assert isinstance(smw, I.DemoSMW) and isinstance(fsw, I.DemoFSW)
    assert smw.b is fsw.b
    assert "DEMO" in smw.idn and "DEMO" in fsw.idn


@correctness
def test_engine_dpd_improves_aclr(iq_run):
    """DPD 가 ACLR · EVM 을 실제로 낫게 한다 (데모 PA 압축 영역). 기준 6 dB 는 관측 최소 12.0 dB 의 절반"""
    e, rs, logs, cb = iq_run
    assert len(rs) == 1 + 3                               # DPD OFF + 반복 3 회
    assert rs[0]["label"] == "DPD OFF"
    assert len(cb) == len(rs)                             # on_result 콜백으로 같은 결과가 화면 쪽에 간다
    off = worst(rs[0])
    best = min(worst(r) for r in rs[1:])
    assert math.isfinite(off) and math.isfinite(best)
    assert best < off - 6.0, "DPD 개선이 6 dB 미만: OFF %.1f → 최고 %.1f dBc" % (off, best)
    assert rs[1]["evm"] < rs[0]["evm"]
    for r in rs:
        assert r["aclr_src"] == "iq"
    assert e.last_pd is not None and len(e.last_pd) == len(e.sig.x)


@characterization
def test_engine_demo_baseline_iq(iq_run):
    """지금 코드의 데모 결과 고정 (근거: 머리말 (나) 시드 8 회 범위 + 여유)"""
    _e, rs, _l, _c = iq_run
    off = worst(rs[0])
    best = min(worst(r) for r in rs[1:])
    assert -33.3 < off < -32.7                            # 관측 -32.984 ~ -32.979
    assert -46.0 < best < -44.5                           # 관측 -45.491 ~ -45.015
    assert 11.5 < off - best < 13.0                       # 관측 12.04 ~ 12.51
    assert rs[0]["evm"] == pytest.approx(4.588, abs=0.05)
    assert 1.9 < rs[1]["evm"] < 2.15                      # 관측 2.015 ~ 2.031
    assert rs[0]["pout"] == pytest.approx(40.82, abs=0.05)
    assert max(r["nmse"] for r in rs[1:]) < -44.7         # 관측 최악 -45.58 ~ -45.24


@characterization
def test_engine_demo_deterministic(iq_run):
    """같은 설정을 다시 돌리면 같은 값 (시드 고정) - 관측 6 회 모두 같았음"""
    _e, rs, _l, _c = iq_run
    _e2, rs2, _l2, _c2 = run_engine(aclr_src="iq")
    for a, b in zip(rs, rs2):
        assert worst(a) == pytest.approx(worst(b), abs=1e-6)
        assert a["evm"] == pytest.approx(b["evm"], abs=1e-6)


@characterization
def test_engine_fsw_mod_aclr_path():
    """기본 ACLR 읽기 (aclr_src='fsw' = FSW Mod. 화면). 데모 FSW 는 I/Q 로 흉내 내고 3 dB 낮게 돌려준다
    관측 OFF -36.044 · 시드 8 회 -36.039 ~ -36.002 dBc (DPD OFF 만 돌림)"""
    p = dict(BASE)
    p.update(aclr_src="fsw")
    rs = E.Engine(p).run(do_dpd=False)
    assert len(rs) == 1
    r = rs[0]
    assert r["label"] == "DPD OFF" and r["aclr_src"] == "fsw"
    assert -36.4 < worst(r) < -35.7


@correctness
def test_engine_stop_flag():
    e = E.Engine(dict(BASE))
    e.stop = True
    with pytest.raises(E.Stop):
        e.check()


@correctness
def test_ext_selftest_with_builtin_gmp():
    """확장 모델 검사 함수는 내장 GMP 로도 돈다 (가짜 PA, 장비 안 씀). 통과 = 학습 · 적용 · 크기 · 시간 검사 통과"""
    ok, msg = E.ext_selftest(dict(model="gmp", K=5, M=3, L=1, n_fit=8000), n=16384)
    assert ok, msg


@correctness
def test_method_label_and_migrate():
    assert E.method_label(dict(model="gmp", method="ila")) == "GMP-ILA"
    assert E.method_label(dict(model="gmp", method="dla")) == "GMP-DLA"
    p = E.migrate_method(dict(method="nn"))
    assert p["model"] == "nn" and p["method"] == "ila"
