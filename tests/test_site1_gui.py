# -*- coding: utf-8 -*-
"""Site1 진입점 (pa_bench_monitor_site1) 을 실제 창으로 확인 (tkinter + 화면 필요, 없으면 건너뜀)

새 프로세스에서 tests/gui_probe_site1.py 를 데모 설정으로 띄운다. 실제 장비에는 연결하지 않는다
(주소 demo / DEMO, 장비 검색은 가짜 장비).

- 모두 켬 (preset all) = 원래 Site1 (python pa_bench_monitor.py) 화면 + 새 화면 요소 (장비 검색 탭 · 안전 설정 칸) 만 더해짐
- 파일 없음 = DPD 전용 기본값: Site2 와 같은 요소가 숨고 Site1 외부 전원 · 바이어스 칸은 남음
- 장비 검색: *IDN? 만 · 감시 중 장비 건너뜀 · 식별 = 글자 · 삐 · 지움만 · 적용은 확인 뒤
- 안전 설정: 장비에 쓰기 명령 없음 · 바이어스 켜짐이면 장비 값 안 읽음
"""
import json
import os
import subprocess

import pytest

from test_feature_ui_gui import GUI_PY  # tkinter · 화면 확인 (없으면 그 모듈이 건너뜀)

pytestmark = [pytest.mark.gui, pytest.mark.correctness]

HERE = os.path.dirname(os.path.abspath(__file__))
PROBE = os.path.join(HERE, "gui_probe_site1.py")
DEMO_SETTINGS = {"smw_host": "demo", "fsw_host": "demo", "psu_host": "demo", "psu_e_addr": "DEMO", "psu_n_addr": "DEMO"}
NEW = ("disc_tab", "discovery_host", "safety_", ".model_io")


def probe(tmp_path, name, mode, features=None, env=None):
    appdata = tmp_path / name
    (appdata / "PABenchMonitor").mkdir(parents=True)
    (appdata / "PABenchMonitor" / "settings.json").write_text(json.dumps(DEMO_SETTINGS), encoding="utf-8")
    if features is not None:
        (appdata / "PABenchMonitor" / "features.json").write_text(json.dumps(features), encoding="utf-8")
    out = tmp_path / (name + ".json")
    r = subprocess.run([GUI_PY, PROBE, str(appdata), mode, str(out)], capture_output=True, text=True, timeout=240,
                       env=dict(os.environ, **(env or {})))
    assert r.returncode == 0 and out.exists(), r.stdout[-3000:] + r.stderr[-3000:]
    return json.loads(out.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    t = tmp_path_factory.mktemp("gui1")
    return dict(original=probe(t, "original", "original"),
                all_on=probe(t, "all_on", "switched", {"preset": "all", "psu_layout": False}),   # 새 배치만 끔 = 원래 배치
                default=probe(t, "default", "switched"))


def test_site1_path_has_no_site2(runs):
    for k in ("original", "all_on", "default"):
        assert runs[k]["site2_installed"] is False and runs[k]["site2_loaded"] is False
        assert runs[k]["has_ext_psu"] is True                       # Site1 외부 전원 (ext_psu) 이 붙음


def test_all_on_equals_original_plus_new(runs):
    _same_as_original(runs["original"], runs["all_on"])


def _same_as_original(o, a):
    for stage in ("start", "dpd", "psu"):
        wo, wa = o[stage]["widgets"], a[stage]["widgets"]
        assert set(wo) <= set(wa), "%s: 원래 위젯이 없어짐" % stage
        diff = [k for k in wo if wo[k] != wa[k]]
        if stage != "psu":
            # 숨은 파워서플라이 화면 오른쪽 칸: 안전 설정 칸이 칸 크기를 키워, 원래는 자리가 모자라 안 그려지던 (pack 이 unmap)
            # 맨 아래 글이 그려짐. 파워서플라이 화면을 연 'psu' 단계에서는 모두 같아야 함
            right = a["start"]["safety"]["boxes"]["psu"]["parent"]
            diff = [k for k in diff if not (k.startswith(right + ".") and wo[k][0] == "TLabel")]
        assert not diff, "%s: 위젯 상태가 다름 %s" % (stage, diff[:10])
        extra = [k for k in wa if k not in wo]
        assert extra and all(any(n in k for n in NEW) for k in extra), [k for k in extra if not any(n in k for n in NEW)][:10]
        for k in o[stage]:
            if k not in ("widgets", "title", "features_log", "discovery", "safety", "model_io"):
                assert o[stage][k] == a[stage][k], "%s.%s" % (stage, k)
    assert o["after_pulse_request"] == a["after_pulse_request"] == {"view": "pulse"}
    assert o["start"]["discovery"] == {"attached": False}
    assert a["start"]["discovery"]["tab_mapped"] is True and a["start"]["safety"]["attached"]
    assert o["dpd"]["model_io"] is None and a["dpd"]["model_io"]["buttons"] == ["Surrogate 비교…", "캡처 저장…", "모델 불러오기…", "모델 저장…"]


def test_titles(runs):
    assert "Site1" not in runs["original"]["start"]["title"]
    for k in ("all_on", "default"):
        t = runs[k]["start"]["title"]
        assert "Site1" in t and "dpd-" in t and t.startswith(runs["original"]["start"]["title"])


def test_default_hides_bench_keeps_bias_and_safety(runs):
    d = runs["default"]
    s = d["start"]
    assert s["view"] == "dpd"
    assert s["view_btns"] == {"pulse": False, "mod": False, "dpd": True, "equip": True, "psu": True}
    assert s["discovery"]["tab_mapped"] is True and s["discovery"]["shown"] is False
    assert s["chips"]["rto"] is False and s["btn_cur"] is False
    assert s["bias_box"] is True
    assert "■ 바이어스 OFF" in s["bias_buttons"] and "▶ 바이어스 ON" in s["bias_buttons"]
    assert "▶▶ ON + 측정" not in s["bias_buttons"]
    assert s["mini_trend"] is True and s["psu_trend"] is True          # 감시 표시는 기본 보임 (주인 결정)
    assert [c[0] for c in s["trend_parent_children"]] == ["Canvas"]   # 숨길 때도 추이 틀에 OFF 버튼 · 경고 없음
    tabs = dict(s["equip_tabs"])
    assert tabs["RTO2044 (전류)"] == "hidden" and tabs["파워서플라이 연결 · SCPI"] == "normal"
    assert s["da_off"] == {"found": True, "tab": "파워서플라이 연결 · SCPI", "tab_state": "normal"}
    mi = d["dpd"]["model_io"]
    assert mi["mapped"] and mi["buttons"] == ["Surrogate 비교…", "캡처 저장…", "모델 불러오기…", "모델 저장…"]
    assert not any("숨기지 못함" in x for x in s["features_log"] + d["dpd"]["features_log"])
    # 파워서플라이 화면: 안전 설정 칸 보임
    ps = d["psu"]["widgets"]
    assert any("safety_psu" in k and v[1] for k, v in ps.items())
    assert d["after_pulse_request"] == {"view": "dpd"}


@pytest.mark.parametrize("feat", [{"bias": False}, {"preset": "all", "bias": False},
                                  {"bias": False, "psu_trend": False, "dpd": False}])
def test_bias_false_keeps_driver_amp_off(tmp_path, feat):
    """Site1 bias=false: '파워서플라이 연결 · SCPI' 탭 안에 [드라이버 앰프 OFF] 가 있으므로 그 탭은 숨기지 않는다.
    바이어스 칸 (POWER 램프 · ■ 바이어스 OFF) · 긴급 정지도 남는다"""
    d = probe(tmp_path, "b", "switched", feat)
    s = d["start"]
    assert s["da_off"] == {"found": True, "tab": "파워서플라이 연결 · SCPI", "tab_state": "normal"}
    assert s["bias_box"] is True and "■ 바이어스 OFF" in s["bias_buttons"]
    assert s["estop"] is True                                          # 맨 위 [■ 긴급 정지 (Esc)] 보임
    assert any(x.startswith("안 숨김: 장비 탭 '파워서플라이 연결") for x in s["features_log"])
    assert s["view_btns"]["psu"] is False and d["psu"]["view"] == "psu"   # 화면 버튼만 숨음, 전원 이상 때 화면은 열림


def test_model_io_buttons_end_to_end_site1(tmp_path):
    """Site1 진입점에서도 [모델 저장…] → [모델 불러오기…] 적용 (데모 장비)"""
    d = probe(tmp_path, "mio", "model_io_run")
    r = d["model_io_run"]
    assert "error" not in r, r
    assert r["ok1"] and r["ok2"] and r["saved"] and r["same_model"]
    assert [x["label"] for x in r["rows2"]] == ["DPD OFF", "불러온 모델"]
    # 'openpyxl 이 없습니다' 는 최고 신호 보관함의 측정 엑셀 (원래 기능) - 테스트 파이썬에 openpyxl 이 없어서 (벤치 PC 는 requirements.txt 로 있음)
    errs = [s for s in r["shown"] if s[0] == "showerror" and "openpyxl" not in s[1]]
    assert not errs, r["shown"]


def test_replay_mode_site1(tmp_path):
    """Site1 진입점에서도 [캡처 저장…] → replay: 주소 → 창 제목 · 빨간 표시 '재생 모드' → 되돌리면 꺼짐, 소켓 연결 0 번"""
    d = probe(tmp_path, "rp", "replay_run")
    r = d["replay_run"]
    assert "error" not in r, r
    assert r["ok1"] and r["ok2"] and r["saved"]
    assert "재생 모드" in r["title_replay"] and "Site1" in r["title_replay"]
    assert "재생 모드" not in r["title0"] and "재생 모드" not in r["title_after"]
    assert r["mark"]["mapped"] and not r["mark_after"]
    assert all(s.startswith("REPLAY") for s in r["idn"]) and len(r["idn"]) == 2
    assert r["sock_calls"] == []


def test_model_io_row_not_clipped_site1(runs):
    """Site1 진입점에서도 기록 칸 맨 윗줄 (새 버튼 4 개 + 원래 버튼) 이 안 잘림"""
    from test_feature_ui_gui import _assert_row_not_clipped
    _assert_row_not_clipped(runs["default"]["dpd"]["model_io"])


def test_discovery_switch_off(tmp_path):
    d = probe(tmp_path, "nodisc", "switched", {"discovery": False})
    assert d["start"]["discovery"] == {"attached": False}
    assert d["start"]["safety"]["attached"] is True
    assert not any("disc_tab" in k for k in d["start"]["widgets"])


@pytest.fixture(scope="module")
def ex(tmp_path_factory):
    return probe(tmp_path_factory.mktemp("gui1x"), "ex", "exercise")


def test_discovery_tab_flow(ex):
    assert ex["disc_open"] == {"attached": True, "shown": True, "host_mapped": True, "tab_mapped": True, "view": "equip"}
    assert ex["scan_refused"].startswith("검색 안 함: 바이어스")
    rows = {r["addr"]: r for r in ex["rows"]}
    assert rows["GPIB0::6::INSTR"]["model"] == "E36155A" and rows["192.0.2.12"]["model"] == "FSW-26"
    assert rows["ASRL1::INSTR"]["state"] == "skip"
    # 식별 버튼: 전원 (명령 미확인 후보 포함) 은 켜짐, 응답 없음 · RF 장비는 꺼짐
    assert ex["id_btn"] == {"GPIB0::6::INSTR": "normal", "GPIB0::5::INSTR": "normal", "GPIB0::7::INSTR": "normal",
                            "ASRL1::INSTR": "disabled", "192.0.2.12": "disabled"}
    # 시리얼은 화면 표에만 (상태 줄 기록에 없음)
    assert not any("MY11111111" in x or "MY22222222" in x for x in ex["status_log"])
    assert ex["after_psu"]["view"] == "psu" and ex["after_psu"]["host_mapped"] is False


def test_identify_sends_no_output_voltage_current_protection(ex):
    log = ex["backend_log"]
    scan_part = [c for a, k, c in log if k in ("query", "write") and c != "SYST:ERR?" and not (a == "GPIB0::7::INSTR" and k == "write")]
    assert set(scan_part) == {"*IDN?"}
    ident = [c for a, k, c in log if k == "write"]
    assert ident == ['DISP:TEXT "ID 3"', "SYST:BEEP", "DISP:TEXT:CLE"]
    assert {a for a, k, c in log if c == "SYST:ERR?"} == {"GPIB0::7::INSTR"}      # 명령 미확인 → 오류 읽기 (질의)
    for c in ident:
        head = c.split('"')[0]
        for w in ("OUTP", "VOLT", "CURR", "PROT", "APPL", "INST", "RST", "POW", "SOUR"):
            assert w not in head


def test_apply_preview_and_confirm(ex):
    assert ex["applied"] is True
    t = ex["ask_text"][0]
    assert "DEMO  →  GPIB0::6::INSTR" in t and "(빈칸)  →  GPIB0::7::INSTR" in t
    assert ex["after_apply"] == {"psu_e": "GPIB0::6::INSTR", "pk_addr": "GPIB0::7::INSTR"}


def test_safety_reads_without_writes(ex):
    assert ex["safety_writes"] == []
    sf = ex["safety"]
    assert all(c.split()[0].endswith("?") for c in sf["reads"])
    psu = sf["boxes"]["psu"]
    names = [a for a, _b in psu["prog"]]
    assert "Vdd 최대 (프로그램 한계)" in names and "외부 PK 안전 한계" in names
    assert any("N6705C" in a for a, _b in psu["dev"]) and any("E36155A" in a for a, _b in psu["dev"])
    assert sf["boxes"]["smw"]["dev"] and sf["boxes"]["smw"]["dev"][0][0] == "RF 레벨 상한 (장비)"
    assert ex["safety_bias_on"]["new_reads"] == [] and "바이어스 켜짐" in ex["safety_bias_on"]["state"]
    assert ex["connected"]                                             # 데모 전원 연결 → '연결됨' 목록에 들어감


# ------------------------------------------------------------------ 파워서플라이 화면 새 배치 (psu_layout) - Site2 와 같은 방식
def test_psu_layout_site1(tmp_path):
    from test_feature_ui_gui import assert_psu_layout
    d = probe(tmp_path, "lay", "psu_layout")
    assert any(x.startswith("배치 바꿈: 파워서플라이 화면") for x in d["start"]["features_log"])
    assert_psu_layout(d["psu_layout"])


def test_psu_layout_off_is_original_site1(runs):
    assert not any("배치" in x for x in runs["all_on"]["start"]["features_log"])
    assert any(x.startswith("배치 바꿈") for x in runs["default"]["start"]["features_log"])


def test_psu_layout_failure_falls_back_site1(tmp_path, runs):
    a = probe(tmp_path, "layfail", "switched", {"preset": "all"}, env={"PSU_LAYOUT_FAIL": "1"})
    assert any("원래 배치로 되돌림" in x for x in a["start"]["features_log"])
    _same_as_original(runs["original"], a)
