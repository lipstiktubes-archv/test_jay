# -*- coding: utf-8 -*-
"""벤치 PC 자체 확인 - pytest 없이 한 줄로:   python tests\\selfcheck.py

데모 장비 (주소 'demo') 와 임시 폴더만 쓴다. 실제 장비에 연결하지 않고, 파일은 끝나면 지운다.
표준 라이브러리 + requirements.txt 패키지 (numpy) 만 쓴다.
항목마다 [통과] / [실패] 한 줄, 맨 끝에 요약 한 줄. 모두 통과면 종료 코드 0, 하나라도 실패면 1.
화면에 장비 주소 · 시리얼 · 폴더 경로를 찍지 않는다 (결과 줄을 그대로 옮겨 적어도 됨).

항목 (docs/BENCH_CHECKLIST.md 2단계):
  1 버전 표시          창 제목 끝에 붙는 버전 글자
  2 스위치 기본값      features.py 의 기본값이 문서와 같은지 (+ 이 PC 의 features.json 이 있으면 무엇이 다른지 알림)
  3 데모 DPD 개선량    데모 PA 로 DPD 3 번 → ACLR 이 6 dB 이상 좋아짐
  4 모델 저장/불러오기 저장 → 새 엔진에 불러와 적용 → 같은 ACLR (1 dB 안)
  5 캡처 → 재생        캡처 저장 → 'replay:' 주소로 다시 DPD → 데모와 가까움
  6 Surrogate · sim    캡처로 Surrogate 학습 → 'sim:' 주소로 DPD → 데모와 가까움
  7 접두어 한 곳       'replay:' · 'sim:' 글자가 한 파일 (dpd_capture_io) 에서만 정해짐
  8 식별 명령 안전     [식별] 이 보내는 명령에 출력 · 전압 · 전류 · 보호 명령이 없음
  9 엑셀 (openpyxl)    DPD [엑셀 저장…] 에 쓰는 openpyxl 이 있고 쓰기/읽기가 됨
"""
import os
import shutil
import sys
import tempfile
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.chdir(ROOT)

BASE = dict(smw_host="demo", fsw_host="demo", n_sym=8, auto_model=False, iters=3,
            sg_dbm=3.0, sg_max_dbm=20.0, aclr_src="iq", model="gmp")
MIN_IMPROVE_DB = 6.0     # DPD 효과 기준 (데모 관측 약 12 dB)
SAME_DB = 1.0            # 저장/불러오기 · 재생 · sim 허용 차이 (tests/test_replay.py · test_surrogate.py 와 같은 근거)

# features.py 기본값 (DPD 전용 묶음). 바뀌면 docs/FEATURES.md 표와 함께 고친다
EXPECTED_SWITCHES = {
    "dpd": True, "bias": True, "bench_measure": False, "rto": False, "analyzer": False,
    "bench_records": False, "psu_trend": True, "dpd_queue": False, "claude": False,
    "discovery": True, "model_io": True, "psu_layout": True,
}

RESULTS = []
STATE = {}


def _quiet(_s):
    pass


def check(no, name):
    def deco(fn):
        def run():
            t0 = time.time()
            try:
                msg = fn()
                ok = True
            except AssertionError as e:
                ok, msg = False, str(e) or "조건 맞지 않음"
            except Exception as e:                                 # 예상 못 한 오류도 '실패' 한 줄로
                ok, msg = False, "%s: %s" % (type(e).__name__, e)
                STATE.setdefault("tb", []).append((no, traceback.format_exc()))
            dt = time.time() - t0
            RESULTS.append((no, name, ok))
            print("[%s] %d. %-18s %s  (%.0f 초)" % ("통과" if ok else "실패", no, name, msg or "", dt))
            sys.stdout.flush()
        run.no = no
        return run
    return deco


def worst(r):
    import dpd_core as C
    return C.aclr_worst(r)


def tmp(name):
    return os.path.join(STATE["dir"], name)


# ------------------------------------------------------------------ 1 버전
@check(1, "버전 표시")
def c_version():
    import build_info as B
    t = B.text()
    assert t.startswith("dpd-"), "버전 글자가 'dpd-' 로 시작하지 않음: %r" % t
    assert not t.endswith("?"), ("버전 글자 %r - 커밋을 모름 (GitHub 'Download ZIP' 로 받으면 채워짐, "
                                 "git 으로 받았으면 git 이 PATH 에 있어야 함)" % t)
    return "창 제목 끝 = '%s'" % t


# ------------------------------------------------------------------ 2 스위치
@check(2, "스위치 기본값")
def c_switches():
    import features as F
    got = {k: v[0] for k, v in F.SWITCHES.items()}
    assert got == EXPECTED_SWITCHES, "기본값이 다름: %s" % sorted(set(got.items()) ^ set(EXPECTED_SWITCHES.items()))
    info = F.load()
    if info["source"] == "default":
        note = "features.json 없음 → 기본값 그대로"
    elif info["source"] == "error":
        note = "features.json 을 못 읽음 → 기본값으로 뜸 (파일을 지우거나 고칠 것)"
    else:
        diff = sorted(k for k in got if info["flags"].get(k) != got[k])
        note = "features.json 있음 - 기본값과 다른 스위치: %s" % (", ".join(diff) if diff else "없음")
        if info["warnings"]:
            note += " / 경고 %d 개" % len(info["warnings"])
    return "켬 %d · 끔 %d. %s" % (sum(got.values()), len(got) - sum(got.values()), note)


# ------------------------------------------------------------------ 3 데모 DPD
@check(3, "데모 DPD 개선량")
def c_demo():
    import dpd_engine as E
    import dpd_capture_io as CIO
    CIO.install()
    e = E.Engine(dict(BASE), log=_quiet)
    rs = e.run(do_dpd=True)
    labels = [r["label"] for r in rs]
    assert labels[0] == "DPD OFF" and len(rs) == 4, "측정 줄이 예상과 다름: %s" % labels
    off, best = worst(rs[0]), min(worst(r) for r in rs[1:])
    STATE.update(e=e, rs=rs, off=off, best=best)
    impr = off - best
    assert impr >= MIN_IMPROVE_DB, "개선 %.1f dB < %.0f dB" % (impr, MIN_IMPROVE_DB)
    return "ACLR %.1f → %.1f dBc, 개선 %.1f dB (기준 %.0f dB 이상)" % (off, best, impr, MIN_IMPROVE_DB)


# ------------------------------------------------------------------ 4 모델 저장/불러오기
@check(4, "모델 저장/불러오기")
def c_model_io():
    import dpd_engine as E
    import dpd_model_io as MIO
    assert "e" in STATE, "3 번 (데모 DPD) 이 실패해서 건너뜀"
    path = MIO.save_engine(tmp("model"), STATE["e"])
    L = MIO.load(path)
    saved = worst(L.extra()["last"])
    e2 = E.Engine(dict(BASE), log=_quiet)
    out = MIO.run_loaded(e2, L)
    assert [r["label"] for r in out] == ["DPD OFF", "불러온 모델"], [r["label"] for r in out]
    off, got = worst(out[0]), worst(out[1])
    assert got < off - MIN_IMPROVE_DB, "불러온 모델 효과 부족: %.1f → %.1f dBc" % (off, got)
    assert abs(got - saved) <= SAME_DB, "저장 때 %.1f, 불러온 뒤 %.1f dBc (차이 > %.0f dB)" % (saved, got, SAME_DB)
    return "저장 때 %.1f · 불러와 적용 %.1f dBc (차이 %.2f dB)" % (saved, got, abs(got - saved))


def _close_to_demo(rs, what):
    off, best = worst(rs[0]), min(worst(r) for r in rs[1:])
    d_off, d_best = STATE["off"], STATE["best"]
    assert [r["label"] for r in rs] == ["DPD OFF", "DPD 1", "DPD 2", "DPD 3"], [r["label"] for r in rs]
    assert abs(off - d_off) <= 0.5, "%s DPD OFF %.1f · 데모 %.1f dBc (차이 > 0.5)" % (what, off, d_off)
    assert abs((off - best) - (d_off - d_best)) <= 2.0, "%s 개선 %.1f · 데모 %.1f dB (차이 > 2)" % (
        what, off - best, d_off - d_best)
    assert best < off - MIN_IMPROVE_DB, "%s 개선 부족" % what
    return "%s ACLR %.1f → %.1f dBc (데모 %.1f → %.1f)" % (what, off, best, d_off, d_best)


# ------------------------------------------------------------------ 5 캡처 → 재생
@check(5, "캡처 → 재생")
def c_replay():
    import dpd_engine as E
    import dpd_capture_io as CIO
    import replay_bench as R
    assert "e" in STATE, "3 번 (데모 DPD) 이 실패해서 건너뜀"
    R.install()
    cap = CIO.save_engine(tmp("cap"), STATE["e"])
    STATE["cap"] = cap
    c = CIO.load(cap)
    assert len(c.pairs) == len(STATE["rs"]), "캡처 쌍 수 %d ≠ 측정 수 %d" % (len(c.pairs), len(STATE["rs"]))
    logs = []
    p = dict(BASE, smw_host=CIO.REPLAY_PREFIX + cap, fsw_host=CIO.REPLAY_PREFIX + cap)
    e = E.Engine(p, log=logs.append)
    rs = e.run(do_dpd=True)
    assert isinstance(e.smw, R.ReplaySMW) and isinstance(e.fsw, R.ReplayFSW), "재생 장비가 아님"
    assert any("재생 모드" in s for s in logs), "로그에 '재생 모드' 없음"
    return _close_to_demo(rs, "재생")


# ------------------------------------------------------------------ 6 Surrogate · sim
@check(6, "Surrogate · sim")
def c_sim():
    import dpd_engine as E
    import dpd_capture_io as CIO
    import replay_bench as R
    import surrogate_pa as S
    assert "cap" in STATE, "5 번 (캡처) 이 실패해서 건너뜀"
    S.install()
    sur = S.train(CIO.load(STATE["cap"]), log=_quiet)
    err = sur.meta["quality"]["aclr_err_max_db"]
    assert err < SAME_DB, "Surrogate 예측 ACLR 오차 %.2f dB ≥ %.0f dB" % (err, SAME_DB)
    sp = S.save(tmp("sur"), sur)
    logs = []
    p = dict(BASE, smw_host=CIO.SIM_PREFIX + sp, fsw_host=CIO.SIM_PREFIX + sp)
    e = E.Engine(p, log=logs.append)
    rs = e.run(do_dpd=True)
    assert isinstance(e.smw.b, S.SimBench) and e.fsw.b is e.smw.b, "sim 장비가 아님"
    assert isinstance(e.smw, R.ReplaySMW), "sim 이 실장비 클래스로 열림"
    assert any("Simulation 모드" in s for s in logs), "로그에 'Simulation 모드' 없음"
    return "학습 오차 %.2f dB, %s" % (err, _close_to_demo(rs, "sim"))


# ------------------------------------------------------------------ 7 접두어
@check(7, "접두어 한 곳")
def c_prefix():
    import dpd_capture_io as CIO
    import replay_bench as R
    import surrogate_pa as S
    assert CIO.REPLAY_PREFIX == "replay:" and CIO.SIM_PREFIX == "sim:", (CIO.REPLAY_PREFIX, CIO.SIM_PREFIX)
    assert R.PREFIX is CIO.REPLAY_PREFIX, "replay_bench 가 'replay:' 를 따로 정함"
    assert R.SIM_PREFIX is CIO.SIM_PREFIX and S.PREFIX is CIO.SIM_PREFIX, "'sim:' 을 따로 정한 곳이 있음"
    return "'replay:' · 'sim:' 모두 dpd_capture_io 한 곳"


# ------------------------------------------------------------------ 8 식별 명령
@check(8, "식별 명령 안전")
def c_identify():
    import instrument_discovery as D
    bad = ("OUTP", "VOLT", "CURR", "PROT", "APPL", "SOUR", "INST", "RST")
    n_model = n_cmd = 0
    for model in D.IDENTIFY:
        ok, _t, _why = D.identify_info(model)
        if not ok:
            continue
        show, clear = D.identify_commands(model, "FOUND")
        n_model += 1
        for c in show + clear:
            n_cmd += 1
            up = c.upper().split('"')[0]
            assert not any(w in up for w in bad), "%s 식별 명령 %r 에 금지 낱말" % (model, c)
            assert D.is_identify_safe(c), "%s 식별 명령 %r 이 허용 모양이 아님" % (model, c)
    for c in ("OUTP ON", "OUTP OFF", "VOLT 5", "CURR 0.1", "VOLT:PROT 10", "APPL P6V,1,0.1", "*RST",
              'DISP:TEXT "A";:OUTP ON', "INST:SEL P25V"):
        assert not D.is_identify_safe(c), "금지 명령 %r 이 통과됨" % c
    assert n_model >= 4, "식별 켜진 모델 %d 개 (전원 4 종 예상)" % n_model
    return "모델 %d 종 명령 %d 개 모두 글자 · 삐 소리만, 금지 명령 9 개 모두 거절" % (n_model, n_cmd)


# ------------------------------------------------------------------ 9 엑셀
@check(9, "엑셀 (openpyxl)")
def c_excel():
    try:
        import openpyxl
    except ImportError:
        raise AssertionError("openpyxl 이 없음 - DPD [엑셀 저장…] 이 'openpyxl 이 없습니다' 로 멈춤. "
                             "pip install -r requirements.txt")
    p = tmp("x.xlsx")
    wb = openpyxl.Workbook()
    wb.active.append(["단계", "ACLR"])
    wb.active.append(["DPD OFF", -33.0])
    wb.save(p)
    ws = openpyxl.load_workbook(p).active
    assert ws.cell(2, 1).value == "DPD OFF" and ws.cell(2, 2).value == -33.0, "엑셀 쓰기 → 읽기 값이 다름"
    return "openpyxl %s · 한글 엑셀 쓰기/읽기 됨" % openpyxl.__version__


def main():
    try:                                    # Windows 콘솔 (cp949) 에 없는 글자가 있어도 멈추지 않게
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass
    print("PA Bench Monitor 자체 확인 (데모 장비만, 실장비 연결 없음)")
    print("파이썬 %s · %s" % (sys.version.split()[0], sys.platform))
    try:
        import numpy
        print("numpy %s" % numpy.__version__)
    except Exception as e:
        print("[실패] numpy 를 불러오지 못함: %s - pip install -r requirements.txt" % e)
        print("요약: 실패 (numpy 없음)")
        return 1
    STATE["dir"] = tempfile.mkdtemp(prefix="pabm_selfcheck_")
    t0 = time.time()
    try:
        for fn in (c_version, c_switches, c_demo, c_model_io, c_replay, c_sim, c_prefix, c_identify, c_excel):
            fn()
    finally:
        shutil.rmtree(STATE["dir"], ignore_errors=True)
    if "-v" in sys.argv:
        for no, tb in STATE.get("tb", []):
            print("--- %d 번 오류 자세히 ---\n%s" % (no, tb))
    n_ok = sum(1 for r in RESULTS if r[2])
    fails = [str(r[0]) for r in RESULTS if not r[2]]
    if fails:
        print("요약: %d 개 중 %d 개 통과, 실패 %s 번 (총 %.0f 초) - 자세히 보려면 python tests\\selfcheck.py -v"
              % (len(RESULTS), n_ok, ", ".join(fails), time.time() - t0))
        return 1
    print("요약: %d 개 모두 통과 (총 %.0f 초)" % (len(RESULTS), time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
