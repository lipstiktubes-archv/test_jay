# -*- coding: utf-8 -*-
"""기능 표시 스위치를 실제 창에 적용해 확인 (tkinter + 화면 필요, 없으면 건너뜀)

Site2 창 (pa_bench_monitor_site2) 을 데모 설정으로 새 프로세스에서 띄운다 (tests/gui_probe.py).
장비에는 연결하지 않는다 (시작할 때 연결하는 코드가 없고, 주소도 demo). 아무 버튼도 누르지 않는다.

- 모든 스위치 true (preset all) = 원래 프로그램 (feature_ui 를 부르지 않음) 과 위젯 · 메뉴 · 탭 상태가 같고
  2단계 새 버튼 [모델 저장…] [모델 불러오기…] 틀만 더 있다. model_io=false 를 더하면 완전히 같다
- model_io_run: 데모 장비로 DPD → 모델 저장 → 불러와 적용 (파일 고르기 · 묻기 창은 정해 둔 답)
- 파일 없음 = DPD 전용 기본값: 정해 둔 화면 요소만 숨는다

Linux (Xvfb) 에서 돌린 결과다. Windows 의 실제 모양 (글꼴 · 크기) 은 docs/BENCH_CHECKLIST.md 로 사람이 확인한다.
"""
import json
import os
import subprocess
import sys

import pytest

pytestmark = [pytest.mark.gui, pytest.mark.correctness]

HERE = os.path.dirname(os.path.abspath(__file__))
PROBE = os.path.join(HERE, "gui_probe.py")
DEMO_SETTINGS = {"smw_host": "demo", "fsw_host": "demo", "psu_host": "demo", "psu_e_addr": "DEMO", "psu_n_addr": "DEMO"}


def _gui_python():
    """tkinter 가 되는 파이썬: 지금 파이썬, 아니면 환경 변수 DPD_GUI_PYTHON"""
    for py in (sys.executable, os.environ.get("DPD_GUI_PYTHON")):
        if not py:
            continue
        r = subprocess.run([py, "-c", "import tkinter, numpy; r = tkinter.Tk(); r.destroy()"], capture_output=True)
        if r.returncode == 0:
            return py
    return None


GUI_PY = _gui_python() if (os.environ.get("DISPLAY") or sys.platform.startswith("win")) else None
if GUI_PY is None:
    pytest.skip("tkinter 또는 화면 (DISPLAY) 이 없음 - GUI 확인 건너뜀", allow_module_level=True)


def probe(tmp_path, name, mode, features=None, env=None):
    appdata = tmp_path / name
    (appdata / "PABenchMonitor").mkdir(parents=True)
    (appdata / "PABenchMonitor" / "settings.json").write_text(json.dumps(DEMO_SETTINGS), encoding="utf-8")
    if features is not None:
        (appdata / "PABenchMonitor" / "features.json").write_text(json.dumps(features), encoding="utf-8")
    out = tmp_path / (name + ".json")
    r = subprocess.run([GUI_PY, PROBE, str(appdata), mode, str(out)], capture_output=True, text=True, timeout=400,
                       env=dict(os.environ, **(env or {})))
    assert r.returncode == 0 and out.exists(), r.stdout[-3000:] + r.stderr[-3000:]
    return json.loads(out.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    t = tmp_path_factory.mktemp("gui")
    return dict(original=probe(t, "original", "original"),
                all_on=probe(t, "all_on", "switched", {"preset": "all"}),
                default=probe(t, "default", "switched"))


BUTTONS = ["Surrogate 비교…", "캡처 저장…", "모델 불러오기…", "모델 저장…"]   # model_io 틀 (오른쪽부터) · 재생/Simulation 표시는 그때만


def _strip(s):
    return {k: v for k, v in s.items() if k not in ("features_log", "model_io")}


def _same_as_original(o, a, new_ok=False):
    """a 가 원래 화면 o 와 같은지. new_ok = 2단계 새 버튼 틀 (이름 model_io) 안의 위젯만 더 있어도 됨"""
    for stage in ("start", "dpd", "psu"):
        so, sa = _strip(o[stage]), _strip(a[stage])
        diff = [k for k in so["widgets"] if so["widgets"][k] != sa["widgets"].get(k)]
        assert not diff, "%s: 위젯 상태가 다름 %s" % (stage, diff[:10])
        extra = set(sa["widgets"]) - set(so["widgets"])
        if new_ok:
            assert all(".model_io" in k for k in extra), "%s: 새 버튼 말고 더 생긴 위젯 %s" % (stage, sorted(extra)[:10])
        else:
            assert not extra, "%s: 더 생긴 위젯 %s" % (stage, sorted(extra)[:10])
        assert set(so["widgets"]) <= set(sa["widgets"])
        for k in so:
            if k != "widgets":
                assert so[k] == sa[k], "%s.%s" % (stage, k)
    assert o["after_pulse_request"] == a["after_pulse_request"] == {"view": "pulse"}


def test_all_on_equals_original_plus_model_buttons(runs):
    """모두 true = 원래 화면 + DPD [모델 저장…] [모델 불러오기…] 버튼 (그 틀 안 위젯만 더 있음)"""
    o, a = runs["original"], runs["all_on"]
    _same_as_original(o, a, new_ok=True)
    mi = a["dpd"]["model_io"]
    assert mi["mapped"] and mi["buttons"] == BUTTONS
    assert "계수 CSV…" in mi["row_buttons"]                        # 기록 칸 맨 윗줄 (계수 CSV… 와 같은 줄)
    assert o["dpd"]["model_io"] is None


def test_all_on_model_io_off_equals_original(tmp_path, runs):
    """model_io=false 면 새 버튼을 안 붙인다 → 모두 true 와 원래 화면이 완전히 같다"""
    a = probe(tmp_path, "all_no_mio", "switched", {"preset": "all", "model_io": False})
    _same_as_original(runs["original"], a, new_ok=False)
    assert a["dpd"]["model_io"] is None


def test_default_hides_bench_and_shows_dpd_bias(runs):
    d = runs["default"]
    s = d["start"]
    assert s["view"] == "dpd"                                         # 숨긴 Pulse 화면 대신 DPD 화면으로 시작
    assert s["view_btns"] == {"pulse": False, "mod": False, "dpd": True, "equip": True, "psu": True}
    assert s["chips"]["rto"] is False and s["chips"]["smw"] and s["chips"]["fsw"]
    assert s["chips"]["vdd"] and s["chips"]["gate"]
    assert s["btn_cur"] is False
    assert s["bias_box"] is True                                      # 바이어스 칸 (POWER 램프 · OFF 버튼) 보임
    assert "■ 바이어스 OFF" in s["bias_buttons"] and "▶ 바이어스 ON" in s["bias_buttons"]
    assert "▶▶ ON + 측정" not in s["bias_buttons"]
    assert s["mini_trend"] is False and s["psu_trend"] is False
    tabs = dict(s["equip_tabs"])
    assert tabs["RTO2044 (전류)"] == "hidden"
    assert tabs["SMW200A (신호발생기)"] == "normal" and tabs["FSW (스펙트럼 분석기)"] == "normal"
    assert tabs["파워서플라이 연결 · SCPI"] == "normal"
    menus = dict((m[0], m[1]) for m in s["menus"])
    assert "그래프" not in menus
    f = menus["파일"]
    assert not any(x.startswith(("측정 기록", "선택 행")) for x in f)
    assert "종료" in f and any(x.startswith("케이블 손실 표") for x in f) and any(x.startswith("설정 저장") for x in f)
    assert f[0] != "---" and f[-1] != "---"
    assert not any(f[i] == f[i + 1] == "---" for i in range(len(f) - 1))
    dp = d["dpd"]
    assert dp["dpd_cards"]["9"] is False
    assert all(v for k, v in dp["dpd_cards"].items() if k != "9")      # 다른 DPD 카드는 그대로
    assert dp["model_io"]["mapped"] and dp["model_io"]["buttons"] == BUTTONS   # 기본 = 보임
    assert d["psu"]["view"] == "psu"
    assert d["after_pulse_request"] == {"view": "dpd"}                 # 숨긴 화면으로 가라는 요청 → DPD
    assert not any("숨기지 못함" in x for x in s["features_log"] + dp["features_log"])


def test_trend_parent_has_only_canvas(runs):
    """숨김 안전 점검: Vdd 전류 추이는 부모 틀째 숨김 → 그 틀에 그래프 말고 다른 것 (OFF 버튼 · 경고) 이 없는지"""
    ch = runs["default"]["start"]["trend_parent_children"]
    assert [c[0] for c in ch] == ["Canvas"]


def test_queue_on_claude_off(tmp_path):
    d = probe(tmp_path, "q", "switched", {"dpd_queue": True, "claude": False})
    rows = d["dpd"]["card9_rows"]
    assert d["dpd"]["dpd_cards"]["9"] is True
    assert all(not v for r in ("10", "11", "12", "13") for v in rows[r])          # Claude 칸만 숨음
    assert all(all(rows[r]) for r in ("0", "1", "3", "4", "5", "9"))              # 큐 시작 · 안전 · 확장 모델은 보임


def test_bias_false_keeps_power_off_controls(tmp_path):
    """bias=false: 파워서플라이 탭 버튼 · Vdd/Gate 표시 · '파워서플라이 연결' 탭만 숨고 바이어스 칸 (POWER 램프 · OFF) 은 남는다.
    파워서플라이 화면으로 가는 코드 경로 (전원 이상 때 show_right('psu')) 는 막지 않는다"""
    d = probe(tmp_path, "b", "switched", {"bias": False})
    s = d["start"]
    assert s["view_btns"]["psu"] is False
    assert s["chips"]["vdd"] is False and s["chips"]["gate"] is False
    assert dict(s["equip_tabs"])["파워서플라이 연결 · SCPI"] == "hidden"
    assert s["bias_box"] is True and "■ 바이어스 OFF" in s["bias_buttons"]
    assert d["psu"]["view"] == "psu"


def test_model_io_buttons_end_to_end(tmp_path):
    """데모 장비로 DPD → [모델 저장…] → [모델 불러오기…] (파일 고르기 · 묻기 창은 정해 둔 답) → 불러온 모델로 측정.
    4 카드 실행 방식이 '파워 스윕' 이어도 한 레벨로 적용되고 칸은 되돌아온다"""
    d = probe(tmp_path, "mio", "model_io_run")
    r = d["model_io_run"]
    assert "error" not in r, r
    assert r["ok1"] and r["ok2"] and r["saved"]
    lab1 = [x["label"] for x in r["rows1"]]                           # 화면 기본값은 모델 크기 자동 (후보 줄이 먼저)
    assert lab1[0] == "DPD OFF" and lab1[-1].startswith("DPD "), lab1
    assert [x["label"] for x in r["rows2"]] == ["DPD OFF", "불러온 모델"]
    assert r["loaded_cls"] == "DPDModel" and r["same_model"]
    best1 = min(x["worst"] for x in r["rows1"][1:])
    got = r["rows2"][1]["worst"]
    assert got < r["rows2"][0]["worst"] - 6.0                          # DPD 효과 그대로
    assert abs(got - r["rows1"][-1]["worst"]) < 1.0, (got, best1)       # 저장한 (마지막) 계수와 같은 ACLR (데모 잡음 범위)
    assert r["run_mode_after"] == "sweep" and r["run_restored"]
    assert not [s for s in r["shown"] if s[0] == "showerror"], r["shown"]


def test_replay_mode_end_to_end(tmp_path):
    """데모로 DPD → [캡처 저장…] → Bench 장비 주소 replay:<캡처> → 창 제목 · 빨간 표시 '재생 모드' → DPD 새 학습이 재생 장비로 돎
    → 주소를 demo 로 되돌리면 표시가 꺼짐. 그동안 소켓 연결 시도 0 번"""
    d = probe(tmp_path, "rp", "replay_run")
    r = d["replay_run"]
    assert "error" not in r, r
    assert r["ok1"] and r["ok2"] and r["saved"]
    assert "재생 모드" in r["title_replay"] and "재생 모드" not in r["title0"] and "재생 모드" not in r["title_after"]
    assert r["mark"]["mapped"] and "gui_capture.npz" in r["mark"]["text"] and not r["mark_after"]
    assert all(s.startswith("REPLAY") for s in r["idn"]) and len(r["idn"]) == 2
    lab2 = [x["label"] for x in r["rows2"]]
    assert lab2 == ["DPD OFF", "DPD 1", "DPD 2"], lab2
    off1, off2 = r["rows1"][0]["worst"], r["rows2"][0]["worst"]
    assert abs(off2 - off1) < 0.5                                     # 재생 OFF ≈ 데모 OFF (test_replay.py 와 같은 범위)
    assert min(x["worst"] for x in r["rows2"][1:]) < off2 - 6.0
    assert r["sock_calls"] == []
    assert not [s for s in r["shown"] if s[0] == "showerror"], r["shown"]


def test_surrogate_compare_and_simulation_end_to_end(tmp_path):
    """4단계: 데모로 DPD → [캡처 저장…] → [Surrogate 비교…] 창 (캡처 열기 · 학습 · 표 · 그래프 · 저장 · 화면 찍기)
    → Bench 주소 sim:<Surrogate> → 보라 띠 · 창 제목 'Simulation 모드' → DPD 가 Surrogate 장비로 돎
    → replay: 로 바꾸면 빨간 재생 표시 → demo 로 되돌리면 꺼짐. 그동안 소켓 연결 시도 0 번"""
    shot = tmp_path / "shot.png"
    d = probe(tmp_path, "sim", "sim_run", env={"SUR_SHOT": str(shot)})
    r = d["sim_run"]
    assert "error" not in r, r
    assert r["ok1"] and r["ok2"] and r["saved"] and r["again"]
    assert "Surrogate" in r["win_title"]
    # 비교 표: 쌍 3 개 (OFF · DPD 1 · DPD 2) × 7 줄, 열 = 구분 · 쌍 · 항목 · 실측 · 예측 · 차이
    assert len(r["table"]) == 3 * 7 and all(len(x) == 6 for x in r["table"])
    kinds = sorted(set(x[0] for x in r["table"]))
    assert kinds == ["DPD 전", "DPD 후"]
    aclr = [x for x in r["table"] if x[2].startswith("ACLR")]
    assert len(aclr) == 6
    for x in aclr:                                                    # 데모: 예측 − 실측 이 1 dB 안 (test_surrogate 근거)
        assert abs(float(x[5].replace("▲ ", ""))) < 1.0, x
        assert abs(float(x[4]) - float(x[3]) - float(x[5].replace("▲ ", ""))) < 0.02
    assert all("big" not in t for t in r["tags"])                      # 데모는 빨간 줄 없음
    assert r["big"].startswith("차이가 허용 안")
    assert r["plots"] == [4, 4, 4]                                     # OFF · DPD 후 × 실측 · 예측
    # Simulation 표시
    assert "Simulation 모드" in r["title_sim"] and "재생 모드" not in r["title_sim"]
    assert "Simulation" not in r["title0"] and "Simulation" not in r["title_after"]
    assert r["mark"]["mapped"] and "gui_surrogate.npz" in r["mark"]["text"] and "Simulation" in r["mark"]["text"]
    assert r["mark"]["bg"].lower() == "#6a1b9a"                         # 재생 (빨강 #c62828) 과 다른 색
    assert r["mark_replay"]["bg"].lower() == "#c62828"
    assert "재생 모드" in r["mark_replay"]["title"] and "Simulation" not in r["mark_replay"]["title"]
    assert not r["mark_after"]
    assert all(s.startswith("SIM") for s in r["idn"]) and len(r["idn"]) == 2
    assert [x["label"] for x in r["rows2"]] == ["DPD OFF", "DPD 1", "DPD 2"]
    off1, off2 = r["rows1"][0]["worst"], r["rows2"][0]["worst"]
    assert abs(off2 - off1) < 0.5
    assert min(x["worst"] for x in r["rows2"][1:]) < off2 - 6.0
    assert r["sock_calls"] == []
    assert not [s for s in r["shown"] if s[0] == "showerror"], r["shown"]
    if r["shot"] and not str(r["shot"]).startswith("실패"):            # 화면 찍기 (X 서버가 32 비트일 때)
        assert shot.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" and shot.stat().st_size > 10000


def test_title_has_build_version(runs):
    for k in ("original", "all_on", "default"):
        assert "dpd-only" in runs[k]["start"]["title"]
