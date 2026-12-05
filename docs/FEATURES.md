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
| `psu_trend` | 보임 (감시 표시라 숨기지 않음 · 주인 결정) | 파워서플라이 화면의 'Vdd 전류 (최근 60 초)' 추이 그래프, 맨 위 바이어스 칸의 작은 추이 그래프 |
| `dpd_queue` | 숨김 | DPD 왼쪽 9 카드 '자동 실험 (큐)' 전체 (확장 모델 줄 포함) |
| `claude` | 숨김 | 9 카드 안 'Claude 설명' 칸과 'Claude FSW 제어' 칸 (`dpd_queue` 를 켰을 때만 의미 있음) |
| `discovery` | 보임 | 맨 위 모드 탭 '🔎 장비 검색' (Site1 · Site2 진입점에 붙음, 11절). false 면 탭과 화면을 아예 만들지 않음 |
| `model_io` | 보임 | 모델 저장/불러오기 · 캡처 저장 · 재생 · Surrogate 비교 · Simulation: DPD 아래 '측정 기록' 카드 제목 줄 오른쪽의 [모델 저장…] · [모델 불러오기…] · [캡처 저장…] · [Surrogate 비교…] 와 `replay:` · `sim:` 주소 (6 · 8 · 9절). 이 스위치만 '숨김' 이 아니라 **붙이지 않음** 이다 (원래 프로그램에 없던 버튼) |
| `psu_layout` | 켬 | 파워서플라이 화면 새 배치 (14절): 왼쪽 = 감시 (상태 · 작은 ON/OFF · 빨간 OFF · 긴급 정지 · 전류 추이 · E36155A/N6705C 전압 · 전류), 오른쪽 = 설정 (안전 설정 칸 · 바이어스 설정 · 제어 잠금 · Site2 Vdd 2 대). false = 원래 배치. 숨기는 스위치가 아니라 **배치만 바꿈** |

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

모든 스위치를 `true` 로 하면 원래 프로그램 화면에 새 버튼 [모델 저장…] [모델 불러오기…] [캡처 저장…] [Surrogate 비교…] 와 장비 검색 탭 · 안전 설정 칸이 더해지고 파워서플라이 화면이 새 배치 (14절) 인 화면이다. `{ "preset": "all", "psu_layout": false }` 면 파워서플라이 화면까지 원래 배치다. `{ "preset": "all", "model_io": false, "psu_layout": false }` 면 원래 프로그램 화면에 장비 검색 탭 · 안전 설정 칸만 더해진 화면이다 (Linux 가상 화면에서 위젯 · 메뉴 · 탭 상태를 비교해 확인함. 그 밖에 다른 점은 창 제목 끝의 버전 표시뿐). 장비 검색 탭은 `"discovery": false` 로 뺄 수 있고 안전 설정 칸은 늘 붙는다.

## 4. 버전 표시

벤치 PC 에서 어떤 묶음을 돌렸는지 알 수 있게 창 제목 끝과 시작 로그 (`[version] …`) 에 버전을 붙인다.
예: `PA Bench Monitor Site2 v2.5.190 (Site2 …) · dpd-only 2단계 · 05f93cc (2026-12-03)`

- 값은 프로그램 폴더의 `dpd_version.txt` 에서 읽는다 (`build_info.py`).
- `commit` · `date` 는 GitHub 에서 zip 으로 받으면 자동으로 채워진다 (`.gitattributes` 의 `export-subst`, git archive 기능). 사람이 고칠 필요 없다.
- git 으로 받은 개발 폴더에서는 그 칸이 `$Format:%h$` 그대로라 git 명령으로 읽고 끝에 `(git)` 을 붙인다. 커밋 안 한 수정이 있으면 `+수정` 이 붙는다.
- 둘 다 안 되면 `dpd-only 2단계 · ?` 처럼 번호 자리에 `?` 가 나온다. 이때는 GitHub 브랜치 화면의 커밋 번호를 체크리스트에 손으로 적는다.
- **갱신 방법**: 벤치 PC 로 보낼 새 묶음마다 `dpd_version.txt` 의 `label=` 줄만 손으로 고쳐 커밋한다 (예: `label=dpd-only 2단계`). commit · date 줄은 건드리지 않는다.
- `bm.VERSION` (프로그램 안 버전 문자열) 은 바꾸지 않는다. 이 값은 .pam 의 `added_how`, `live.json` 의 `app`, 설정 내보내기 파일의 `version` 에 저장되기 때문이다.
- exe 로 빌드하면 `build_exe_site2.bat` 가 `dpd_version.txt` 를 함께 넣는다.

## 5. 코드 위치

| 파일 | 역할 |
|---|---|
| `features.py` | 스위치 목록 · 기본값 · 파일 읽기 (tkinter 없음, `tests/test_features.py`) |
| `feature_ui.py` | 화면에 적용 (탭 · 버튼 · 메뉴 · 카드 숨기기, 새 버튼 붙이기, `tests/test_feature_ui_gui.py`) |
| `pa_bench_monitor_site2.py` | site2 화면 붙이기 (`attach_ui` · `attach_vdd_ui` · `attach_da_order` · `attach_addr_ui`) 가 끝난 뒤 `feature_ui.apply_bench(self)` · `feature_ui.attach_extras(self, "Site2")` 두 줄 |
| `build_info.py`, `dpd_version.txt`, `.gitattributes` | 버전 표시 |
| `dpd_model_io.py` | DPD 모델 저장 · 불러오기 · 신호 확인 · 적용 측정 (tkinter 없음, `tests/test_model_io.py`) |
| `dpd_model_ui.py` | [모델 저장…] [모델 불러오기…] 버튼 (feature_ui 가 DPD 화면을 처음 만들 때 붙임) |

`pa_bench_monitor.py` 를 직접 실행하면 (원래 Site1 실행) 스위치가 적용되지 않는다 (모델 · 캡처 버튼도 없다). 스위치 · 버전 표시 · 모델 · 캡처 버튼이 붙는 진입점은 Site1 = `pa_bench_monitor_site1.py` (`run_without_build_site1.bat`, 10절), Site2 = `pa_bench_monitor_site2.py` (`run_without_build_site2.bat`) 이다. 장비 검색 · 안전 설정 칸은 두 진입점 모두에 붙는다 (10절).

## 6. DPD 모델 저장 · 불러오기 (2단계)

학습한 DPD 모델 (계수 · 신경망 가중치 · 모델 구조) 을 파일 하나로 저장해 두고, 프로그램을 다시 켠 뒤에도 불러와 같은 신호에 그대로 적용한다.
DPD 를 다시 학습하지 않는다. 다음 단계 (오프라인 재생, Surrogate PA, Simulation 모드) 가 이 파일을 쓴다.

### 6.1 사용법

1. DPD 를 실행한다 (6 카드 [▶ DPD 실행] 한 레벨 · 파워 스윕, ILC 결과로 모델, [＋ 이어서 반복]). 끝나면 아래 '측정 기록' 카드 제목 줄 오른쪽의 **[모델 저장…]** → 파일 이름 (기본 `DPD_model_<모델>_<날짜_시각>.npz`).
   - 저장되는 것은 **마지막 실행의 마지막 모델** (엔진의 지금 모델과 그 계수) 이다. 측정 표에서 고른 줄이 아니다.
     파워 스윕이면 마지막 SG 레벨의 모델이다. 로그의 `모델 저장: …` 줄에 모델 이름과 저장 때 ACLR 이 나온다.
   - 방식 비교 실행 · ILC 만 (한계 ACLR) · 투톤 · 백오프 뒤에는 엔진에 학습한 모델이 남지 않아 `DPD 를 실행한 뒤에 모델을 저장할 수 있습니다` 가 뜬다 (원래 코드가 비교 뒤 모델을 새로 만듦). 원하는 방식으로 한 번 더 [▶ DPD 실행] 한 뒤 저장한다.
   - 측정 중에는 저장되지 않는다.
2. 나중에 (프로그램을 다시 켠 뒤도) **[모델 불러오기…]** → 파일을 고른다.
   - 묻는 창에 모델 요약 (모델 · 계수 수 · 신호 · 만든 때 · 만든 프로그램 버전 · 저장 때 ACLR · SG) 이 나온다.
   - 지금 1 카드 신호가 저장 때와 다르면 `⚠ 저장 때 신호와 지금 신호가 다릅니다` 와 다른 점 (샘플 수 · 샘플레이트 · n_sym · 신호 파일 이름 · 신호 내용) 이 나온다.
     신호가 다르면 보통 [아니요] 를 누르고 1 카드를 저장 때와 같게 맞춘다.
   - [예] → **DPD OFF → 불러온 모델** 두 번 측정한다 (SG 는 저장 때 레벨, 최고값 제한도 저장 때 값). 측정 표에 두 줄이 생긴다.
     4 카드 실행 방식이 '파워 스윕' 이어도 이번 한 번은 한 레벨로 하고, 칸은 그대로 둔다.
   - 끝나면 그 결과에서 [＋ 이어서 반복] (불러온 계수에서 이어서 학습) · [▶ 고른 입력 내보내기] 가 평소처럼 된다.
   - 다음 [▶ DPD 실행] 은 4 카드 모델 설정으로 새로 학습한다 (화면 칸이 저장 때와 다르면 새 모델, 같으면 같은 구조로 새로 학습).
3. 깨진 파일 · DPD 모델 파일이 아닌 것 · 더 새 프로그램이 만든 파일 (형식 버전이 높음) 은 `모델 파일을 못 읽음` 창이 뜨고 아무것도 바뀌지 않는다.

장비 없이 파일 내용을 보려면 프로그램 폴더에서 `python dpd_model_io.py 파일.npz` (요약 · 신호 정보 출력).

### 6.2 되는 모델

4 카드의 11 종 모두 (화면 이름 · 키): GMP `gmp`, GMP+꺾임 `kgmp`, 반송파별 GMP (2D) `bgmp`, GMP+반송파별 `hgmp` (Hybrid GMP), GMP+반송파별2D+DVR꺾임 `hdvr` (Hybrid DVR),
GMP 항 고르기 `omp` (OMP), 구간 GMP `sgmp`, DVR `dvr`, 신경망 `nn`, 위상정규 신경망 `pnn`, torch 신경망 `tnn`.
ILC → 모델 다듬기에서 생기는 선형 GMP · 트래핑 GMP (`LinGMPModel` · `TrapGMPModel`) 도 된다.
반송파별 3 종 (`bgmp` · `hgmp` · `hdvr`) 은 원래대로 반송파 2 개 신호에서만 만들어진다.
- `tnn` 은 torch 가 없는 PC 에서는 원래 코드대로 numpy 신경망으로 대신 학습된다. 그 모델은 numpy 신경망으로 저장되고 요약에 `torch 없어 numpy 신경망으로 대신 학습한 모델` 이 붙는다.
  torch 로 학습한 `tnn` 파일은 torch 가 있는 PC 에서만 불러온다.
- **확장 모델 (9 카드 ext_model) 은 저장하지 않는다** (`저장할 수 없는 모델 종류` 창).

### 6.3 파일 형식 (형식 이름 `pa-dpd-model`, 형식 버전 1)

numpy `.npz` (zip) 하나. numpy 만 있으면 장비 · 이 프로그램 없이 읽힌다: `np.load(파일, allow_pickle=False)`.

| 항목 | 내용 |
|---|---|
| `meta` | JSON 글자 (아래 표) |
| `a0`, `a1`, … | 모델 안의 숫자 배열 (계수 `w`, 신경망 가중치, OMP 후보 등). `meta.state` 가 이름으로 가리킨다 |
| `sig_x` | 저장 때 원래 신호 x (complex64). 불러올 때 지금 신호와 같은지 비교 (ILC 결과 저장과 같은 방식) |

| `meta` 키 | 내용 |
|---|---|
| `format`, `format_version` | `"pa-dpd-model"`, `1`. 더 높은 버전 파일은 거절한다 (옛 버전은 계속 읽게 유지) |
| `created`, `program` | 만든 시각, 만든 프로그램 버전 (`build_info`, 창 제목 끝과 같은 글) |
| `model` | `key` (gmp · kgmp …), `cls` (클래스 이름), `label` (예 GMP-ILA), `n_coef`, `K` · `M` · `L`, `fallback` |
| `train` | 학습 방법: `method` (ila · dla · ilcm …), `mu`, `iters`, `lam`, `n_fit`, `odd_only`, `g_ref` |
| `apply` | 적용 조건: `peak_lim_db` (최고값 제한), `os_factor` (모델 안 고배속 배수), `G` (목표 이득, 참고) |
| `params` | 그때 설정 값 (글자 · 숫자 · 참거짓만). **장비 주소 · 경로 · 연동 키는 뺀다** (이름에 host · addr · ip · serial · visa · gpib · port · path · dir · file · claude · key · token 등이 있는 키, 값에 주소 · 경로 모양이 있는 글) |
| `signal` | `fs`, `n` (샘플 수), `rms`, `papr_db`, `sha256_c64` (신호 지문), 신호 설정 (`sig_src` · `n_sym` · `mod` · `os` · `cfr_on` · `papr_db` …), 신호 파일은 **이름만** (`wv_name`), `ch_bw_mhz` · `adj_mhz`, 찾은 반송파 (`carriers_mhz`), 대역폭 (`bw_mhz`) |
| `extra` | `sg_dbm` (저장 때 SG), `last` (마지막 측정 결과 줄의 숫자: ACLR · EVM · Pout …), `pd_vs_last_db` (저장 계수로 만든 신호와 마지막 보낸 신호의 차이), `soft_limit` |
| `state` | 모델 객체 내용: `{"__obj__": 클래스 이름, "attrs": {속성: 값}}`. 배열은 `{"__nd__": "a3"}`, 묶음 (tuple) 은 `{"__t__": […]}`, 사전은 `{"__d__": [[키, 값], …]}`, 복소수는 `{"__c__": [re, im]}` |

- pickle 은 쓰지 않는다. 불러올 때 만드는 객체는 위 11 종의 모델 클래스뿐이다 (그 밖의 이름이 있으면 거절).
- 계산 캐시 (`_cache`, `_rot`) 와 학습 때만 쓰는 함수 (OMP · torch 의 `fw`, OMP 의 `log`) 는 저장하지 않는다 (적용에는 안 쓰임).
- GMP 계열의 '모델 안 고배속 계산' 배수는 원래 전역 설정을 따르는데, 저장할 때 그때 값으로 모델에 고정한다 → 불러온 뒤 설정이 달라도 같은 출력.
- 신호가 같은지 보는 기준: 샘플 수 같음 · 샘플레이트 차이 1 Hz 미만 · 신호 차이 -40 dB 미만 (ILC 결과 불러오기와 같은 기준). 화면 칸 (n_sym 등) 도 비교한다.
- 파일 크기: 데모 NR 신호 (n_sym 8) 로 약 1 MB (대부분 `sig_x`).
- 장비 데이터다. 실장비 PA 로 학습한 모델 파일은 벤치 밖으로 가져가지 않는다 (BENCH_CHECKLIST D).

### 6.4 다른 형식 버전이 필요해지면

`dpd_model_io.FORMAT_VERSION` 을 올리고, `_open` 에서 옛 버전을 새 모양으로 바꿔 읽는 코드를 더한다. 옛 버전 파일을 계속 읽게 테스트 (`tests/test_model_io.py`) 에 옛 파일 예를 더한다.

## 7. 테스트

```
python -m pip install -r requirements-test.txt
python -m pytest -q
```

- `-m correctness` 올바름 검증만, `-m characterization` 현재 동작 고정만, `-m "not gui"` 화면 없는 것만.
- GUI 테스트는 tkinter 와 화면이 있어야 돈다 (없으면 건너뜀). tkinter 가 다른 파이썬에 있으면 `DPD_GUI_PYTHON` 환경 변수로 그 파이썬을 알려 준다.
- 가상 화면은 벤치 모니터만큼 크게: `xvfb-run -a -s "-screen 0 1920x1200x24" python -m pytest tests`. `xvfb-run` 기본 (640x480) 이면 창이 좁아 맨 위 줄 오른쪽 [■ 긴급 정지 (Esc)] · DPD 기록 칸 버튼이 잘려 '보임' 검사가 실패한다 (원래 프로그램도 같은 창 크기에서 같음).
- 메모리가 작은 PC (4 GB) 에서는 파일별로 나눠 돌린다 (`test_model_io.py` · `test_replay.py` 는 몇 분 걸림).
- Site1 진입점 · 장비 검색 · 안전 설정: `tests/test_discovery.py` · `tests/test_safety_levels.py` (화면 없음), `tests/test_site1_gui.py` (+ `tests/gui_probe_site1.py`, 화면 필요).


## 8. 측정 캡처 저장 · 오프라인 재생 (3단계)

벤치에서 잰 PA 입력 · 출력 쌍을 파일로 남겨 두고, 나중에 장비 없이 (벤치 PC 안에서) 그 PA 를 흉내 낸 '재생 장비' 로 DPD 를 돌린다.
캡처 · 재생 모두 벤치 PC 안에서만 쓴다. **캡처 파일은 실장비 측정 데이터라 벤치 밖으로 가져가지 않는다.** 다음 단계 Surrogate PA 학습 데이터로도 쓴다.
버튼과 재생 주소는 `model_io` 스위치 (2절) 를 같이 쓴다 (따로 스위치 없음). `model_io=false` 면 [캡처 저장…] 도 없고 재생 장비도 준비되지 않아, `replay:` 주소는 '연결 못 함' 오류가 난다 (그 이름의 장비는 없으므로 실장비에 닿지 않음).

**캡처 저장**
1. DPD 를 실행한다 (한 레벨 · 파워 스윕 · 이어서 반복 · 불러온 모델 적용 무엇이든). 실행 중 측정마다 (보낸 신호, 정렬된 FSW 출력, 결과 줄) 이 메모리에 쌓인다 (실행마다 새로, 최대 12 쌍: 첫 측정 DPD OFF + 최근 11 개).
2. 끝나면 '측정 기록' 카드 제목 줄 **[캡처 저장…]** → `DPD_capture_<모델>_<날짜_시각>.npz`. 자동 저장은 없다 (누를 때만). 로그에 `캡처 저장: …` 과 재생 주소 (`replay:<파일>`) 가 나온다.
3. 파일 크기: 데모 NR 신호 (n_sym 8) 4 쌍 약 9 MB (complex64).

**재생**
1. 장비 주소 칸 (Bench 안이면 Bench [장비 설정] 의 SMW · FSW 주소) 에 `replay:<캡처 파일 전체 경로>` 를 넣는다. 예: `replay:C:\bench\captures\DPD_capture_gmp_20261203_101500.npz`.
   SMW · FSW 중 하나만 넣어도 둘 다 재생 장비가 된다 (데모 `demo` 와 같은 방식, 실장비와 섞이지 않음).
2. 주소를 넣으면 1 초 안에 **창 제목 끝에 `· ⟲ 재생 모드 (실제 장비 아님)`**, DPD 기록 칸 맨 위에 **빨간 띠 `⟲ 재생 모드: 캡처 <파일 이름> 로 만든 PA (실제 장비 아님)`** 가 뜬다. 주소를 되돌리면 사라진다.
3. 그다음은 평소처럼: [▶ DPD 실행] (새 학습), [모델 불러오기…] (저장한 모델 적용) 모두 재생 장비로 돈다. 로그 `⟲ 재생 모드: 캡처 … · PA 모델 GMP K7 M4 L2 · 맞춤 잔차 … dB`.
4. 재생 장비는 실제 장비에 연결하지 않는다: `replay:` 주소로는 SCPI 소켓을 열지 않고 (열려 하면 오류), FSW 화면 저장 · 설정 저장/불러오기는 데모처럼 동작한다. 바이어스 · 전원은 재생과 상관없다 (Bench 그대로).

**재생 장비가 하는 일** (`replay_bench.py`)
- 연결할 때 캡처의 모든 쌍으로 정방향 PA 모델 (GMP K7 M4 L2) 을 맞춘다 (데모 캡처 기준 몇 초). 입력 = 보낸 신호의 RMS 를 그때 SMW 레벨에 맞춘 것, 출력 = FSW 단위 출력.
- SMW 로 신호를 보내면 그 레벨 · 신호로 모델 출력을 만들고, 맞춤 잔차 크기의 잡음과 임의 위상 · 시작점을 더해 FSW 캡처로 돌려준다. ACLR (FSW Mod. 방식) 은 그 I/Q 로 계산한다.
- 캡처에 있던 가장 큰 입력보다 큰 입력은 그 크기에서 자른다 (배운 범위 밖, 로그 `⚠ 재생: 입력 … 샘플이 캡처 최대 입력보다 큼`).
- 주파수는 흉내 내지 않는다: 다른 주파수로 보내도 캡처 때 PA 그대로 (로그 경고). Vdd 전류도 없다 (DE · PAE 빈칸).

**조건 다름 경고** (막지 않음, 로그와 [모델 불러오기…] 묻는 창)
- 불러온 모델의 저장 때 조건 vs 지금 설정, 재생 중이면 vs 캡처 조건: 주파수, 입력 · 출력 손실, Pout 보정, 최고값 제한, 채널 폭 · 인접 간격, ACLR 읽기 방식.
- 재생 연결 때: 캡처 조건 vs 지금 설정 (`⚠ 재생 조건 다름: …`).

**캡처 파일 형식** (`pa-dpd-capture`, 형식 버전 1, `dpd_capture_io.py`): `.npz` 하나, pickle 없음, `np.load(파일, allow_pickle=False)` 로 읽힘.

| 항목 | 내용 |
|---|---|
| `meta` | JSON: `format` · `format_version` · `created` · `program` (버전) · `method` · `model_key` · `conditions` (freq_ghz · in/out_loss_db · cal_db · xloss · sg_dbm · sg_max_dbm · peak_lim_db · ch_bw/adj · aclr_src · pout_src · cap_up · iq_avg · fsw_ref/att/rbw · settle_s) · `params` (거른 설정) · `signal` (6.3 과 같음) · `G` · `pairs` (쌍마다 결과 줄 숫자: label · sg = 실제 SMW 레벨 · pin · pout · ACLR · EVM · NMSE … + rms_pd · rms_y · peak_pd) |
| `x_ref` | 원래 신호 (complex64) |
| `pd_<i>` · `y_<i>` | i 번째 측정의 보낸 신호 · 정렬된 FSW 출력 (출력 손실 · 보정 전, complex64, 같은 길이 · 같은 시간) |

장비 주소 · 시리얼 · 경로는 넣지 않는다 (6.3 과 같은 거름). 장비 없이 요약 보기: `python dpd_capture_io.py 캡처.npz`.

## 9. Surrogate PA 비교 · Simulation 모드 (4단계)

캡처 (8절) 의 PA 입력 · 출력 쌍으로 PA 모델 (Surrogate) 을 학습해 파일로 남기고, (1) 예측과 실측을 나란히 비교하고 (2) 장비 없이 그 모델만으로 DPD 를 시험한다 (Simulation 모드).
학습 · 비교 · Simulation 모두 벤치 PC 안에서만. **Surrogate 파일도 실장비 데이터로 만든 것이라 벤치 밖으로 가져가지 않는다.** 스위치는 `model_io` 를 같이 쓴다.

**비교 창** ('측정 기록' 카드 제목 줄 **[Surrogate 비교…]**, `surrogate_ui.py`)
1. [캡처 열기…] → 8절의 캡처 파일.
2. [Surrogate 학습] (화면은 안 멈춤, 데모 캡처 기준 약 50 초) 또는 [Surrogate 열기…] (저장해 둔 것).
3. 그래프 3 개 (AM/AM · AM/PM · 스펙트럼): 빨강 = DPD 전 (OFF), 파랑 = 위 칸에서 고른 DPD 후 쌍. 실선 = 실측, 점선 = Surrogate 예측.
4. 표: 쌍마다 ACLR L/U · EVM · Pout 의 실측 · 예측 · 차이 (예측 − 실측), 모델 오차 NMSE · AM/AM · AM/PM. 차이가 허용 (ACLR 1 dB · EVM 0.5 %p · Pout 0.3 dB · NMSE −30 dB · AM/AM 0.3 dB · AM/PM 2°) 보다 크면 그 줄이 빨갛고 차이 앞에 ▲.
   DPD 후 쌍의 예측 = 그 실행에서 SMW 로 보낸 신호 (같은 DPD 계수로 만든 신호) 를 같은 SMW 레벨로 Surrogate 에 넣은 출력.
5. [Surrogate 저장…] → `surrogate_<캡처 이름>.npz`. 로그에 Simulation 주소 (`sim:<파일>`) 가 나온다.

**Simulation 모드**
1. 장비 주소 칸에 `sim:<Surrogate 파일 전체 경로>` (재생의 `replay:` 와 같은 방식, 하나만 넣어도 둘 다).
2. 1 초 안에 창 제목 끝 **`· ◆ Simulation 모드 (Surrogate PA · 실제 장비 아님)`**, 기록 칸 맨 위 **보라 띠** (재생은 빨강). 장비 IDN 이 `SIM,…`.
3. 그다음은 평소처럼 [▶ DPD 실행] · [모델 불러오기…]. 실제 장비 연결 (소켓 · VISA) 은 하지 않는다. `sim:` 은 Surrogate 가 준비되기 전에도 가상 주소로만 본다.
4. 연결 때 지금 설정이 Surrogate 학습 조건과 다르면 `⚠ Simulation 조건 다름: …` (막지 않음).

**모델 고르기** (`surrogate_pa.py`): 정방향 GMP 후보 K5M3L1 · K7M4L2 · K9M4L2 · K7M6L3 를, 마지막 쌍 (가장 최근 DPD 신호) 을 빼고 맞춘 뒤 그 쌍의 ACLR 을 예측한 오차 (hold-out) 로 비교한다. 가장 작은 오차 + 0.1 dB 안에서 계수가 가장 적은 것을 고르고, 전체 쌍으로 다시 맞춘다. numpy 만 쓴다.

**파일 형식** (`pa-surrogate`, 형식 버전 1): `.npz`, pickle 없음.

| 항목 | 내용 |
|---|---|
| `meta` | JSON: `format` · `format_version` · `created` · `program` · `model` (GMP K · M · L · lam · n_coef) · `apply` (a_cap = 배운 최대 입력, noise_rel = 맞춤 잔차) · `fs` · `conditions` (캡처 조건, 주소 거름) · `signal` · `capture` (캡처 파일 이름만 · 만든 때 · 쌍 수 · 쌍 이름) · `choose` (후보별 hold-out NMSE · ACLR 오차) · `quality` (쌍마다 NMSE · AM/AM · AM/PM 오차 · ACLR · EVM · Pout 실측/예측/차이, 최악 값) |
| `w` | GMP 계수 (complex) |

장비 없이 학습 · 품질 보기: `python surrogate_pa.py 캡처.npz [저장.npz]`.

## 10. Site1 실행 방법

Site1 = 원래 PA Bench Monitor 구성 (Vdd E36155A 1 대 + 게이트 N6705C + 외부 전원 ext_psu). 바이어스 순서는 `psu_panel.py` + `ext_psu.py` 그대로다.

| 방법 | 화면 |
|---|---|
| `run_without_build_site1.bat` (= `python pa_bench_monitor_site1.py`) | 원래 Site1 + 기능 표시 스위치 · 버전 표시 · 🔎 장비 검색 탭 · 🛡 안전 설정 칸 |
| `build_exe_site1.bat` → `dist\PA-Bench-Monitor-Site1-DPD\…exe` | 위와 같음 (exe) |
| `python pa_bench_monitor.py` (예전 방법, 그대로) | 원래 Site1 (스위치 · 새 칸 없음) |

- 진입점은 `site2` 를 import 하지 않는다 → `site2.install()` 이 장비 열기를 감싸지 않고, 원래처럼 `ext_psu.attach` 가 붙는다 (GUI 테스트가 확인: `site2` 모듈이 안 올라오고 `app.ext_psu` 가 있음).
- 붙이는 순서: 원래 `BenchApp.__init__` (+ ext_psu) → `feature_ui.apply_bench` → `discovery_ui.attach` → `safety_ui.attach` → 창 제목에 `· Site1 · <버전>`. 시작 로그 `[version] PA Bench Monitor v2.5.190 · Site1 · …`.
- `bm.VERSION` · `bm.APP_NAME` 은 바꾸지 않는다 (4절과 같은 이유).
- 모든 스위치 true = 원래 Site1 화면 + 장비 검색 탭 + 안전 설정 칸 + 모델 · 캡처 버튼 (GUI 테스트로 확인. 원래 위젯은 상태가 같고, 더해진 위젯은 이 셋 밑에만 있음).
- 모델 저장/불러오기 · 캡처 저장 → `replay:` 재생 모드도 Site2 와 같이 돈다 (GUI 테스트 `test_model_io_buttons_end_to_end_site1` · `test_replay_mode_site1`).

**Site2 진입점** (`pa_bench_monitor_site2.py`, 이번 벤치): `feature_ui.apply_bench` 다음 한 줄 `feature_ui.attach_extras(self, "Site2")` 로 같은 장비 검색 탭 · 안전 설정 칸이 붙는다 (역할 제안은 Site2 역할 먼저). 벤치 구성과 코드 가정 비교는 docs/BENCH_SITE2_NOTES.md.

**숨기지 않는 것 (어떤 스위치 조합에서도, 주인 결정)**: 맨 위 바이어스 칸 (POWER 램프 · ■ 바이어스 OFF), [■ 긴급 정지 (Esc)], 전원 이상 경고 (빨간 창 · 파워서플라이 화면으로 가는 경로), 안에 OFF · 정지 버튼이 든 탭 (`feature_ui._nb_hide_unless_off`: Site1 '파워서플라이 연결 · SCPI' 탭의 [드라이버 앰프 OFF] 때문에 `bias=false` 여도 그 탭은 남음, 콘솔 `[features] 안 숨김: …`). 전류 추이 (`psu_trend`) 는 기본 보임이다. GUI 테스트가 Site1 · Site2 에서 `bias=false` 와 여러 조합으로 확인한다.

## 11. 🔎 장비 검색 탭

맨 위 모드 탭 줄의 '⚡ 파워서플라이' 오른쪽. 장비 화면 자리에 대신 보인다 (내부 화면 상태는 '장비' 그대로라 측정 종류 · 감시 한계 판단이 바뀌지 않음).

1. [🔎 검색]: VISA 목록 (GPIB · USB · TCPIP) 과 'LAN 주소' 칸 (쉼표로, 처음에는 지금 SMW · FSW · RTO IP) 에 **`*IDN?` 만** 보낸다. 시리얼 포트 (ASRL) 는 건너뛴다. SMW · FSW 는 raw socket 5025 라 VISA 목록에 안 나올 수 있어 LAN 칸으로 찾는다.
2. 표: 주소 · 경로 · 제조사 · 모델 · 시리얼 (화면에만, 파일 · 로그로 내보내지 않음) · 상태 · 제안 역할 (지금 사이트 먼저, 다른 사이트 역할도 표시) · 지금 설정 (지금 설정에 같은 주소가 있으면 그 역할 ✔) · 맨 오른쪽 **시리얼 끝 4자리** (큰 글자, '장비 뒷면/앞판 시리얼과 비교' - 명령 없이 장비를 맞추는 방법, 화면에만).
3. [식별]: 장비 앞판에 `ID n` 글자 + 삐 소리 → 3 초 뒤 글자 지움 (N6705C 는 삐만). 전원 4 종 (E3632A · E3631A · N6705C · E36155A) 은 매뉴얼 원문으로 명령을 확인하지 못해 **'(명령 미확인)'** 후보로 켠다: 보내기 전에 `SYST:ERR?` 로 남은 오류를 비우고, 글자 · 삐 뒤와 지운 뒤에 `SYST:ERR?` 로 오류를 본다. 오류가 나면 버튼 옆과 상태 줄에 '이 모델은 소리/글자 식별 안 됨' 이 뜨고 그 장비 버튼은 꺼진다 (시리얼 끝자리로 맞춤). 원문으로 확인되면 `IDENTIFY` 표의 `verified=True` (그때는 `SYST:ERR?` 없이). SMW · FSW · RTO 는 식별 끔. 출력 · 전압 · 전류 · 보호 명령은 보내지 않는다 (보내기 전에 명령마다 허용 모양 검사 - 글자 · 지움 · 삐 · `*IDN?` · `SYST:ERR?` 만, 하나라도 아니면 아무것도 안 보냄). 전압을 올리는 시험은 없다 (GaN DUT 는 게이트 0 V 에서 켜짐). 연결되어 감시 중인 장비에는 보내지 않는다.
4. '적용할 역할' 을 고르고 [고른 역할 적용…]: 바뀌는 칸 (이전 → 새 값) 을 보여 주고 확인을 받은 뒤 기존 화면 칸 (Vdd · N6705C 주소, 외부 전원 칸 + [적용], SMW · FSW · RTO IP) 에 넣고 기존 자동 저장으로 `settings.json` 에 저장한다. 장비에는 아무것도 보내지 않는다. 연결은 원래대로 [연결] 을 눌러야 한다. 지금 연결 중인 칸은 바꾸지 않는다 (연결 해제 뒤 다시).

감시 루프와 부딪히지 않게:
- 프로그램이 연결해 감시 중인 장비 (Vdd · 게이트 전원, 외부 전원, SMW · FSW 감시, RTO, DPD 연결, 따로 띄운 DPD Tester 측정 중의 SMW · FSW) 는 새 VISA 세션 · 소켓을 열지 않고 '연결됨' 으로만 표시한다. 같은 장비에 세션이 둘이면 감시 질의와 응답이 섞이거나 (GPIB: 질의 중단 · 시간 초과 → `visa_reconnect` 의 다시 연결, LAN: 다른 소켓 응답 섞임 → Bench 의 다시 맞춤) 감시 값이 끊길 수 있다. 같은 장비 판단은 GPIB 보드 + 주소, LAN 은 IP 로 (VISA 이름이 달라도 같은 IP 면 같은 장비).
- 바이어스 순서 · 바이어스 켜짐 · 전원 이상 처리 · 자동 측정 · DPD 측정 중에는 검색 · 식별을 하지 않는다. 다른 GPIB 주소라도 같은 GPIB 줄을 쓰므로 응답 없는 주소의 시간 초과 (1.5 초) 동안 Vdd 전류 읽기가 밀릴 수 있다.
- VISA 는 파워서플라이 화면이 연 자원 관리자를 쓰되 `ext_psu` · `visa_reconnect` 의 감싼 열기를 거치지 않는다 (검색용 세션이 외부 PK 연동 · 자동 다시 연결 대상이 되지 않게). 검색은 따로 쓰레드에서 돈다.

## 12. 🛡 안전 설정 칸

파워서플라이 화면 (새 배치 14절: 오른쪽 설정 쪽 맨 위 / `psu_layout=false`: 오른쪽 장비 화면 아래), 장비 탭의 SMW200A · FSW 탭 아래에 작은 칸. 왼쪽 = 장비 쪽 값 (읽기 질의만), 오른쪽 = 프로그램 쪽 값 (코드의 값, 표시만).

| 칸 | 장비 쪽 (질의) | 프로그램 쪽 |
|---|---|---|
| 파워서플라이 | E36155A: `CURR?` · `VOLT:PROT?` · `CURR:PROT:STAT?` / N6705C: 같은 질의 `(@1:4)` / 외부 전원 E3631A: `APPL? P6V` · `APPL? P25V` · `APPL? N25V`, E3632A: `CURR?` · `VOLT:PROT?` | Vdd 최대 · 전류 제한, 게이트 범위 · 전류 제한, 이상 감시 최대 Id · 급상승 (지금 측정 종류 것), 게이트 허용 오차 · 게이트 전류 최대, 외부 PK 안전 한계 · 외부 PK · 드라이버 앰프 사용 |
| SMW200A | `SOUR1:POW:LIM?` (장비 RF 레벨 상한) | SG 최대 허용 (Pulse) · SG 최대 (Mod.), DPD SG 최대 · DPD 큐 Pout 상한 (DPD 탭을 연 뒤) |
| FSW | `INP:ATT?` · `INP:ATT:AUTO?` · `DISP:TRAC:Y:RLEV?` | Ref Level 칸 · 자동 |

- 장비 값은 **연결할 때** 와 **[새로 읽기]** 때만 읽는다. 파워서플라이 · 외부 전원은 `psu_panel` 의 통신 쓰레드 (`P.worker.tasks`), SMW · FSW 는 Bench 장비 쓰레드 (`smw_w` / `fsw_w` 의 `call`) 에 일을 넣어 그 세션으로 차례로 읽는다 (감시 읽기와 섞이지 않음, 새 세션 없음).
- 바이어스 순서 · 바이어스 켜짐 (파워서플라이 칸) · 전원 이상 처리 · 자동 측정 · DPD 측정 중에는 장비 값을 읽지 않고 '프로그램 쪽 값만' 이라고 보인다.
- 질의 하나가 실패하면 그 장비는 거기서 멈춘다 (같은 장비에 실패를 이어 쌓지 않아 `visa_reconnect` 의 '2 번 실패 → 다시 연결' 을 부르지 않음). SMW · FSW 의 시간 초과는 그 통신 쓰레드가 원래 방식대로 남은 응답을 비우고 다시 맞춘다.
- `?` 로 끝나지 않는 명령은 표에 있어도 보내지 않는다. 장비 설정은 바꾸지 않는다.
- Site2 (site2 묶음): Vdd `DualPSU` 안의 E3632A 두 대 ('Vdd 앞 장비' · 'Vdd 뒤 장비': `CURR?` · `VOLT:PROT?`), 게이트 `GateMux` 안의 N6705C (CH1~4) · DRV E3631A · PK E3631A (`APPL?` 세 출력) 를 site2 가 이미 연 세션 그대로 같은 통신 쓰레드에서 읽는다 (`safety_ui.psu_parts`). 프로그램 쪽에 Site2 Vdd 앞 · 뒤 최대 · 합 상한 · PK 게이트 출력 · 게이트 배치 (CA CH · 드라이버 앰프 CH).
- '(확인 필요)' 로 적은 질의 (E36155A OVP · OCP, E3632A OVP) 는 매뉴얼 원문으로 확인하지 못했다. 장비가 모르는 명령이면 그 줄에 '읽기 실패' 가 보이고 다음 질의는 보내지 않는다 (docs/BENCH_SITE1_NOTES.md).

## 13. 새 파일

| 파일 | 역할 |
|---|---|
| `pa_bench_monitor_site1.py`, `run_without_build_site1.bat`, `build_exe_site1.bat` | Site1 진입점 · 실행 |
| `instrument_discovery.py` | 검색 (`*IDN?`) · 주소 비교 · 사이트별 역할 표 · 식별 명령표 · 적용 미리보기 (tkinter 없음) |
| `discovery_ui.py` | 🔎 장비 검색 탭 화면 |
| `safety_levels.py` | 모델별 안전 질의표 · 프로그램 값 읽기 (tkinter 없음) |
| `safety_ui.py` | 🛡 안전 설정 칸 (바깥에서 붙임) |
| `docs/BENCH_SITE1_NOTES.md` · `docs/BENCH_SITE2_NOTES.md` | 벤치에서 사람이 확인할 항목 (Site2 = 이번 벤치 구성 vs 코드 가정 표) |
| `psu_layout.py` | 파워서플라이 화면 새 배치 (14절, 바깥에서 다시 놓기만) |

## 14. 파워서플라이 화면 배치 (왼쪽 감시 · 오른쪽 설정)

주인 요청: 파워서플라이 창이 뭐가 뭔지 알아보기 어렵다 → 왼쪽에 감시, 오른쪽에 설정. 스위치 `psu_layout` (기본 켬, false = 원래 배치). Site2 · Site1 진입점 둘 다 같은 방식.

| 쪽 | 위에서부터 |
|---|---|
| 왼쪽 (감시) | POWER SUPPLY 상태 칸: 램프 · **[■ 긴급 정지]** (빨강) · 작은 [ON] [ON + 측정] **[OFF]** (빨강) · 진행 글 (이상 때 빨간 글) · 지금 장비 상태 0 ~ 4 · 이상 글 · 단계 칩 → Vdd 전류 추이 → E36155A · N6705C 화면 (전압 · 전류 · 출력 · 다이얼 · 주소 줄) |
| 오른쪽 (설정) | 🛡 안전 설정 칸 → 바이어스 설정 (기본값 · 목표 전류 · 이상 판정, 접기/펼치기) · 한 단계씩 (디버그) → 제어 잠금 · 안전 한계 → Site2 Vdd 2 대 (Site2) |

- 상태 칸은 스크롤하지 않는다 (늘 맨 위에 보임). 그 아래 장비 화면 칸과 오른쪽 설정 칸이 **따로** 스크롤된다 (마우스 휠은 마우스 아래 칸).
- 버튼 · 표시 · 입력 칸은 **원래 위젯을 다시 놓은 것** 이다 (새로 만들어 값을 복사하지 않음). [ON] · [OFF] · [■ 긴급 정지] 는 같은 명령 → 바이어스 순서 · 끄기 순서 · 전류 읽기 · 추이 · 이상 감시는 원래 그대로 돈다. 바뀐 것은 자리 · 글씨 크기 · [OFF] 색 (회색 → 빨강) 뿐이다.
- tkinter 는 위젯의 부모를 바꿀 수 없어서, 원래 부모 (또는 그 자손) 안에서 `pack(in_=…)` 으로 다시 놓는다. 그래서 원래 두 칸 (왼쪽 ON/OFF · 설정 / 오른쪽 장비 화면) 사이의 나눔 막대는 없어지고, 장비 화면 칸이 상태 칸 아래로 들어간다.
- 실패하면 바꾼 것을 모두 되돌려 원래 배치로 뜬다 (로그 `배치 바꾸지 못함: … → 원래 배치로 되돌림`).
- '파워서플라이 연결 · SCPI' 장비 탭의 Site2 주소 칸 (`site2.attach_addr_ui`) 은 그 탭 안에 그대로 있다 (다른 화면의 자식이라 옮길 수 없음). 파워서플라이 화면 안의 E36155A · N6705C 주소 줄은 각 장비 화면 위에 붙어 있어 감시 쪽에 남는다.
- N6705C 화면 안에서 채널별 [On/Off] 줄 (입력 칸 · 다이얼 포함) 을 채널 숫자 칸 **위** 로 옮겼다 (같은 칸 안 차례만). 추이 그래프 높이는 140 → 96 px.
- 창 크기별 (테스트 `test_psu_layout_window_sizes`): 1920 x 1160 은 상태 칸 · 긴급 정지 · OFF · 추이 · E36155A 숫자 · N6705C 채널별 [On/Off] 가 스크롤 없이 보이고, N6705C 채널 숫자 (전압 · 전류) 는 왼쪽 아래 칸을 조금 스크롤해야 보인다. 1600 x 900 · 1560 x 900 은 상태 칸 · 긴급 정지 · OFF · 추이 · E36155A 숫자 · E36155A [On/Off] 까지 보이고 N6705C 는 왼쪽 아래 칸을 스크롤해야 보인다. 그때 채널을 끄려면 상태 칸의 [OFF] (게이트까지 순서대로 끔) 나 맨 위 바이어스 칸의 [■ 바이어스 OFF] · [■ 긴급 정지 (Esc)] 를 쓴다.
- Site2 화면의 Vdd 장비 칸 제목 'E36155A' 는 원래 코드 (psu_panel) 의 표시다 (이번 벤치는 E3632A 두 대를 site2 가 한 대처럼 묶음). 고치지 않았다.
