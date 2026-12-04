# -*- coding: utf-8 -*-
"""안전 레벨 표시 - 장비 쪽 값 (읽기 질의만) · 프로그램 쪽 값 (코드의 값을 읽어 표시만). 화면 (tkinter) 없이 쓰는 부분

장비 쪽: 모델별 SCPI 질의 표. 모두 '?' 로 끝나는 읽기 명령이며 설정을 바꾸지 않는다 (is_query_only 로 검사).
  질의 하나가 실패하면 그 장비는 거기서 멈춘다 (같은 장비에 실패를 이어서 쌓지 않음 → visa_reconnect 의 '2 번 실패 → 다시 연결' 을 부르지 않게).
프로그램 쪽: psu_panel 의 안전 한계 · 이상 감시 기준, ext_psu 의 외부 PK 한계, Bench 의 SG 최대, DPD 의 SG 최대 · Pout 상한.
  값을 읽기만 하고 바꾸지 않는다.
"""
import re
import socket

from instrument_discovery import model_key

# 모델 → [(표시 이름, 질의, 근거)]. {ch} 는 채널 목록 (@1:4)
QUERIES = {
    "E36155A": [
        ("전류 제한 (설정)", "CURR?", "psu_panel 이 이미 읽는 질의 (read_job)"),
        ("OVP 레벨", "VOLT:PROT?", "Keysight E36150 Series Programming Guide, SOURce:VOLTage:PROTection (확인 필요)"),
        ("OCP 켬", "CURR:PROT:STAT?", "Keysight E36150 Series Programming Guide, SOURce:CURRent:PROTection:STATe (확인 필요)"),
    ],
    "N6705C": [
        ("전류 제한 CH1~4", "CURR? (@1:4)", "psu_panel 이 이미 읽는 질의 (read_job, 채널 목록)"),
        ("OVP 레벨 CH1~4", "VOLT:PROT? (@1:4)", "Keysight N6705 Programmer's Reference, [SOURce:]VOLTage:PROTection[:LEVel]"),
        ("OCP 켬 CH1~4", "CURR:PROT:STAT? (@1:4)", "Keysight N6705 Programmer's Reference, [SOURce:]CURRent:PROTection:STATe"),
    ],
    "E3631A": [
        ("+6V 설정 (V, A)", "APPL? P6V", "Keysight E3631A User's Guide 4장, APPLy? {P6V|P25V|N25V} (OVP 없는 모델)"),
        ("+25V 설정 (V, A)", "APPL? P25V", "같음"),
        ("-25V 설정 (V, A)", "APPL? N25V", "같음"),
    ],
    "E3632A": [
        ("전류 제한 (설정)", "CURR?", "Keysight E3632A User's Guide 4장, CURRent? "),
        ("OVP 레벨", "VOLT:PROT?", "Keysight E3632A User's Guide 4장, VOLTage:PROTection? (확인 필요)"),
    ],
    "SMW200A": [
        ("RF 레벨 상한 (장비)", "SOUR1:POW:LIM?", "R&S SMW200A User Manual, SOURce:POWer:LIMit[:AMPLitude]"),
    ],
    "FSW": [
        ("입력 감쇠 (dB)", "INP:ATT?", "R&S FSW User Manual, INPut:ATTenuation"),
        ("감쇠 자동", "INP:ATT:AUTO?", "R&S FSW User Manual, INPut:ATTenuation:AUTO"),
        ("Ref Level (dBm)", "DISP:TRAC:Y:RLEV?", "R&S FSW User Manual, DISPlay:TRACe:Y:RLEVel"),
    ],
}


def is_query_only(cmd):
    """읽기 질의만 (명령 머리가 ? 로 끝남 · 한 줄 · ; 없음)"""
    c = str(cmd).strip()
    if not c or ";" in c or "\n" in c:
        return False
    head = c.split()[0]
    return head.endswith("?")


def queries_for(model):
    return list(QUERIES.get(model_key(model), []))


def read_device(inst, model):
    """장비에서 표의 질의를 차례로 → [(이름, 값 글자)] · 실패하면 그 줄에 '읽기 실패' 넣고 멈춤.
    socket.timeout · TimeoutError 는 다시 올림 (SMW · FSW 통신 스레드가 남은 응답을 비우고 다시 맞추게)"""
    out = []
    qs = queries_for(model)
    if not qs:
        return [("장비 값", "이 모델은 질의표 없음 (%s)" % (model or "모름"))]
    for name, cmd, _src in qs:
        if not is_query_only(cmd):                     # 표가 잘못돼도 쓰기 명령은 안 보냄
            out.append((name, "보내지 않음 (질의가 아님)"))
            break
        try:
            out.append((name, str(inst.query(cmd)).strip()))
        except (TimeoutError, socket.timeout):
            out.append((name, "응답 없음"))
            raise
        except Exception as e:
            out.append((name, "읽기 실패 (%s)" % str(e)[:40]))
            break
    return out


# ------------------------------------------------------------------ 프로그램 쪽 값 (읽기만)


def _get(var):
    try:
        return str(var.get()).strip()
    except Exception:
        return ""


def psu_program_values(P):
    """psu_panel.App → [(이름, 값)] - 안전 한계 · 이상 감시 기준 (지금 측정 종류 것)"""
    out = []
    lim = getattr(P, "lim", {}) or {}
    out.append(("Vdd 최대 (프로그램 한계)", "%s V" % _get(lim.get("vdd_max"))))
    out.append(("Vdd 전류 제한 (프로그램)", "%s A" % _get(lim.get("vdd_imax"))))
    out.append(("게이트 범위", "%s ~ %s V" % (_get(lim.get("g_min")), _get(lim.get("g_max")))))
    out.append(("게이트 전류 제한", "%s A" % _get(lim.get("g_imax"))))
    try:
        pre = P.lim_prefix()
    except Exception:
        pre = ""
    tag = {"": "Pulse", "mod_": "Mod.", "dpd_": "DPD"}.get(pre, pre)
    try:
        imax = P.sqf(pre + "imax", P.sqf("imax", 1.5))
        pct = P.sqf(pre + "spike_pct", P.sqf("spike_pct", 50))
        ma = P.sqf(pre + "spike_ma", P.sqf("spike_ma", 100))
        out.append(("이상 감시 최대 Id (%s)" % tag, "%g A" % imax))
        out.append(("이상 감시 급상승 (%s)" % tag, "+%g %% 그리고 +%g mA" % (pct, ma)))
        out.append(("게이트 허용 오차 · 게이트 전류 최대", "%g V · %g mA" % (P.sqf("gtol", 0.05), P.sqf("gimax", 5))))
    except Exception as e:
        out.append(("이상 감시 기준", "읽기 실패 (%s)" % e))
    return out


def ext_program_values(app):
    """ext_psu (Site1 외부 전원) 설정 → [(이름, 값)] (없으면 빈 목록)"""
    ext = getattr(app, "ext_psu", None)
    if ext is None:
        return []
    try:
        c = ext.cfg()
        lo, hi = ext.pk_lims()
    except Exception:
        return []
    out = [("외부 PK 안전 한계", "%g ~ %g V" % (lo, hi))]
    pk = (c.get("pk_addr") or "").strip()
    out.append(("외부 PK 게이트", ("%s %s" % (pk, c.get("pk_out", ""))) if pk else "안 씀"))
    out.append(("드라이버 앰프 전원", ("%s %s (ON/OFF 만)" % (c.get("da_addr", ""), c.get("da_out", ""))) if c.get("da_use") else "안 씀"))
    return out


def site2_program_values():
    """site2 (Site2 진입점에서만 올라옴) 의 Vdd 두 대 한계 · 게이트 배치 → [(이름, 값)]. 없으면 빈 목록. 읽기만"""
    import sys
    s2 = sys.modules.get("site2")
    if s2 is None or not getattr(getattr(sys.modules.get("psu_panel"), "Visa", None), "_site2", False):
        return []
    out = []
    try:
        vm = list(getattr(s2, "VMAX", []))
        out.append(("Site2 Vdd 앞 · 뒤 장비 최대 (직렬)", "%s V · %s V" % (vm[0], vm[1]) if len(vm) == 2 else "?"))
        out.append(("Site2 Vdd 합 상한", "%s V" % getattr(s2, "VSUM", "?")))
        out.append(("Site2 PK 게이트 출력", {"P6V": "E3631A (2) +6V", "P25V": "E3631A (2) +25V"}.get(
            getattr(s2, "PK_OUT", ""), str(getattr(s2, "PK_OUT", "")))))
        g = getattr(s2, "CURRENT_GATE", None)
        if g is not None:
            out.append(("Site2 게이트 배치", "DRV = E3631A (1) +6V · CA = N6705C CH%s · PK = E3631A (2) · 드라이버 앰프 = N6705C CH%s"
                        % (getattr(g, "ca_ch", "?"), getattr(g, "da_ch", "?"))))
    except Exception as e:
        out.append(("Site2 값", "읽기 실패 (%s)" % e))
    return out


def smw_program_values(app):
    out = []
    for name, attr in (("SG 최대 허용 (Pulse)", "var_smw_max"), ("SG 최대 (Mod.)", "var_mod_max")):
        v = getattr(app, attr, None)
        if v is not None:
            out.append((name, "%s dBm" % _get(v)))
    d = getattr(app, "dpd", None)
    v = getattr(d, "v", None) if d is not None else None
    if isinstance(v, dict):
        if "sg_max_dbm" in v:
            out.append(("DPD SG 최대", "%s dBm" % _get(v["sg_max_dbm"])))
        if "q_pcap" in v:
            out.append(("DPD 큐 Pout 상한", "%s dBm" % _get(v["q_pcap"])))
    else:
        out.append(("DPD SG 최대 · Pout 상한", "DPD 탭을 열면 보임"))
    return out


def fsw_program_values(app):
    out = []
    v = getattr(app, "var_fsw_rlev", None)
    if v is not None:
        out.append(("Ref Level (프로그램 칸)", "%s dBm" % _get(v)))
    v = getattr(app, "var_fsw_rlev_auto", None)
    if v is not None:
        out.append(("Ref Level 자동", "켬" if v.get() else "끔"))
    return out


def fmt(rows):
    return "\n".join("%s: %s" % (a, b) for a, b in rows)


def short_model(idn):
    m = re.sub(r"\s*\(.*?\)", "", (str(idn).split(",") + ["", ""])[1]).strip()
    return m
