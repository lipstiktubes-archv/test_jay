# -*- coding: utf-8 -*-
"""Surrogate PA (dpd-only 4단계) - 캡처 (dpd_capture_io) 의 PA 입력 · 출력 쌍으로 맞춘 PA 모델 · 품질 숫자 · 파일 · Simulation 장비

- 학습: SurrogatePA.fit(capture) - 정방향 GMP (replay_bench 와 같은 맞춤). 모델 크기는 CANDIDATES 를 hold-out 으로 비교해 고름
  (choose). numpy 만 씀 (새 의존성 없음).
- 품질: quality(sur, cap) → 쌍마다 NMSE · AM/AM · AM/PM 오차 · ACLR · EVM 예측 오차 (meta 에 저장).
- 파일: save / load (.npz + JSON meta, 형식 'pa-surrogate' 버전 1, pickle 없음, 주소 · 경로 거름 - 캡처 파일은 이름만).
- Simulation 모드: 장비 주소 'sim:<Surrogate 파일>' → SimBench (replay_bench 의 재생 SMW/FSW 모양 그대로, PA 자리에 Surrogate).
  replay_bench.register 로 붙음 → install() 은 replay_bench.install() 과 함께.

학습 · Simulation 은 벤치 PC 안에서 실장비 캡처로 한다. 이쪽 검증은 데모 캡처로만.
"""
import datetime
import json
import math
import os
import time
import types

import numpy as np

import dpd_core as C
import dpd_capture_io as CIO
import dpd_model_io as MIO

FORMAT_NAME = "pa-surrogate"
FORMAT_VERSION = 1
FILE_EXT = ".npz"
PREFIX = CIO.SIM_PREFIX             # 'sim:' - replay_bench.SIM_PREFIX 와 같은 값 (dpd_capture_io 한 곳에서 정함)

CANDIDATES = ((5, 3, 1), (7, 4, 2), (9, 4, 2), (7, 6, 3))   # (K, M, L) - choose() 가 hold-out 오차로 고름
DEFAULT_KML = (7, 4, 2)
FIT_PER_PAIR = 60000
BLOCK = 16384                       # 기저 행렬을 이 샘플 수씩 (약 32 MB) 만들고 버림
LAM = 1e-7
AM_BINS = 40
AM_RANGE_DB = 30.0                  # AM/AM · AM/PM 비교 범위: 최고 입력 아래 30 dB 까지


class SurrogateFileError(Exception):
    pass


def u_of(pd, lvl_dbm):
    """SMW 출력 기저대역 (RMS = 레벨, 0 dBm 기준 진폭) - replay_bench 와 같음"""
    return np.asarray(pd) / C.rms(pd) * 10 ** (float(lvl_dbm) / 20)


def pairs_uy(cap, idx=None):
    out = []
    for i, (pd, y, info) in enumerate(cap.pairs):
        if idx is not None and i not in idx:
            continue
        lvl = info.get("sg")
        if lvl is None or not np.isfinite(lvl):
            continue
        out.append((i, u_of(pd, lvl), np.asarray(y)))
    return out


# ------------------------------------------------------------------ 모델
class SurrogatePA:
    """정방향 GMP: u (SMW 레벨 기준 입력) → y (FSW 단위 출력). __call__(u) → (y, 자른 샘플 수) - 재생 장비와 같은 모양"""

    def __init__(self, kml=DEFAULT_KML, w=None, a_cap=None, noise_rel=0.0, lam=LAM):
        self.kml = tuple(int(v) for v in kml)
        self.lam = float(lam)
        self.m = C.DPDModel(self.kml[0], self.kml[1], self.kml[2], False, self.lam)
        self.m.os = 1                                   # 전역 고배속 설정과 상관없이
        self.w = None if w is None else np.asarray(w, complex)
        self.m.w = self.w
        self.a_cap = a_cap
        self.a_max = a_cap
        self.noise_rel = float(noise_rel)
        self.meta = {}

    @classmethod
    def fit(cls, cap, kml=DEFAULT_KML, idx=None, lam=LAM):
        """캡처의 쌍 (idx = 쓸 쌍 번호, None = 전부) 으로 맞춤. 정규 방정식을 조각마다 더함 (메모리 적게)"""
        s = cls(kml, lam=lam)
        uy = pairs_uy(cap, idx)
        if not uy:
            raise ValueError("캡처에 SMW 레벨 (sg) 이 있는 쌍이 없음")
        rng = np.random.default_rng(0)
        A = b = None
        n_tot = 0
        for _i, u, y in uy:
            for s0_, n_ in C.fit_segs(len(u), min(FIT_PER_PAIR, len(u)), rng=rng):
                for s0 in range(s0_, s0_ + n_, BLOCK):              # 작은 조각으로 (벤치 PC 화면 안에서 학습해도 메모리 적게)
                    n = min(BLOCK, s0_ + n_ - s0)
                    B = s.m._basis_seg(u, s0, n)
                    d = y[np.arange(s0, s0 + n) % len(y)]
                    Bh = B.conj().T
                    A = Bh @ B if A is None else A + Bh @ B
                    b = Bh @ d if b is None else b + Bh @ d
                    n_tot += n
                    del B, Bh
        sc = np.sqrt(np.abs(np.diag(A)).real / n_tot)
        sc[sc == 0] = 1.0
        As = A / np.outer(sc, sc)
        lam_ = lam * np.trace(As).real / As.shape[0]
        s.w = np.linalg.solve(As + lam_ * np.eye(As.shape[0]), b / sc) / sc
        s.m.w = s.w
        s.a_cap = s.a_max = max(float(np.max(np.abs(u))) for _i, u, _y in uy)
        res_p = sig_p = 0.0
        for _i, u, y in uy:
            e = s.predict_u(u) - y
            res_p += np.mean(np.abs(e) ** 2)
            sig_p += np.mean(np.abs(y) ** 2)
        s.noise_rel = float(np.sqrt(res_p / sig_p))
        s.n_pairs = len(uy)
        return s

    def predict_u(self, u):
        a = np.abs(u)
        if self.a_max:
            u = np.where(a > self.a_max, u * self.a_max / np.maximum(a, 1e-30), u)
        return self.m.apply(u, self.w, chunk=BLOCK)

    def __call__(self, u):
        n_clip = int(np.sum(np.abs(u) > self.a_max)) if self.a_max else 0
        return self.predict_u(u), n_clip

    def predict(self, pd, lvl_dbm, noise=True, seed=5):
        """보낸 신호 pd · SMW 레벨 → 예측 출력 (FSW 단위, pd 와 같은 시간). noise = 맞춤 잔차 크기 잡음 (Simulation 과 같게)"""
        y = self.predict_u(u_of(pd, lvl_dbm))
        if noise and self.noise_rel > 0:
            rng = np.random.default_rng(seed)
            sd = self.noise_rel * C.rms(y) / np.sqrt(2)
            y = y + sd * (rng.standard_normal(len(y)) + 1j * rng.standard_normal(len(y)))
        return y

    @property
    def n_coef(self):
        return 0 if self.w is None else len(self.w)


# ------------------------------------------------------------------ 품질 숫자
def evm_wave(x, y):
    """파형 EVM (%) - 복소 이득만 맞춘 오차 / 원래 신호 (dpd_core.evm_any 의 파일 신호 쪽과 같음)"""
    g = np.vdot(x, y) / np.vdot(x, x)
    return float(100 * math.sqrt(np.mean(np.abs(y / g - x) ** 2) / np.mean(np.abs(x) ** 2)))


def am_curves(u, y, nb=AM_BINS, rng_db=AM_RANGE_DB, ref=None):
    """입력 크기 (최고값 기준 dB) 구간마다 평균 이득 (dB) · 위상 (도). 위상은 작은 신호 구간 기준 0.
    ref = (a_ref, ph0): 같은 기준으로 그릴 때 (실측 · 예측을 같은 축에)"""
    a = np.abs(u)
    a_ref = ref[0] if ref else float(np.max(a))
    xdb = 20 * np.log10(np.maximum(a, 1e-30) / a_ref)
    edges = np.linspace(-rng_db, 0, nb + 1)
    k = np.digitize(xdb, edges) - 1
    g = y / np.where(a > 0, u, 1)
    gdb = 20 * np.log10(np.maximum(np.abs(g), 1e-30))
    ph = np.angle(g)
    cx, cg, cp = [], [], []
    for j in range(nb):
        m = k == j
        if np.sum(m) < 20:
            cx.append(np.nan); cg.append(np.nan); cp.append(np.nan)
            continue
        cx.append(0.5 * (edges[j] + edges[j + 1]))
        cg.append(float(np.mean(gdb[m])))
        cp.append(float(np.degrees(np.angle(np.mean(np.exp(1j * ph[m]))))))
    cx, cg, cp = np.array(cx), np.array(cg), np.array(cp)
    if ref:
        ph0 = ref[1]
    else:
        ok = np.isfinite(cp)
        ph0 = float(np.nanmean(cp[ok][:max(3, int(ok.sum() * 0.25))])) if ok.any() else 0.0
    cp = (cp - ph0 + 180) % 360 - 180
    return cx, cg, cp, (a_ref, ph0)


def pair_compare(sur, cap, i, noise=True):
    """쌍 i: 실측 y vs Surrogate 예측 (같은 보낸 신호 · 같은 SMW 레벨) → 숫자 · 곡선"""
    pd, y, info = cap.pairs[i]
    lvl = info.get("sg")
    yp = sur.predict(pd, lvl, noise=noise, seed=100 + i)
    u = u_of(pd, lvl)
    fs = cap.fs
    c = cap.cond
    bwc = float(c.get("ch_bw_mhz") or 98.28) * 1e6
    adj = float(c.get("adj_mhz") or 100.0) * 1e6
    loss = float(c.get("out_loss_db") or 0) + float(c.get("cal_db") or 0)
    out = dict(i=i, label=info.get("label"), sg=lvl)
    for nm, yy in (("meas", y), ("pred", yp)):
        al, au, _f = C.aclr(yy, fs, bwc, adj)
        out[nm] = dict(aclr_l=float(al), aclr_u=float(au), evm=evm_wave(cap.x_ref, yy),
                       pout=float(C.iq_power_dbm(yy, loss)))
    out["nmse_db"] = float(10 * np.log10(np.mean(np.abs(yp - y) ** 2) / np.mean(np.abs(y) ** 2)))
    mx, mg, mp, ref = am_curves(u, y)
    _px, pg, pp, _r = am_curves(u, yp, ref=ref)
    ok = np.isfinite(mg) & np.isfinite(pg)
    out["am"] = dict(x=mx, meas_g=mg, pred_g=pg, meas_p=mp, pred_p=pp)
    d_g = np.abs(mg[ok] - pg[ok])
    d_p = np.abs(((mp[ok] - pp[ok]) + 180) % 360 - 180)
    out["amam_rms_db"] = float(np.sqrt(np.mean(d_g ** 2))) if ok.any() else float("nan")
    out["amam_max_db"] = float(np.max(d_g)) if ok.any() else float("nan")
    out["ampm_rms_deg"] = float(np.sqrt(np.mean(d_p ** 2))) if ok.any() else float("nan")
    out["ampm_max_deg"] = float(np.max(d_p)) if ok.any() else float("nan")
    out["d_aclr_l"] = out["pred"]["aclr_l"] - out["meas"]["aclr_l"]
    out["d_aclr_u"] = out["pred"]["aclr_u"] - out["meas"]["aclr_u"]
    out["d_evm"] = out["pred"]["evm"] - out["meas"]["evm"]
    out["d_pout"] = out["pred"]["pout"] - out["meas"]["pout"]
    out["_y"], out["_yp"], out["_u"] = y, yp, u
    return out


def quality(sur, cap):
    """모든 쌍 비교 → meta 용 숫자 (배열 빼고)"""
    rows = []
    for i in range(len(cap.pairs)):
        r = pair_compare(sur, cap, i)
        rows.append({k: v for k, v in r.items() if not k.startswith("_") and k != "am"})
    worst = lambda k: max((abs(r[k]) for r in rows if r[k] == r[k]), default=float("nan"))
    return dict(pairs=rows, nmse_worst_db=max(r["nmse_db"] for r in rows),
                aclr_err_max_db=max(worst("d_aclr_l"), worst("d_aclr_u")), evm_err_max=worst("d_evm"),
                pout_err_max_db=worst("d_pout"), amam_rms_max_db=worst("amam_rms_db"), ampm_rms_max_deg=worst("ampm_rms_deg"),
                noise_rel=sur.noise_rel)


def holdout(cap, kml):
    """모델 크기 고르기용: 마지막 쌍 (가장 최근 DPD 입력) 을 빼고 맞춘 뒤 그 쌍을 예측 → (NMSE, ACLR 예측 오차 최대)"""
    n = len(cap.pairs)
    if n < 2:
        return float("nan"), float("nan")
    sur = SurrogatePA.fit(cap, kml, idx=set(range(n - 1)))
    r = pair_compare(sur, cap, n - 1)
    return r["nmse_db"], max(abs(r["d_aclr_l"]), abs(r["d_aclr_u"]))


def choose(cap, candidates=CANDIDATES, log=None):
    """후보 크기마다 hold-out → ACLR 예측 오차가 가장 작은 것 (0.1 dB 안이면 계수 적은 것) → (kml, 표)"""
    tab = []
    for kml in candidates:
        t0 = time.time()
        nm, da = holdout(cap, kml)
        tab.append(dict(kml=list(kml), holdout_nmse_db=nm, holdout_aclr_err_db=da, t=time.time() - t0,
                        n_coef=SurrogatePA(kml).m.n_coef()))
        if log:
            log("  후보 GMP K%d M%d L%d: hold-out NMSE %.1f dB · ACLR 예측 오차 %.2f dB" % (kml + (nm, da)))
    ok = [r for r in tab if r["holdout_aclr_err_db"] == r["holdout_aclr_err_db"]]
    if not ok:
        return tuple(DEFAULT_KML), tab
    best = min(r["holdout_aclr_err_db"] for r in ok)
    near = [r for r in ok if r["holdout_aclr_err_db"] <= best + 0.1]
    pick = min(near, key=lambda r: (r["n_coef"], r["holdout_aclr_err_db"]))
    return tuple(pick["kml"]), tab


def train(cap, auto=True, log=None):
    """캡처 → Surrogate (크기 고르기 → 전체 쌍으로 다시 맞춤 → 품질). sur.meta 에 근거"""
    log = log or (lambda s: None)
    t0 = time.time()
    if auto:
        kml, tab = choose(cap, log=log)
    else:
        kml, tab = tuple(DEFAULT_KML), []
    sur = SurrogatePA.fit(cap, kml)
    q = quality(sur, cap)
    sur.meta = dict(choose=tab, quality=q, train_s=time.time() - t0)
    log("  Surrogate GMP K%d M%d L%d (%d 계수) · NMSE 최악 %.1f dB · ACLR 예측 오차 최대 %.2f dB · %.0f 초"
        % (kml + (sur.n_coef, q["nmse_worst_db"], q["aclr_err_max_db"], time.time() - t0)))
    sur.cap_info = _cap_info(cap)
    sur.cond = dict(cap.cond)
    sur.signal = dict(cap.meta.get("signal") or {})
    sur.fs = cap.fs
    return sur


def _cap_info(cap):
    return dict(name=os.path.basename(str(cap.path).replace("\\", "/")) if cap.path else None,
                created=cap.meta.get("created"), program=cap.meta.get("program"), method=cap.meta.get("method"),
                n_pairs=len(cap.pairs), labels=[q.get("label") for _p, _y, q in cap.pairs])


# ------------------------------------------------------------------ 파일
def _clean(v):
    """JSON 에 넣을 수 있게 (nan → None, numpy → 파이썬)"""
    if isinstance(v, dict):
        return {str(k): _clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        v = float(v)
        return v if math.isfinite(v) else None
    if isinstance(v, np.ndarray):
        return _clean(v.tolist())
    return v


def save(path, sur):
    if sur.w is None:
        raise ValueError("학습한 Surrogate 가 없음")
    cond = {k: v for k, v in (getattr(sur, "cond", None) or {}).items()
            if MIO._param_ok(k, v)}
    meta = dict(format=FORMAT_NAME, format_version=FORMAT_VERSION,
                created=datetime.datetime.now().isoformat(timespec="seconds"), program=MIO._program(),
                model=dict(kind="GMP", K=sur.kml[0], M=sur.kml[1], L=sur.kml[2], lam=sur.lam, n_coef=sur.n_coef, os=1),
                apply=dict(a_cap=sur.a_cap, noise_rel=sur.noise_rel,
                           note="입력 u = 보낸 신호 / RMS × 10^(SMW 레벨 dBm / 20) · 출력 = FSW 단위 (출력 손실 · 보정 전) · 입력은 a_cap 에서 자름"),
                fs=getattr(sur, "fs", None), conditions=cond, signal=getattr(sur, "signal", None),
                capture=getattr(sur, "cap_info", None), **_clean(sur.meta))
    meta = _clean(meta)
    if not str(path).lower().endswith(FILE_EXT):
        path = str(path) + FILE_EXT
    np.savez_compressed(path, meta=np.array(json.dumps(meta, ensure_ascii=False)), w=np.asarray(sur.w, complex))
    return path


def load(path):
    try:
        z = np.load(path, allow_pickle=False)
    except FileNotFoundError:
        raise SurrogateFileError("Surrogate 파일이 없음: %s" % os.path.basename(str(path)))
    except Exception as e:
        raise SurrogateFileError("Surrogate 파일을 못 읽음 (깨졌거나 .npz 가 아님): %s: %s" % (type(e).__name__, e))
    try:
        with z:
            if "meta" not in z.files:
                raise SurrogateFileError("Surrogate 파일이 아님 (meta 없음)")
            try:
                meta = json.loads(str(z["meta"]))
            except Exception as e:
                raise SurrogateFileError("메타 (JSON) 가 깨짐: %s" % e)
            if not isinstance(meta, dict) or meta.get("format") != FORMAT_NAME:
                raise SurrogateFileError("Surrogate 파일이 아님 (format=%r)" % (meta.get("format") if isinstance(meta, dict) else None))
            ver = meta.get("format_version")
            if not isinstance(ver, int) or ver < 1:
                raise SurrogateFileError("형식 버전이 이상함: %r" % (ver,))
            if ver > FORMAT_VERSION:
                raise SurrogateFileError("더 새 프로그램이 만든 Surrogate (형식 버전 %d) - 이 프로그램은 %d 까지 읽음" % (ver, FORMAT_VERSION))
            if "w" not in z.files:
                raise SurrogateFileError("계수 (w) 가 없음 (파일이 깨짐)")
            w = z["w"].astype(complex)
    except SurrogateFileError:
        raise
    except Exception as e:
        raise SurrogateFileError("Surrogate 파일 안 내용이 깨짐: %s: %s" % (type(e).__name__, e))
    md = meta.get("model") or {}
    kml = (int(md.get("K", 7)), int(md.get("M", 4)), int(md.get("L", 2)))
    ap = meta.get("apply") or {}
    s = SurrogatePA(kml, w=w, a_cap=ap.get("a_cap"), noise_rel=ap.get("noise_rel") or 0.0, lam=md.get("lam", LAM))
    if s.n_coef != s.m.n_coef():
        raise SurrogateFileError("계수 수 (%d) 가 모델 크기 K%d M%d L%d (%d) 와 다름" % ((s.n_coef,) + kml + (s.m.n_coef(),)))
    s.meta = meta
    s.cond = meta.get("conditions") or {}
    s.signal = meta.get("signal")
    s.fs = meta.get("fs")
    s.cap_info = meta.get("capture")
    s.path = path
    return s


def summary(s):
    q = (s.meta or {}).get("quality") or {}
    ci = getattr(s, "cap_info", None) or {}
    return "Surrogate GMP K%d M%d L%d · 캡처 %s (%s 쌍) · NMSE 최악 %s dB · ACLR 예측 오차 최대 %s dB" % (
        s.kml + (ci.get("name") or "?", ci.get("n_pairs", "?"),
                 ("%.1f" % q["nmse_worst_db"]) if q.get("nmse_worst_db") is not None else "?",
                 ("%.2f" % q["aclr_err_max_db"]) if q.get("aclr_err_max_db") is not None else "?"))


# ------------------------------------------------------------------ Simulation 장비 (sim:<Surrogate 파일>)
_sim_cache = {}


class SimBench:
    """replay_bench.ReplayBench 와 같은 모양 (재생 SMW/FSW 가 그대로 씀). PA 자리에 Surrogate"""
    idn_tag, mode_name = "SIM", "Simulation"

    def __init__(self, path, seed=13):
        import replay_bench
        try:
            key = (os.path.abspath(path), os.path.getmtime(path))
        except OSError:
            raise replay_bench.ReplayError("Simulation Surrogate 파일이 없음")
        if key not in _sim_cache:
            try:
                _sim_cache.clear()
                _sim_cache[key] = load(path)
            except SurrogateFileError as e:
                raise replay_bench.ReplayError("Simulation Surrogate 를 못 읽음: %s" % e)
        self.pa = _sim_cache[key]
        self.cap = types.SimpleNamespace(cond=dict(self.pa.cond or {}), fs=float(self.pa.fs or 491.52e6))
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

    def describe(self):
        return "◆ Simulation 모드: %s (실제 장비 아님)" % summary(self.pa)


def sim_path(host):
    h = str(host or "").strip().strip("'\"")
    return h[len(PREFIX):].strip().strip("'\"") if h.lower().startswith(PREFIX) else None


def install():
    """sim: 주소 등록 + 재생 · 캡처 감싸기 (replay_bench.install)"""
    import replay_bench
    replay_bench.register(PREFIX, SimBench)
    replay_bench.install()


if __name__ == "__main__":                       # python surrogate_pa.py 캡처.npz [저장.npz] → 학습 · 품질 (장비 없이)
    import sys
    c_ = CIO.load(sys.argv[1])
    s_ = train(c_, log=print)
    print(summary(s_))
    if len(sys.argv) > 2:
        print("저장:", save(sys.argv[2], s_))
