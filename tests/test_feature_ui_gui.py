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
    # all_on: 모든 스위치 true 에서 파워서플라이 새 배치만 끔 (psu_layout=false = 원래 배치) → 원래 화면과 비교
    return dict(original=probe(t, "original", "original"),
                all_on=probe(t, "all_on", "switched", {"preset": "all", "psu_layout": False}),
                default=probe(t, "default", "switched"))


BUTTONS = ["Surrogate 비교…", "캡처 저장…", "모델 불러오기…", "모델 저장…"]   # model_io 틀 (오른쪽부터) · 재생/Simulation 표시는 그때만


def _strip(s):
    return {k: v for k, v in s.items() if k not in ("features_log", "model_io")}


EXTRAS = ("disc_tab", "discovery_host", "safety_")             # 장비 검색 탭 · 안전 설정 칸 (attach_extras)
SKIP_KEYS = ("discovery", "safety", "safety_parent", "title")


def _same_as_original(o, a, new_ok=False):
    """a 가 원래 화면 o 와 같은지. 장비 검색 탭 · 안전 설정 칸 밑 위젯은 더 있어도 됨.
    new_ok = 2단계 새 버튼 틀 (이름 model_io) 안의 위젯도 더 있어도 됨"""
    allowed = EXTRAS + ((".model_io",) if new_ok else ())
    right = a["start"].get("safety_parent")
    for stage in ("start", "dpd", "psu"):
        so, sa = _strip(o[stage]), _strip(a[stage])
        diff = [k for k in so["widgets"] if so["widgets"][k] != sa["widgets"].get(k)]
        if stage != "psu" and right:
            # 숨은 파워서플라이 화면 오른쪽 칸: 안전 설정 칸이 칸 크기를 키워, 원래는 자리가 모자라 안 그려지던 맨 아래 글이
            # 그려짐 (Site1 테스트와 같은 예외). 파워서플라이 화면을 연 'psu' 단계에서는 모두 같아야 함
            diff = [k for k in diff if not (k.startswith(right + ".") and so["widgets"][k][0] == "TLabel")]
        assert not diff, "%s: 위젯 상태가 다름 %s" % (
            stage, [(k, so["widgets"][k], sa["widgets"].get(k)) for k in diff[:10]])
        extra = set(sa["widgets"]) - set(so["widgets"])
        assert all(any(n in k for n in allowed) for k in extra), \
            "%s: 새 요소 말고 더 생긴 위젯 %s" % (stage, sorted(k for k in extra if not any(n in k for n in allowed))[:10])
        assert set(so["widgets"]) <= set(sa["widgets"])
        for k in so:
            if k not in ("widgets",) + SKIP_KEYS:
                assert so[k] == sa[k], "%s.%s" % (stage, k)
    assert o["after_pulse_request"] == a["after_pulse_request"] == {"view": "pulse"}


def test_all_on_equals_original_plus_model_buttons(runs):
    """모두 true = 원래 화면 + DPD [모델 저장…] [모델 불러오기…] 버튼 (그 틀 안 위젯만 더 있음)"""
    o, a = runs["original"], runs["all_on"]
    _same_as_original(o, a, new_ok=True)
    mi = a["dpd"]["model_io"]
    assert mi["mapped"] and mi["buttons"] == BUTTONS
    assert "계수 CSV…" in mi["row_buttons"] and mi["own_row"]      # 원래 버튼 줄 (계수 CSV…) 은 그대로, 새 버튼은 '측정 기록' 제목 줄
    assert o["dpd"]["model_io"] is None


def _assert_row_not_clipped(mi):
    """새 버튼 4 개 ('측정 기록' 제목 줄) + 원래 버튼 줄이 모두 그려지고, 글자 폭만큼 넓고, 줄 · 창 오른쪽 끝을 넘지 않음"""
    clip = mi["clip"]
    assert clip and all(len(c) == 7 for c in clip), clip
    names = [c[0] for c in clip]
    assert all(b in names for b in BUTTONS) and "계수 CSV…" in names
    for text, mapped, w, req, right, row_r, win_r in clip:
        assert mapped, (text, clip)
        assert w >= req, "%s: 폭 %d < 필요 %d (글자 잘림)" % (text, w, req)
        assert right <= row_r + 1 and right <= win_r + 1, "%s: 오른쪽 끝 %d > 줄 %d / 창 %d" % (text, right, row_r, win_r)


@pytest.mark.parametrize("k", ["default", "all_on"])
def test_model_io_row_not_clipped_site2(runs, k):
    """4단계로 버튼이 4 개 ([모델 저장…] [모델 불러오기…] [캡처 저장…] [Surrogate 비교…]) 가 돼도 Site2 화면에서 안 잘림
    (가상 화면 1920x1200 - docs/FEATURES.md 7절)"""
    _assert_row_not_clipped(runs[k]["dpd"]["model_io"])


def test_all_on_model_io_off_equals_original(tmp_path, runs):
    """model_io=false 면 새 버튼을 안 붙인다 → 모두 true 와 원래 화면이 같다 (장비 검색 탭 · 안전 설정 칸만 더 있음)"""
    a = probe(tmp_path, "all_no_mio", "switched", {"preset": "all", "model_io": False, "psu_layout": False})
    _same_as_original(runs["original"], a, new_ok=False)
    assert a["dpd"]["model_io"] is None


def test_site2_has_discovery_and_safety(runs):
    """Site2 진입점에도 장비 검색 탭 · 안전 설정 칸 (파워서플라이 화면 · SMW · FSW 탭)"""
    o, a, d = runs["original"], runs["all_on"], runs["default"]
    assert o["start"]["discovery"] is False and o["start"]["safety"] == []
    for r in (a, d):
        assert r["start"]["discovery"] is True and r["start"]["safety"] == ["fsw", "psu", "smw"]
        assert any("disc_tab" in k and v[1] for k, v in r["start"]["widgets"].items())
        assert any("safety_psu" in k and v[1] for k, v in r["psu"]["widgets"].items())
        assert "Site2" in r["start"]["title"] and "dpd-" in r["start"]["title"]


@pytest.fixture(scope="module")
def ex2(tmp_path_factory):
    return probe(tmp_path_factory.mktemp("gui2x"), "ex2", "site2_exercise")["site2_exercise"]


def test_site2_discovery_suggests_bench_roles(ex2):
    """이번 벤치 Site2 구성: E3632A × 2 = Vdd 앞 · 뒤, N6705C = CA 게이트 · 드라이버 앰프, E3631A × 2 = DRV · PK 게이트"""
    sug = {r["addr"]: r["sug"] for r in ex2["rows"]}
    assert sug["GPIB0::4::INSTR"][:2] == ["s2_vdd_a", "s2_vdd_b"] and sug["GPIB0::6::INSTR"][:2] == ["s2_vdd_a", "s2_vdd_b"]
    assert sug["GPIB0::5::INSTR"][0] == "s2_n"
    assert sug["GPIB0::7::INSTR"][:2] == ["s2_drv", "s2_pk"]
    assert ex2["role_opts"]["GPIB0::4::INSTR"] == ["s2_vdd_a", "s2_vdd_b"]          # 고를 수 있는 것은 Site2 역할만
    assert ex2["role_opts"]["GPIB0::7::INSTR"] == ["s2_drv", "s2_pk"]


def test_site2_identify_unverified_fallback(ex2):
    """식별: 명령 미확인 모델도 버튼은 켜고 '(명령 미확인)' 표시. 보낸 뒤 SYST:ERR? 오류 → '이 모델은 소리/글자 식별 안 됨'.
    시리얼 끝 4자리는 화면 표에만 (상태 기록에 없음). 출력 · 전압 · 전류 · 보호 명령 없음"""
    assert set(ex2["id_btn"].values()) == {"normal"}
    assert set(ex2["id_note"].values()) == {"(명령 미확인)"}
    assert "1111" in ex2["tails"] and "2222" in ex2["tails"] and "3333" in ex2["tails"]
    assert not any("MY4000" in x or "1111" in x or "MY56" in x for x in ex2["log"])
    assert ex2["ident_GPIB0::4::INSTR"].startswith("식별 끝") and "명령 오류 없음" in ex2["ident_GPIB0::4::INSTR"]
    assert "이 모델은 소리/글자 식별 안 됨" in ex2["ident_GPIB0::8::INSTR"]
    assert ex2["id_btn_after"]["GPIB0::8::INSTR"] == "disabled"
    assert ex2["id_note_after"]["GPIB0::8::INSTR"] == "이 모델은 소리/글자 식별 안 됨"
    assert ex2["id_btn_after"]["GPIB0::4::INSTR"] == "normal"
    sent = [(a, k, c) for a, k, c in ex2["backend_log"]
            if a in ("GPIB0::4::INSTR", "GPIB0::8::INSTR") and k in ("query", "write") and c != "*IDN?"]
    s4 = [c for a, k, c in sent if a == "GPIB0::4::INSTR"]
    assert s4[1].startswith('DISP:TEXT "ID ')
    assert s4[:1] + s4[2:] == ["SYST:ERR?", "SYST:BEEP", "SYST:ERR?", "DISP:TEXT:CLE", "SYST:ERR?"]
    for _a, _k, c in ex2["backend_log"]:
        head = c.split('"')[0]
        for w in ("OUTP", "VOLT", "CURR", "PROT", "APPL", "INST", "RST", "POW", "SOUR"):
            assert w not in head, c


def test_site2_safety_reads_bundle_without_writes(ex2):
    """Site2 묶음 (Vdd 두 대 · N6705C · E3631A 두 대) 을 site2 가 연 세션 그대로 읽기만"""
    assert ex2["parts"][:2] == ["Vdd 앞 장비", "Vdd 뒤 장비"]
    assert ex2["parts"][2].startswith("게이트 N6705C (CA CH1 · 드라이버 앰프 CH3)")
    assert ex2["parts"][3:] == ["DRV 게이트", "PK 게이트"]
    assert ex2["safety_writes"] == []        # 안전 칸 코드에서 부른 쓰기 0 (GateMux 감시 읽기의 INST:SEL 등은 따로 셈)
    assert ex2["safety_reads"] and all(c.split()[0].endswith("?") for c in ex2["safety_reads"])
    names = [a for a, _b in ex2["safety_dev"]]
    for p in ("Vdd 앞 장비", "Vdd 뒤 장비", "게이트 N6705C", "DRV 게이트", "PK 게이트"):
        assert any(n.startswith(p) for n in names), (p, names)
    prog = [a for a, _b in ex2["safety_prog"]]
    assert "Site2 Vdd 앞 · 뒤 장비 최대 (직렬)" in prog and "Site2 게이트 배치" in prog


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
    assert s["mini_trend"] is True and s["psu_trend"] is True          # 감시 표시는 기본 보임 (주인 결정)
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


def test_trend_parent_has_only_canvas(tmp_path):
    """숨김 안전 점검: psu_trend=false 면 Vdd 전류 추이는 부모 틀째 숨김 → 그 틀에 그래프 말고 다른 것 (OFF 버튼 · 경고) 이 없는지"""
    d = probe(tmp_path, "nt", "switched", {"psu_trend": False})
    s = d["start"]
    assert s["mini_trend"] is False and s["psu_trend"] is False
    ch = s["trend_parent_children"]
    assert [c[0] for c in ch] == ["Canvas"]


def test_queue_on_claude_off(tmp_path):
    d = probe(tmp_path, "q", "switched", {"dpd_queue": True, "claude": False})
    rows = d["dpd"]["card9_rows"]
    assert d["dpd"]["dpd_cards"]["9"] is True
    assert all(not v for r in ("10", "11", "12", "13") for v in rows[r])          # Claude 칸만 숨음
    assert all(all(rows[r]) for r in ("0", "1", "3", "4", "5", "9"))              # 큐 시작 · 안전 · 확장 모델은 보임


@pytest.mark.parametrize("feat", [{"bias": False}, {"preset": "dpd_only", "bias": False, "psu_trend": False, "dpd": False}])
def test_bias_false_keeps_power_off_controls(tmp_path, feat):
    """bias=false: 파워서플라이 탭 버튼 · Vdd/Gate 표시만 숨고 바이어스 칸 (POWER 램프 · OFF) · 긴급 정지 · 안전 설정 칸은 남는다.
    '파워서플라이 연결' 탭은 안에 OFF · 정지 버튼이 없을 때만 숨는다 (Site2 는 없음 - 드라이버 앰프는 게이트와 같이 자동 OFF).
    파워서플라이 화면으로 가는 코드 경로 (전원 이상 때 show_right('psu')) 는 막지 않는다"""
    d = probe(tmp_path, "b", "switched", feat)
    s = d["start"]
    assert s["view_btns"]["psu"] is False
    assert s["chips"]["vdd"] is False and s["chips"]["gate"] is False
    kept = any(x.startswith("안 숨김: 장비 탭 '파워서플라이 연결") for x in s["features_log"])
    assert dict(s["equip_tabs"])["파워서플라이 연결 · SCPI"] == ("normal" if kept else "hidden")
    assert s["bias_box"] is True and "■ 바이어스 OFF" in s["bias_buttons"]
    assert s["estop"] is True
    assert d["psu"]["view"] == "psu"
    assert any("safety_psu" in k and v[1] for k, v in d["psu"]["widgets"].items())   # 전원 화면이 열리면 안전 설정 칸 보임


def test_keep_buttons_helper():
    """숨기기 전 점검 도우미: OFF · 정지 버튼 글을 찾는다 (tkinter 위젯 없이 가짜로)"""
    sys.path.insert(0, os.path.dirname(HERE))
    import feature_ui

    class W:
        def __init__(self, cls, text="", kids=()):
            self.cls, self.text, self.kids = cls, text, list(kids)

        def winfo_children(self):
            return self.kids

        def winfo_class(self):
            return self.cls

        def cget(self, k):
            return self.text
    tab = W("TFrame", kids=[W("TButton", "드라이버 앰프 OFF"), W("TLabel", "OFF"), W("TFrame", kids=[W("Button", "■ 측정 정지")])])
    assert feature_ui._keep_buttons(tab) == ["드라이버 앰프 OFF", "■ 측정 정지"]
    assert feature_ui._keep_buttons(W("TFrame", kids=[W("TButton", "주소 적용")])) == []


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
    assert not [s for s in r["shown"] if s[0] == "showerror" and "openpyxl" not in s[1]], r["shown"]   # openpyxl 없는 테스트 파이썬: 보관함 엑셀만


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
    assert not [s for s in r["shown"] if s[0] == "showerror" and "openpyxl" not in s[1]], r["shown"]   # openpyxl 없는 테스트 파이썬: 보관함 엑셀만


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
    assert not [s for s in r["shown"] if s[0] == "showerror" and "openpyxl" not in s[1]], r["shown"]   # openpyxl 없는 테스트 파이썬: 보관함 엑셀만
    if r["shot"] and not str(r["shot"]).startswith("실패"):            # 화면 찍기 (X 서버가 32 비트일 때)
        assert shot.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" and shot.stat().st_size > 10000


def test_title_has_build_version(runs):
    for k in ("original", "all_on", "default"):
        assert "dpd-" in runs[k]["start"]["title"]                    # dpd_version.txt label (dpd-only … / dpd-site1 …)


# ------------------------------------------------------------------ 파워서플라이 화면 새 배치 (psu_layout, 5단계)
def assert_psu_layout(r):
    """왼쪽 위: 긴급 정지 · 빨간 OFF · ON · 램프 · 진행 글 · 이상 글, 그 아래 전류 추이 · 전류 숫자 (그려짐 · 창 안 · 안 가림 ·
    글자 폭 · 왼쪽 칸). 오른쪽: 안전 설정 칸 · 바이어스 설정. 누르면 원래 명령. 데모 연결 뒤 읽기 · 추이 계속"""
    assert r["layout"] is True
    assert r["outer_scroll"] is False                                # 바깥은 안 밀림 → 상태 칸이 늘 맨 위
    for k in ("estop", "off", "on", "lamp", "seq", "warn", "trend", "e_im"):
        mapped, inside, uncovered, wide, left, _t = r["vis"][k]
        assert mapped and inside and uncovered and wide and left, (k, r["vis"][k])
    assert r["off_color"] == "#c62828" and r["estop_color"] == "#c62828"   # 바이어스 OFF · 긴급 정지 = 빨강
    assert r["vis_safety"][:4] == [True, True, True, True] and r["safety_right"] and r["settings_right"]
    assert r["clip"] and all(w >= req and right <= box + 1 for _t, w, req, right, box in r["clip"]), r["clip"]
    assert any("연결" in m for nm, m in r["off_pressed"] if nm == "showwarning")   # [OFF] = 원래 power_off (연결 전 경고)
    assert r["connected"] and r["polling"]
    assert r["trend_n"][1] > r["trend_n"][0] >= 3 and r["trend_items"] > 0      # 전류 읽기 · 추이 계속
    assert r["e_im"] != "---"
    assert [nm for nm, _m in r["estop_pressed"]] == ["askyesno"] and "긴급 정지" in r["estop_pressed"][0][1]
    assert r["seq_running"] is False                                 # 확인 창에 '아니오' → 전압 안 바꿈
    for k, v in r["vis_after"].items():
        assert v[0] and v[1] and v[2], (k, v)


def test_psu_layout_site2(tmp_path):
    """Site2 (이번 벤치) 기본값 = 새 배치. docs/FEATURES.md 14절"""
    d = probe(tmp_path, "lay", "psu_layout")
    assert any(x.startswith("배치 바꿈: 파워서플라이 화면") for x in d["start"]["features_log"])
    assert_psu_layout(d["psu_layout"])
    # 'Site2 Vdd 2 대' 칸 · 제어 잠금 칸도 오른쪽 (그려짐)
    w = d["psu"]["widgets"]
    assert any(k.endswith("psu_bias_settings") and v[1] for k, v in w.items())


@pytest.mark.parametrize("geom,chan", [("1920x1160+0+0", True), ("1600x900+0+0", False)])
def test_psu_layout_window_sizes(tmp_path, geom, chan):
    """창 크기별: 바이어스 OFF · 긴급 정지 · 전류 추이 · E36155A 전류 · On/Off 는 늘 스크롤 없이 보임.
    N6705C 채널별 [On/Off] 는 1920 x 1160 에서 스크롤 없이 보이고, 1600 x 900 에서는 왼쪽 아래 칸을 스크롤해야 보임 (보고서 4차)"""
    d = probe(tmp_path, "g", "psu_layout", env={"PSU_GEOM": geom})
    r = d["psu_layout"]
    assert r["geometry"].startswith(geom.split("+")[0])
    for k in ("estop", "off", "trend", "e_im"):
        assert r["vis"][k][:3] == [True, True, True], (k, r["vis"][k])
    assert r["vis_e_led"][:3] == [True, True, True]
    assert all(v[2] == chan for v in r["vis_n_leds"].values()), r["vis_n_leds"]
    assert r["outer_scroll"] is False and r["polling"]


def test_psu_layout_off_is_original(runs):
    """psu_layout=false = 원래 배치 (모두 켬 비교 테스트가 이 값으로 원래 화면과 같음을 확인). 배치 로그 없음"""
    assert not any("배치" in x for x in runs["all_on"]["start"]["features_log"])
    assert any(x.startswith("배치 바꿈") for x in runs["default"]["start"]["features_log"])


def test_psu_layout_failure_falls_back_to_original(tmp_path, runs):
    """배치 바꾸기가 반쯤 하다 실패해도 → 바꾼 것을 되돌려 원래 배치로 뜸 (모두 켬 + 새 배치 켬 + 일부러 실패 = 원래 화면)"""
    a = probe(tmp_path, "layfail", "switched", {"preset": "all"}, env={"PSU_LAYOUT_FAIL": "1"})
    assert any("원래 배치로 되돌림" in x for x in a["start"]["features_log"])
    _same_as_original(runs["original"], a, new_ok=True)
