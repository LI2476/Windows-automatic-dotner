"""生成界面截图（README 配图用）。

用法：
    python screenshot.py [输出文件名] [等待毫秒]

流程：起一个原生测试窗口 -> 打开连点器 -> 真实走一遍 F8 抓点 -> 截图 -> 清理。
截出来的就是程序真正运行时的样子，没有预置假数据。
"""
from __future__ import annotations

import ctypes
import os
import struct
import subprocess
import sys
import time
import zlib
from ctypes import wintypes as wt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

user32.GetWindowDC.argtypes = [wt.HWND]
user32.GetWindowDC.restype = wt.HDC
user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
user32.PrintWindow.argtypes = [wt.HWND, wt.HDC, wt.UINT]
user32.PrintWindow.restype = wt.BOOL
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.GetWindowRect.restype = wt.BOOL

gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
gdi32.CreateCompatibleDC.restype = wt.HDC
gdi32.CreateCompatibleBitmap.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int]
gdi32.CreateCompatibleBitmap.restype = wt.HBITMAP
gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi32.SelectObject.restype = wt.HGDIOBJ
gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wt.HDC]
gdi32.GetDIBits.argtypes = [wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT, ctypes.c_void_p,
                            ctypes.c_void_p, wt.UINT]
gdi32.GetDIBits.restype = ctypes.c_int


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
        ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG),
        ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD),
        ("biClrImportant", wt.DWORD),
    ]


def grab(hwnd: int, width: int, height: int) -> bytes:
    """用 PrintWindow 把窗口画面抓成 RGB 字节（窗口被遮挡也能抓）。"""
    window_dc = user32.GetWindowDC(hwnd)
    mem_dc = gdi32.CreateCompatibleDC(window_dc)
    bitmap = gdi32.CreateCompatibleBitmap(window_dc, width, height)
    old = gdi32.SelectObject(mem_dc, bitmap)
    try:
        ok = False
        for flag in (2, 0):          # PW_RENDERFULLCONTENT 优先
            if user32.PrintWindow(hwnd, mem_dc, flag):
                ok = True
                break
        if not ok:
            raise RuntimeError("PrintWindow 失败")
        header = BITMAPINFOHEADER()
        header.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        header.biWidth = width
        header.biHeight = -height   # 负数 = 自上而下
        header.biPlanes = 1
        header.biBitCount = 32
        header.biCompression = 0
        buffer = ctypes.create_string_buffer(width * height * 4)
        got = gdi32.GetDIBits(mem_dc, bitmap, 0, height, buffer,
                              ctypes.byref(header), 0)
        if not got:
            raise RuntimeError("GetDIBits 失败")
        raw = buffer.raw
        rgb = bytearray(width * height * 3)
        rgb[0::3] = raw[2::4]
        rgb[1::3] = raw[1::4]
        rgb[2::3] = raw[0::4]
        return bytes(rgb)
    finally:
        gdi32.SelectObject(mem_dc, old)
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(hwnd, window_dc)


def write_png(path: str, width: int, height: int, rgb: bytes) -> None:
    stride = width * 3
    raw = bytearray()
    for row in range(height):
        raw.append(0)
        start = row * stride
        raw += rgb[start:start + stride]

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 6))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as handle:
        handle.write(png)


def main() -> None:
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "ui.png")
    wait = int(sys.argv[2]) if len(sys.argv) > 2 else 500

    import autoclicker as ac

    count_file = os.path.join(HERE, "_shot_count.txt")
    meta_file = os.path.join(HERE, "_shot_meta.txt")
    for path in (count_file, meta_file):
        try:
            os.remove(path)
        except OSError:
            pass

    target = subprocess.Popen(
        [sys.executable, os.path.join(HERE, "test_native_target.py"), count_file, meta_file])

    try:
        for _ in range(200):
            if os.path.exists(meta_file) and open(meta_file, encoding="utf-8").read().strip():
                break
            time.sleep(0.05)
        hwnd, cx, cy = (int(v) for v in open(meta_file, encoding="utf-8").read().split())

        app = ac.AutoClickerApp()
        app.points.clear()
        app._refresh_tree()
        screen_w = user32.GetSystemMetrics(0) or 1920
        screen_h = user32.GetSystemMetrics(1) or 1080
        app.update_idletasks()
        win_w = max(app.winfo_reqwidth(), 776)
        win_h = max(app.winfo_reqheight(), 879)
        pos_x = max(0, min(screen_w - win_w - 8, 940))
        pos_y = max(0, min(screen_h - win_h - 8, 20))
        app.geometry(f"+{pos_x}+{pos_y}")
        app.interval_var.set("50")
        app.update()

        # 真实抓一个点位：把光标放到目标窗口里的位置，再走 F8 那条入口
        pt = wt.POINT(cx + 40, cy + 28)
        user32.ClientToScreen(hwnd, ctypes.byref(pt))
        user32.SetCursorPos(pt.x, pt.y)
        time.sleep(0.15)
        app._fire_hotkey("capture")
        deadline = time.time() + 4.5
        while time.time() < deadline:
            app.update()
            time.sleep(0.01)

        def shoot() -> None:
            app.update_idletasks()
            app.update()
            frame = int(app.wm_frame(), 16)
            user32.ShowWindow(frame, 9)
            user32.SetWindowPos(frame, wt.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040)
            user32.BringWindowToTop(frame)
            user32.SetForegroundWindow(frame)
            app.update()
            time.sleep(0.3)
            app.update()
            rect = wt.RECT()
            user32.GetWindowRect(frame, ctypes.byref(rect))
            width, height = rect.right - rect.left, rect.bottom - rect.top
            write_png(out, width, height, grab(frame, width, height))
            print(f"截图已保存: {out} ({width}x{height}) 位置 {rect.left},{rect.top}")
            app._closing = True
            app._hk.stop()
            app.destroy()

        app.after(wait, shoot)
        app.mainloop()
    finally:
        target.terminate()
        for path in (count_file, meta_file):
            try:
                os.remove(path)
            except OSError:
                pass


if __name__ == "__main__":
    main()
