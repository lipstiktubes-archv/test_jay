# 기능 표시 스위치 (dpd-only 브랜치)

이 브랜치는 "PA Bench Monitor Site2" 를 DPD 테스트 전용으로 쓰기 위한 것이다.
Bench 기능은 지우지 않고 **화면에서만 숨긴다**. 무엇을 보일지는 숨은 설정 파일 하나로 정한다.

## 1. 파일 위치와 형식

| 항목 | 값 |
|---|---|
| 파일 | `%APPDATA%\PABenchMonitor\features.json` |
| 보통 실제 경로 | `C:\Users\<사용자>\AppData\Roaming\PABenchMonitor\features.json` |
| 같은 폴더에 있는 것 | Bench 설정 `settings.json`, `live.json` 등 (기존 설정 저장 방식과 같은 폴더) |
| 형식 | UTF-8 JSON 객체 (메모장 'UTF-8' 또는 'UTF-8 (BOM)' 저장 모두 됨) |
| 읽는 때 | **프로그램을 시작할 때 한 번**. 고친 뒤에는 프로그램을 다시 켜야 반영된다. |
| 파일이 없을 때 | DPD 전용 기본값 (아래 표의 '기본') |
| 파일이 깨졌을 때 | DPD 전용 기본값으로 뜨고, 콘솔과 상태줄에 이유를 적는다 (프로그램은 그대로 뜬다) |

`AppData` 는 숨김 폴더다. 탐색기 주소창에 `%APPDATA%\PABenchMonitor` 를 넣으면 바로 열린다.

## 2. 스위치

`true` = 보임, `false` = 숨김. `1`/`0`, `"on"`/`"off"`, `"켜기"`/`"끄기"` 도 된다.

| 스위치 | 기본 | 숨기는 화면 요소 |
|---|---|---|
| `dpd` | 보임 | 모드 탭 'DPD 측정' |
| `bias` | 보임 | 모드 탭 '⚡ 파워서플라이', 맨 위 'E36155A Vdd' · 'N6705C Gate' 표시, 장비 탭의 '파워서플라이 연결 · SCPI' 탭. **맨 위 바이어스 칸 (POWER 램프 · ▶ 바이어스 ON · ■ 바이어스 OFF) 은 false 여도 숨기지 않는다** (전원 끄기 버튼과 상태 표시가 있어서). |
| `bench_measure` | 숨김 | 모드 탭 'Pulse 측정' · 'Mod. 측정' (Bench 파워 스윕 화면, 그 안의 Bench 그래프 · 측정 기록 표 포함), 바이어스 칸의 [▶▶ ON + 측정] 버튼 (바이어스 뒤 Bench 자동 측정을 시작하는 버튼). 숨기면 시작 화면은 DPD 측정. |
| `rto` | 숨김 | 장비 탭의 'RTO2044 (전류)' 탭, 맨 위 'RTO2044' 표시, [▶ 전류 측정 시작] 버튼 |
| `analyzer` | 숨김 | 맨 위 'PA Analyzer' 표시, [그래프] 메뉴의 'PA Analyzer 그래프 창 열기' |
| `bench_records` | 숨김 | [파일] 메뉴의 '측정 기록 엑셀 저장' · '측정 기록 CSV 저장' · '선택 행 복사' · '선택 행 PA Analyzer 프로젝트(.pam)로 저장' · '측정 기록 전체 지우기', [그래프] 메뉴의 '그래프 새 창' (항목이 다 빠지면 [그래프] 메뉴 자체가 빠짐) |
| `psu_trend` | 숨김 | 파워서플라이 화면의 'Vdd 전류 (최근 60 초)' 추이 그래프, 맨 위 바이어스 칸의 작은 추이 그래프 |
| `dpd_queue` | 숨김 | DPD 왼쪽 9 카드 '자동 실험 (큐)' 전체 (확장 모델 줄 포함) |
| `claude` | 숨김 | 9 카드 안 'Claude 설명' 칸과 'Claude FSW 제어' 칸 (`dpd_queue` 를 켰을 때만 의미 있음) |

**숨기지 않는 것** (지시받은 숨김 목록에 없음): 장비 탭의 SMW200A · FSW 탭 (DPD 7 카드가 Bench 안에서는 이 주소를 씀), 맨 위 [모두 연결] · [⚙ 장비 설정] · [■ 긴급 정지 (Esc)], 진행 줄의 [■ DPD 측정 중지], DPD 1~8 카드, DPD 기록의 'PA Analyzer 용 엑셀 내보내기' 버튼, Site2 의 PK 게이트 +6V/+25V 버튼, 상태줄의 단축키 안내 글.

### 숨겨도 그대로 도는 것

숨기는 것은 화면 요소뿐이다. 다음은 스위치와 관계없이 원래대로 만들어지고 돈다.

- 전원 읽기 · 이상 감시 · 긴급 종료 (`psu_panel` 의 `check_faults`, 바이어스 순서 `job_power_on` · `tune_gate` · `_safe_down`, site2 전원 순서). 이 파일들은 한 줄도 바뀌지 않았다.
- Vdd · Id 읽기 (`e_last`), DE · PAE 계산용 전류 공유 (`live.json`), 전류 추이 데이터 쌓기. 추이 **그래프만** 안 보인다.
- RTO 객체, PA Analyzer 연결 객체, Bench 그래프 · 기록 객체, 자동 실험 큐 감시 타이머 (`q_tick`). 큐는 [▶ 큐 시작] 버튼으로만 시작하므로 카드를 숨기면 시작되지 않는다.
- 단축키 [4] [5] [6] (SG 올리기 · 기록 · 내리기) 는 원래 코드가 DPD 화면에서는 막는다. 장비 · 파워서플라이 화면에서는 '보던 측정 화면' 기준인데, 스위치가 그 기준을 DPD 로 맞춘다.

### 숨긴 화면으로 가라는 요청

코드 안에는 '보던 측정 화면으로 돌아가기' 처럼 Pulse/Mod. 화면을 여는 곳이 있다. `bench_measure=false` 면 그 요청은 DPD 측정 화면으로 (DPD 도 숨겼으면 장비 화면으로) 바뀐다. 파워서플라이 화면으로 가는 요청 (전원 이상 때 등) 은 `bias=false` 여도 막지 않는다.

## 3. 켜는 방법

1. 프로그램을 끈다.
2. `%APPDATA%\PABenchMonitor\features.json` 을 메모장으로 만든다 (또는 연다).
   기본값으로 파일을 만들려면 프로그램 폴더에서 `python features.py --write` (있으면 안 건드림).
   지금 적용될 값을 보려면 `python features.py`.
3. 예시

원래 프로그램 화면 전부:

```json
{ "preset": "all" }
```

DPD 전용 기본값에서 자동 실험 큐만 보이게 (Claude 칸은 숨김):

```json
{ "preset": "dpd_only", "dpd_queue": true }
```

원래 화면에서 Claude 칸만 숨김:

```json
{ "preset": "all", "claude": false }
```

`preset` 은 바탕값 (`dpd_only` 기본 · `all`) 이고 각 스위치가 그 위에 덮어쓴다. `_` 로 시작하는 키 (`"_설명"` 등) 는 메모로 무시한다. 모르는 키나 값은 무시하고 경고만 남긴다.

4. 프로그램을 다시 켠다. 상태줄 (아래) 에 `기능 표시: …` 줄이 잠깐 뜨고, 콘솔 (`run_without_build_site2.bat` 로 켰을 때) 에 `[features] …` 줄이 남는다.

모든 스위치를 `true` 로 하면 원래 프로그램과 같은 화면이다 (Linux 가상 화면에서 위젯 · 메뉴 · 탭 상태를 비교해 확인함. 다른 점은 창 제목 끝의 버전 표시뿐).

## 4. 버전 표시

벤치 PC 에서 어떤 묶음을 돌렸는지 알 수 있게 창 제목 끝과 시작 로그 (`[version] …`) 에 버전을 붙인다.
예: `PA Bench Monitor Site2 v2.5.190 (Site2 …) · dpd-only 1단계 · 47e2aec (2026-12-03)`

- 값은 프로그램 폴더의 `dpd_version.txt` 에서 읽는다 (`build_info.py`).
- `commit` · `date` 는 GitHub 에서 zip 으로 받으면 자동으로 채워진다 (`.gitattributes` 의 `export-subst`, git archive 기능). 사람이 고칠 필요 없다.
- git 으로 받은 개발 폴더에서는 그 칸이 `$Format:%h$` 그대로라 git 명령으로 읽고 끝에 `(git)` 을 붙인다. 커밋 안 한 수정이 있으면 `+수정` 이 붙는다.
- 둘 다 안 되면 `dpd-only 1단계 · ?` 처럼 번호 자리에 `?` 가 나온다. 이때는 GitHub 브랜치 화면의 커밋 번호를 체크리스트에 손으로 적는다.
- **갱신 방법**: 벤치 PC 로 보낼 새 묶음마다 `dpd_version.txt` 의 `label=` 줄만 손으로 고쳐 커밋한다 (예: `label=dpd-only 2단계`). commit · date 줄은 건드리지 않는다.
- `bm.VERSION` (프로그램 안 버전 문자열) 은 바꾸지 않는다. 이 값은 .pam 의 `added_how`, `live.json` 의 `app`, 설정 내보내기 파일의 `version` 에 저장되기 때문이다.
- exe 로 빌드하면 `build_exe_site2.bat` 가 `dpd_version.txt` 를 함께 넣는다.

## 5. 코드 위치

| 파일 | 역할 |
|---|---|
| `features.py` | 스위치 목록 · 기본값 · 파일 읽기 (tkinter 없음, `tests/test_features.py`) |
| `feature_ui.py` | 화면에 적용 (탭 · 버튼 · 메뉴 · 카드 숨기기, `tests/test_feature_ui_gui.py`) |
| `pa_bench_monitor_site2.py` | site2 화면 붙이기 (`attach_ui` · `attach_vdd_ui` · `attach_da_order` · `attach_addr_ui`) 가 끝난 뒤 `feature_ui.apply_bench(self)` 한 줄 |
| `build_info.py`, `dpd_version.txt`, `.gitattributes` | 버전 표시 |

`pa_bench_monitor.py` 를 직접 실행하면 (Site2 아닌 판) 스위치가 적용되지 않는다. 벤치 PC 실행 파일은 Site2 판 (`pa_bench_monitor_site2.py`, `run_without_build_site2.bat`) 이다.

## 6. 테스트

```
python -m pip install -r requirements-test.txt
python -m pytest -q
```

- `-m correctness` 올바름 검증만, `-m characterization` 현재 동작 고정만, `-m "not gui"` 화면 없는 것만.
- GUI 테스트는 tkinter 와 화면이 있어야 돈다 (없으면 건너뜀). tkinter 가 다른 파이썬에 있으면 `DPD_GUI_PYTHON` 환경 변수로 그 파이썬을 알려 준다.
