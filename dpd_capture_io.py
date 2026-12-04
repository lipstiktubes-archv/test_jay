# -*- coding: utf-8 -*-
"""측정 캡처 저장 · 불러오기 (dpd-only 3단계) - tkinter 없음 · 장비 없이 읽을 수 있음

DPD 실행 중 측정마다 PA 입력 · 출력 쌍 (보낸 신호 pd, 정렬된 측정 출력 y_al) 을 메모리에 들고 있다가
사람이 [캡처 저장…] 을 누를 때만 파일 하나 (.npz) 로 저장한다 (자동 저장 없음).
이 파일은 오프라인 재생 (replay_bench.py) 과 다음 단계 Surrogate PA 학습 데이터로 쓴다.

파일 형식 (FORMAT_NAME, FORMAT_VERSION) - np.load(path, allow_pickle=False) 로 읽힌다:
  meta     : JSON 글자. 형식 이름 · 버전 · 만든 때 · 프로그램 버전 · 조건 (주파수 · 손실 · FSW 설정 …) · 신호 정보 · 쌍 목록
  x_ref    : 원래 신호 x (complex64)
  pd_<i>   : i 번째 측정에서 SMW 로 보낸 신호 (complex64, 원래 신호와 같은 길이 · 시간)
  y_<i>    : i 번째 측정의 정렬된 FSW 출력 y_al (complex64, FSW 단위 그대로: 출력 손실 · 보정 전)
  쌍마다 meta.pairs[i] = 그 측정 결과 줄의 숫자 (label · sg = 실제 SMW 레벨 dBm · pout · ACLR · EVM …)
pickle 은 쓰지 않는다. 장비 주소 · 시리얼 · 경로는 넣지 않는다 (dpd_model_io 와 같은 거름 규칙).
"""
import datetime
import json
import math

import numpy as np

import dpd_core as C
import dpd_model_io as MIO

FORMAT_NAME = "pa-dpd-capture"
FORMAT_VERSION = 1
FILE_EXT = ".npz"
# 가상 장비 주소 앞글자 - 한 곳에서만 정한다 (replay_bench.PREFIX · SIM_PREFIX, surrogate_pa.PREFIX 가 이 값을 씀).
# 이 파일은 replay_bench · surrogate_pa 를 import 하지 않으므로 둘 다 여기서 가져가도 순환 import 가 없다.
REPLAY_PREFIX = "replay:"          # 오프라인 재생 (캡처 파일)
SIM_PREFIX = "sim:"                # Simulation (Surrogate 파일)
MAX_PAIRS = 12                    # 실행 하나에서 들고 있는 쌍 수 (처음 = DPD OFF 는 늘 남기고 나머지는 최근 것)

# 조건: 재생 · Surrogate 에서 '같은 조건인지' 볼 값 (Engine.p 키)
COND_KEYS = ("freq_ghz", "in_loss_db", "out_loss_db", "cal_db", "xloss_in", "xloss_out", "sg_dbm", "sg_max_dbm",
             "peak_lim_db", "ch_bw_mhz", "adj_mhz", "aclr_src", "pout_src", "cap_up", "iq_avg",
             "fsw_ref_dbm", "fsw_att_db", "fsw_rbw_khz", "settle_s")
# '조건 다름' 경고를 낼 키와 허용 차이 (숫자). 글자 키는 같아야 함
COND_TOL = {"freq_ghz": 1e-6, "in_loss_db": 0.05, "out_loss_db": 0.05, "cal_db": 0.05, "peak_lim_db": 0.05,
            "ch_bw_mhz": 1e-3, "adj_mhz": 1e-3, "aclr_src": None}
COND_NAMES = {"freq_ghz": "주파수 (GHz)", "in_loss_db": "입력 손실 (dB)", "out_loss_db": "출력 손실 (dB)", "cal_db": "Pout 보정 (dB)",
              "peak_lim_db": "최고값 제한 (dB)", "ch_bw_mhz": "채널 폭 (MHz)", "adj_mhz": "인접 간격 (MHz)", "aclr_src": "ACLR 읽기"}


class CaptureFileError(Exception):
    """깨진 파일 · 캡처 파일 아님 · 다른 형식 버전"""


class CaptureSaveError(Exception):
    """저장할 캡처가 없음"""


# ------------------------------------------------------------------ 실행 중 쌍 모으기 (Engine.measure 를 바깥에서 감쌈)
_installed = {}


def install(engine_cls=None):
    """Engine.measure 를 감싸 측정마다 (pd, y_al, 결과) 를 eng._cap 에 둠 (메모리만 · 파일은 안 씀). 여러 번 불러도 한 번만"""
    if engine_cls is None:
        import dpd_engine
        engine_cls = dpd_engine.Engine
    if _installed.get(engine_cls):
        return
    orig = engine_cls.measure

    def measure(self, pd, label, it=0, nmse=None, step="", kind=None):
        out = orig(self, pd, label, it, nmse, step, kind)
        try:
            record(self, pd, out)
        except Exception:                          # 캡처 모으기가 실패해도 측정은 그대로
            pass
        return out
    measure._capture_orig = orig
    engine_cls.measure = measure
    _installed[engine_cls] = True


def record(eng, pd, out):
    if not (isinstance(out, tuple) and len(out) == 2 and isinstance(out[1], dict)):
        return
    y_al, r = out
    sig = getattr(eng, "sig", None)
    if sig is None or y_al is None or len(y_al) != len(sig.x) or len(pd) != len(sig.x):
        return
    cap = getattr(eng, "_cap", None)
    if cap is None or cap.get("run") is not eng.results or cap.get("sig") is not sig:
        cap = eng._cap = dict(run=eng.results, sig=sig, pairs=[])     # 새 실행 (Engine 은 실행마다 results 를 새 목록으로)
    cap["pairs"].append(dict(pd=pd, y=y_al, r=dict(r)))
    if len(cap["pairs"]) > MAX_PAIRS:
        del cap["pairs"][1]                       # 첫 쌍 (보통 DPD OFF) 은 남김


def pairs_of(eng):
    cap = getattr(eng, "_cap", None)
    return list(cap["pairs"]) if cap else []


# ------------------------------------------------------------------ 저장
def conditions(p):
    out = {}
    for k in COND_KEYS:
        v = (p or {}).get(k)
        if isinstance(v, (np.integer, np.floating, np.bool_)):
            v = v.item()
        if isinstance(v, float) and not math.isfinite(v):
            v = None
        if v is None or isinstance(v, (bool, int, float, str)):
            out[k] = v
    return out


def save_engine(path, eng):
    """지금 엔진의 마지막 실행 캡처 → .npz (실제 경로). 쌍이 없으면 CaptureSaveError"""
    pairs = pairs_of(eng)
    if not pairs or getattr(eng, "sig", None) is None:
        raise CaptureSaveError("저장할 캡처가 없음 (DPD 측정을 먼저 실행)")
    p = eng.p
    try:
        import dpd_engine as E
        label = E.method_label(p)
    except Exception:
        label = ""
    arrays = {"x_ref": np.asarray(eng.sig.x).astype(np.complex64)}
    plist = []
    for i, q in enumerate(pairs):
        arrays["pd_%d" % i] = np.asarray(q["pd"]).astype(np.complex64)
        arrays["y_%d" % i] = np.asarray(q["y"]).astype(np.complex64)
        s = MIO._result_summary(q["r"]) or {}
        s["rms_pd"] = float(C.rms(q["pd"]))
        s["rms_y"] = float(C.rms(q["y"]))
        s["peak_pd"] = float(np.max(np.abs(q["pd"])))
        plist.append(s)
    G = getattr(eng, "G", None)
    meta = dict(
        format=FORMAT_NAME, format_version=FORMAT_VERSION,
        created=datetime.datetime.now().isoformat(timespec="seconds"),
        program=MIO._program(),
        method=label, model_key=p.get("model"),
        conditions=conditions(p),
        params=MIO.clean_params(p),
        signal=MIO.signal_info(eng.sig, p),
        G=None if G is None else [float(np.real(G)), float(np.imag(G))],
        pairs=plist,
        note="y = 정렬된 FSW 출력 (출력 손실 · 보정 전, FSW 단위). pd 의 SMW RMS 레벨 = pairs[i].sg dBm",
    )
    if not str(path).lower().endswith(FILE_EXT):
        path = str(path) + FILE_EXT
    np.savez_compressed(path, meta=np.array(json.dumps(meta, ensure_ascii=False)), **arrays)
    return path


# ------------------------------------------------------------------ 불러오기
class Capture:
    """meta · x_ref · pairs [(pd, y, info)] · fs"""

    def __init__(self, meta, x_ref, pairs, path):
        self.meta, self.x_ref, self.pairs, self.path = meta, x_ref, pairs, path

    @property
    def fs(self):
        return float((self.meta.get("signal") or {}).get("fs") or 0)

    @property
    def cond(self):
        return self.meta.get("conditions") or {}

    def summary(self):
        c = self.cond
        offs = [q for _a, _b, q in self.pairs if q.get("label") == "DPD OFF"]
        best = min((max(q.get("aclr_l", 0), q.get("aclr_u", 0)) for _a, _b, q in self.pairs
                    if q.get("aclr_l") is not None and q.get("label") != "DPD OFF"), default=None)
        t = "캡처 %d 쌍 · %s · %.4g GHz · SG %s dBm · 만든 때 %s · 프로그램 %s" % (
            len(self.pairs), self.meta.get("method") or "?", float(c.get("freq_ghz") or 0),
            ("%.2f" % c["sg_dbm"]) if c.get("sg_dbm") is not None else "?", self.meta.get("created", "?"),
            self.meta.get("program", "?"))
        if offs and offs[0].get("aclr_l") is not None:
            t += " · DPD OFF ACLR %.1f / %.1f dBc" % (offs[0]["aclr_l"], offs[0]["aclr_u"])
        if best is not None:
            t += " · DPD 최고 %.1f dBc" % best
        return t


def load(path):
    try:
        z = np.load(path, allow_pickle=False)
    except FileNotFoundError:
        raise CaptureFileError("캡처 파일이 없음: %s" % str(path).replace("\\", "/").split("/")[-1])
    except Exception as e:
        raise CaptureFileError("캡처 파일을 못 읽음 (깨졌거나 .npz 가 아님): %s: %s" % (type(e).__name__, e))
    try:
        with z:
            if "meta" not in z.files:
                raise CaptureFileError("캡처 파일이 아님 (meta 없음)")
            try:
                meta = json.loads(str(z["meta"]))
            except Exception as e:
                raise CaptureFileError("메타 (JSON) 가 깨짐: %s" % e)
            if not isinstance(meta, dict) or meta.get("format") != FORMAT_NAME:
                raise CaptureFileError("캡처 파일이 아님 (format=%r)" % (meta.get("format") if isinstance(meta, dict) else None))
            ver = meta.get("format_version")
            if not isinstance(ver, int) or ver < 1:
                raise CaptureFileError("형식 버전이 이상함: %r" % (ver,))
            if ver > FORMAT_VERSION:
                raise CaptureFileError("더 새 프로그램이 만든 캡처 (형식 버전 %d) - 이 프로그램은 %d 까지 읽음" % (ver, FORMAT_VERSION))
            if "x_ref" not in z.files:
                raise CaptureFileError("원래 신호 (x_ref) 가 없음 (파일이 깨짐)")
            x_ref = z["x_ref"].astype(complex)
            pairs = []
            for i, info in enumerate(meta.get("pairs") or []):
                a, b = "pd_%d" % i, "y_%d" % i
                if a not in z.files or b not in z.files:
                    raise CaptureFileError("쌍 %d 의 배열 (%s · %s) 이 없음 (파일이 깨짐)" % (i, a, b))
                pd, y = z[a].astype(complex), z[b].astype(complex)
                if len(pd) != len(x_ref) or len(y) != len(x_ref):
                    raise CaptureFileError("쌍 %d 길이가 원래 신호와 다름" % i)
                pairs.append((pd, y, info))
            if not pairs:
                raise CaptureFileError("측정 쌍이 없음")
    except CaptureFileError:
        raise
    except Exception as e:
        raise CaptureFileError("캡처 파일 안 내용이 깨짐: %s: %s" % (type(e).__name__, e))
    return Capture(meta, x_ref, pairs, path)


# ------------------------------------------------------------------ 조건 비교 ('조건 다름' 경고)
def compare_conditions(a, b, name_a="파일", name_b="지금"):
    """조건 사전 둘 (conditions() 모양 또는 Engine.p) 비교 → 다른 점 문장 목록. 양쪽에 다 있는 키만"""
    out = []
    for k, tol in COND_TOL.items():
        if k not in a or k not in b or a[k] is None or b[k] is None:
            continue
        va, vb = a[k], b[k]
        if tol is None or isinstance(va, str) or isinstance(vb, str):
            same = str(va) == str(vb)
        else:
            try:
                same = abs(float(va) - float(vb)) <= tol
            except (TypeError, ValueError):
                same = str(va) == str(vb)
        if not same:
            out.append("%s: %s %s · %s %s" % (COND_NAMES.get(k, k), name_a, va, name_b, vb))
    return out


def model_vs_conditions(loaded, cond, name_b="지금"):
    """불러온 모델 (dpd_model_io.Loaded) 의 저장 때 조건 vs cond → 다른 점 목록"""
    mp = dict(loaded.meta.get("params") or {})
    ap = loaded.meta.get("apply") or {}
    if ap.get("peak_lim_db") is not None:
        mp["peak_lim_db"] = ap["peak_lim_db"]
    return compare_conditions(mp, cond, "모델 저장 때", name_b)


def default_name(eng, stamp=None):
    stamp = stamp or datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return "DPD_capture_%s_%s%s" % (MIO.re.sub(r"[^A-Za-z0-9_-]", "", str(eng.p.get("model") or "gmp")), stamp, FILE_EXT)


if __name__ == "__main__":                       # python dpd_capture_io.py 캡처.npz → 요약 (장비 없이)
    import sys
    for a_ in sys.argv[1:]:
        try:
            c_ = load(a_)
            print(a_, "\n ", c_.summary())
            for i_, (_p, _y, q_) in enumerate(c_.pairs):
                print("  %2d %-14s SG %6.2f dBm · Pout %s · ACLR %s / %s" % (i_, q_.get("label"), q_.get("sg", float("nan")),
                                                                         q_.get("pout"), q_.get("aclr_l"), q_.get("aclr_u")))
        except CaptureFileError as e:
            print(a_, "→ 못 읽음:", e)
