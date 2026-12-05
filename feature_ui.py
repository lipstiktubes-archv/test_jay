# -*- coding: utf-8 -*-
"""기능 표시 스위치를 화면에 적용 (tkinter) - features.py 의 값으로 탭 · 버튼 · 메뉴 · 카드를 숨김

원칙
- 화면 요소만 숨긴다 (pack_forget · grid_remove · Notebook.hide · 메뉴 항목 빼기).
  객체 생성 · 백그라운드 동작 (장비 읽기, 큐 감시, 전류 감시, 바이어스 이상 감시) 은 그대로 둔다.
- 바이어스 순서 · 안전 로직 (psu_panel, site2) 은 건드리지 않는다.
- 스위치가 모두 true 면 숨기는 것이 없다 (원래 화면 + 2단계 새 버튼 [모델 저장…] [모델 불러오기…] 뿐).
  새 버튼은 model_io=false 면 붙이지 않는다 (그때 모두 true 와 원래 화면이 완전히 같다).
- 숨기기 하나가 실패해도 프로그램은 계속 뜬다 (실패는 app.features_log 와 콘솔에 남김).

붙이는 곳: pa_bench_monitor_site2.py 의 BenchApp.__init__ 끝 (site2 화면 붙이기 다음) 에서 apply_bench(app).
DPD 탭 (pa_dpd_tester.App) 은 처음 열 때 만들어지므로 app.ensure_dpd 를 감싸 그때 apply_dpd 를 부른다.
"""
import features

MEAS_VIEWS = ("pulse", "mod")


def _log(app, msg):
    app.__dict__.setdefault("features_log", []).append(msg)
    try:
        print("[features] " + msg)
    except Exception:
        pass


def _do(app, what, fn):
    try:
        fn()
        _log(app, "숨김: " + what)
    except Exception as e:                      # 화면 요소 하나 못 숨겨도 프로그램은 계속
        _log(app, "숨기지 못함: %s (%s: %s)" % (what, type(e).__name__, e))


# ------------------------------------------------------------------ 메뉴 · 탭 도우미
def _menubar(app):
    name = app.root.cget("menu")
    return app.root.nametowidget(name) if name else None


def _cascade(menubar, label):
    end = menubar.index("end")
    for i in range(0 if end is None else end + 1):
        if menubar.type(i) == "cascade" and menubar.entrycget(i, "label") == label:
            return i, menubar.nametowidget(menubar.entrycget(i, "menu"))
    return None, None


def _menu_delete(menu, labels):
    """메뉴에서 이름이 labels 로 시작하는 항목을 뺌 → 뺀 개수. 남은 구분선이 겹치거나 끝에 있으면 정리"""
    n = 0
    end = menu.index("end")
    for i in range(0 if end is None else end, -1, -1):
        if menu.type(i) in ("command", "checkbutton", "radiobutton", "cascade"):
            lab = menu.entrycget(i, "label")
            if any(lab.startswith(t) for t in labels):
                menu.delete(i)
                n += 1
    prev_sep = True                              # 맨 앞 구분선도 지움
    i = 0
    while menu.index("end") is not None and i <= menu.index("end"):
        if menu.type(i) == "separator":
            if prev_sep:
                menu.delete(i)
                continue
            prev_sep = True
        else:
            prev_sep = False
        i += 1
    end = menu.index("end")
    if end is not None and menu.type(end) == "separator":
        menu.delete(end)
    return n


def _descendants(w):
    for c in w.winfo_children():
        yield c
        yield from _descendants(c)


def _nb_hide(nb, text_part):
    for tid in nb.tabs():
        if text_part in nb.tab(tid, "text"):
            nb.hide(tid)
            return True
    raise LookupError("탭 '%s' 없음" % text_part)


# 어떤 스위치 조합에서도 숨기지 않는 버튼 (전원 끄기 · 정지). 이런 버튼이 든 탭 · 틀은 통째로 숨기지 않는다 (주인 결정)
KEEP_WORDS = ("OFF", "정지")


def _keep_buttons(w):
    """w 안의 전원 끄기 · 정지 버튼 글 목록"""
    out = []
    for c in _descendants(w):
        try:
            if c.winfo_class() in ("Button", "TButton") and any(k in str(c.cget("text")) for k in KEEP_WORDS):
                out.append(str(c.cget("text")))
        except Exception:
            pass
    return out


def _nb_hide_unless_off(app, nb, text_part, what):
    """탭 안에 OFF · 정지 버튼이 있으면 숨기지 않고 로그만 (예: Site1 '파워서플라이 연결 · SCPI' 탭의 [드라이버 앰프 OFF])"""
    for tid in nb.tabs():
        if text_part in nb.tab(tid, "text"):
            keep = _keep_buttons(nb.nametowidget(tid))
            if keep:
                _log(app, "안 숨김: %s (안에 끄기 버튼 %s)" % (what, ", ".join("[%s]" % k for k in keep[:3])))
                return False
            break
    _do(app, what, lambda: _nb_hide(nb, text_part))
    return True


# ------------------------------------------------------------------ Bench (주 창)
def apply_bench(app, info=None):
    """BenchApp 이 다 만들어진 뒤 한 번 부름. info = features.load() 결과 (없으면 지금 읽음)"""
    info = info or features.load()
    f = info["flags"]
    app.features = f
    app.features_info = info
    _log(app, features.describe(info))
    for w in info["warnings"]:
        _log(app, "⚠ " + w)
    _hook_dpd(app, f)                            # DPD 탭은 처음 열 때 만들어짐 → 그때 새 버튼 붙이기 · DPD 쪽 숨기기
    if all(f.values()):
        return f

    # --- 탭 이동 막기: 숨긴 측정 화면으로 가라는 요청 (코드 안의 '보던 화면으로 돌아가기' 등) 은 보이는 화면으로
    def target(key):
        if key in MEAS_VIEWS and not f["bench_measure"]:
            return "dpd" if f["dpd"] else "equip"
        if key == "dpd" and not f["dpd"]:
            return "pulse" if f["bench_measure"] else "equip"
        return key                               # 장비 · 파워서플라이는 늘 갈 수 있음 (전원 이상 때 파워서플라이 화면)

    orig_set_view = app.set_view

    def set_view(key, *a, **k):
        return orig_set_view(target(key), *a, **k)
    app.set_view = set_view
    app.features_target = target

    btns = getattr(app, "view_btns", {})
    if not f["bench_measure"]:
        for k_ in MEAS_VIEWS:
            _do(app, "모드 탭 %s" % k_, btns[k_].pack_forget)

        def hide_on_measure():
            bt = app.lbl_power_lamp.master.master          # 바이어스 칸 (build_bias_tuner 의 parent) - 이 버튼 하나만 숨김
            hits = [b for b in _descendants(bt) if b.winfo_class() == "Button" and "ON + 측정" in str(b.cget("text"))]
            if len(hits) != 1:
                raise LookupError("[▶▶ ON + 측정] 버튼 %d 개" % len(hits))
            hits[0].pack_forget()
        _do(app, "바이어스 칸 [▶▶ ON + 측정] 버튼 (Bench 자동 측정 시작)", hide_on_measure)
    if not f["dpd"]:
        _do(app, "모드 탭 dpd", btns["dpd"].pack_forget)
    if not f["bias"]:
        # 맨 위 바이어스 칸 (POWER 램프 · ■ 바이어스 OFF 버튼 · 상태) 은 bias=false 여도 숨기지 않는다 (전원 끄기 · 상태 표시)
        # 파워서플라이 화면 자체도 남는다: 전원 이상 때 on_fault → show_right("psu") 로 그 화면이 열린다 (set_view 막지 않음)
        _do(app, "모드 탭 psu (파워서플라이)", btns["psu"].pack_forget)
        for k_ in ("vdd", "gate"):
            if k_ in app.chips:
                _do(app, "맨 위 표시 %s" % k_, app.chips[k_].pack_forget)
        # 이 탭에 OFF 버튼이 있으면 (Site1: 외부 전원 칸 [드라이버 앰프 OFF]) 숨기지 않는다
        _nb_hide_unless_off(app, app.nb, "파워서플라이 연결", "장비 탭 '파워서플라이 연결 · SCPI'")
    if not f["rto"]:
        _do(app, "장비 탭 'RTO2044 (전류)'", lambda: _nb_hide(app.nb, "RTO2044"))
        if "rto" in app.chips:
            _do(app, "맨 위 표시 RTO2044", app.chips["rto"].pack_forget)
        _do(app, "[▶ 전류 측정 시작] 버튼", app.btn_cur.pack_forget)
    if not f["analyzer"] and "ana" in getattr(app, "chips", {}):
        _do(app, "맨 위 표시 PA Analyzer", app.chips["ana"].pack_forget)
    mb = _menubar(app)
    if mb is not None:
        if not f["bench_records"]:
            _i, mfile = _cascade(mb, "파일")
            if mfile is not None:
                _do(app, "[파일] 메뉴 측정 기록 항목", lambda: _menu_delete(
                    mfile, ("측정 기록 엑셀", "측정 기록 CSV", "선택 행 복사", "선택 행 PA Analyzer", "측정 기록 전체 지우기")))
        gi, mgr = _cascade(mb, "그래프")
        if mgr is not None:
            if not f["analyzer"]:
                _do(app, "[그래프] 메뉴 PA Analyzer 그래프 창", lambda: _menu_delete(mgr, ("PA Analyzer",)))
            if not f["bench_records"]:
                _do(app, "[그래프] 메뉴 그래프 새 창", lambda: _menu_delete(mgr, ("그래프 새 창",)))
            if mgr.index("end") is None:
                _do(app, "빈 [그래프] 메뉴", lambda: mb.delete(gi))
    if not f["psu_trend"]:
        _do(app, "바이어스 칸 작은 전류 추이", app.mini_trend.pack_forget)
        _do(app, "파워서플라이 화면 Vdd 전류 추이", lambda: app.psu_panel.trend_cv.master.pack_forget())

    # --- 시작 화면: 숨긴 Pulse / Mod. 화면으로 뜨면 보이는 화면으로 (원래 코드도 800 ms 뒤에 DPD 화면으로 감)
    def start_view():
        v = getattr(app, "view", None)
        if v in MEAS_VIEWS and target(v) != v:
            app.set_view(target(v))
        if getattr(app, "equip_prev", None) in MEAS_VIEWS and target(app.equip_prev) != app.equip_prev:
            app.equip_prev = target(app.equip_prev)
    if not f["bench_measure"] or not f["dpd"]:
        app.root.after(850, start_view)
    try:
        app.status(features.describe(info), "#90caf9")
    except Exception:
        pass
    return f


def attach_extras(app, site):
    """장비 검색 탭 (discovery_ui) · 안전 설정 칸 (safety_ui) 붙이기 - apply_bench 다음에 부름 (Site2 진입점).
    하나가 실패해도 프로그램 시작은 막지 않음"""
    import discovery_ui
    import safety_ui
    attach_psu_layout(app)
    for name, fn in (("장비 검색", lambda: discovery_ui.attach(app, site)), ("안전 설정", lambda: safety_ui.attach(app))):
        try:
            fn()
        except Exception as e:
            _log(app, "붙이지 못함: %s (%s: %s)" % (name, type(e).__name__, e))


def attach_psu_layout(app):
    """파워서플라이 화면 새 배치 (psu_layout.py: 왼쪽 감시 · 오른쪽 설정) - 스위치 psu_layout (기본 켬).
    안전 설정 칸보다 먼저 부름 (그 칸을 오른쪽 맨 위에 두려고). 실패하면 바꾼 것을 되돌려 원래 배치로 뜸 → 시작은 계속"""
    f = getattr(app, "features", None) or features.load()["flags"]
    if not f.get("psu_layout") or getattr(app, "psu_panel", None) is None:
        return None
    try:
        import psu_layout
        return psu_layout.apply(app, log=lambda m: _log(app, m))
    except Exception as e:
        _log(app, "배치 바꾸지 못함: 파워서플라이 화면 (%s: %s)" % (type(e).__name__, e))
        return None


# ------------------------------------------------------------------ DPD 탭 (pa_dpd_tester.App)
def _hook_dpd(app, f):
    """app.ensure_dpd 를 감싸 DPD 화면이 처음 만들어질 때: model_io 버튼 붙이기 · 9 카드 / Claude 칸 숨기기
    할 일이 없으면 (model_io 끔 · 큐와 Claude 칸 보임) 감싸지 않는다"""
    if not (f.get("model_io") or not (f["dpd_queue"] and f["claude"])):
        return
    orig_ensure = app.ensure_dpd

    def ensure_dpd(*a, **k):
        new = getattr(app, "dpd", None) is None
        ok = orig_ensure(*a, **k)
        if ok and new and getattr(app, "dpd", None) is not None:
            if f.get("model_io"):
                attach_model_io(app.dpd, log_to=app)
            if not (f["dpd_queue"] and f["claude"]):
                apply_dpd(app.dpd, f, log_to=app)
        return ok
    app.ensure_dpd = ensure_dpd


def attach_model_io(dpd, log_to=None):
    """2단계 새 기능: [모델 저장…] [모델 불러오기…] 버튼 (dpd_model_ui). 실패해도 프로그램은 계속"""
    who = log_to if log_to is not None else dpd
    try:
        import dpd_model_ui
        dpd_model_ui.attach(dpd)
        _log(who, "붙임: DPD [모델 저장…] [모델 불러오기…] 버튼")
    except Exception as e:
        _log(who, "붙이지 못함: DPD 모델 저장/불러오기 버튼 (%s: %s)" % (type(e).__name__, e))


def apply_dpd(dpd, flags, log_to=None):
    """DPD 화면이 만들어진 뒤: 9 카드 (자동 실험 큐) · Claude 칸 숨기기. 큐 감시 타이머 (q_tick) 는 그대로 돈다"""
    who = log_to if log_to is not None else dpd
    cards = getattr(dpd, "cards_num", {})
    if 9 not in cards:
        _log(who, "숨기지 못함: DPD 9 카드 (cards_num[9] 없음)")
        return
    body = cards[9][1]
    if not flags["dpd_queue"]:
        _do(who, "DPD 9 카드 '자동 실험 (큐)'", body.master.pack_forget)
    if not flags["claude"]:
        # build_queue_card 의 grid 줄: 10 Claude 설명 제목 · 11 설명 글 · 12 Claude FSW 제어 제목 · 13 허용 체크 · 최소 감쇠
        def hide_claude():
            n = 0
            for row in (10, 11, 12, 13):
                for w in body.grid_slaves(row=row):
                    w.grid_remove()
                    n += 1
            if n == 0:
                raise LookupError("Claude 칸 (9 카드 10~13 줄) 없음")
        _do(who, "9 카드 'Claude 설명' · 'Claude FSW 제어' 칸", hide_claude)
