# -*- coding: utf-8 -*-
"""pytest 공통 준비.

- 저장소 최상위를 import 경로에 넣는다 (dpd_core, dpd_engine 등은 패키지가 아니라 최상위 모듈이다).
- APPDATA 를 임시 폴더로 바꾼다. bench_link · dpd_engine 은 import 할 때 %APPDATA% 아래 경로를 정하므로
  테스트가 실제 사용자 설정 폴더 (PABenchMonitor, PADPDTester) 를 건드리지 않게 import 전에 바꿔 둔다.
"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

_APPDATA = tempfile.mkdtemp(prefix="dpdtest_appdata_")
os.environ["APPDATA"] = _APPDATA
