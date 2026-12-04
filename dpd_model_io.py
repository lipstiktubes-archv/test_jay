# -*- coding: utf-8 -*-
"""DPD 모델 저장 · 불러오기 (dpd-only 2단계) - tkinter 없음 · 장비 없이 읽을 수 있음

학습한 DPD 모델 (Engine.make_model 이 만드는 11 종: gmp · kgmp · bgmp · hgmp · hdvr · sgmp · omp · dvr · nn · pnn · tnn)
을 파일 하나 (.npz) 로 저장하고, 나중에 새 모델 객체로 불러와 같은 입력에 같은 출력을 낸다.

파일 형식 (FORMAT_NAME, FORMAT_VERSION) - numpy 만 있으면 읽힌다 (np.load(path, allow_pickle=False)):
  meta    : JSON 글자 (0 차원 유니코드 배열). 형식 이름 · 버전 · 모델 종류 · 구조 · 학습 방법 · 신호 정보 · 프로그램 버전
  a0, a1… : 모델 안의 numpy 배열 (계수 w · 신경망 가중치 등). meta 의 "state" 가 이름으로 가리킨다
  sig_x   : 저장 때 원래 신호 x (complex64) - 불러올 때 지금 신호와 같은지 확인 (ILC 저장 ilc_save_arrays 와 같은 방식)
pickle 은 쓰지 않는다 (파일을 열어도 코드가 실행되지 않음). 만들 수 있는 모델 클래스는 MODEL_CLASSES 목록뿐이다.

장비 주소 · 시리얼 · 전체 파일 경로는 넣지 않는다 (파라미터는 PARAM_SKIP 규칙으로 거르고, 신호 파일은 이름만).
"""
import datetime
import hashlib
import json
import math
import os
import re

import numpy as np

import dpd_core as C

FORMAT_NAME = "pa-dpd-model"
FORMAT_VERSION = 1                  # 형식이 바뀌면 올린다. 더 높은 버전 파일은 이 프로그램이 거절한다
FILE_EXT = ".npz"

# 저장 · 불러오기를 허락한 모델 클래스 (이름 → 만드는 곳). 이 밖의 객체는 저장도 불러오기도 안 함
MODEL_CLASSES = ("DPDModel", "LinGMPModel", "TrapGMPModel", "KneeGMPModel", "BandGMPModel", "HybridGMPModel",
                 "HybridDVRModel", "SegGMPModel", "SparseGMPModel", "DVRModel", "NNModel", "TorchNNModel")

# 객체 속성 중 저장하지 않는 것: 계산 캐시 (불러온 뒤 None 으로 둠 → 처음 쓸 때 다시 계산) · 매번 다시 만드는 값
ATTR_RESET = ("_cache",)            # None 으로 되돌림
ATTR_DROP = ("_rot",)               # 빼기 (apply 가 다시 만듦)
# 함수 (fw · log 등 학습 때 쓰는 콜백) 는 저장할 수 없어서 None 으로 둔다 → 적용 (apply) 에는 안 쓰임

# 파라미터 (Engine.p) 중 파일에 넣지 않는 키: '_' 로 나눈 낱말 중 하나라도 이 목록에 있으면 뺌
# (장비 주소 · 경로 · 개인 정보 · 다른 프로그램 연동). 예: smw_host · wv_path · torch_dir · claude_… · ext_file
PARAM_SKIP = ("host", "addr", "address", "ip", "serial", "sn", "visa", "resource", "gpib", "port", "path", "dir",
              "folder", "file", "claude", "key", "token", "user", "mail", "email", "idn")
_ADDR_RE = re.compile(r"(::|tcpip|gpib|usb\d|asrl|\binstr\b|\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}|[\\/])", re.I)

# 신호가 같은지 볼 때 쓰는 설정 키 (pa_dpd_tester.App.SIG_KEYS 와 같은 뜻 · wv_path 는 이름만)
SIG_PARAM_KEYS = ("sig_src", "os", "n_sym", "mod", "cfr_on", "papr_db", "file_max_msps", "file_up", "bw_mode")
SIG_SAME_DB = -40.0                 # 저장 신호와 지금 신호의 차이 (NMSE) 가 이보다 작으면 같은 신호 (ILC 와 같은 기준)


class ModelFileError(Exception):
    """깨진 파일 · 모델 파일 아님 · 다른 형식 버전 · 모르는 모델 클래스"""


class ModelSaveError(Exception):
    """저장할 수 없는 모델 (확장 모델 · 학습 안 됨 · 저장 못 하는 값)"""


class SignalMismatch(Exception):
    """불러온 모델의 신호와 지금 신호가 다름 (적용을 막을 때)"""


# ------------------------------------------------------------------ 모델 클래스 찾기
def _model_class(name):
    if name not in MODEL_CLASSES:
        raise ModelFileError("모르는 모델 클래스 '%s' (허락한 것: %s)" % (name, ", ".join(MODEL_CLASSES)))
    if name == "TorchNNModel":
        import dpd_torch
        if getattr(dpd_torch, "_torch", None) is None:
            raise ModelFileError("torch 신경망 모델 파일인데 이 PC 에서 torch 를 못 읽음 - [설정 ▾] - [torch 폴더 지정…] 뒤 다시")
        return dpd_torch.TorchNNModel
    return getattr(C, name)


def _is_model(v):
    return type(v).__name__ in MODEL_CLASSES and type(v).__module__ in ("dpd_core", "dpd_torch")


def _is_tensor(v):
    return type(v).__module__.startswith("torch") and hasattr(v, "detach") and hasattr(v, "numpy")


# ------------------------------------------------------------------ 객체 ↔ JSON + 배열
class _Enc:
    def __init__(self):
        self.arrays = {}

    def arr(self, a):
        k = "a%d" % len(self.arrays)
        self.arrays[k] = a
        return k

    def enc(self, v, where):
        if v is None or isinstance(v, (bool, str)):
            return v
        if isinstance(v, np.bool_):
            return bool(v)
        if isinstance(v, (int, np.integer)):
            return int(v)
        if isinstance(v, (float, np.floating)):
            return float(v)
        if isinstance(v, (complex, np.complexfloating)):
            return {"__c__": [float(v.real), float(v.imag)]}
        if isinstance(v, np.ndarray):
            if v.dtype == object:
                raise ModelSaveError("%s: object 배열은 저장 못 함" % where)
            return {"__nd__": self.arr(v)}
        if _is_tensor(v):
            return {"__torch__": self.arr(v.detach().cpu().numpy())}
        if isinstance(v, tuple):
            return {"__t__": [self.enc(x, "%s[%d]" % (where, i)) for i, x in enumerate(v)]}
        if isinstance(v, list):
            return [self.enc(x, "%s[%d]" % (where, i)) for i, x in enumerate(v)]
        if isinstance(v, dict):
            return {"__d__": [[self.enc(k, where + ".key"), self.enc(x, "%s[%r]" % (where, k))] for k, x in v.items()]}
        if _is_model(v):
            return self.obj(v, where)
        if callable(v):
            return {"__none__": "함수"}
        raise ModelSaveError("%s: 저장 못 하는 값 (%s)" % (where, type(v).__name__))

    def obj(self, m, where="model"):
        attrs = {}
        for k, v in vars(m).items():
            if k in ATTR_DROP:
                continue
            if k in ATTR_RESET:
                attrs[k] = None
                continue
            attrs[k] = self.enc(v, "%s.%s" % (where, k))
        if isinstance(m, C.DPDModel) and getattr(type(m), "_os_capable", False):
            # 고배속 계산 배수: 원래는 전역 C.OS_FACTOR 를 따름 → 저장 때 실제 쓰인 값으로 고정 (불러온 뒤 전역과 상관없이 같은 출력)
            attrs["os"] = int(getattr(m, "os", 0) or C.OS_FACTOR or 1)
        return {"__obj__": type(m).__name__, "attrs": attrs}


def _dec(v, arrays):
    if isinstance(v, list):
        return [_dec(x, arrays) for x in v]
    if not isinstance(v, dict):
        return v
    if "__c__" in v:
        return complex(v["__c__"][0], v["__c__"][1])
    if "__nd__" in v:
        k = v["__nd__"]
        if k not in arrays:
            raise ModelFileError("배열 '%s' 가 파일에 없음 (파일이 깨짐)" % k)
        return np.array(arrays[k])
    if "__torch__" in v:
        import dpd_torch
        if getattr(dpd_torch, "_torch", None) is None:
            raise ModelFileError("torch 가중치인데 torch 를 못 읽음")
        return dpd_torch._torch.from_numpy(np.array(arrays[v["__torch__"]]))
    if "__t__" in v:
        return tuple(_dec(x, arrays) for x in v["__t__"])
    if "__d__" in v:
        out = {}
        for kv in v["__d__"]:
            k = _dec(kv[0], arrays)
            out[k] = _dec(kv[1], arrays)
        return out
    if "__none__" in v:
        return None
    if "__obj__" in v:
        cls = _model_class(v["__obj__"])
        m = cls.__new__(cls)                     # __init__ 을 안 부름 (torch 검사 · 기본값 대신 저장한 값 그대로)
        for k, x in (v.get("attrs") or {}).items():
            setattr(m, k, _dec(x, arrays))
        return m
    raise ModelFileError("알 수 없는 값 %r (파일이 깨졌거나 다른 프로그램 파일)" % (list(v)[:3],))


# ------------------------------------------------------------------ 메타 만들기
def _param_ok(k, v):
    if any(t in PARAM_SKIP for t in re.split(r"[_\W]+", k.lower())):
        return False
    if isinstance(v, str) and _ADDR_RE.search(v):
        return False
    return v is None or isinstance(v, (bool, int, float, str))


def clean_params(p):
    """Engine.p → 파일에 넣을 값만 (장비 주소 · 경로 · 연동 키 빼고, 글자 · 숫자 · 참거짓만)"""
    out = {}
    for k, v in (p or {}).items():
        if isinstance(v, (np.integer, np.floating, np.bool_)):
            v = v.item()
        if isinstance(v, float) and not math.isfinite(v):
            v = None
        if _param_ok(str(k), v):
            out[str(k)] = v
    return out


def signal_info(sig, p=None):
    """신호 정보 (장비 없이 비교 · 표시용). sig = Engine.sig (x · fs). 파일 신호는 이름만"""
    p = p or {}
    x = np.asarray(sig.x)
    x64 = x.astype(np.complex64)
    d = dict(fs=float(sig.fs), n=int(len(x)), rms=float(C.rms(x)), papr_db=float(C.papr(x)),
             sha256_c64=hashlib.sha256(x64.tobytes()).hexdigest())
    for k in SIG_PARAM_KEYS:
        if k in p and (p[k] is None or isinstance(p[k], (bool, int, float, str))):
            d[k] = p[k]
    if p.get("sig_src") == "file" and p.get("wv_path"):
        d["wv_name"] = os.path.basename(str(p["wv_path"]).replace("\\", "/"))
    for k in ("ch_bw_mhz", "adj_mhz"):
        if k in p:
            d[k] = p[k]
    try:
        cars = C.find_carriers(x, sig.fs)
        d["carriers_mhz"] = [[round(fc / 1e6, 3), round(w / 1e6, 3)] for fc, w in cars]
        if cars:
            d["bw_mhz"] = round(max(abs(fc) + w / 2 for fc, w in cars) * 2 / 1e6, 3)
    except Exception:
        pass
    for k in ("fs_file", "up", "drop_db"):
        v = getattr(sig, k, None)
        if isinstance(v, (int, float, np.integer, np.floating)) and v == v:
            d[k] = float(v)
    return d


def _program():
    try:
        import build_info
        return build_info.text()
    except Exception as e:
        return "? (%s)" % type(e).__name__


def _result_summary(r):
    """마지막 결과 줄에서 숫자 · 글자만 (벤치에서 같은 ACLR 이 나오는지 비교용)"""
    if not isinstance(r, dict):
        return None
    out = {}
    for k, v in r.items():
        if isinstance(v, (np.integer, np.floating, np.bool_)):
            v = v.item()
        if isinstance(v, float) and not math.isfinite(v):
            continue
        if isinstance(v, (bool, int, float)) or (isinstance(v, str) and len(v) < 120 and _param_ok(k, v)):
            out[str(k)] = v
    return out


# ------------------------------------------------------------------ 저장
def save(path, model, sig=None, p=None, model_key=None, G=None, extra=None, store_signal=True):
    """모델 → .npz. path 끝에 .npz 가 없으면 붙인다 → 실제 경로
    sig = 학습 신호 (x · fs, 없으면 신호 확인 없이 저장) · p = Engine.p (거른 값만 들어감)"""
    if model is None or getattr(model, "w", None) is None:
        raise ModelSaveError("학습한 모델이 없음 (DPD 를 먼저 실행)")
    if not _is_model(model):
        raise ModelSaveError("저장할 수 없는 모델 종류 '%s' (확장 모델은 저장 안 됨)" % type(model).__name__)
    p = p or {}
    enc = _Enc()
    state = enc.obj(model)
    key = model_key or p.get("model") or "gmp"
    try:
        import dpd_engine as E
        label = E.method_label(p) if p else ""
    except Exception:
        label = ""
    meta = dict(
        format=FORMAT_NAME, format_version=FORMAT_VERSION,
        created=datetime.datetime.now().isoformat(timespec="seconds"),
        program=_program(),
        model=dict(key=key, cls=type(model).__name__, label=label,
                   n_coef=_safe(lambda: int(model.n_coef())),
                   K=_jsonable(getattr(model, "K", None)), M=_jsonable(getattr(model, "M", None)),
                   L=_jsonable(getattr(model, "L", None)),
                   fallback=bool(getattr(model, "fallback", False))),
        train=dict(method=p.get("method"), mu=p.get("mu"), iters=p.get("iters"), lam=p.get("lam"), n_fit=p.get("n_fit"),
                   odd_only=p.get("odd_only"), g_ref=p.get("g_ref")),
        apply=dict(peak_lim_db=p.get("peak_lim_db"), os_factor=int(C.OS_FACTOR or 1),
                   G=None if G is None else [float(np.real(G)), float(np.imag(G))]),
        params=clean_params(p),
        signal=signal_info(sig, p) if sig is not None else None,
        state=state,
    )
    if extra:
        meta["extra"] = enc.enc(extra, "extra")
    arrays = dict(enc.arrays)
    if sig is not None and store_signal:
        arrays["sig_x"] = np.asarray(sig.x).astype(np.complex64)
    if not str(path).lower().endswith(FILE_EXT):
        path = str(path) + FILE_EXT
    np.savez_compressed(path, meta=np.array(json.dumps(meta, ensure_ascii=False)), **arrays)
    return path


def _safe(fn):
    try:
        return fn()
    except Exception:
        return None


def _jsonable(v):
    if isinstance(v, (np.integer, np.floating)):
        return v.item()
    return v if (v is None or isinstance(v, (bool, int, float, str))) else str(v)


def save_engine(path, eng, extra=None, store_signal=True):
    """Engine 의 지금 모델 (마지막 DPD 계수) 을 저장. 마지막 결과 요약 · SG 레벨 · 최고값 제한도 meta 에"""
    m = getattr(eng, "model", None)
    if m is None or getattr(m, "w", None) is None:
        raise ModelSaveError("학습한 모델이 없음 (DPD 를 먼저 실행)")
    st = getattr(eng, "_resume", None) or {}
    ex = dict(extra or {})
    ex.setdefault("sg_dbm", _jsonable(getattr(eng, "last_sg", None)))
    if st.get("kind") == "dpd":
        ex.setdefault("last", _result_summary(st.get("last")))
    lp = getattr(eng, "last_pd", None)
    if lp is not None and eng.sig is not None and len(lp) == len(eng.sig.x):
        # 저장하는 계수로 만든 신호가 마지막으로 보낸 신호와 같은지 (비교 · 이어서 실행 등으로 다르면 참고로 남김)
        try:
            pd, _n = eng.limit_pd(m.apply(eng.sig.x, m.w))
            ex.setdefault("pd_vs_last_db", float(10 * np.log10(np.mean(np.abs(pd - lp) ** 2) / np.mean(np.abs(lp) ** 2) + 1e-30)))
        except Exception:
            pass
    ex.setdefault("soft_limit", bool(getattr(eng, "_soft", False)))
    return save(path, m, eng.sig, eng.p, model_key=eng.p.get("model"), G=getattr(eng, "G", None), extra=ex,
                store_signal=store_signal)


# ------------------------------------------------------------------ 불러오기
class Loaded:
    """불러온 모델. model = 새 모델 객체 (w 포함) · meta = 파일 메타 · x_ref = 저장 때 신호 (없으면 None)"""

    def __init__(self, model, meta, x_ref, path):
        self.model, self.meta, self.x_ref, self.path = model, meta, x_ref, path

    @property
    def key(self):
        return (self.meta.get("model") or {}).get("key")

    def extra(self):
        e = self.meta.get("extra")
        return _dec(e, {}) if e is not None else {}

    def summary(self):
        m, s = self.meta.get("model") or {}, self.meta.get("signal") or {}
        ex = self.extra()
        t = "%s (%s) · 계수 %s · %s · 만든 때 %s · 프로그램 %s" % (
            m.get("label") or m.get("key"), m.get("cls"), m.get("n_coef"),
            ("신호 %.2f MSps %d 샘플" % (s["fs"] / 1e6, s["n"])) if s else "신호 정보 없음",
            self.meta.get("created", "?"), self.meta.get("program", "?"))
        last = ex.get("last") or {}
        if last.get("aclr_l") is not None and last.get("aclr_u") is not None:
            t += " · 저장 때 ACLR %.2f / %.2f dBc" % (last["aclr_l"], last["aclr_u"])
        if ex.get("sg_dbm") is not None:
            t += " · SG %.2f dBm" % ex["sg_dbm"]
        if m.get("fallback"):
            t += " · (torch 없어 numpy 신경망으로 대신 학습한 모델)"
        return t


def read_meta(path):
    """메타만 읽기 (모델 객체는 안 만듦). 깨진 파일 · 형식 다름 → ModelFileError"""
    meta, _arrays = _open(path, want_arrays=False)
    return meta


def _open(path, want_arrays=True):
    try:
        z = np.load(path, allow_pickle=False)
    except FileNotFoundError:
        raise ModelFileError("파일이 없음: %s" % os.path.basename(str(path)))
    except Exception as e:
        raise ModelFileError("모델 파일을 못 읽음 (깨졌거나 .npz 가 아님): %s: %s" % (type(e).__name__, e))
    try:
        with z:
            if not hasattr(z, "files") or "meta" not in z.files:
                raise ModelFileError("DPD 모델 파일이 아님 (meta 없음)")
            try:
                meta = json.loads(str(z["meta"]))
            except Exception as e:
                raise ModelFileError("메타 (JSON) 가 깨짐: %s" % e)
            if not isinstance(meta, dict) or meta.get("format") != FORMAT_NAME:
                raise ModelFileError("DPD 모델 파일이 아님 (format=%r)" % (meta.get("format") if isinstance(meta, dict) else None))
            ver = meta.get("format_version")
            if not isinstance(ver, int) or ver < 1:
                raise ModelFileError("형식 버전이 이상함: %r" % (ver,))
            if ver > FORMAT_VERSION:
                raise ModelFileError("더 새 프로그램이 만든 파일 (형식 버전 %d) - 이 프로그램은 %d 까지 읽음. 프로그램을 새 판으로"
                                     % (ver, FORMAT_VERSION))
            arrays = {}
            if want_arrays:
                for k in z.files:
                    if k != "meta":
                        arrays[k] = z[k]
            return meta, arrays
    except ModelFileError:
        raise
    except Exception as e:                        # zip 안 내용 깨짐 (CRC · 잘린 파일 등)
        raise ModelFileError("모델 파일 안 내용이 깨짐: %s: %s" % (type(e).__name__, e))


def load(path):
    """파일 → Loaded. 깨진 파일 · 다른 형식 버전 · 모르는 모델 → ModelFileError (신호 확인은 check_signal)"""
    meta, arrays = _open(path)
    st = meta.get("state")
    if not isinstance(st, dict) or "__obj__" not in st:
        raise ModelFileError("모델 내용 (state) 이 없음")
    try:
        model = _dec(st, arrays)
    except ModelFileError:
        raise
    except Exception as e:
        raise ModelFileError("모델을 만들지 못함 (파일이 깨짐): %s: %s" % (type(e).__name__, e))
    if getattr(model, "w", None) is None:
        raise ModelFileError("모델 계수 (w) 가 없음")
    if (meta.get("model") or {}).get("fallback"):
        model.fallback = True
    x_ref = arrays.get("sig_x")
    return Loaded(model, meta, None if x_ref is None else x_ref.astype(complex), path)


# ------------------------------------------------------------------ 신호 확인
def check_signal(loaded, sig=None, p=None):
    """불러온 모델의 신호와 지금 신호 비교 → 다른 점 목록 (빈 목록 = 같음)
    sig = 지금 Engine.sig (있으면 샘플까지 비교 · ILC 와 같은 기준) · p = 지금 설정 (있으면 신호 설정 칸 비교)"""
    meta = loaded.meta if isinstance(loaded, Loaded) else loaded
    x_ref = loaded.x_ref if isinstance(loaded, Loaded) else None
    s = meta.get("signal") or {}
    out = []
    if not s:
        return ["파일에 신호 정보가 없음 (같은 신호인지 확인 못 함)"]
    if p:
        for k in SIG_PARAM_KEYS:
            if k in s and k in p and p[k] != s[k] and not _num_eq(p[k], s[k]):
                out.append("신호 설정 '%s': 파일 %r · 지금 %r" % (k, s[k], p[k]))
        if s.get("wv_name") and p.get("sig_src") == "file":
            now = os.path.basename(str(p.get("wv_path") or "").replace("\\", "/"))
            if now != s["wv_name"]:
                out.append("신호 파일: 파일 %s · 지금 %s" % (s["wv_name"], now or "?"))
    if sig is not None:
        x0 = np.asarray(sig.x)
        if len(x0) != s.get("n") or abs(float(sig.fs) - float(s.get("fs") or 0)) >= 1.0:
            out.append("샘플 수 · 샘플레이트: 파일 %s 샘플 %.2f MSps · 지금 %d 샘플 %.2f MSps"
                       % (s.get("n"), float(s.get("fs") or 0) / 1e6, len(x0), float(sig.fs) / 1e6))
        else:
            if x_ref is not None and len(x_ref) == len(x0):
                d = 10 * np.log10(np.mean(np.abs(x0 - x_ref) ** 2) / np.mean(np.abs(x0) ** 2) + 1e-30)
                if d >= SIG_SAME_DB:
                    out.append("신호 내용이 다름 (차이 %.1f dB, 같은 신호면 %.0f dB 아래)" % (d, SIG_SAME_DB))
            elif s.get("sha256_c64"):
                h = hashlib.sha256(x0.astype(np.complex64).tobytes()).hexdigest()
                if h != s["sha256_c64"]:
                    out.append("신호 내용이 다름 (지문 다름 · 저장 신호가 파일에 없어 차이 크기는 모름)")
    return out


def _num_eq(a, b):
    try:
        return abs(float(a) - float(b)) < 1e-9
    except (TypeError, ValueError):
        return False


# ------------------------------------------------------------------ Engine 에 적용 (장비 측정)
MODEL_PARAM_KEYS = ("model", "method", "K", "M", "L", "odd_only", "lam", "nn_hidden", "nn_epochs", "nn_lead", "dvr_seg",
                    "knee_pct", "knee_n", "knee_crit", "long_mem", "long_ns", "omp_n")


def run_loaded(eng, loaded, allow_other_signal=False, use_saved_sg=True):
    """불러온 모델을 지금 신호에 그대로 적용해 측정: DPD OFF (기준 이득) → 불러온 모델 → 결과 목록
    - 신호가 다르면 SignalMismatch (allow_other_signal=True 면 로그만 남기고 진행)
    - SG 레벨 · 최고값 제한은 저장 때 값으로 (use_saved_sg) - 측정 뒤 원래 칸 값으로 되돌림
    - 끝나면 eng.model = 불러온 모델 · last_pd · _resume (이어서 n 번 · 최종 신호 내보내기가 그대로 됨)"""
    eng.stop = False
    eng.results = []
    eng.connect()
    if eng.sig is None:
        eng.make_signal()
    p = eng.p
    diff = check_signal(loaded, eng.sig, p)
    if diff:
        msg = "불러온 모델의 신호와 지금 신호가 다름: " + " / ".join(diff)
        if not allow_other_signal:
            raise SignalMismatch(msg + " → 1 카드 신호를 저장 때와 같게")
        eng.log("  ⚠ " + msg + " (그대로 적용)")
    loaded.cond_diff = []
    try:                                              # 3단계 '조건 다름' 경고 (막지 않음): 지금 설정 · 재생 캡처 조건과 비교
        import dpd_capture_io as CIO
        loaded.cond_diff = CIO.model_vs_conditions(loaded, p, "지금")
        cap = getattr(getattr(eng.fsw, "b", None), "cap", None)
        if cap is not None and hasattr(cap, "cond"):
            loaded.cond_diff += ["(재생 캡처) " + d for d in CIO.model_vs_conditions(loaded, cap.cond, "캡처")]
        for d in loaded.cond_diff:
            eng.log("  ⚠ 조건 다름: %s" % d)
    except Exception as e:
        eng.log("  (조건 비교 못 함: %s)" % e)
    ex = loaded.extra()
    ap = loaded.meta.get("apply") or {}
    base = {k: p.get(k) for k in ("sg_dbm", "peak_lim_db")}
    soft0 = getattr(eng, "_soft", False)
    eng.log("▶ 불러온 모델 적용: %s" % loaded.summary())
    try:
        if use_saved_sg and ex.get("sg_dbm") is not None:
            p["sg_dbm"] = float(ex["sg_dbm"])
        if ap.get("peak_lim_db") is not None:
            p["peak_lim_db"] = float(ap["peak_lim_db"])
        eng._soft = bool(ex.get("soft_limit", False))
        eng._nfit_apply()
        eng.model = loaded.model
        # 모델 설정 칸을 저장 때 값으로 (다음 [DPD 실행] 때 화면 칸과 다르면 화면 칸 값으로 새 모델을 만들게)
        for k in MODEL_PARAM_KEYS:
            if k in (loaded.meta.get("params") or {}):
                p[k] = loaded.meta["params"][k]
        x = eng.sig.x
        eng.G = None
        stp = "SG %.2f dBm · 불러온 모델" % p["sg_dbm"]
        eng.eta_reset(2)
        eng.eta_level(2)
        y0, r0 = eng.measure(x, "DPD OFF", 0, step=stp)
        pd, n_clip = eng.dpd_signal(loaded.model.w)
        if n_clip:
            eng.log("  최고값 제한 (+%.1f dB) 에 걸린 샘플 %d 개" % (p["peak_lim_db"], n_clip))
        y1, r1 = eng.measure(pd, "불러온 모델", 1, step=stp, kind="dpd")
        eng.last_pd, eng.last_sg = pd, p["sg_dbm"]
        eng._resume = dict(kind="dpd", sg=p["sg_dbm"], w=loaded.model.w, pd=pd, last=r1, y_al=y1)
        last = ex.get("last") or {}
        if last.get("aclr_l") is not None and r1.get("aclr_l") is not None:
            eng.log("  저장 때 ACLR %.2f / %.2f → 지금 %.2f / %.2f dBc" % (last["aclr_l"], last["aclr_u"], r1["aclr_l"], r1["aclr_u"]))
    finally:
        p["sg_dbm"] = base["sg_dbm"]
        if base["peak_lim_db"] is not None:
            p["peak_lim_db"] = base["peak_lim_db"]
        eng._soft = soft0
    return eng.results


def default_name(eng, stamp=None):
    """저장 파일 이름 제안: DPD_model_<모델>_<시각>.npz (장비 · 사람 정보 없음)"""
    stamp = stamp or datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    key = str((getattr(eng, "p", None) or {}).get("model") or "gmp")
    return "DPD_model_%s_%s%s" % (re.sub(r"[^A-Za-z0-9_-]", "", key), stamp, FILE_EXT)


if __name__ == "__main__":                       # python dpd_model_io.py 파일.npz → 메타 요약 (장비 없이)
    import sys
    for a in sys.argv[1:]:
        try:
            L_ = load(a)
            print(a, "\n ", L_.summary())
            print("  신호:", json.dumps(L_.meta.get("signal"), ensure_ascii=False))
        except ModelFileError as e:
            print(a, "→ 못 읽음:", e)
