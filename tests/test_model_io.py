# -*- coding: utf-8 -*-
"""DPD 모델 저장 · 불러오기 (dpd_model_io) 테스트 - 데모 장비 (DemoBench) 만 쓴다 (smw_host / fsw_host = "demo").

11 종 모델 각각: Engine 으로 데모 PA 에서 학습 → 파일로 저장 → 새 객체로 불러오기 → 같은 입력에 같은 출력.
허용 오차: 출력 차이 최대값 / 입력 RMS ≤ 1e-12 (배열은 npz 에 그대로, 실수는 JSON repr 로 저장해 비트 단위로 같아야 함.
          2026-12-03 이 Linux 환경에서 11 종 모두 차이 0 으로 관측. 1e-12 는 BLAS · CPU 가 달라도 남는 여유)
깨진 파일 · 다른 형식 버전 · 다른 신호 파일도 확인한다.
마커 뜻은 test_dpd_core.py 머리말과 같다 (correctness = 올바름 검증, characterization = 현재 동작 고정).
"""
import json
import zipfile

import numpy as np
import pytest

import dpd_core as C
import dpd_engine as E
import dpd_model_io as MIO

correctness = pytest.mark.correctness
characterization = pytest.mark.characterization

BASE = dict(smw_host="demo", fsw_host="demo", n_sym=8, auto_model=False, iters=2,
            sg_dbm=3.0, sg_max_dbm=20.0, aclr_src="iq", nn_epochs=4)

# Engine.make_model 의 11 종 (tnn 은 torch 가 없으면 numpy 신경망 pnn 으로 대신 - meta.model.fallback)
KEYS = ("gmp", "kgmp", "bgmp", "hgmp", "hdvr", "sgmp", "omp", "dvr", "nn", "pnn", "tnn")
TOL = 1e-12


# 반송파별 모델 (bgmp · hgmp · hdvr) 은 반송파 2 개 신호에서만 만들어진다 → 데모 NR 신호 두 개를 ±100 MHz 로 옮겨 .wv 로
TWO_CARRIER = ("bgmp", "hgmp", "hdvr")


def make_two_carrier_wv(path):
    e = E.Engine(dict(BASE), log=lambda s: None)
    sig = e.make_signal()
    x, fs = sig.x, sig.fs
    n = len(x)
    k = int(round(100e6 * n / fs))                         # 주기 신호가 되게 정수 칸만큼 옮김
    t = np.arange(n)
    y = x * np.exp(-2j * np.pi * k * t / n) + np.roll(x, n // 3) * np.exp(2j * np.pi * k * t / n)
    C.write_wv(path, y, fs, comment="test two carrier")
    return path


@pytest.fixture(scope="module")
def wv2(tmp_path_factory):
    return make_two_carrier_wv(str(tmp_path_factory.mktemp("sig") / "two_carrier.wv"))


def train(key, **kw):
    p = dict(BASE, model=key)
    p.update(kw)
    e = E.Engine(p, log=lambda s: None)
    rs = e.run(do_dpd=True)
    assert e.model is not None and e.model.w is not None
    return e, rs


@pytest.fixture(scope="module")
def trained(wv2):
    return {"_wv2": wv2}


def get(trained, key):
    if key not in trained:
        kw = dict(sig_src="file", wv_path=trained["_wv2"]) if key in TWO_CARRIER else {}
        trained[key] = train(key, **kw)
    return trained[key]


def rel_diff(a, b, x):
    return float(np.max(np.abs(a - b)) / C.rms(x))


@correctness
@pytest.mark.parametrize("key", KEYS)
def test_roundtrip_same_output(trained, key, tmp_path):
    """학습 → 저장 → 새 객체로 불러오기 → 같은 입력에 같은 출력 (학습 신호 + 다른 무작위 신호)"""
    e, _rs = get(trained, key)
    path = MIO.save_engine(str(tmp_path / ("m_" + key)), e)
    assert path.endswith(".npz")
    L = MIO.load(path)
    assert L.model is not e.model
    assert type(L.model) is type(e.model)
    assert L.key == key
    x = e.sig.x
    a = e.model.apply(x, e.model.w)
    b = L.model.apply(x)
    assert rel_diff(a, b, x) <= TOL
    rng = np.random.default_rng(5)
    x2 = (rng.standard_normal(20000) + 1j * rng.standard_normal(20000)) * 0.3 * C.rms(x)
    assert rel_diff(e.model.apply(x2, e.model.w), L.model.apply(x2), x2) <= TOL
    assert MIO.check_signal(L, e.sig, e.p) == []
    m = L.meta
    assert m["format"] == MIO.FORMAT_NAME and m["format_version"] == MIO.FORMAT_VERSION
    assert m["model"]["cls"] == type(e.model).__name__
    assert m["signal"]["n"] == len(x) and m["signal"]["fs"] == pytest.approx(e.sig.fs)
    assert m["program"]                                  # build_info.text()
    assert m["train"]["method"] == e.p.get("method")
    # 저장한 계수로 만든 신호 = 마지막으로 보낸 신호 (차이 아주 작음)
    assert L.extra()["pd_vs_last_db"] < -100


@correctness
def test_tnn_fallback_recorded(trained, tmp_path):
    """torch 가 없는 PC: tnn 은 numpy 신경망으로 대신 학습되고 파일에 그 사실이 남는다"""
    e, _ = get(trained, "tnn")
    L = MIO.load(MIO.save_engine(str(tmp_path / "t"), e))
    if getattr(e.model, "fallback", False):
        assert L.meta["model"]["fallback"] is True and L.model.fallback is True
        assert "torch 없어" in L.summary()
    else:                                                  # torch 가 있으면 TorchNNModel 그대로
        assert type(L.model).__name__ == "TorchNNModel"


@correctness
def test_no_address_or_path_in_file(trained, tmp_path):
    """파일에 장비 주소 · 경로가 들어가지 않는다 (호스트 칸 이름 · 값 모두)"""
    e, _ = get(trained, "gmp")
    e.p["smw_host"] = "TCPIP0::192.0.2.10::inst0::INSTR"   # 문서용 예시 주소 (RFC 5737) - 연결하지 않음, 거르는지만 봄
    e.p["wv_path"] = r"C:\Users\someone\signals\test.wv"
    try:
        path = MIO.save_engine(str(tmp_path / "addr"), e)
    finally:
        e.p["smw_host"] = "demo"
        e.p.pop("wv_path", None)
    with zipfile.ZipFile(path) as z:
        raw = b"".join(z.read(n) for n in z.namelist() if n.startswith("meta"))
    txt = np.load(path, allow_pickle=False)["meta"].item()
    for bad in ("192.0.2.10", "TCPIP", "smw_host", "fsw_host", "someone", "C:\\"):
        assert bad not in txt
        assert bad.encode() not in raw


@correctness
def test_loaded_ignores_global_os_factor(trained, tmp_path):
    """GMP 고배속 계산 배수는 저장 때 값으로 고정 → 불러온 뒤 전역 C.OS_FACTOR 가 바뀌어도 같은 출력"""
    e, _ = get(trained, "gmp")
    x = e.sig.x
    ref = e.model.apply(x, e.model.w)
    L = MIO.load(MIO.save_engine(str(tmp_path / "os"), e))
    old = C.OS_FACTOR
    try:
        C.OS_FACTOR = 2
        assert rel_diff(ref, L.model.apply(x), x) <= TOL
    finally:
        C.OS_FACTOR = old


@correctness
def test_corrupt_files(tmp_path):
    """깨진 파일은 ModelFileError (이유가 글로) - 프로그램이 죽지 않게"""
    junk = tmp_path / "junk.npz"
    junk.write_bytes(b"this is not a zip file at all" * 10)
    with pytest.raises(MIO.ModelFileError):
        MIO.load(str(junk))
    with pytest.raises(MIO.ModelFileError):
        MIO.load(str(tmp_path / "none.npz"))
    other = tmp_path / "other.npz"                         # npz 이지만 모델 파일 아님 (예: ILC 저장 파일 모양)
    np.savez(str(other), u=np.zeros(4, np.complex64))
    with pytest.raises(MIO.ModelFileError, match="meta"):
        MIO.load(str(other))
    badjson = tmp_path / "badjson.npz"
    np.savez(str(badjson), meta=np.array("{not json"))
    with pytest.raises(MIO.ModelFileError, match="JSON"):
        MIO.load(str(badjson))


@correctness
def test_truncated_and_missing_array(trained, tmp_path):
    e, _ = get(trained, "gmp")
    good = MIO.save_engine(str(tmp_path / "good"), e)
    data = open(good, "rb").read()
    cut = tmp_path / "cut.npz"
    cut.write_bytes(data[: len(data) // 2])                # 반쯤 잘린 파일 (복사 중 끊김)
    with pytest.raises(MIO.ModelFileError):
        MIO.load(str(cut))
    z = np.load(good, allow_pickle=False)                  # 계수 배열 하나를 뺀 파일
    keep = {k: z[k] for k in z.files if k not in ("a0",)}
    miss = tmp_path / "miss.npz"
    np.savez(str(miss), **keep)
    with pytest.raises(MIO.ModelFileError, match="a0"):
        MIO.load(str(miss))


def _rewrite_meta(src, dst, fn):
    z = np.load(src, allow_pickle=False)
    arrs = {k: z[k] for k in z.files}
    meta = json.loads(str(arrs["meta"]))
    fn(meta)
    arrs["meta"] = np.array(json.dumps(meta, ensure_ascii=False))
    np.savez(dst, **arrs)
    return dst


@correctness
def test_other_format_version(trained, tmp_path):
    """더 새 형식 버전 · 이상한 버전 · 다른 형식 이름 · 허락 안 한 클래스는 거절"""
    e, _ = get(trained, "gmp")
    good = MIO.save_engine(str(tmp_path / "good"), e)
    newer = _rewrite_meta(good, str(tmp_path / "newer.npz"), lambda m: m.update(format_version=MIO.FORMAT_VERSION + 1))
    with pytest.raises(MIO.ModelFileError, match="형식 버전"):
        MIO.load(newer)
    with pytest.raises(MIO.ModelFileError):
        MIO.read_meta(newer)
    zero = _rewrite_meta(good, str(tmp_path / "zero.npz"), lambda m: m.update(format_version=0))
    with pytest.raises(MIO.ModelFileError, match="형식 버전"):
        MIO.load(zero)
    other = _rewrite_meta(good, str(tmp_path / "fmt.npz"), lambda m: m.update(format="something-else"))
    with pytest.raises(MIO.ModelFileError, match="모델 파일이 아님"):
        MIO.load(other)

    def evil(m):
        m["state"]["__obj__"] = "Popen"
    bad_cls = _rewrite_meta(good, str(tmp_path / "cls.npz"), evil)
    with pytest.raises(MIO.ModelFileError, match="모르는 모델 클래스"):
        MIO.load(bad_cls)
    assert MIO.read_meta(good)["format_version"] == MIO.FORMAT_VERSION


@correctness
def test_other_signal_file(trained, tmp_path):
    """다른 신호로 저장한 모델: 불러오면 다른 점을 알려 주고, 적용은 막는다 (허락하면 경고만 하고 진행)"""
    e, _ = get(trained, "gmp")
    path = MIO.save_engine(str(tmp_path / "sig8"), e)
    L = MIO.load(path)
    p4 = dict(BASE, model="gmp", n_sym=4)                  # 심볼 수가 다른 신호
    e4 = E.Engine(p4, log=lambda s: None)
    e4.make_signal()
    diff = MIO.check_signal(L, e4.sig, e4.p)
    assert any("n_sym" in d for d in diff)
    assert any("샘플" in d for d in diff)
    assert MIO.check_signal(L, None, e4.p)                 # 신호를 아직 안 만들어도 설정 칸으로 알려 줌
    with pytest.raises(MIO.SignalMismatch):
        MIO.run_loaded(e4, L)
    # 길이는 같고 내용만 다른 신호 (CFR 다름)
    p_c = dict(BASE, model="gmp", cfr_on=not e.p.get("cfr_on"))
    ec = E.Engine(p_c, log=lambda s: None)
    ec.make_signal()
    if len(ec.sig.x) == len(e.sig.x):
        dc = MIO.check_signal(L, ec.sig, None)
        assert any("신호 내용이 다름" in d for d in dc)
    logs = []
    e4.log = logs.append
    rs = MIO.run_loaded(e4, L, allow_other_signal=True)
    assert [r["label"] for r in rs] == ["DPD OFF", "불러온 모델"]
    assert any("신호와 지금 신호가 다름" in s for s in logs)


@correctness
def test_run_loaded_new_engine_reproduces_aclr(trained, tmp_path):
    """새 Engine (프로그램 재시작과 같음) 에서 불러와 적용 → 저장 때와 같은 ACLR (데모 측정 잡음 범위 안 1 dB)"""
    e, rs = get(trained, "gmp")
    path = MIO.save_engine(str(tmp_path / "g"), e)
    L = MIO.load(path)
    saved = L.extra()["last"]
    e2 = E.Engine(dict(BASE, model="gmp"), log=lambda s: None)
    out = MIO.run_loaded(e2, L)
    assert [r["label"] for r in out] == ["DPD OFF", "불러온 모델"]
    off, got = C.aclr_worst(out[0]), C.aclr_worst(out[1])
    assert got < off - 6.0                                 # DPD 효과가 그대로
    assert got == pytest.approx(C.aclr_worst(saved), abs=1.0)
    assert e2.model is L.model and e2.last_pd is not None
    assert e2._resume["kind"] == "dpd"                     # [이어서 n 번] · 최종 신호 내보내기가 이어서 됨
    assert e2.p["sg_dbm"] == BASE["sg_dbm"]                # 칸 값은 되돌림


@correctness
@pytest.mark.parametrize("make", [lambda: C.LinGMPModel(5, 3, 1, False, 1e-6, 16, 2),
                                  lambda: C.TrapGMPModel(5, 3, 1, False, 1e-6, 0, fs=491.52e6)],
                         ids=["LinGMP", "TrapGMP"])
def test_roundtrip_ilcm_models(make, tmp_path):
    """ILC → 모델 다듬기에서 생기는 선형 GMP · 트래핑 GMP 도 왕복 (가짜 PA 로 학습, 장비 안 씀)"""
    rng = np.random.default_rng(1)
    n = 16384
    u = (rng.standard_normal(n) + 1j * rng.standard_normal(n)) / np.sqrt(2)
    d = u * (1 - 0.08 * np.abs(u) ** 2) + 0.05 * np.roll(u, 1) * np.abs(u)
    m = make()
    m.w, _nm = m.fit(u, d, n_fit=n)
    L = MIO.load(MIO.save(str(tmp_path / "m"), m))
    assert type(L.model) is type(m)
    assert rel_diff(m.apply(u, m.w), L.model.apply(u), u) <= TOL


@correctness
def test_save_after_compare_has_no_model(trained, tmp_path):
    """방식 비교 뒤처럼 엔진 모델이 새로 만들어져 계수가 없으면 저장 대신 알림 (ModelSaveError)"""
    e, _ = get(trained, "gmp")
    keep = e.model
    try:
        e.model = e.make_model()
        with pytest.raises(MIO.ModelSaveError, match="DPD 를 먼저"):
            MIO.save_engine(str(tmp_path / "c"), e)
    finally:
        e.model = keep


@correctness
def test_save_refuses_untrained_and_unknown(tmp_path):
    m = C.DPDModel(5, 2, 0)
    with pytest.raises(MIO.ModelSaveError):
        MIO.save(str(tmp_path / "u"), m)

    class Ext:
        w = np.ones(3)
    with pytest.raises(MIO.ModelSaveError, match="확장"):
        MIO.save(str(tmp_path / "x"), Ext())


@correctness
def test_clean_params_filters():
    p = dict(smw_host="demo", fsw_host="TCPIP::x", wv_path="a/b.wv", torch_dir="C:\\t", claude_key="k", K=7, lam=1e-6,
             mod="64QAM", note="C:\\Users\\a", method="ila", arr=[1, 2], clip_db=3.0)
    out = MIO.clean_params(p)
    assert out == dict(K=7, lam=1e-6, mod="64QAM", method="ila", clip_db=3.0)
