# Site1 벤치에서 확인할 항목 (dpd-site1)

그림이 들어간 벤치 체크리스트는 따로 새로 쓴다. 여기는 Site1 에서 사람이 확인할 항목 목록만 둔다.
장비 없이 (Linux 가상 화면 · 데모 장비) 확인한 것은 docs/FEATURES.md 7 ~ 9절.

## 1. 코드가 가정하는 Site1 장비 구성 (맞는지 표시)

| 역할 | 코드가 가정하는 장비 | 연결 | 코드 위치 | 맞음? |
|---|---|---|---|---|
| Vdd 드레인 전원 | Keysight E36155A 1 대 (출력 1 개) | GPIB (기본 `GPIB0::6::INSTR`) | `psu_panel.py` 'E36155A 주소' 칸 (`psu_e_addr`) | ☐ |
| 게이트 바이어스 | Keysight N6705C: CH1 DRV · CH2 CA · CH3 PK (· CH4) | GPIB (기본 `GPIB0::5::INSTR`) | `psu_panel.py` 'N6705C 주소' 칸 (`psu_n_addr`) | ☐ |
| 외부 PK 게이트 (샘플마다 '외부 PK V' 가 있을 때만) | 별도 전원 출력 1 개, 기본 E3631A +25V (`P25V`) · 안전 한계 기본 -6 ~ 6 V | GPIB | `ext_psu.py` (장비 탭 '외부 전원 (GPIB)', `ext_psu.pk_addr` · `pk_out`) | ☐ |
| 드라이버 앰프 전원 (켜고 끄기만) | 별도 전원 1 대 (E36xx · E3631A · N67xx 채널), '사용' 체크 기본 꺼짐 | GPIB | `ext_psu.py` (`ext_psu.da_use` · `da_addr` · `da_out`) | ☐ |
| 신호발생기 | R&S SMW200A | LAN raw socket 5025 (`smw_host`) | `pa_bench_monitor.py` SMW 탭 | ☐ |
| 스펙트럼 분석기 | R&S FSW | LAN raw socket 5025 (`fsw_host`) | `pa_bench_monitor.py` FSW 탭 | ☐ |
| 전류 스코프 (DPD 전용 기본값에서는 숨김) | R&S RTO2044 | LAN | `rto_current_meter.py` | ☐ |

바이어스 순서 (Site1): 외부 PK 게이트 (값이 있으면, 읽어서 확인) → 게이트 ON (핀치오프) → Vdd 0 → 목표 → 캐리어 · 드라이버 게이트로 목표 Id → 드라이버 앰프 전원 ON (마지막). 끌 때 드라이버 앰프 먼저 OFF. (`psu_panel.py` + `ext_psu.py`, 고치지 않음)

## 2. 실행

- [ ] `run_without_build_site1.bat` 로 켜짐 · 창 제목 끝에 `· Site1 · dpd-only …` · 콘솔 `[version] … · Site1 · …`
- [ ] 예전 방법 `python pa_bench_monitor.py` 도 그대로 켜짐 (스위치 · 새 칸 없음)
- [ ] (exe 를 쓸 경우) `build_exe_site1.bat` 빌드 · exe 제목에 버전이 나옴 (`dpd_version.txt` 포함)
- [ ] 파워서플라이 연결 · SCPI 탭에 '외부 전원 (GPIB)' 칸과 'E36155A · N6705C 주소' 칸이 보임 (Site1 = ext_psu 가 붙음, Site2 주소 칸은 없음)

## 3. 기능 표시 스위치 (Site1)

- [ ] 기본값: 모드 탭에 DPD 측정 · 🔧 장비 · ⚡ 파워서플라이 · 🔎 장비 검색 (Pulse · Mod. 없음), 시작 화면 DPD
- [ ] 바이어스 칸: POWER 램프 · [▶ 바이어스 ON] · [■ 바이어스 OFF] · 외PK 줄 (외부 PK 주소가 있을 때) 이 보임, [▶▶ ON + 측정] 만 없음
- [ ] [■ 긴급 정지 (Esc)] · Esc 키 동작
- [ ] `{"preset": "all"}` 이면 원래 Site1 화면 + 장비 검색 탭 + 안전 설정 칸
- [ ] 알아 둘 것: `bias=false` 면 '파워서플라이 연결 · SCPI' 탭이 숨는데, Site1 은 그 탭에 외부 전원 칸의 [드라이버 앰프 ON] · [드라이버 앰프 OFF] 손 버튼이 있다. 바이어스 OFF · 이상 처리 순서는 드라이버 앰프를 먼저 끄므로 동작은 같지만 손으로 끄는 버튼은 안 보인다 (기본값 `bias=true` 는 해당 없음).

## 4. 숨김 안전 (바이어스를 켠 상태에서)

- [ ] 바이어스 ON 뒤 맨 위 Vdd · Id 값이 계속 바뀜 (추이 그래프는 숨어도 전류 읽기는 돔)
- [ ] DPD 측정 중 DE · PAE 값이 나옴 (Vdd 전류 공유)
- [ ] 외부 전원 앞면 (파워서플라이 화면 N6705C 아래) 값이 측정 아닐 때 2 초마다 바뀜
- [ ] (가능하면) 이상 감시 한계를 낮춰 경고 → 빨간 창 · 파워서플라이 화면으로 감 (숨김과 상관없이)

## 5. 🔎 장비 검색

- [ ] 바이어스 OFF · 측정 안 할 때 [🔎 검색] → GPIB 장비가 모델 · 시리얼과 함께 보임
- [ ] 이미 [연결] 한 장비 (Vdd · 게이트 · 외부 전원 · SMW · FSW) 는 '연결됨 … 건너뜀' 으로 보이고 그 장비 감시 값이 끊기지 않음
- [ ] 바이어스 ON 상태에서 [🔎 검색] → '검색 안 함: 바이어스가 켜져 있음'
- [ ] LAN 칸에 SMW · FSW IP 를 넣고 검색 (VISA 목록에 안 나올 때)
- [ ] '제안 역할' 이 1절 표와 맞음 · '지금 설정' 에 ✔ 가 맞는 줄에 붙음
- [ ] E3631A / E3632A [식별]: 앞판에 `ID n` 글자 + 삐 → 약 3 초 뒤 글자가 지워지고 원래 표시로 돌아옴 · 출력 · 전압이 바뀌지 않음 (앞판 OUTPUT 표시 그대로)
- [ ] 식별 뒤 그 장비 앞판이 Remote 로 남으면 [Local] 키로 돌아오는지 (GPIB 는 원래 프로그램도 Local 복귀 명령을 안 보냄)
- [ ] 역할을 고르고 [고른 역할 적용…] → 미리보기에 바뀌는 칸만 · [아니요] 면 안 바뀜 · [예] 면 해당 주소 칸이 바뀜 (장비 연결은 안 됨)
- [ ] 다음 실행 때 바뀐 주소가 남아 있음 (settings.json)

## 6. 식별 명령 · 안전 질의 확인 (매뉴얼 · 장비로)

이 환경에서 매뉴얼 원문을 열어 확인하지 못한 것. 장비가 받아들이면 표의 `verified` 를 바꿔 켤 수 있다 (`instrument_discovery.IDENTIFY`).

- [ ] E36155A: `DISP:TEXT "ID 1"` · `DISP:TEXT:CLE` · `SYST:BEEP` 가 있는지 (E36150 Series Programming Guide) - 지금 식별 버튼 꺼짐
- [ ] N6705C: `SYST:BEEP` 가 있는지 (N6705 Programmer's Reference 9018-03616) - 지금 식별 버튼 꺼짐
- [ ] SMW200A · FSW · RTO: 식별 명령 없음 (IP 로 확인) - 필요하면 매뉴얼의 표시 · 소리 명령을 찾아 추가
- [ ] 안전 설정 칸 '(확인 필요)' 질의: E36155A `VOLT:PROT?` · `CURR:PROT:STAT?`, E3632A `VOLT:PROT?` 가 값으로 나오는지 ('읽기 실패' 면 그 질의를 표에서 뺌)

## 7. 🛡 안전 설정 칸

- [ ] 바이어스 OFF 에서 전원 [연결] → 파워서플라이 화면 '안전 설정' 장비 쪽에 E36155A · N6705C 값 (OVP · 전류 제한) 이 나옴 · 앞판 값과 같음
- [ ] 외부 전원 (E3631A) 이 연결돼 있으면 `APPL?` 값 (V, A) 이 앞판 설정과 같음
- [ ] 바이어스 ON 뒤 [새로 읽기] → '장비 값 안 읽음: 바이어스 켜짐' (장비 값은 OFF 때 것 그대로), 감시 값은 끊기지 않음
- [ ] 프로그램 쪽 값이 파워서플라이 화면 '안전 한계' · 이상 감시 칸과 같음 (칸을 바꾸면 1 초 안에 따라 바뀜)
- [ ] SMW 탭 '안전 설정': 장비 RF 레벨 상한 (`SOUR1:POW:LIM?`) 이 SMW 앞판 Level Limit 과 같음 · 프로그램 쪽 SG 최대 값들
- [ ] FSW 탭 '안전 설정': 감쇠 · Ref Level 이 FSW 앞판과 같음
- [ ] DPD 측정 중에는 SMW · FSW 장비 값을 읽지 않음 (상태 글 'DPD 측정 중')
