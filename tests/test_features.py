# -*- coding: utf-8 -*-
"""features.py (기능 표시 스위치 읽기 · 기본값) 테스트 - tkinter 없이 돈다. 모두 올바름 검증 (정해 둔 규칙 확인)"""
import json
import os
import subprocess
import sys

import pytest

import features as F

pytestmark = pytest.mark.correctness


def write(tmp_path, obj, raw=None):
    p = tmp_path / "features.json"
    p.write_text(raw if raw is not None else json.dumps(obj), encoding="utf-8")
    return str(p)


def test_no_tkinter_import():
    """스위치 모듈은 tkinter 없이 import 된다 (새 프로세스에서 확인)"""
    code = "import sys; import features; assert 'tkinter' not in sys.modules; print('ok')"
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "ok"


def test_path_is_bench_settings_folder(tmp_path):
    assert F.features_path(str(tmp_path)) == os.path.join(str(tmp_path), "PABenchMonitor", "features.json")
    # 환경 변수 APPDATA 를 따름 (conftest 가 임시 폴더로 바꿔 둠)
    assert F.features_path() == os.path.join(os.environ["APPDATA"], "PABenchMonitor", "features.json")


def test_defaults_when_file_missing(tmp_path):
    info = F.load(str(tmp_path / "nope.json"))
    assert info["source"] == "default" and info["warnings"] == []
    f = info["flags"]
    assert f["dpd"] is True and f["bias"] is True
    for k in ("bench_measure", "rto", "analyzer", "bench_records", "dpd_queue", "claude"):
        assert f[k] is False, k
    assert f["psu_trend"] is True                     # 감시 표시라 기본 보임 (주인 결정)
    assert set(f) == set(F.SWITCHES)


def test_all_preset_turns_everything_on(tmp_path):
    info = F.load(write(tmp_path, {"preset": "all"}))
    assert info["source"] == "file"
    assert all(info["flags"].values())
    assert info["flags"] == F.ALL_ON


def test_individual_switch_overrides_preset(tmp_path):
    info = F.load(write(tmp_path, {"preset": "all", "claude": False}))
    assert info["flags"]["claude"] is False
    assert info["flags"]["dpd_queue"] is True
    info2 = F.load(write(tmp_path, {"dpd_queue": True}))          # preset 없으면 DPD 전용 바탕
    assert info2["flags"]["dpd_queue"] is True and info2["flags"]["rto"] is False


@pytest.mark.parametrize("v,exp", [(True, True), (False, False), (1, True), (0, False), ("on", True), ("OFF", False),
                                   ("true", True), ("false", False), ("켜기", True), ("끄기", False)])
def test_value_forms(tmp_path, v, exp):
    info = F.load(write(tmp_path, {"rto": v}))
    assert info["flags"]["rto"] is exp
    assert info["warnings"] == []


def test_bad_values_and_keys_warn_and_keep_default(tmp_path):
    info = F.load(write(tmp_path, {"rto": "maybe", "nope": True, "preset": "xyz", "_메모": "무시"}))
    assert info["flags"] == F.DPD_ONLY
    w = " ".join(info["warnings"])
    assert "rto" in w and "nope" in w and "xyz" in w
    assert "_메모" not in w


def test_broken_json_falls_back(tmp_path):
    info = F.load(write(tmp_path, None, raw="{ dpd: true,"))
    assert info["source"] == "error"
    assert info["flags"] == F.DPD_ONLY
    assert info["warnings"]


def test_not_an_object_falls_back(tmp_path):
    info = F.load(write(tmp_path, [1, 2]))
    assert info["flags"] == F.DPD_ONLY and info["warnings"]


def test_utf8_bom_file(tmp_path):
    p = tmp_path / "features.json"
    p.write_bytes(b"\xef\xbb\xbf" + json.dumps({"preset": "all"}).encode("utf-8"))   # 메모장 'UTF-8 (BOM)'
    assert all(F.load(str(p))["flags"].values())


def test_template_roundtrip_and_write_default(tmp_path):
    txt = F.template()
    flags, warn = F.resolve(json.loads(txt))
    assert flags == F.DPD_ONLY and warn == []
    p = str(tmp_path / "PABenchMonitor" / "features.json")
    made, path = F.write_default(p)
    assert made and path == p and os.path.exists(p)
    assert F.load(p)["flags"] == F.DPD_ONLY
    with open(p, "w", encoding="utf-8") as f:
        f.write('{"preset": "all"}')
    made2, _ = F.write_default(p)                     # 있으면 안 건드림
    assert made2 is False
    assert all(F.load(p)["flags"].values())


def test_describe_mentions_hidden(tmp_path):
    s = F.describe(F.load(str(tmp_path / "nope.json")))
    assert "DPD 전용 기본값" in s and "bench_measure" in s
    s2 = F.describe(F.load(write(tmp_path, {"preset": "all"})))
    assert "원래 화면" in s2
