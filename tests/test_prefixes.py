# -*- coding: utf-8 -*-
"""가상 장비 주소 앞글자 (replay: · sim:) 는 dpd_capture_io 한 곳에서 정하고, 순환 import 가 없다"""
import os
import subprocess
import sys

import pytest

pytestmark = pytest.mark.correctness

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_one_source():
    import dpd_capture_io as CIO
    import replay_bench
    import surrogate_pa
    assert CIO.REPLAY_PREFIX == "replay:" and CIO.SIM_PREFIX == "sim:"
    assert replay_bench.PREFIX is CIO.REPLAY_PREFIX
    assert replay_bench.SIM_PREFIX is CIO.SIM_PREFIX and surrogate_pa.PREFIX is CIO.SIM_PREFIX


def test_capture_io_imports_neither():
    src = open(os.path.join(ROOT, "dpd_capture_io.py"), encoding="utf-8").read()
    for m in ("replay_bench", "surrogate_pa", "surrogate_ui", "dpd_model_ui"):
        assert "import %s" % m not in src


@pytest.mark.parametrize("order", [("surrogate_pa", "replay_bench"), ("replay_bench", "surrogate_pa"), ("dpd_model_ui",)])
def test_import_order_fresh_process(order):
    """새 파이썬에서 어느 순서로 import 해도 됨 (순환 import 없음)"""
    code = "import sys; sys.path.insert(0, %r)\n" % ROOT + "".join("import %s\n" % m for m in order)
    code += "import dpd_capture_io as C, replay_bench as R, surrogate_pa as S\nassert R.SIM_PREFIX == S.PREFIX == C.SIM_PREFIX\n"
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
