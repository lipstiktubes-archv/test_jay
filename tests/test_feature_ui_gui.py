# -*- coding: utf-8 -*-
"""기능 표시 스위치를 실제 창에 적용해 확인 (tkinter + 화면 필요, 없으면 건너뜀)

Site2 창 (pa_bench_monitor_site2) 을 데모 설정으로 새 프로세스에서 띄운다 (tests/gui_probe.py).
장비에는 연결하지 않는다 (시작할 때 연결하는 코드가 없고, 주소도 demo). 아무 버튼도 누르지 않는다.

- 모든 스위치 true (preset all) = 원래 프로그램 (feature_ui 를 부르지 않음) 과 위젯 · 메뉴 · 탭 상태가 같다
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


def probe(tmp_path, name, mode, features=None):
    appdata = tmp_path / name
    (appdata / "PABenchMonitor").mkdir(parents=True)
    (appdata / "PABenchMonitor" / "settings.json").write_text(json.dumps(DEMO_SETTINGS), encoding="utf-8")
    if features is not None:
        (appdata / "PABenchMonitor" / "features.json").write_text(json.dumps(features), encoding="utf-8")
    out = tmp_path / (name + ".json")
    r = subprocess.run([GUI_PY, PROBE, str(appdata), mode, str(out)], capture_output=True, text=True, timeout=240)
    assert r.returncode == 0 and out.exists(), r.stdout[-3000:] + r.stderr[-3000:]
    return json.loads(out.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    t = tmp_path_factory.mktemp("gui")
    return dict(original=probe(t, "original", "original"),
                all_on=probe(t, "all_on", "switched", {"preset": "all"}),
                default=probe(t, "default", "switched"))


def _strip(s):
    return {k: v for k, v in s.items() if k != "features_log"}


def test_all_on_equals_original(runs):
    o, a = runs["original"], runs["all_on"]
    for stage in ("start", "dpd", "psu"):
        so, sa = _strip(o[stage]), _strip(a[stage])
        diff = [k for k in so["widgets"] if so["widgets"][k] != sa["widgets"].get(k)]
        assert not diff, "%s: 위젯 상태가 다름 %s" % (stage, diff[:10])
        assert set(so["widgets"]) == set(sa["widgets"])
        for k in so:
            if k != "widgets":
                assert so[k] == sa[k], "%s.%s" % (stage, k)
    assert o["after_pulse_request"] == a["after_pulse_request"] == {"view": "pulse"}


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


def test_title_has_build_version(runs):
    for k in ("original", "all_on", "default"):
        assert "dpd-only" in runs[k]["start"]["title"]
