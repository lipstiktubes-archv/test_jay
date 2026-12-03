# -*- coding: utf-8 -*-
"""dpd_engine.Engine 엔드투엔드 테스트 - 데모 장비 (DemoBench: DemoSMW → DemoPA → DemoFSW) 만 쓴다.

실제 장비 주소는 쓰지 않는다 (smw_host / fsw_host = "demo").
기준값 (2026-12-03, 커밋 47e171f, 이 Linux 환경): n_sym 8 · SG +3 dBm · GMP K7 M4 L1 ILA 3 회에서
DPD OFF 최악 ACLR 약 -33.0 dBc → DPD 최고 약 -45.2 dBc (약 12 dB 개선). 테스트는 6 dB 이상 개선이면 통과.
"""
import math

import pytest

import dpd_core as C
import dpd_engine as E
import instruments as I

BASE = dict(smw_host="demo", fsw_host="demo", n_sym=8, auto_model=False, iters=3,
            sg_dbm=3.0, sg_max_dbm=20.0)


def run_engine(**kw):
    p = dict(BASE)
    p.update(kw)
    logs, results = [], []
    e = E.Engine(p, log=logs.append, on_result=results.append)
    rs = e.run(do_dpd=True)
    return e, rs, logs, results


def worst(r):
    return C.aclr_worst(r)


def test_open_pair_demo_is_virtual():
    smw, fsw = I.open_pair("demo", "DEMO")
    assert isinstance(smw, I.DemoSMW) and isinstance(fsw, I.DemoFSW)
    assert smw.b is fsw.b
    assert "DEMO" in smw.idn and "DEMO" in fsw.idn


def test_engine_dpd_improves_aclr_iq():
    e, rs, logs, cb = run_engine(aclr_src="iq")
    assert len(rs) == 1 + 3                               # DPD OFF + 반복 3 회
    assert rs[0]["label"] == "DPD OFF"
    assert len(cb) == len(rs)                             # on_result 콜백으로 같은 결과가 화면 쪽에 간다
    off = worst(rs[0])
    best = min(worst(r) for r in rs[1:])
    assert math.isfinite(off) and math.isfinite(best)
    assert -40.0 < off < -25.0                            # 데모 PA 가 압축 영역에서 돈다
    assert best < off - 6.0, "DPD 개선이 6 dB 미만: OFF %.1f → 최고 %.1f dBc" % (off, best)
    for r in rs:
        assert r["aclr_src"] == "iq"
        assert 0 < r["evm"] < 10
        assert 35 < r["pout"] < 50
    assert all(r.get("nmse") is not None and r["nmse"] < -20 for r in rs[1:])
    assert rs[1]["evm"] < rs[0]["evm"]                    # EVM 도 나아진다
    assert e.last_pd is not None and len(e.last_pd) == len(e.sig.x)


def test_engine_dpd_off_only_with_fsw_mod_aclr():
    """기본 ACLR 읽기 (aclr_src='fsw' = FSW Mod. 화면) 경로: 데모 FSW 는 I/Q 로 흉내 낸다"""
    p = dict(BASE)
    p.update(aclr_src="fsw")
    rs = E.Engine(p).run(do_dpd=False)
    assert len(rs) == 1
    r = rs[0]
    assert r["label"] == "DPD OFF"
    assert math.isfinite(worst(r)) and worst(r) < -20


def test_engine_stop_flag():
    e = E.Engine(dict(BASE))
    e.stop = True
    with pytest.raises(E.Stop):
        e.check()


def test_ext_selftest_with_builtin_gmp():
    """확장 모델 검사 함수는 내장 GMP 로도 돈다 (가짜 PA, 장비 안 씀)"""
    ok, msg = E.ext_selftest(dict(model="gmp", K=5, M=3, L=1, n_fit=8000), n=16384)
    assert ok, msg


def test_method_label_and_migrate():
    assert E.method_label(dict(model="gmp", method="ila")) == "GMP-ILA"
    assert E.method_label(dict(model="gmp", method="dla")) == "GMP-DLA"
    p = E.migrate_method(dict(method="nn"))
    assert p["model"] == "nn" and p["method"] == "ila"
