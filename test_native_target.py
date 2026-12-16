# -*- coding: utf-8 -*-
"""原生 Win32 目标窗口（独立进程），用于验证跨进程 PostMessage 投递。"""
import ctypes
import sys
from ctypes import wintypes as wt

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
WPARAM, LPARAM = ctypes.c_size_t, ctypes.c_ssize_t

WM_LBUTTONDOWN, WM_RBUTTONDOWN, WM_MBUTTONDOWN = 0x0201, 0x0204, 0x0207
WM_CLOSE, WM_DESTROY = 0x0010, 0x0002

count_file, meta_file = sys.argv[1], sys.argv[2]
counts = {"l": 0, "r": 0, "m": 0}

WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT, WPARAM, LPARAM)


def flush():
    with open(count_file, "w", encoding="utf-8") as h:
        h.write(f"{counts['l']} {counts['r']} {counts['m']}")


def proc(hwnd, msg, wp, lp):
    if msg == WM_LBUTTONDOWN:
        counts["l"] += 1
        flush()
    elif msg == WM_RBUTTONDOWN:
        counts["r"] += 1
        flush()
    elif msg == WM_MBUTTONDOWN:
        counts["m"] += 1
        flush()
    elif msg == WM_CLOSE:
        user32.DestroyWindow(hwnd)
        return 0
    elif msg == WM_DESTROY:
        user32.PostQuitMessage(0)
        return 0
    return user32.DefWindowProcW(hwnd, msg, wp, lp)


wndproc = WNDPROC(proc)
hinst = kernel32.GetModuleHandleW(None)
user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, WPARAM, LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t


class WNDCLASS(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
                ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR)]


wc = WNDCLASS(0, wndproc, 0, 0, hinst, None, None, None, None, "NativeCrossProcTarget")
user32.RegisterClassW(ctypes.byref(wc))
hwnd = user32.CreateWindowExW(0, "NativeCrossProcTarget", "NativeCrossProcTarget",
                              0x00CF0000, 300, 300, 360, 240, None, None, hinst, None)
user32.ShowWindow(hwnd, 5)
user32.SetWindowPos(hwnd, wt.HWND(-1), 300, 300, 360, 240, 0x0010 | 0x0040)  # TOPMOST
user32.UpdateWindow(hwnd)
flush()
with open(meta_file, "w", encoding="utf-8") as h:
    h.write(f"{hwnd} 40 40")

msg = wt.MSG()
while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
    user32.TranslateMessage(ctypes.byref(msg))
    user32.DispatchMessageW(ctypes.byref(msg))
