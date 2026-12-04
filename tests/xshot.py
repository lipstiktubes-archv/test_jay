# -*- coding: utf-8 -*-
"""테스트용 화면 찍기 (Linux X 서버 · Xvfb) - 새 패키지 없이 libX11 (ctypes) + zlib 로 PNG.
grab(widget, path): 위젯이 있는 창 영역을 루트 창에서 잘라 저장. 안 되면 예외 (부르는 쪽이 건너뜀)"""
import ctypes
import ctypes.util
import os
import struct
import zlib

import numpy as np


class _XImage(ctypes.Structure):
    _fields_ = [("width", ctypes.c_int), ("height", ctypes.c_int), ("xoffset", ctypes.c_int), ("format", ctypes.c_int),
                ("data", ctypes.c_void_p), ("byte_order", ctypes.c_int), ("bitmap_unit", ctypes.c_int),
                ("bitmap_bit_order", ctypes.c_int), ("bitmap_pad", ctypes.c_int), ("depth", ctypes.c_int),
                ("bytes_per_line", ctypes.c_int), ("bits_per_pixel", ctypes.c_int),
                ("red_mask", ctypes.c_ulong), ("green_mask", ctypes.c_ulong), ("blue_mask", ctypes.c_ulong)]


def _png(path, rgb):
    h, w, _ = rgb.shape
    raw = b"".join(b"\x00" + rgb[i].tobytes() for i in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def grab(widget, path):
    top = widget.winfo_toplevel()
    top.update()
    x, y, w, h = top.winfo_rootx(), top.winfo_rooty(), top.winfo_width(), top.winfo_height()
    X = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
    X.XOpenDisplay.restype = ctypes.c_void_p
    X.XOpenDisplay.argtypes = [ctypes.c_char_p]
    X.XDefaultRootWindow.restype = ctypes.c_ulong
    X.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
    X.XGetImage.restype = ctypes.POINTER(_XImage)
    X.XGetImage.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint,
                            ctypes.c_ulong, ctypes.c_int]
    X.XDestroyImage = getattr(X, "XDestroyImage", None)
    X.XCloseDisplay.argtypes = [ctypes.c_void_p]
    d = X.XOpenDisplay(os.environ.get("DISPLAY", "").encode() or None)
    if not d:
        raise RuntimeError("X 디스플레이를 못 엶")
    try:
        im = X.XGetImage(d, X.XDefaultRootWindow(d), x, y, w, h, 0xffffffff, 2)     # 2 = ZPixmap
        if not im:
            raise RuntimeError("XGetImage 실패")
        r = im.contents
        if r.bits_per_pixel != 32:
            raise RuntimeError("32 비트 화면만 (지금 %d)" % r.bits_per_pixel)
        buf = ctypes.string_at(r.data, r.bytes_per_line * r.height)
        a = np.frombuffer(buf, np.uint8).reshape(r.height, r.bytes_per_line)[:, :w * 4].reshape(h, w, 4)
        rgb = np.ascontiguousarray(a[:, :, [2, 1, 0]])                               # BGRX → RGB (리틀 엔디언)
    finally:
        X.XCloseDisplay(d)
    _png(path, rgb)
    return path
