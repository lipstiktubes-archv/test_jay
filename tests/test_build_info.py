# -*- coding: utf-8 -*-
"""build_info.py (DPD 전용 브랜치 버전 표시) 테스트 - 올바름 검증 (정해 둔 규칙)"""
import pytest

import build_info as B

pytestmark = pytest.mark.correctness


def test_repo_file_has_label_and_format_placeholders():
    d = B.read_file()
    assert d["label"].startswith("dpd-")             # dpd-only … / dpd-site1 … (브랜치 묶음 이름)
    assert d["commit"] == "$Format:%h$"             # git 폴더에서는 그대로 (zip 으로 받을 때만 채워짐)


def test_zip_filled_values(tmp_path):
    p = tmp_path / "dpd_version.txt"
    p.write_text("label=dpd-only 1단계\ncommit=abc1234\ndate=2026-12-03\n", encoding="utf-8")
    i = B.info(str(p), use_git=False)
    assert i == dict(label="dpd-only 1단계", commit="abc1234", date="2026-12-03", source="zip")
    assert B.text(str(p), use_git=False) == "dpd-only 1단계 · abc1234 (2026-12-03)"


def test_unfilled_without_git(tmp_path):
    p = tmp_path / "dpd_version.txt"
    p.write_text("label=dpd-only\ncommit=$Format:%h$\ndate=$Format:%cs$\n", encoding="utf-8")
    assert B.text(str(p), use_git=False) == "dpd-only · ?"


def test_missing_file(tmp_path):
    assert B.text(str(tmp_path / "none.txt"), use_git=False) == "dpd-only · ?"


def test_git_fallback_in_repo():
    i = B.info()
    assert i["source"] in ("git", "unknown")        # 이 저장소는 git 폴더라 보통 git
    if i["source"] == "git":
        assert len(i["commit"].split("+")[0]) >= 7
