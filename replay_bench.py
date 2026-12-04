# -*- coding: utf-8 -*-
"""오프라인 재생 장비 (dpd-only 3단계) - 저장한 캡처 (dpd_capture_io) 로 PA 를 흉내 냄. 실제 장비에 연결하지 않음

장비 주소 칸에 'replay:<캡처 파일>' 을 넣으면 (SMW · FSW 중 하나라도) 둘 다 재생 장비가 된다 (데모의 'demo' 와 같은 방식).
  예: replay:C:\\bench\\captures\\DPD_capture_gmp_20261203_101500.npz

재생 방식: 캡처의 입력 · 출력 쌍으로 맞춘 PA 모델 (정방향 GMP) 로 출력을 만든다.
  SMW 에 신호를 보내면 → (신호 RMS 를 SMW 레벨에 맞춘 입력) → PA 모델 → 출력 + 맞춤 잔차 크기의 잡음 → FSW 캡처로 돌려줌.
  '기록 중 가장 가까운 출력 고르기' 는 쓰지 않는다: DPD 반복은 매번 캡처에 없던 새 신호를 보내므로
  기록에서 고르면 새 학습 · 다른 모델 적용에 맞는 출력을 줄 수 없다 (자세한 근거: 3단계 보고서).
  캡처에 있던 가장 큰 입력보다 큰 입력은 그 크기에서 자른다 (모델이 배운 범위 밖 · 로그와 bench.n_clip 에 남김).

install(): instruments / dpd_engine 을 바깥에서 감싼다 (파일은 안 고침).
  - instruments.open_pair · Engine.connect_one: replay: 주소면 재생 장비
  - instruments.ScpiSocket (+ Bench 의 rto.ScpiSocket): replay: 주소로는 소켓을 열지 않고 오류
  - fsw_screenshot · fsw_state_save · fsw_state_load: replay: 주소면 demo 처럼 (장비 안 씀)
"""
import os
import sys
import threading
import time

import numpy as np

import dpd_core as C
import dpd_capture_io as CIO

PREFIX = CIO.REPLAY_PREFIX         # 'replay:' (앞글자는 dpd_capture_io 한 곳에서 정함)
PA_K, PA_M, PA_L = 7, 4, 2          # 정방향 GMP 크기 (데모 PA 로 맞춤 잔차 · 재생 ACLR 을 보고 고름 - 보고서)
FIT_PER_PAIR = 60000                # 쌍마다 맞춤에 쓰는 샘플 수 (신호 전체에 고르게)
CLIP_MARGIN = 1.0                   # 입력 크기 상한 = 캡처 최대 입력 × 이 값

ACTIVE = {"path": None, "since": None}      # 지금 재생 장비가 연결돼 있으면 캡처 경로 (화면 표시용)
_lock = threading.Lock()
_cache = {}


def replay_path(host):
    """'replay:<파일>' → 파일 경로 (아니면 None)"""
    h = str(host or "").strip().strip("'\"")
    if h.lower().startswith(PREFIX):
        return h[len(PREFIX):].strip().strip("'\"")
    return None


def is_replay(*hosts):
    return any(replay_path(h) for h in hosts)


# 가상 장비 주소 앞글자 → 벤치 만드는 함수 (path → 벤치). 4단계 Simulation (sim:) 이 surrogate_pa.py 에서 등록
VIRTUAL = {}
SIM_PREFIX = CIO.SIM_PREFIX                  # 'sim:' (surrogate_pa.PREFIX 와 같은 값 · 한 곳) - 등록 전이어도 늘 가상 주소로 봄 (실제 장비 쪽으로 새지 않게)


def register(prefix, bench_factory):
    VIRTUAL[prefix.lower()] = bench_factory


def target(host):
    """'replay:<파일>' · 'sim:<파일>' 등 가상 장비 주소 → (앞글자, 경로), 아니면 None"""
    h = str(host or "").strip().strip("'\"")
    hl = h.lower()
    for pre in [PREFIX, SIM_PREFIX] + [k for k in VIRTUAL if k not in (PREFIX, SIM_PREFIX)]:
        if hl.startswith(pre):
            return pre, h[len(pre):].strip().strip("'\"")
    return None


def make_bench(*hosts):
    """주소 중 처음 나온 가상 장비 주소로 벤치 (없으면 None)"""
    for h in hosts:
        t = target(h)
        if t:
            if t[0] == SIM_PREFIX and SIM_PREFIX not in VIRTUAL:
                import surrogate_pa                  # Simulation 장비 등록 (surrogate_pa.install)
                register(SIM_PREFIX, surrogate_pa.SimBench)
            return VIRTUAL.get(t[0], ReplayBench)(t[1])
    return None


class ReplayError(RuntimeError):
    pass


# ------------------------------------------------------------------ PA 모델 (캡처로 맞춤)
def _u_of(pd, lvl_dbm):
    """SMW 출력 기저대역 (RMS = 레벨): SMW 는 파형의 RMS 를 설정 레벨에 맞춤 → 0 dBm 기준 진폭"""
    return np.asarray(pd) / C.rms(pd) * 10 ** (float(lvl_dbm) / 20)


class ReplayPA:
    """캡처 쌍 (SMW 입력 u → FSW 출력 y) 으로 맞춘 정방향 GMP"""

    def __init__(self, cap, K=None, M=None, L=None, lam=1e-7):
        K, M, L = K or PA_K, M or PA_M, L if L is not None else PA_L
        self.kml = (K, M, L)
        self.m = C.DPDModel(K, M, L, False, lam)
        self.m.os = 1                                   # 전역 고배속 설정과 상관없이
        U, Y = [], []
        for pd, y, info in cap.pairs:
            lvl = info.get("sg")
            if lvl is None or not np.isfinite(lvl):
                continue
            U.append(_u_of(pd, lvl))
            Y.append(np.asarray(y))
        if not U:
            raise ReplayError("캡처에 SMW 레벨 (sg) 이 있는 쌍이 없음")
        rng = np.random.default_rng(0)
        A = b = None                                    # 정규 방정식을 조각마다 더함 (큰 basis 행렬을 한꺼번에 안 만듦 → 메모리 적게)
        n_tot = 0
        for u, y in zip(U, Y):
            for s0, n in C.fit_segs(len(u), min(FIT_PER_PAIR, len(u)), rng=rng):
                B = self.m._basis_seg(u, s0, n)
                d = y[np.arange(s0, s0 + n) % len(y)]
                A = B.conj().T @ B if A is None else A + B.conj().T @ B
                b = B.conj().T @ d if b is None else b + B.conj().T @ d
                n_tot += n
        sc = np.sqrt(np.abs(np.diag(A)).real / n_tot)  # 열 크기 맞춤 (DPDModel.fit 과 같은 뜻)
        sc[sc == 0] = 1.0
        As = A / np.outer(sc, sc)
        lam_ = lam * np.trace(As).real / As.shape[0]
        self.w = np.linalg.solve(As + lam_ * np.eye(As.shape[0]), b / sc) / sc
        self.m.w = self.w
        self.a_cap = max(float(np.max(np.abs(u))) for u in U)
        self.a_max = self.a_cap * CLIP_MARGIN
        # 맞춤 확인: 쌍마다 (신호 전체) 잔차 NMSE → 재생 잡음 크기로도 씀
        self.fit_db = []
        res_p, sig_p = 0.0, 0.0
        for u, y in zip(U, Y):
            e = self.m.apply(u, self.w) - y
            self.fit_db.append(float(10 * np.log10(np.mean(np.abs(e) ** 2) / np.mean(np.abs(y) ** 2))))
            res_p += np.mean(np.abs(e) ** 2)
            sig_p += np.mean(np.abs(y) ** 2)
        self.noise_rel = float(np.sqrt(res_p / sig_p))   # 잔차 RMS / 출력 RMS (모든 쌍)
        self.n_pairs = len(U)

    def __call__(self, u):
        a = np.abs(u)
        n_clip = int(np.sum(a > self.a_max))
        if n_clip:
            u = np.where(a > self.a_max, u * self.a_max / np.maximum(a, 1e-30), u)
        return self.m.apply(u, self.w), n_clip


def pa_for(path):
    """캡처 파일 → (Capture, ReplayPA). 같은 파일 (수정 시각 같음) 이면 다시 맞추지 않음"""
    key = (os.path.abspath(path), os.path.getmtime(path) if os.path.exists(path) else None)
    with _lock:
        if key in _cache:
            return _cache[key]
        cap = CIO.load(path)
        pa = ReplayPA(cap)
        _cache.clear()
        _cache[key] = (cap, pa)
        return cap, pa


# ------------------------------------------------------------------ 재생 장비 (DemoSMW · DemoFSW 와 같은 모양)
class ReplayBench:
    idn_tag, mode_name = "REPLAY", "재생"

    def __init__(self, path, seed=11):
        try:
            self.cap, self.pa = pa_for(path)
        except CIO.CaptureFileError as e:
            raise ReplayError("재생 캡처를 못 읽음: %s" % e)
        except FileNotFoundError:
            raise ReplayError("재생 캡처 파일이 없음")
        self.path = path
        self.name = os.path.basename(str(path).replace("\\", "/"))
        self.wave = None
        self.wave_fs = None
        self.level = -30.0
        self.rf_on = False
        self.freq = None
        self.rng = np.random.default_rng(seed)
        self.n_clip = 0
        self.log = lambda s: None
        ACTIVE["path"], ACTIVE["since"] = path, time.time()


class ReplaySMW:
    def __init__(self, bench):
        self.b = bench
        self.idn = "%s,SMW200A (%s: %s)" % (bench.idn_tag, bench.mode_name, bench.name)

    def load_wave(self, wv_bytes, freq, level, rf_on=True):
        import tempfile
        fd, p = tempfile.mkstemp(suffix=".wv")
        try:
            os.write(fd, wv_bytes)
            os.close(fd)
            x, fs = C.read_wv(p)
        finally:
            try:
                os.remove(p)
            except OSError:
                pass
        b = self.b
        b.wave, b.wave_fs, b.freq, b.level, b.rf_on = x, fs, freq, level, bool(rf_on)
        cf = b.cap.cond.get("freq_ghz")
        if cf and freq and abs(freq / 1e9 - float(cf)) > 1e-6 and not getattr(b, "_freq_warned", False):
            b._freq_warned = True
            self.log("  ⚠ %s: 캡처는 %.4g GHz 에서 잰 PA → 지금 %.4g GHz 로 보내도 캡처 때 PA 그대로"
                     % (b.mode_name, float(cf), freq / 1e9))

    def set_level(self, level):
        self.b.level = level

    def rf(self, on):
        self.b.rf_on = bool(on)

    def close(self):
        pass


class ReplayFSW:
    def __init__(self, bench):
        self.b = bench
        self.idn = "%s,FSW (%s: %s)" % (bench.idn_tag, bench.mode_name, bench.name)
        self.fs = bench.cap.fs or 491.52e6
        self.last = None

    def auto_level(self):
        return 5.0, 20.0

    def set_ref(self, ref_dbm):
        pass

    def get_att(self):
        return None, None

    def overload(self, clear_only=False):
        return ""

    def park_spec(self, freq=None):
        pass

    def restore_view(self):
        return False

    def restore(self, keep_view=False):
        pass

    def tidy(self):
        pass

    def show_like(self, freq=None, att=None, rbw=None, ref=None, span=None):
        return "Spectrum (%s)" % self.b.mode_name

    def mod_aclr(self, freq=None, rbw=None, att=None):
        """재생: 마지막 I/Q 로 계산 (진짜 FSW 의 스펙트럼 ACLR 대신)"""
        if self.last is None:
            raise RuntimeError("재생: 측정 없음")
        al, au, _ = C.aclr(self.last, self.fs)
        f, db = C.spectrum_db(self.last[:min(len(self.last), 500000)], self.fs)
        fw, pw = C.welch_psd(self.last[:min(len(self.last), 500000)], self.fs)
        dfw = fw[1] - fw[0]
        dba = 10 * np.log10(np.maximum(pw * dfw / 100.0 * 1e3, 1e-30))
        return dict(tx=float("nan"), aclr_l=float(al), aclr_u=float(au), ch="재생 Spectrum",
                    f=(f / 1e6).tolist(), db=np.asarray(db).tolist(), f_abs=(fw / 1e6).tolist(), db_abs=dba.tolist(),
                    rbw=dfw / 1.065, tx_sum=float(10 * np.log10(np.mean(np.abs(self.last) ** 2) / 100.0 * 1e3)), tx_list=[], n_tx=1)

    def setup(self, freq, fs, ref_dbm, att_db=None, rbw=None):
        self.fs = fs
        return 0.8 * fs

    def capture(self, n, n_min=None):
        b = self.b
        if b.wave is None or not b.rf_on:
            return 1e-6 * (b.rng.standard_normal(n) + 1j * b.rng.standard_normal(n))
        k = int(round(self.fs / b.wave_fs)) if (b.wave_fs and self.fs) else 1
        if k > 1:                                    # FSW 만 K 배로 받기: 신호 샘플레이트로 만든 뒤 올림
            self.fs, keep = b.wave_fs, self.fs
            try:
                y = self.capture(n // k + 64, None)
            finally:
                self.fs = keep
            m = len(y)
            Y = np.fft.fft(y)
            h = m // 2
            y = np.fft.ifft(np.concatenate([Y[:h], np.zeros(m * (k - 1), complex), Y[h:]])) * k
            self.last = y[:n]
            return y[:n]
        u = _u_of(b.wave, b.level)
        y1, n_clip = b.pa(u) if callable(getattr(b, "pa", None)) else (None, 0)
        if n_clip:
            b.n_clip += n_clip
            b.log("  ⚠ %s: 입력 %d 샘플이 캡처 최대 입력보다 큼 → 그 크기에서 자름 (캡처 밖 범위)" % (b.mode_name, n_clip))
        reps = int(np.ceil(n / len(y1))) + 1
        y = np.tile(y1, reps)
        s0 = int(b.rng.integers(0, len(y1)))
        y = y[s0:s0 + n]
        sd = b.pa.noise_rel * C.rms(y1) / np.sqrt(2)
        y = y + sd * (b.rng.standard_normal(n) + 1j * b.rng.standard_normal(n))
        y = y * np.exp(1j * b.rng.uniform(0, 2 * np.pi))
        self.last = y
        return y

    def close(self):
        pass


def open_replay(path):
    b = ReplayBench(path)
    return ReplaySMW(b), ReplayFSW(b)


register(PREFIX, ReplayBench)


# ------------------------------------------------------------------ 설치 (바깥에서 감싸기)
_done = {}


def _guard_socket(cls):
    if cls is None or getattr(cls, "_replay_guard", False):
        return
    orig = cls.__init__

    def __init__(self, host, *a, **k):
        if target(host) is not None:
            raise ReplayError("가상 장비 주소 (replay: · sim:) 로는 실제 장비에 연결하지 않음")
        return orig(self, host, *a, **k)
    cls.__init__ = __init__
    cls._replay_guard = True


def install():
    """여러 번 불러도 한 번만. instruments · dpd_engine · (있으면) rto 를 감쌈"""
    import instruments as I
    import dpd_engine as E
    if not _done.get("I"):
        _done["I"] = True
        orig_open = I.open_pair

        def open_pair(smw_host, fsw_host, smw_port=5025, fsw_port=5025):
            b = make_bench(smw_host, fsw_host)          # 둘 중 하나라도 가상 장비 주소면 둘 다 가상 (실장비와 섞이지 않음)
            if b is not None:
                return ReplaySMW(b), ReplayFSW(b)
            ACTIVE["path"] = None
            return orig_open(smw_host, fsw_host, smw_port, fsw_port)
        I.open_pair = open_pair
        for nm in ("fsw_screenshot", "fsw_state_save", "fsw_state_load"):
            f0 = getattr(I, nm)

            def f(host, *a, _f0=f0, **k):
                if target(host) is not None:
                    return _f0("demo", *a, **k)
                return _f0(host, *a, **k)
            setattr(I, nm, f)
        _guard_socket(I.ScpiSocket)
    if not _done.get("E"):
        _done["E"] = True
        orig_one = E.Engine.connect_one

        def connect_one(self, which):
            if getattr(self, which) is not None:
                return getattr(self, which)
            hosts = (self.p.get("smw_host"), self.p.get("fsw_host"))
            if not any(target(h) for h in hosts):
                return orig_one(self, which)
            other = getattr(self, "fsw" if which == "smw" else "smw")
            b = getattr(other, "b", None) if other is not None else None
            if b is None or not hasattr(b, "mode_name"):
                b = make_bench(*hosts)
            d = (ReplaySMW if which == "smw" else ReplayFSW)(b)
            d.log = self.log
            setattr(self, which, d)
            self.log("  %s 연결: %s" % ("SMW" if which == "smw" else "FSW", d.idn))
            return d
        E.Engine.connect_one = connect_one
        orig_c0 = E.Engine._connect0

        def _connect0(self):
            new = self.smw is None and self.fsw is None
            orig_c0(self)
            b = getattr(self.fsw, "b", None)
            if new and isinstance(b, ReplayBench):
                b.log = self.log
                pa = b.pa
                self.log("  ⟲ 재생 모드: 캡처 %s (%d 쌍) · PA 모델 GMP K%d M%d L%d · 맞춤 잔차 %s dB · 입력 상한 %.3g"
                         % ((b.name, pa.n_pairs) + tuple(pa.kml) + (" / ".join("%.1f" % v for v in pa.fit_db), pa.a_max)))
            elif new and b is not None and hasattr(b, "mode_name") and hasattr(b, "describe"):
                b.log = self.log
                self.log("  " + b.describe())
            if new and b is not None and hasattr(b, "mode_name"):
                diff = CIO.compare_conditions(b.cap.cond, self.p, "캡처", "지금")
                for d_ in diff:
                    self.log("  ⚠ %s 조건 다름: %s" % (b.mode_name, d_))
        E.Engine._connect0 = _connect0
    if not _done.get("rto") and "rto" in sys.modules:
        _done["rto"] = True
        _guard_socket(getattr(sys.modules["rto"], "ScpiSocket", None))
    CIO.install(E.Engine)
