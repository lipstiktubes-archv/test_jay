# docs/tools — 체크리스트 그림 · PDF 다시 만들기 (개발 PC 용)

벤치 PC 에서는 쓰지 않는다. 벤치 PC 는 `docs/BENCH_CHECKLIST.pdf` 를 인쇄하고 `python tests\selfcheck.py` 만 돌린다.

| 파일 | 하는 일 |
|---|---|
| `bench_shots.py` | Site2 창을 데모 설정으로 띄워 화면을 찍고 빨간 테두리 · 번호 원을 그려 `docs/img/*.png` 로 저장 |
| `build_checklist_pdf.py` | `docs/BENCH_CHECKLIST.md` → `docs/BENCH_CHECKLIST.pdf` (A4) |

## 한글 글꼴 (저장소에 넣지 않음)

Linux 개발 PC 에 한글 글꼴이 없으면 그림의 한글이 네모로, PDF 는 만들어지지 않는다. 시스템 패키지를 깔지 않고 사용자 계정 안에만 둔다.

1. 공식 배포처 (Google Fonts 저장소, OFL 라이선스) 에서 나눔고딕 세 파일을 `~/.local/share/fonts/` 로 받는다.
   - `https://github.com/google/fonts/raw/main/ofl/nanumgothic/NanumGothic-Regular.ttf`
   - `https://github.com/google/fonts/raw/main/ofl/nanumgothic/NanumGothic-Bold.ttf`
   - `https://github.com/google/fonts/raw/main/ofl/nanumgothiccoding/NanumGothicCoding-Regular.ttf`
2. `fc-cache -f ~/.local/share/fonts` → `fc-list :lang=ko family` 에 NanumGothic 이 보이면 Tk 가 한글을 그린다.
3. (선택) 화면 코드의 글꼴 이름 '맑은 고딕' 을 나눔고딕으로 바꿔 쓰게 하려면 `~/.config/fontconfig/fonts.conf` 에 별칭을 둔다 (없어도 fontconfig 가 한글이 있는 글꼴로 대신 그림).

`.gitignore` 에 `*.ttf` · `*.otf` 가 있어 글꼴 파일이 저장소에 들어가지 않는다.

## 그림 다시 찍기

```
xvfb-run -a -s "-screen 0 1920x1200x24" .venv/bin/python docs/tools/bench_shots.py
```

- 주소는 `demo` / `DEMO` 만, 장비 검색은 가짜 장비 (`DEMO1` ~ `DEMO5`, 지어낸 시리얼). 전원은 `DEMO` 로만 연결하고 [ON] · 바이어스 ON 은 누르지 않는다.
- 화면의 임시 폴더 경로는 찍기 전에 `C:\bench\work` 로 바꾸고 상태줄을 비운다. 그래도 찍은 그림은 커밋 전에 눈으로 본다 (경로 · 주소 · 시리얼 없음).
- 데모 DPD · Surrogate 학습을 포함해 약 5 분.

## PDF 다시 만들기

PDF 도구 (reportlab) 는 저장소 가상환경 `.venv` 나 requirements.txt 에 넣지 않고 문서용 가상환경에만 깐다.

```
uv venv ~/.cache/pabm-docs-venv --python 3.12
uv pip install --python ~/.cache/pabm-docs-venv/bin/python reportlab==4.2.5
~/.cache/pabm-docs-venv/bin/python docs/tools/build_checklist_pdf.py
pdftoppm -r 60 -png docs/BENCH_CHECKLIST.pdf /tmp/chk      # 몇 쪽을 그림으로 보고 한글 · 표 · 그림 확인
```

- 나눔고딕에 없는 기호 (⚡ ⚠ ⟲ ◆ 등) 는 DejaVu Sans 로, 어느 글꼴에도 없는 그림 글자 (🔎 🔧 🛡) 는 PDF 에서만 빠진다 (마크다운에는 그대로).
- 손으로 적는 칸: 빈 칸이 있는 표 줄은 높이 20 pt, '메모' 한 칸 표는 44 pt.
