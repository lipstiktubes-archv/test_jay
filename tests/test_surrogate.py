# -*- coding: utf-8 -*-
"""Surrogate PA (surrogate_pa) 와 Simulation 모드 (sim:) 테스트 - 데모 장비 캡처만 쓴다.

흐름: 데모 장비로 DPD → 캡처 저장 → Surrogate 학습 (모델 크기 hold-out 고르기) → 저장 · 불러오기 → 주소 'sim:<Surrogate>' 로 DPD.

허용 범위의 근거 (2026-12-04, 이 Linux 환경, 데모 설정 = test_replay.BASE · ACLR 읽기 I/Q):
  모델 크기 hold-out (마지막 쌍 DPD 3 을 빼고 맞춘 뒤 예측): K5M3L1 0.51 · K7M4L2 0.19 · K9M4L2 0.18 · K7M6L3 0.11 dB
    → 최소 + 0.1 dB 안에서 계수가 가장 적은 K7 M4 L2 (124 계수) 를 고름.
  전체 쌍 예측 (학습 쌍 · 잡음 넣음): ACLR 예측 오차 0.05 ~ 0.21 dB · NMSE -47.9 ~ -48.6 dB · EVM 0.002 ~ 0.034 %p ·
    Pout 0.001 dB · AM/AM 0.009 ~ 0.021 dB rms · AM/PM 0.02 ~ 0.09° rms
  → ACLR 예측 오차는 1.0 dB 까지 (관측 최대 0.21 의 약 5 배 · 비교 창 빨간 줄 기준과 같음, 실장비에선 측정 잡음 · 드리프트가 더 붙음)
    hold-out (학습에 없던 DPD 신호) 도 1.0 dB. NMSE < -40 dB, EVM ±0.2 %p, Pout ±0.1 dB, AM/AM < 0.1 dB rms, AM/PM < 1° rms.
  Simulation (sim:) 새 DPD 학습: 관측 OFF -32.94 · 최고 -44.28 dBc (데모 -32.98 · -45.32) → 재생 모드와 같은 허용 (OFF ±0.5 · 개선 ±2 dB).
"""
import json
import os
import socket
import sys
import types
import zipfile

import numpy as np
import pytest

import dpd_capture_io as CIO
import dpd_core as C
import dpd_engine as E
import instruments as I
import replay_bench as R
import surrogate_pa as S

correctness = pytest.mark.correctness
characterization = pytest.mark.characterization

BASE = dict(smw_host="demo", fsw_host="demo", n_sym=8, auto_model=False, iters=3,
            sg_dbm=3.0, sg_max_dbm=20.0, aclr_src="iq")
ACLR_TOL = 1.0


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    """데모로 DPD 한 번 → 캡처 → Surrogate 학습 (크기 고르기 포함) → 저장"""
    S.install()
    d = tmp_path_factory.mktemp("sur")
    e = E.Engine(dict(BASE), log=lambda s: None)
    rs = e.run(do_dpd=True)
    cap_path = CIO.save_engine(str(d / "cap"), e)
    cap = CIO.load(cap_path)
    logs = []
    sur = S.train(cap, log=logs.append)
    sp = S.save(str(d / "sur"), sur)
    return dict(e=e, rs=rs, cap=cap, cap_path=cap_path, sur=sur, sur_path=sp, logs=logs, dir=d)


def sim_p(path, **kw):
    p = dict(BASE, smw_host="sim:" + path, fsw_host="sim:" + path)
    p.update(kw)
    return p


# ------------------------------------------------------------------ 학습 · 품질
@correctness
def test_model_choice(demo):
    """크기 후보를 hold-out 으로 비교하고 근거를 meta 에 남긴다"""
    sur = demo["sur"]
    tab = sur.meta["choose"]
    assert [tuple(r["kml"]) for r in tab] == list(S.CANDIDATES)
    assert sur.kml in S.CANDIDATES
    best = min(r["holdout_aclr_err_db"] for r in tab)
    pick = [r for r in tab if tuple(r["kml"]) == sur.kml][0]
    assert pick["holdout_aclr_err_db"] <= best + 0.1 + 1e-9
    assert pick["holdout_aclr_err_db"] < ACLR_TOL                 # 학습에 없던 DPD 신호도 (관측 0.19 dB)
    assert sur.kml == (7, 4, 2)                                   # 관측: 최소 0.11 (K7M6L3) + 0.1 안에서 계수 최소


@correctness
def test_predicted_aclr_close_to_demo(demo):
    """같은 보낸 신호 · 같은 SMW 레벨 → Surrogate 예측 ACLR 이 데모 실측과 1 dB 안 (근거: 머리말)"""
    q = demo["sur"].meta["quality"]
    labels = [r["label"] for r in q["pairs"]]
    assert labels == ["DPD OFF", "DPD 1", "DPD 2", "DPD 3"]
    for r in q["pairs"]:
        assert abs(r["d_aclr_l"]) < ACLR_TOL and abs(r["d_aclr_u"]) < ACLR_TOL, r
        assert r["nmse_db"] < -40.0
        assert abs(r["d_evm"]) < 0.2 and abs(r["d_pout"]) < 0.1
        assert r["amam_rms_db"] < 0.1 and r["ampm_rms_deg"] < 1.0
    # DPD 전 · 후 개선량도 예측이 실측을 따라감
    off, last = q["pairs"][0], q["pairs"][-1]
    impr_m = off["meas"]["aclr_l"] - last["meas"]["aclr_l"]
    impr_p = off["pred"]["aclr_l"] - last["pred"]["aclr_l"]
    assert impr_p == pytest.approx(impr_m, abs=ACLR_TOL)
    assert q["aclr_err_max_db"] < ACLR_TOL


@correctness
def test_predict_matches_engine_measurement(demo):
    """예측 ACLR 을 엔진이 낸 데모 ACLR (rs) 과 직접 비교 (캡처 쌍 = 엔진 측정 그대로)"""
    sur, cap, rs = demo["sur"], demo["cap"], demo["rs"]
    for i, r in enumerate(rs):
        pd, _y, info = cap.pairs[i]
        yp = sur.predict(pd, info["sg"])
        al, au, _ = C.aclr(yp, cap.fs, cap.cond["ch_bw_mhz"] * 1e6, cap.cond["adj_mhz"] * 1e6)
        assert max(al, au) == pytest.approx(C.aclr_worst(r), abs=ACLR_TOL)


# ------------------------------------------------------------------ 파일
@correctness
def test_save_load_round_trip(demo):
    sur = demo["sur"]
    s2 = S.load(demo["sur_path"])
    assert s2.kml == sur.kml and np.array_equal(s2.w, sur.w)
    assert s2.a_cap == pytest.approx(sur.a_cap) and s2.noise_rel == pytest.approx(sur.noise_rel)
    pd, _y, info = demo["cap"].pairs[1]
    assert np.allclose(s2.predict(pd, info["sg"]), sur.predict(pd, info["sg"]))
    m = s2.meta
    assert m["format"] == "pa-surrogate" and m["format_version"] == 1
    for k in ("nmse_worst_db", "aclr_err_max_db", "amam_rms_max_db", "ampm_rms_max_deg", "evm_err_max", "pairs"):
        assert k in m["quality"]
    assert m["quality"]["aclr_err_max_db"] == pytest.approx(sur.meta["quality"]["aclr_err_max_db"])
    assert m["capture"]["name"] == os.path.basename(demo["cap_path"]) and m["capture"]["n_pairs"] == 4
    assert s2.cond["freq_ghz"] == demo["cap"].cond["freq_ghz"]
    with zipfile.ZipFile(demo["sur_path"]) as z:
        assert sorted(z.namelist()) == ["meta.npy", "w.npy"]   # pickle 없음 (np.load allow_pickle=False 로 읽힘)


@correctness
def test_file_has_no_address_or_path(demo, tmp_path):
    """장비 주소 · 폴더 경로는 파일에 안 들어감 (캡처는 파일 이름만)"""
    sur = S.SurrogatePA(demo["sur"].kml, w=demo["sur"].w, a_cap=demo["sur"].a_cap, noise_rel=demo["sur"].noise_rel)
    sur.meta = dict(demo["sur"].meta)
    sur.cond = dict(demo["cap"].cond, smw_host="192.0.2.55", fsw_host="TCPIP0::192.0.2.66::inst0::INSTR",
                    save_dir="/home/benchuser/secret_dir", ext_psu_addr="GPIB0::7::INSTR")
    sur.cap_info = dict(demo["sur"].cap_info, name=os.path.basename("C:/bench/secret_dir/cap.npz"))
    sur.fs = demo["sur"].fs
    p = S.save(str(tmp_path / "addr"), sur)
    with zipfile.ZipFile(p) as z:
        raw = b"".join(z.read(n) for n in z.namelist())
    txt = json.dumps(S.load(p).meta, ensure_ascii=False)
    for bad in ("192.0.2.55", "192.0.2.66", "secret_dir", "benchuser", "GPIB0", "TCPIP"):
        assert bad not in txt
        assert bad.encode() not in raw
    assert str(tmp_path) not in txt


@correctness
def test_bad_files(demo, tmp_path):
    p = tmp_path / "x.npz"
    p.write_bytes(b"not a zip")
    with pytest.raises(S.SurrogateFileError):
        S.load(str(p))
    with pytest.raises(S.SurrogateFileError):
        S.load(str(tmp_path / "none.npz"))
    with pytest.raises(S.SurrogateFileError):                     # 캡처 파일은 Surrogate 가 아님
        S.load(demo["cap_path"])
    meta = dict(demo["sur"].meta, format="pa-surrogate", format_version=99)
    np.savez(str(tmp_path / "new.npz"), meta=np.array(json.dumps(S._clean(meta))), w=demo["sur"].w)
    with pytest.raises(S.SurrogateFileError, match="새"):
        S.load(str(tmp_path / "new.npz"))
    meta = S.load(demo["sur_path"]).meta
    np.savez(str(tmp_path / "short.npz"), meta=np.array(json.dumps(meta)), w=demo["sur"].w[:-3])
    with pytest.raises(S.SurrogateFileError, match="계수 수"):
        S.load(str(tmp_path / "short.npz"))


# ------------------------------------------------------------------ Simulation 모드
@pytest.fixture(scope="module")
def sim_run(demo):
    logs = []
    e = E.Engine(sim_p(demo["sur_path"]), log=logs.append)
    rs = e.run(do_dpd=True)
    return e, rs, logs


@correctness
def test_simulation_end_to_end(demo, sim_run):
    """sim:<Surrogate> 로 DPD 학습 → 데모 실측과 가깝다 (재생 모드와 같은 허용)"""
    e, rs, logs = sim_run
    assert isinstance(e.smw, R.ReplaySMW) and isinstance(e.fsw, R.ReplayFSW)
    assert isinstance(e.smw.b, S.SimBench) and e.fsw.b is e.smw.b
    assert [r["label"] for r in rs] == ["DPD OFF", "DPD 1", "DPD 2", "DPD 3"]
    d_rs = demo["rs"]
    off, best = C.aclr_worst(rs[0]), min(C.aclr_worst(r) for r in rs[1:])
    d_off, d_best = C.aclr_worst(d_rs[0]), min(C.aclr_worst(r) for r in d_rs[1:])
    assert off == pytest.approx(d_off, abs=0.5)
    assert (off - best) == pytest.approx(d_off - d_best, abs=2.0)
    assert best < off - 6.0
    assert rs[0]["pout"] == pytest.approx(d_rs[0]["pout"], abs=0.2)
    assert rs[0]["evm"] == pytest.approx(d_rs[0]["evm"], abs=0.2)
    assert any("◆ Simulation 모드" in s for s in logs)
    assert any("SIM,SMW" in s for s in logs) and any("SIM,FSW" in s for s in logs)
    assert not any("재생 모드" in s for s in logs)


@characterization
def test_simulation_values_fixed(sim_run):
    """지금 코드의 Simulation 결과 고정 (관측 OFF -32.94 · 최고 -44.28 dBc)"""
    _e, rs, _l = sim_run
    assert -33.3 < C.aclr_worst(rs[0]) < -32.6
    assert -45.5 < min(C.aclr_worst(r) for r in rs[1:]) < -43.5


@correctness
def test_simulation_never_opens_real_instruments(demo, monkeypatch):
    """Simulation 중 실제 장비 연결 호출 (소켓 · SCPI · VISA 클래스) 이 0"""
    calls = []

    def boom(*a, **k):
        calls.append(a)
        raise AssertionError("실제 연결 시도: %r" % (a,))
    monkeypatch.setattr(socket, "create_connection", boom)
    monkeypatch.setattr(socket.socket, "connect", boom)
    monkeypatch.setattr(I.SMW, "__init__", boom)
    monkeypatch.setattr(I.FSW, "__init__", boom)
    monkeypatch.setitem(sys.modules, "pyvisa", types.SimpleNamespace(ResourceManager=boom))
    sp = demo["sur_path"]
    e = E.Engine(sim_p(sp, iters=1), log=lambda s: None)
    rs = e.run(do_dpd=True)
    assert len(rs) == 2
    e.close_one("fsw")
    e.connect_one("fsw")
    assert isinstance(e.fsw, R.ReplayFSW) and e.fsw.b is e.smw.b
    e.smw = None
    e.connect_one("smw")
    assert isinstance(e.smw.b, S.SimBench)
    with pytest.raises(R.ReplayError):
        I.ScpiSocket("sim:" + sp, 5025)
    assert I.fsw_screenshot("sim:" + sp) == I.fsw_screenshot("demo")
    smw, fsw = I.open_pair("demo", "sim:" + sp)                 # 한쪽만 sim: 이어도 둘 다 가상 장비
    assert isinstance(smw.b, S.SimBench) and fsw.b is smw.b
    assert calls == []


@correctness
def test_sim_prefix_known_before_register(demo, monkeypatch):
    """sim: 이 아직 등록 안 됐어도 실제 장비 주소로 새지 않고 Simulation 장비가 됨"""
    monkeypatch.setattr(R, "VIRTUAL", {k: v for k, v in R.VIRTUAL.items() if k != "sim:"})
    assert R.target("SIM:" + demo["sur_path"]) == ("sim:", demo["sur_path"])
    b = R.make_bench("sim:" + demo["sur_path"])
    assert isinstance(b, S.SimBench)
    assert R.target("demo") is None and R.target("192.0.2.1") is None


@correctness
def test_simulation_bad_file(demo, tmp_path):
    e = E.Engine(sim_p(str(tmp_path / "none.npz")), log=lambda s: None)
    with pytest.raises(R.ReplayError):
        e.run(do_dpd=False)
    e = E.Engine(sim_p(demo["cap_path"]), log=lambda s: None)    # 캡처 파일을 sim: 에 넣으면 거절
    with pytest.raises(R.ReplayError, match="Surrogate"):
        e.run(do_dpd=False)


@correctness
def test_simulation_condition_warning(demo):
    """지금 설정이 Surrogate 학습 조건과 다르면 연결 때 경고 (측정은 막지 않음)"""
    logs = []
    e = E.Engine(sim_p(demo["sur_path"], iters=1, freq_ghz=3.5), log=logs.append)
    rs = e.run(do_dpd=True)
    assert len(rs) == 2
    assert any("Simulation 조건 다름" in s and "주파수" in s for s in logs)
