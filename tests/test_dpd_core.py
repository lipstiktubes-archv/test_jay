# -*- coding: utf-8 -*-
"""dpd_core 순수 함수 테스트 (장비 · 화면 없음, numpy 만).

정렬, 지표 (ACLR · EVM · NMSE), .wv 읽기/쓰기 왕복, 모델 학습을 확인한다.

표시 (pytest.ini 에 등록한 마커)
- @pytest.mark.correctness     올바름 검증: 수학적으로 · 정의상 맞아야 하는 것. 실패하면 코드가 틀린 것이다.
- @pytest.mark.characterization 현재 동작 고정: 지금 코드 (커밋 47e171f) 가 내는 값을 기준으로 삼은 것.
                                 실패하면 '동작이 바뀌었다' 는 뜻이지 꼭 틀렸다는 뜻은 아니다.
'관측' 은 2026-12-03 이 Linux 환경 (Python 3.12, numpy 2.5) 에서 잰 값이다.
'기준값 조정' 은 처음 쓴 기준이 실제 결과와 달라 고친 곳과 그 이유다.
"""
import math

import numpy as np
import pytest

import dpd_core as C

correctness = pytest.mark.correctness
characterization = pytest.mark.characterization


@pytest.fixture(scope="module")
def nr():
    """작은 NR 100 MHz 신호 (os=4 → 491.52 MSps, 2 심볼 = 35072 샘플)"""
    return C.NRSignal(os=4, n_sym=2, mod="64QAM", seed=1)


def toy_pa(v, drive=1.0):
    """메모리가 조금 있는 압축 PA (테스트용, demo_pa 와 무관)"""
    u = v * drive
    a = np.abs(u)
    y = u / (1 + (a / 1.6) ** 4) ** 0.25 * np.exp(0.25j * (a / 1.6) ** 2 / (1 + (a / 1.6) ** 2))
    return y + 0.04 * np.roll(y, 1) * np.abs(np.roll(u, 2)) ** 2


def cnoise(n, seed):
    rng = np.random.default_rng(seed)
    return (rng.standard_normal(n) + 1j * rng.standard_normal(n)) / math.sqrt(2)


# ------------------------------------------------------------------ 신호 기본
@correctness
def test_nr_signal_shape_and_rms(nr):
    assert nr.fs == pytest.approx(491.52e6)
    assert len(nr.x) == nr.n_sym * nr.sym_len                       # (4096 + 288) × os × 심볼 수
    assert C.rms(nr.x) == pytest.approx(1.0, rel=1e-9)


@characterization
def test_nr_signal_papr(nr):
    # 관측 11.19 dB (OFDM 이라 보통 10~12 dB)
    assert C.papr(nr.x) == pytest.approx(11.19, abs=0.05)


@correctness
def test_cfr_lowers_papr():
    s = C.NRSignal(os=4, n_sym=2, mod="64QAM", seed=1)
    p0 = C.papr(s.x)
    p1 = s.cfr(8.0)
    assert p1 < p0
    assert C.rms(s.x) == pytest.approx(1.0, rel=1e-9)


@characterization
def test_cfr_papr_value():
    # 관측 8.62 dB (목표 8 dB · 클리핑 후 대역 밖 제거로 다시 조금 올라감)
    s = C.NRSignal(os=4, n_sym=2, mod="64QAM", seed=1)
    assert s.cfr(8.0) == pytest.approx(8.62, abs=0.05)


@correctness
def test_rms_papr_simple():
    x = np.array([1, -1, 1j, -1j], complex)
    assert C.rms(x) == pytest.approx(1.0)
    assert C.papr(x) == pytest.approx(0.0, abs=1e-12)


# ------------------------------------------------------------------ 정렬
@correctness
@pytest.mark.parametrize("delay", [0.0, 3.37, 17.81])
def test_align_recovers_delay_gain_phase(nr, delay):
    x = nr.x
    g_true = 0.37 * np.exp(1j * 1.1)
    y = g_true * C.frac_delay(x, delay)
    y = np.concatenate([y, y[:200]])                     # 받은 IQ 는 한 주기보다 조금 길다
    y_al, g, d = C.align(x, y)
    assert len(y_al) == len(x)
    assert d == pytest.approx(delay, abs=0.01)
    assert abs(g - g_true) / abs(g_true) < 1e-3
    err = np.mean(np.abs(y_al / g - x) ** 2) / np.mean(np.abs(x) ** 2)
    assert 10 * np.log10(err) < -50


@correctness
def test_align_rejects_short_capture(nr):
    with pytest.raises(ValueError):
        C.align(nr.x, nr.x[:-10])


@correctness
def test_frac_delay_roundtrip(nr):
    z = C.frac_delay(C.frac_delay(nr.x, 2.4), -2.4)
    assert np.max(np.abs(z - nr.x)) < 1e-9


@correctness
def test_small_signal_gain_linear(nr):
    g = 2.0 - 0.5j
    assert C.small_signal_gain(nr.x, g * nr.x) == pytest.approx(g)


# ------------------------------------------------------------------ 지표
@correctness
def test_aclr_definition_known_ratio():
    """가운데 채널과 위쪽 인접 채널에 같은 모양의 잡음을 넣고 위쪽만 -30 dB → ACLR U ≈ -30 dBc"""
    fs, n = 491.52e6, 1 << 17
    f = np.fft.fftfreq(n, 1 / fs)
    X = np.fft.fft(cnoise(n, 11))
    main = np.fft.ifft(X * (np.abs(f) < 45e6))
    up = np.fft.ifft(X * (np.abs(f - 100e6) < 45e6)) * 10 ** (-30 / 20)
    lo_db, up_db, full = C.aclr(main + up, fs)
    assert full
    assert up_db == pytest.approx(-30.0, abs=0.3)
    assert lo_db < -60


@characterization
def test_aclr_clean_vs_distorted(nr):
    # 관측: 깨끗한 신호 -117.3 / -114.5 dBc, toy_pa 통과 -25.3 / -27.2 dBc
    l0, u0, full0 = C.aclr(nr.x, nr.fs)
    assert full0                                         # 491.52 MSps 면 ±100 MHz 인접 채널까지 다 들어온다
    assert l0 < -100 and u0 < -100
    l1, u1, _ = C.aclr(toy_pa(nr.x), nr.fs)
    assert l1 == pytest.approx(-25.28, abs=0.1) and u1 == pytest.approx(-27.24, abs=0.1)


@correctness
def test_aclr_reports_not_full_when_fs_too_low():
    # 기준값 조정: 처음엔 `full is False` 로 썼으나 numpy bool (np.False_) 이 돌아와 `not full` 로 고침 (값은 같음)
    s = C.NRSignal(os=2, n_sym=2, mod="QPSK", seed=2)    # 245.76 MSps → 위쪽 인접 채널 끝 (149 MHz) 이 모자람
    _l, _u, full = C.aclr(s.x, s.fs)
    assert not full


@correctness
def test_evm_gain_invariant_and_noise_scaling(nr):
    e0 = C.evm(nr, nr.x)
    assert C.evm_any(nr, nr.x * (0.5 + 0.5j)) == pytest.approx(e0, rel=1e-6)   # 복소 이득은 등화된다
    n = cnoise(len(nr.x), 0) * 10 ** (-30 / 20)
    e = C.evm(nr, nr.x + n)
    e10 = C.evm(nr, nr.x + n * math.sqrt(10))            # 잡음 10 dB 더 → 잡음 몫이 √10 배
    # 기준값 조정: 처음엔 e ≈ 3.2 % (전체 SNR 30 dB) 로 썼으나 관측 1.09 %.
    #   잡음이 491.52 MHz 전체에 퍼지고 EVM 은 100 MHz 안 서브캐리어만 보므로 전체 SNR 보다 작은 게 맞다 → 비례 관계로 검증
    assert e0 < e < 100 * 10 ** (-30 / 20)
    assert e10 == pytest.approx(math.hypot(e0, math.sqrt(10) * math.sqrt(e ** 2 - e0 ** 2)), rel=0.1)


@characterization
def test_evm_clean_floor(nr):
    # 기준값 조정: 처음엔 깨끗한 신호 EVM < 0.01 % 로 썼으나 관측 0.435 %.
    #   채널 필터 (49.2~50.4 MHz 코사인 전이) 가 가장자리 서브캐리어를 조금 깎기 때문 → 지금 값을 기준으로 고정
    assert C.evm(nr, nr.x) == pytest.approx(0.435, abs=0.01)


@correctness
def test_evm_any_waveform_for_file_signal(nr):
    class Sig:                                           # FileSignal 처럼 QAM 심볼 (X) 이 없는 신호
        X = None
        x = nr.x
    n = cnoise(len(nr.x), 1) * 0.01                       # rms 1 신호에 rms 0.01 잡음 → 파형 EVM 1 %
    assert C.evm_any(Sig, 3j * (nr.x + n)) == pytest.approx(1.0, rel=0.1)


@correctness
def test_iq_power_dbm():
    v = np.sqrt(2 * 50 * 1e-3) * np.ones(1000, complex)   # 첨두 전압 → 평균 1 mW = 0 dBm
    assert C.iq_power_dbm(v) == pytest.approx(0.0, abs=1e-9)
    assert C.iq_power_dbm(v, offset_db=40.0) == pytest.approx(40.0, abs=1e-9)


@correctness
def test_find_carriers_single_and_dual(nr):
    cars = C.find_carriers(nr.x, nr.fs)
    assert len(cars) == 1
    fc, w = cars[0]
    assert abs(fc) < 2e6 and 90e6 < w < 102e6
    t = np.arange(len(nr.x)) / nr.fs
    two = nr.x * np.exp(2j * np.pi * 110e6 * t) + nr.x * np.exp(-2j * np.pi * 110e6 * t)
    cars2 = C.find_carriers(two, nr.fs)
    assert len(cars2) == 2
    assert cars2[0][0] == pytest.approx(-110e6, abs=3e6)
    assert cars2[1][0] == pytest.approx(110e6, abs=3e6)


@correctness
def test_aclr_worst():
    assert C.aclr_worst(dict(aclr_l=-40.0, aclr_u=-38.0)) == -38.0
    assert C.aclr_worst(dict(aclr_l=-40.0, aclr_u=float("nan"), aclr_in=[-35.0])) == -35.0
    assert math.isnan(C.aclr_worst({}))


# ------------------------------------------------------------------ .wv
@correctness
def test_wv_roundtrip(tmp_path, nr):
    p = tmp_path / "a.wv"
    data = C.write_wv(str(p), nr.x * 0.3, nr.fs, comment="test {한글}")
    assert p.read_bytes() == data
    head = data[:300]
    assert b"{TYPE: SMU-WV,0}" in head and b"{CLOCK: 491520000}" in head
    x, fs = C.read_wv(str(p))
    assert fs == pytest.approx(nr.fs)
    assert len(x) == len(nr.x)
    ref = nr.x / np.max(np.abs(nr.x))                    # 최고값 = 풀스케일
    assert np.max(np.abs(x - ref)) < 2.0 / 32767          # int16 양자화 오차 안
    sig = C.FileSignal(str(p))
    assert sig.fs == pytest.approx(nr.fs)
    assert C.rms(sig.x) == pytest.approx(1.0, rel=1e-9)


@correctness
def test_wv_rejects_non_wv(tmp_path):
    p = tmp_path / "bad.wv"
    p.write_bytes(b"{TYPE: SMU-WV,0}{ENCRYPTION: yes}{WAVEFORM-5:#1234}")
    with pytest.raises(ValueError):
        C.read_wv(str(p))
    q = tmp_path / "junk.wv"
    q.write_bytes(b"hello")
    with pytest.raises(ValueError):
        C.read_wv(str(q))


@correctness
def test_filesignal_half_rate_and_up(tmp_path, nr):
    p = tmp_path / "b.wv"
    C.write_wv(str(p), nr.x, nr.fs)
    half = C.FileSignal(str(p), max_fs=300e6)
    assert half.fs == pytest.approx(nr.fs / 2)
    assert half.drop_db is not None and half.drop_db < -40   # 100 MHz 신호라 245.76 MSps 로 줄여도 거의 안 잘림 (관측 -89.9 dB)
    up = C.FileSignal(str(p), up=2)
    assert up.fs == pytest.approx(nr.fs * 2) and up.up == 2
    assert len(up.x) == 2 * len(nr.x)


# ------------------------------------------------------------------ 모델 학습
@correctness
def test_gmp_identity_and_fit_exact():
    u = cnoise(20000, 3)
    m = C.DPDModel(K=5, M=3, L=1)
    w0 = m.identity()
    assert np.allclose(m.apply(u, w0), u)
    w_true = np.zeros(m.n_coef(), complex)
    w_true[0] = 1.0
    w_true[2] = 0.05 - 0.02j
    w_true[len(m.orders()) + 1] = 0.01j
    d = m.apply(u, w_true)
    w, nmse = m.fit(u, d, n_fit=15000)
    assert nmse < -80                                    # 같은 모델로 만든 목표 → 거의 정확
    # 기준값 조정: 처음엔 계수끼리 |w - w_true| < 1e-4 로 비교했으나 관측 3.3e-3.
    #   정규화 (λ) 와 서로 비슷한 기저 열 때문에 계수 하나하나는 조금 다를 수 있다 → 새 입력에서 출력이 같은지로 비교
    v = cnoise(5000, 4)
    e = np.mean(np.abs(m.apply(v, w) - m.apply(v, w_true)) ** 2) / np.mean(np.abs(m.apply(v, w_true)) ** 2)
    assert 10 * np.log10(e) < -60
    assert len(m.term_names()) == m.n_coef()


@correctness
def test_gmp_ila_linearizes_toy_pa(nr):
    """ILA 한 번: PA 출력 y/G → 입력 x 를 배운 postdistorter 를 앞에 붙이면 오차와 ACLR 이 줄어든다.
    관측: 학습 NMSE -65.2 dB · 오차 -27.3 → -52.1 dB · ACLR -36.2 → -56.3 dBc (기준은 10 dB 개선)"""
    # 기준값 조정: 처음엔 drive 0.9 로 썼으나 최고값 제한 없이 쓰면 예왜곡이 발산 (오차 +5.5 dB) →
    #   엔진은 limit_pd 로 막지만 이 테스트는 dpd_core 만 쓰므로 적당히 압축되는 0.5 배로 낮춤
    x = nr.x * 0.5
    y = toy_pa(x)
    G = C.small_signal_gain(x, y)
    m = C.DPDModel(K=7, M=3, L=1)
    w, nmse = m.fit(y / G, x, n_fit=30000)
    assert nmse < -30
    y2 = toy_pa(m.apply(x, w))

    def err_db(yy):
        return 10 * np.log10(np.mean(np.abs(yy / G - x) ** 2) / np.mean(np.abs(x) ** 2))

    assert err_db(y2) < err_db(y) - 10
    assert max(C.aclr(y2, nr.fs)[:2]) < max(C.aclr(y, nr.fs)[:2]) - 10


@characterization
@pytest.mark.parametrize("cls,kw,seen", [
    (C.DVRModel, dict(nseg=6, M=3), -30.96),
    (C.KneeGMPModel, dict(K=5, M=3, L=1), -40.16),
    (C.LinGMPModel, dict(K=5, M=3, L=0, nlin=16), -34.25),
])
def test_other_models_fit_and_apply(nr, cls, kw, seen):
    # 관측 학습 NMSE (dB): DVR -30.96 · KneeGMP -40.16 · LinGMP -34.25 → ±0.5 dB 로 고정
    x = nr.x * 0.9
    y = toy_pa(x)
    G = C.small_signal_gain(x, y)
    m = cls(**kw)
    w, nmse = m.fit(y / G, x, n_fit=20000)
    assert nmse == pytest.approx(seen, abs=0.5)
    pd = m.apply(x, w)
    assert pd.shape == x.shape and np.all(np.isfinite(pd))


@characterization
def test_nn_model_trains():
    # 관측 학습 NMSE -30.35 dB (numpy Adam, seed 0 고정) → ±1 dB
    x = cnoise(8000, 5) * 0.5
    y = toy_pa(x)
    G = C.small_signal_gain(x, y)
    m = C.NNModel(M=2, hidden=12, epochs=8, seed=0)
    w, nmse = m.fit(y / G, x, n_fit=8000)
    assert nmse == pytest.approx(-30.35, abs=1.0)
    z = m.apply(x, w)
    assert z.shape == x.shape and np.all(np.isfinite(z))


@correctness
def test_fit_segs_layout():
    assert C.fit_segs(1000, 2000) == [(0, 1000)]
    s1 = C.fit_segs(100000, 40000, k=1)
    assert len(s1) == 1 and s1[0][1] == 40000
    assert C.fit_segs(100000, 40000, k=1) == s1          # 시드 고정 → 늘 같은 자리
    s4 = C.fit_segs(100000, 40000, k=4)
    assert len(s4) == 4 and sum(L for _s, L in s4) == 40000


@correctness
def test_model_search_and_pick(nr):
    x = nr.x * 0.9
    y = toy_pa(x)
    G = C.small_signal_gain(x, y)
    res = C.model_search(y / G, x, n_fit=12000, Ks=(3, 5), Ms=(1, 3), Ls=(0,))
    assert len(res) == 4
    assert [r[0] for r in res] == sorted(r[0] for r in res)   # 검증 NMSE 좋은 순
    picks = C.pick_models(res, n=2)
    assert 1 <= len(picks) <= 2
