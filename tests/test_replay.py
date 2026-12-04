# -*- coding: utf-8 -*-
"""측정 캡처 저장 (dpd_capture_io) 과 오프라인 재생 (replay_bench) 테스트 - 데모 장비와 재생 장비만 쓴다.

흐름: 데모 장비 (demo) 로 DPD → 캡처 저장 → 주소 'replay:<캡처>' 로 DPD (새 학습) · 저장한 모델 적용.

재생 ACLR 허용 범위의 근거 (2026-12-03, 이 Linux 환경, 데모 설정 = test_engine_demo.BASE · ACLR 읽기 I/Q):
  데모 실측: OFF -32.98 · 최고 -45.32 dBc · 개선 12.34 dB
  재생 (PA 모델 GMP K7 M4 L2, 맞춤 잔차 -50.6 ~ -52.2 dB): OFF -32.94 · 최고 -44.55 dBc · 개선 11.61 dB
    (모델 크기 비교: K5 M3 L1 OFF -32.74 · 최고 -45.34 / K9 M4 L2 OFF -32.94 · 최고 -44.46, 잡음 넣지 않으면 0.1 ~ 0.4 dB 차이)
  → OFF 는 ±0.5 dB (관측 0.04 dB · 1단계 시드 8 회 OFF 범위 0.005 dB 보다 넓게, 모델 크기를 바꿔도 0.24 dB 안)
    개선 (OFF − 최고) 은 데모 개선 ±2.0 dB (관측 0.73 dB 차이 · 1단계 시드 범위 12.04 ~ 12.51 의 폭 0.47 dB 를 더하고 여유)
    Pout 은 ±0.2 dB, EVM (DPD OFF) 은 ±0.2 %p (관측 0.01 dB · 0.01 %p)
"""
import json
import os
import socket
import zipfile

import numpy as np
import pytest

import dpd_capture_io as CIO
import dpd_core as C
import dpd_engine as E
import dpd_model_io as MIO
import instruments as I
import replay_bench as R

correctness = pytest.mark.correctness
characterization = pytest.mark.characterization

BASE = dict(smw_host="demo", fsw_host="demo", n_sym=8, auto_model=False, iters=3,
            sg_dbm=3.0, sg_max_dbm=20.0, aclr_src="iq")
DEMO = dict(off=-32.983, best=-45.318, impr=12.335, pout=40.82, evm_off=4.588)


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    """데모로 DPD 한 번 → 캡처 · 모델 저장"""
    R.install()
    d = tmp_path_factory.mktemp("cap")
    e = E.Engine(dict(BASE), log=lambda s: None)
    rs = e.run(do_dpd=True)
    cap = CIO.save_engine(str(d / "cap"), e)
    mdl = MIO.save_engine(str(d / "mdl"), e)
    return dict(e=e, rs=rs, cap=cap, mdl=mdl, dir=d)


def worst(r):
    return C.aclr_worst(r)


def replay_p(path, **kw):
    p = dict(BASE, smw_host="replay:" + path, fsw_host="replay:" + path)
    p.update(kw)
    return p


@pytest.fixture(scope="module")
def replay_run(demo):
    logs = []
    e = E.Engine(replay_p(demo["cap"]), log=logs.append)
    rs = e.run(do_dpd=True)
    return e, rs, logs


# ------------------------------------------------------------------ 캡처 파일
@correctness
def test_capture_contents(demo):
    c = CIO.load(demo["cap"])
    rs = demo["rs"]
    assert [q["label"] for _p, _y, q in c.pairs] == [r["label"] for r in rs]      # 실행의 측정마다 한 쌍
    e = demo["e"]
    assert np.allclose(c.x_ref, e.sig.x, atol=1e-6 * C.rms(e.sig.x))
    pd_last, y_last, q_last = c.pairs[-1]
    assert np.max(np.abs(pd_last - e.last_pd)) < 1e-5 * C.rms(e.last_pd)          # 마지막 쌍 = 마지막 보낸 신호 (complex64 반올림)
    for (_p, _y, q), r in zip(c.pairs, rs):
        assert q["sg"] == pytest.approx(r["sg"]) and q["aclr_l"] == pytest.approx(r["aclr_l"])
    cond = c.cond
    for k in ("freq_ghz", "in_loss_db", "out_loss_db", "sg_dbm", "aclr_src", "fsw_att_db", "fsw_ref_dbm"):
        assert k in cond
    assert c.meta["format"] == CIO.FORMAT_NAME and c.meta["format_version"] == CIO.FORMAT_VERSION
    assert c.meta["program"] and c.meta["signal"]["n"] == len(e.sig.x)
    assert "DPD OFF" in c.summary()


@correctness
def test_capture_no_address_or_path(demo, tmp_path):
    """캡처 파일에 장비 주소 · 경로가 들어가지 않는다 (문서용 예시 주소 RFC 5737 - 연결하지 않음)"""
    e = demo["e"]
    keep = dict(e.p)
    e.p.update(smw_host="TCPIP0::192.0.2.10::inst0::INSTR", fsw_host="192.0.2.11:5025",
               wv_path=r"C:\Users\someone\signals\test.wv", torch_dir=r"D:\secret\torch")
    try:
        path = CIO.save_engine(str(tmp_path / "addr"), e)
    finally:
        e.p.clear()
        e.p.update(keep)
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        raw = z.read("meta.npy")
    txt = np.load(path, allow_pickle=False)["meta"].item()
    for bad in ("192.0.2.1", "TCPIP", "smw_host", "fsw_host", "someone", "secret", "C:\\", "D:\\"):
        assert bad not in txt
        assert bad.encode("utf-16-le") not in raw and bad.encode() not in raw
    assert sorted(n for n in names if not n.startswith(("pd_", "y_"))) == ["meta.npy", "x_ref.npy"]


@correctness
def test_capture_bad_files(demo, tmp_path):
    junk = tmp_path / "junk.npz"
    junk.write_bytes(b"not a zip" * 20)
    with pytest.raises(CIO.CaptureFileError):
        CIO.load(str(junk))
    with pytest.raises(CIO.CaptureFileError, match="캡처 파일이 아님"):
        CIO.load(demo["mdl"])                               # 모델 파일은 캡처가 아님
    z = np.load(demo["cap"], allow_pickle=False)
    arrs = {k: z[k] for k in z.files}
    meta = json.loads(str(arrs["meta"]))
    meta["format_version"] = CIO.FORMAT_VERSION + 1
    arrs2 = dict(arrs, meta=np.array(json.dumps(meta, ensure_ascii=False)))
    np.savez(str(tmp_path / "newer.npz"), **arrs2)
    with pytest.raises(CIO.CaptureFileError, match="형식 버전"):
        CIO.load(str(tmp_path / "newer.npz"))
    arrs3 = {k: v for k, v in arrs.items() if k != "y_1"}
    np.savez(str(tmp_path / "miss.npz"), **arrs3)
    with pytest.raises(CIO.CaptureFileError, match="y_1"):
        CIO.load(str(tmp_path / "miss.npz"))


@correctness
def test_capture_nothing_to_save(tmp_path):
    e = E.Engine(dict(BASE))
    with pytest.raises(CIO.CaptureSaveError):
        CIO.save_engine(str(tmp_path / "x"), e)


@correctness
def test_capture_keeps_only_last_run(demo):
    """실행을 새로 하면 그 실행의 쌍만 (자동 저장 없음 · 메모리만)"""
    e = E.Engine(dict(BASE, iters=1), log=lambda s: None)
    e.run(do_dpd=True)
    assert [q["r"]["label"] for q in CIO.pairs_of(e)] == ["DPD OFF", "DPD 1"]
    e.run(do_dpd=False)
    assert [q["r"]["label"] for q in CIO.pairs_of(e)] == ["DPD OFF"]


# ------------------------------------------------------------------ 재생
@correctness
def test_replay_new_learning_close_to_demo(demo, replay_run):
    """재생 장비로 새로 학습한 DPD 의 ACLR · 개선이 데모 실측과 가깝다 (허용 범위 근거: 머리말)"""
    e, rs, logs = replay_run
    assert isinstance(e.smw, R.ReplaySMW) and isinstance(e.fsw, R.ReplayFSW)
    assert [r["label"] for r in rs] == ["DPD OFF", "DPD 1", "DPD 2", "DPD 3"]
    d_rs = demo["rs"]
    off, best = worst(rs[0]), min(worst(r) for r in rs[1:])
    d_off, d_best = worst(d_rs[0]), min(worst(r) for r in d_rs[1:])
    assert off == pytest.approx(d_off, abs=0.5)
    assert (off - best) == pytest.approx(d_off - d_best, abs=2.0)
    assert best < off - 6.0
    assert rs[0]["pout"] == pytest.approx(d_rs[0]["pout"], abs=0.2)
    assert rs[0]["evm"] == pytest.approx(d_rs[0]["evm"], abs=0.2)
    assert any("⟲ 재생 모드" in s for s in logs)


@characterization
def test_replay_values_fixed(replay_run):
    """지금 코드의 재생 결과 고정 (관측 OFF -32.94 · 최고 -44.55 dBc, 같은 시드라 매번 같음)"""
    _e, rs, _l = replay_run
    assert -33.3 < worst(rs[0]) < -32.6
    assert -45.5 < min(worst(r) for r in rs[1:]) < -43.5


@correctness
def test_replay_pa_fit_quality(demo):
    cap, pa = R.pa_for(demo["cap"])
    assert pa.n_pairs == len(cap.pairs) == 4
    assert max(pa.fit_db) < -45.0                           # 관측 -50.6 ~ -52.2 dB
    assert 0 < pa.noise_rel < 0.02


@correctness
def test_replay_applies_saved_model(demo):
    """재생 장비에 2단계 저장 모델 적용 (run_loaded) → 저장 때 ACLR 과 가깝다 (새 학습과 같은 허용 범위)"""
    L = MIO.load(demo["mdl"])
    e = E.Engine(replay_p(demo["cap"]), log=lambda s: None)
    rs = MIO.run_loaded(e, L)
    assert [r["label"] for r in rs] == ["DPD OFF", "불러온 모델"]
    saved = C.aclr_worst(L.extra()["last"])
    assert worst(rs[1]) == pytest.approx(saved, abs=2.0)    # 관측: 저장 때 -44.29 → 재생 적용 약 -43.9
    assert worst(rs[1]) < worst(rs[0]) - 6.0
    assert L.cond_diff == []                                # 같은 조건 → 경고 없음


@correctness
def test_condition_mismatch_warning(demo):
    """불러온 모델과 캡처 · 지금 설정의 조건 (주파수 · 손실 · ACLR 읽기) 이 다르면 경고 (측정은 막지 않음)"""
    L = MIO.load(demo["mdl"])
    cap = CIO.load(demo["cap"])
    assert CIO.model_vs_conditions(L, cap.cond) == []
    other = dict(cap.cond, freq_ghz=3.5, out_loss_db=41.0, aclr_src="fsw")
    d = CIO.model_vs_conditions(L, other, "캡처")
    assert any("주파수" in s and "3.5" in s for s in d)
    assert any("출력 손실" in s for s in d) and any("ACLR 읽기" in s for s in d)
    logs = []
    e = E.Engine(replay_p(demo["cap"], freq_ghz=3.5), log=logs.append)
    rs = MIO.run_loaded(e, L)
    assert len(rs) == 2
    assert any("조건 다름" in s and "주파수" in s for s in logs)
    assert any("재생 조건 다름" in s for s in logs)          # 연결 때: 캡처 vs 지금 설정
    assert any("캡처는 3.6 GHz" in s for s in logs)         # SMW 에 다른 주파수로 보냄


@correctness
def test_replay_never_opens_real_instruments(demo, monkeypatch):
    """재생 모드: 실제 장비 연결 코드 (소켓 · SCPI · VISA 클래스) 가 불리지 않는다"""
    calls = []

    def boom(*a, **k):
        calls.append(a)
        raise AssertionError("실제 연결 시도: %r" % (a,))
    monkeypatch.setattr(socket, "create_connection", boom)
    monkeypatch.setattr(socket.socket, "connect", boom)
    monkeypatch.setattr(I.SMW, "__init__", boom)
    monkeypatch.setattr(I.FSW, "__init__", boom)
    import sys
    import types
    monkeypatch.setitem(sys.modules, "pyvisa", types.SimpleNamespace(ResourceManager=boom))
    e = E.Engine(replay_p(demo["cap"], iters=1), log=lambda s: None)
    rs = e.run(do_dpd=True)
    assert len(rs) == 2
    e.close_one("fsw")                                      # 하나만 끊고 다시 (connect_one 경로)
    e.connect_one("fsw")
    assert isinstance(e.fsw, R.ReplayFSW) and e.fsw.b is e.smw.b
    e.smw = None
    e.connect_one("smw")
    assert isinstance(e.smw, R.ReplaySMW)
    with pytest.raises(R.ReplayError):                      # replay: 주소로 직접 SCPI 소켓을 열려 해도 막음
        I.ScpiSocket("replay:" + demo["cap"], 5025)
    assert I.fsw_screenshot("replay:" + demo["cap"]) == I.fsw_screenshot("demo")
    assert I.fsw_state_load("replay:x.npz", b"") == "demo"
    smw, fsw = I.open_pair("demo", "replay:" + demo["cap"])  # 한쪽만 replay 여도 둘 다 재생 (실장비와 섞이지 않음)
    assert isinstance(smw, R.ReplaySMW) and isinstance(fsw, R.ReplayFSW)
    assert calls == []


@correctness
def test_replay_bad_capture_path(tmp_path):
    e = E.Engine(replay_p(str(tmp_path / "none.npz")), log=lambda s: None)
    with pytest.raises(R.ReplayError):
        e.run(do_dpd=False)


@correctness
def test_replay_path_parse():
    assert R.replay_path("replay:C:\\a\\b.npz") == "C:\\a\\b.npz"
    assert R.replay_path(" REPLAY: /x/y.npz ") == "/x/y.npz"
    assert R.replay_path("demo") is None and R.replay_path("192.0.2.1") is None
    assert R.is_replay("demo", "replay:x") and not R.is_replay("demo", "")
