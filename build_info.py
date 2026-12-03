# -*- coding: utf-8 -*-
"""DPD 전용 브랜치 버전 표시 (tkinter 없음) - 벤치 PC 에서 어떤 묶음을 돌렸는지 알 수 있게

dpd_version.txt 를 읽는다.
- GitHub 에서 zip 으로 받으면 commit · date 칸이 그 커밋 값으로 채워져 있다 (.gitattributes 의 export-subst).
- git 폴더 (개발) 에서는 칸이 '$Format:…$' 그대로라서 git 명령으로 읽고 끝에 '(git)' 을 붙인다.
- 둘 다 안 되면 'commit ?' 로 표시한다 (프로그램은 그대로 뜬다).
"""
import os
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION_FILE = os.path.join(HERE, "dpd_version.txt")


def read_file(path=VERSION_FILE):
    """→ dict (label, commit, date). 없거나 못 읽으면 빈 dict"""
    out = {}
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    except Exception:                       # 없음 · 글자 깨짐 등 → 빈 값 (프로그램 시작은 막지 않음)
        pass
    return out


def _filled(v):
    return bool(v) and not v.startswith("$Format")


def _git(args, cwd):
    try:
        r = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True, timeout=5)
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def info(path=VERSION_FILE, use_git=True):
    """→ dict(label, commit, date, source='zip'|'git'|'unknown')"""
    d = read_file(path)
    label = d.get("label") or "dpd-only"
    commit, date = d.get("commit", ""), d.get("date", "")
    if _filled(commit):
        return dict(label=label, commit=commit, date=date if _filled(date) else "", source="zip")
    if use_git:
        cwd = os.path.dirname(os.path.abspath(path))
        c = _git(["rev-parse", "--short", "HEAD"], cwd)
        if c:
            dirty = bool(_git(["status", "--porcelain", "--untracked-files=no"], cwd))
            return dict(label=label, commit=c + ("+수정" if dirty else ""), date=_git(["log", "-1", "--format=%cs"], cwd),
                        source="git")
    return dict(label=label, commit="?", date="", source="unknown")


def text(path=VERSION_FILE, use_git=True):
    """창 제목 · 로그용 한 줄. 예: 'dpd-only 1단계 · 25238f7 (2026-12-03)'"""
    i = info(path, use_git)
    s = "%s · %s" % (i["label"], i["commit"])
    if i["date"]:
        s += " (%s)" % i["date"]
    if i["source"] == "git":
        s += " (git)"
    return s


if __name__ == "__main__":
    print(text())
