"""PA Bench Monitor Site2 - Vdd 파워서플라이 2 대 (예: E3632A × 2, GPIB) 를 1 대처럼 (직렬 24 V + 24 V 등)
나머지는 PA Bench Monitor 와 같음. 자세한 것: site2.py · README_Site2.txt"""
import site2
site2.install()                      # psu_panel 의 장비 열기만 감쌈 (바이어스 자동 순서는 그대로)
import pa_bench_monitor as bm
import feature_ui                    # 기능 표시 스위치 (%APPDATA%\PABenchMonitor\features.json · docs/FEATURES.md)
import build_info                    # DPD 전용 브랜치 버전 (dpd_version.txt) → 창 제목 · 시작 로그

bm.APP_NAME = "PA Bench Monitor %s" % site2.SITE
_init = bm.BenchApp.__init__


def _init2(self, *a, **k):
    _init(self, *a, **k)
    site2.attach_ui(self)            # 맨 위 막대 [PK 게이트 +6V | +25V] (샘플 종류마다)
    site2.attach_vdd_ui(self)        # 파워서플라이 화면: Site2 Vdd 2 대 최대 (앞 · 뒤)
    site2.attach_da_order(self)      # 드라이버 앰프 전원: 바이어스 다 맞춘 뒤 ON · 끌 때 맨 먼저 OFF
    site2.attach_addr_ui(self)       # '파워서플라이 연결 · SCPI' 탭: 주소 칸 직접 입력 + 목록 더블클릭 → 칸 고르기
    feature_ui.apply_bench(self)     # 화면 요소만 숨김 (기능 · 백그라운드 동작 · 바이어스 순서는 그대로). 모두 true = 원래 화면
    feature_ui.attach_extras(self, site2.SITE)   # 🔎 장비 검색 탭 · 🛡 안전 설정 칸 (Site1 진입점과 같음, 실패해도 시작은 계속)
    # DPD 전용 브랜치 버전은 창 제목에만 덧붙임. bm.VERSION 은 그대로 둔다
    # (.pam 의 added_how · live.json 의 app · 설정 내보내기 version 에 저장되므로 바꾸면 파일 내용이 달라짐)
    try:                             # 버전 표시가 실패해도 프로그램 시작은 막지 않음
        self.root.title("%s · %s" % (self.root.title(), DPD_BUILD))
    except Exception:
        pass


bm.BenchApp.__init__ = _init2
bm.VERSION = "%s (%s %s)" % (bm.VERSION, site2.SITE, site2.SITE_VER)
DPD_BUILD = build_info.text()        # 예: 'dpd-only 1단계 · 25238f7 (2026-12-03)' - 창 제목 · 시작 로그에만
try:                                 # 버전 표시가 실패해도 프로그램 시작은 막지 않음 (exe 의 콘솔 없음 등)
    print("[version] %s %s · %s" % (bm.APP_NAME, bm.VERSION, DPD_BUILD))
except Exception:
    pass

if __name__ == "__main__":
    bm.main()
