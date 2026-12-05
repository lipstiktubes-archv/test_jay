# -*- coding: utf-8 -*-
"""기능 표시 스위치 (DPD 전용 브랜치) - tkinter 없이 읽기 · 기본값만 다룸

어떤 화면 요소 (탭 · 버튼 · 메뉴 · 카드) 를 보일지 숨은 설정 파일 하나로 정한다.
  파일: %APPDATA%\\PABenchMonitor\\features.json   (Bench 설정 settings.json 과 같은 폴더)
  파일이 없으면 DPD 전용 기본값 (DPD_ONLY) 을 쓴다.
  모든 스위치를 true 로 하면 (또는 "preset": "all") 원래 프로그램과 같은 화면이다.

숨기는 것은 화면 요소뿐이다. 기능의 객체 · 백그라운드 동작 · 장비 연결 · 바이어스 안전 로직은 그대로 돈다.
실제로 숨기는 일은 feature_ui.py (tkinter) 가 한다.

명령줄:
  python features.py            지금 적용될 값과 파일 위치 보기
  python features.py --write    파일이 없으면 DPD 전용 기본값으로 만들기 (있으면 안 건드림)
"""
import json
import os

FILE_NAME = "features.json"

# 스위치 이름 → (DPD 전용 기본값, 설명)
SWITCHES = {
    "dpd":           (True,  "DPD 측정 탭"),
    "bias":          (True,  "바이어스 세팅: 파워서플라이 탭 · Vdd/Gate 표시 · '파워서플라이 연결 · SCPI' 탭 "
                             "(맨 위 바이어스 칸은 전원 OFF 버튼이 있어 false 여도 안 숨김)"),
    "bench_measure": (False, "Pulse 측정 · Mod. 측정 탭 (Bench 파워 스윕 화면) · 바이어스 칸의 [▶▶ ON + 측정] 버튼"),
    "rto":           (False, "RTO2044 전류계: 장비 탭의 'RTO2044 (전류)' 탭 · 맨 위 RTO 표시 · [▶ 전류 측정 시작] 버튼"),
    "analyzer":      (False, "PA Analyzer 연동: 맨 위 PA Analyzer 표시 · [그래프] 메뉴의 'PA Analyzer 그래프 창 열기'"),
    "bench_records": (False, "Bench 그래프/기록: [파일] 메뉴의 측정 기록 엑셀/CSV/복사/.pam/지우기 · [그래프] 메뉴의 '그래프 새 창'"),
    "psu_trend":     (True,  "전원 트렌드: 파워서플라이 화면의 Vdd 전류 추이 그래프 · 바이어스 칸의 작은 추이 그래프 "
                             "(감시 표시라 기본 보임 - 주인 결정)"),
    "dpd_queue":     (False, "DPD 9 카드 '자동 실험 (큐)' 전체"),
    "claude":        (False, "9 카드 안 'Claude FSW 제어' 와 'Claude 설명' 칸"),
    "discovery":     (True,  "맨 위 모드 탭 '🔎 장비 검색' (*IDN? 검색 · 역할 제안 · 식별, Site1 진입점에서 붙음)"),
    "model_io":      (True,  "모델 저장/불러오기, 캡처 저장 · 재생 · Surrogate 비교 · Simulation "
                             "(DPD 아래 기록 칸 버튼 · replay: / sim: 주소 · dpd_model_ui.py)"),
    "psu_layout":    (True,  "파워서플라이 화면 새 배치: 왼쪽 = 감시 (전압 · 전류 · 추이 · 상태 · 작은 ON/OFF · 긴급 정지), "
                             "오른쪽 = 설정 (안전 설정 칸 · 바이어스 설정 · 제어 잠금 · Site2 Vdd). false = 원래 배치 (psu_layout.py)"),
}

DPD_ONLY = {k: v[0] for k, v in SWITCHES.items()}
ALL_ON = {k: True for k in SWITCHES}
PRESETS = {"dpd_only": DPD_ONLY, "all": ALL_ON}

_TRUE = ("1", "true", "on", "yes", "y", "켜기", "켬", "보임")
_FALSE = ("0", "false", "off", "no", "n", "끄기", "끔", "숨김")


def features_dir(appdata=None):
    base = appdata or os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "PABenchMonitor")


def features_path(appdata=None):
    return os.path.join(features_dir(appdata), FILE_NAME)


def _as_bool(v):
    """true/false · 1/0 · "on"/"off" · "켜기"/"끄기" → bool, 알 수 없으면 None"""
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)) and v in (0, 1):
        return bool(v)
    if isinstance(v, str):
        t = v.strip().lower()
        if t in _TRUE:
            return True
        if t in _FALSE:
            return False
    return None


def resolve(data):
    """파일 내용 (dict) → (스위치 dict, 경고 목록). 'preset' 으로 바탕을 고르고 각 스위치가 덮어씀"""
    warn = []
    if not isinstance(data, dict):
        return dict(DPD_ONLY), ["파일 내용이 {…} (JSON 객체) 가 아님 → DPD 전용 기본값"]
    base = DPD_ONLY
    pr = data.get("preset")
    if pr is not None:
        if isinstance(pr, str) and pr.strip().lower() in PRESETS:
            base = PRESETS[pr.strip().lower()]
        else:
            warn.append("preset %r 모름 (dpd_only · all 만) → dpd_only" % (pr,))
    out = dict(base)
    for k, v in data.items():
        if k == "preset" or k.startswith("_"):              # "_설명" 같은 키는 메모로 둠
            continue
        if k not in SWITCHES:
            warn.append("모르는 스위치 %r 무시" % k)
            continue
        b = _as_bool(v)
        if b is None:
            warn.append("스위치 %s 값 %r 을 모름 (true/false) → %s" % (k, v, "true" if out[k] else "false"))
            continue
        out[k] = b
    return out, warn


def load(path=None):
    """→ dict(flags=스위치 dict, path=파일 위치, source='file'|'default'|'error', warnings=[...])
    파일이 없거나 깨져도 예외 없이 DPD 전용 기본값으로 (프로그램이 뜨지 못하는 일이 없게)"""
    path = path or features_path()
    if not os.path.exists(path):
        return dict(flags=dict(DPD_ONLY), path=path, source="default", warnings=[])
    try:
        with open(path, "r", encoding="utf-8-sig") as f:      # 메모장 UTF-8 (BOM) 저장도 읽음
            data = json.load(f)
    except Exception as e:
        return dict(flags=dict(DPD_ONLY), path=path, source="error",
                    warnings=["features.json 읽기 실패 (%s: %s) → DPD 전용 기본값" % (type(e).__name__, e)])
    flags, warn = resolve(data)
    return dict(flags=flags, path=path, source="file", warnings=warn)


def template(flags=None):
    """features.json 예시 글 (지금 값 + 설명)"""
    flags = dict(DPD_ONLY if flags is None else flags)
    d = {"_설명": "기능 표시 스위치. true = 보임, false = 숨김. 숨겨도 기능 코드와 백그라운드 동작은 그대로. "
                "\"preset\": \"all\" 이면 원래 프로그램 화면 (각 스위치로 덮어쓸 수 있음). 자세한 것: docs/FEATURES.md",
         "preset": "dpd_only"}
    for k in SWITCHES:
        d[k] = bool(flags[k])
    return json.dumps(d, ensure_ascii=False, indent=2) + "\n"


def write_default(path=None):
    """파일이 없을 때만 DPD 전용 기본값으로 만듦 → (만들었나, 경로)"""
    path = path or features_path()
    if os.path.exists(path):
        return False, path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(template())
    return True, path


def describe(info):
    """사람이 읽을 요약 (로그 · 상태줄 · 명령줄)"""
    src = {"file": "파일", "default": "파일 없음 → DPD 전용 기본값", "error": "파일 오류 → DPD 전용 기본값"}[info["source"]]
    hidden = [k for k, v in info["flags"].items() if not v]
    s = "기능 표시: %s (%s)" % (src, info["path"])
    s += " · 숨김: %s" % (", ".join(hidden) if hidden else "없음 (원래 화면)")
    return s


def main(argv=None):
    import sys
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--write" in argv:
        made, p = write_default()
        print(("만듦: " if made else "이미 있음 (안 건드림): ") + p)
    info = load()
    print(describe(info))
    for k, (dflt, desc) in SWITCHES.items():
        print("  %-14s %-5s (기본 %-5s) %s" % (k, "보임" if info["flags"][k] else "숨김", "보임" if dflt else "숨김", desc))
    for w in info["warnings"]:
        print("  ⚠ " + w)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
