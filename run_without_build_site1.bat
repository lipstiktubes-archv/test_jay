@echo off
cd /d %~dp0
REM Site1 (E36155A + N6705C + external PSU) - DPD-only branch entry (feature switches, version, instrument search, safety box)
REM First time only:  python -m pip install openpyxl PySide6 matplotlib numpy pyvisa
REM Original program without these additions:  python pa_bench_monitor.py
python pa_bench_monitor_site1.py
if errorlevel 1 pause
