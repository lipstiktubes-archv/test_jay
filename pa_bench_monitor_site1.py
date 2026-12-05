"""PA Bench Monitor Site1 (DPD 전용 브랜치 진입점) - 원래 PA Bench Monitor 그대로 + 기능 표시 스위치 · 버전 표시 · 장비 검색 · 안전 설정 칸

Site1 = 원래 프로그램 (pa_bench_monitor.py) 구성: Vdd E36155A 1 대 + 게이트 N6705C + 외부 전원 (ext_psu: 드라이버 앰프 · 외부 PK 게이트)
  - site2 는 import 하지 않음 (site2.install 이 장비 열기를 감싸지 않음 → ext_psu 가 붙음)
  - 원래 실행 방법 (python pa_bench_monitor.py) 은 그대로. 이 파일은 그 위에 화면 요소만 더함
자세한 것: docs/FEATURES.md 5 ~ 7절 · docs/BENCH_SITE1_NOTES.md"""
import pa_bench_monitor as bm        # visa_reconnect.install · BenchApp.__init__ 끝에 ext_psu.attach (원래 그대로)
import feature_ui                    # 기능 표시 스위치 (%APPDATA%\PABenchMonitor\features.json · docs/FEATURES.md)
import build_info                    # DPD 전용 브랜치 버전 (dpd_version.txt) → 창 제목 · 시작 로그
import discovery_ui                  # 🔎 장비 검색 모드 탭 (*IDN? 만 · 역할 제안 · 식별)
import safety_ui                     # 🛡 안전 설정 칸 (파워서플라이 화면 · SMW · FSW 탭)

SITE = "Site1"
_init = bm.BenchApp.__init__


def _init1(self, *a, **k):
    _init(self, *a, **k)             # 원래 Bench + ext_psu.attach (Site1 외부 전원)
    feature_ui.apply_bench(self)     # 화면 요소만 숨김 (기능 · 백그라운드 동작 · 바이어스 순서는 그대로). 모두 true = 원래 화면
    feature_ui.attach_psu_layout(self)   # 파워서플라이 화면 왼쪽 감시 · 오른쪽 설정 (psu_layout=false 면 원래 배치, 실패해도 시작은 계속)
    for name, fn in (("장비 검색", lambda: discovery_ui.attach(self, SITE)), ("안전 설정", lambda: safety_ui.attach(self))):
        try:                         # 붙이기가 실패해도 프로그램 시작은 막지 않음
            fn()
        except Exception as e:
            print("[site1] %s 붙이기 실패: %s" % (name, e))
    # 버전은 창 제목에만 덧붙임. bm.VERSION · bm.APP_NAME 은 그대로 (.pam · live.json · 설정 내보내기에 저장되는 값)
    try:
        self.root.title("%s · %s · %s" % (self.root.title(), SITE, DPD_BUILD))
    except Exception:
        pass


bm.BenchApp.__init__ = _init1
DPD_BUILD = build_info.text()        # 예: 'dpd-only 1단계 · 25238f7 (2026-12-03)' - 창 제목 · 시작 로그에만
try:                                 # 버전 표시가 실패해도 프로그램 시작은 막지 않음 (exe 의 콘솔 없음 등)
    print("[version] %s %s · %s · %s" % (bm.APP_NAME, bm.VERSION, SITE, DPD_BUILD))
except Exception:
    pass

if __name__ == "__main__":
    bm.main()
