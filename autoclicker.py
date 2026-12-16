# -*- coding: utf-8 -*-
"""
连点器 AutoClicker v1.0
====================================================================
功能
    * 后台鼠标消息点击：直接向目标窗口投递 WM_LBUTTONDOWN / UP，
      不移动、不占用真实鼠标，目标窗口可以最小化 / 在后台
    * 自定义点击位置：F8 抓取鼠标当前所在的窗口和被点位置（客户区坐标，
      窗口移动后坐标依然有效）
    * 多点循环：可添加任意多个点位，按顺序依次点击，或随机点
    * 速度可调：间隔毫秒 + 随机浮动，实时显示预估次数/秒
    * 不限时长：次数上限 / 时长上限填 0 = 一直点到你按 F6 停止
    * 全局热键：F6 开始/停止、F7 暂停/继续、F8 抓取点位
    * 前台模拟模式：需要真实鼠标点击时切换（会移动光标）
    * 配置与点位自动保存到 autoclicker_config.json

运行
    python autoclicker.py          （带控制台，便于看报错）
    pythonw autoclicker.py         （无控制台窗口，日常使用）
    或直接双击 启动连点器.bat

注意
    目标程序若以管理员权限运行，本程序也必须以管理员权限运行，
    否则系统会拦截消息投递（界面日志里会提示 PostMessage 失败）。
====================================================================
"""

from __future__ import annotations

import ctypes
import json
import os
import queue
import random
import sys
import threading
import time
import traceback
from ctypes import wintypes as wt
from dataclasses import asdict, dataclass, field

import tkinter as tk
from tkinter import font as tkfont
from tkinter import messagebox, ttk

APP_NAME = "连点器 AutoClicker"
APP_VERSION = "1.0"
CONFIG_NAME = "autoclicker_config.json"

FONT_FAMILY = "Microsoft YaHei UI"

# ====================================================================
# Win32
# ====================================================================
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
try:
    winmm = ctypes.WinDLL("winmm")
except OSError:  # pragma: no cover
    winmm = None

WPARAM = ctypes.c_size_t
LPARAM = ctypes.c_ssize_t

# --- 窗口消息 ---
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN, WM_LBUTTONUP, WM_LBUTTONDBLCLK = 0x0201, 0x0202, 0x0203
WM_RBUTTONDOWN, WM_RBUTTONUP, WM_RBUTTONDBLCLK = 0x0204, 0x0205, 0x0206
WM_MBUTTONDOWN, WM_MBUTTONUP, WM_MBUTTONDBLCLK = 0x0207, 0x0208, 0x0209

MK_LBUTTON, MK_RBUTTON, MK_MBUTTON = 0x0001, 0x0002, 0x0010

SMTO_NORMAL, SMTO_ABORTIFHUNG = 0x0000, 0x0002
GA_ROOT = 2

# --- SendInput ---
INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x0002, 0x0004
MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP = 0x0008, 0x0010
MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP = 0x0020, 0x0040
MOUSEEVENTF_ABSOLUTE, MOUSEEVENTF_VIRTUALDESK = 0x8000, 0x4000

SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN = 76, 77
SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 78, 79

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

# --- 函数原型 ---
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, WPARAM, LPARAM]
user32.PostMessageW.restype = wt.BOOL
user32.SendMessageTimeoutW.argtypes = [wt.HWND, wt.UINT, WPARAM, LPARAM,
                                       wt.UINT, wt.UINT, ctypes.POINTER(ctypes.c_size_t)]
user32.SendMessageTimeoutW.restype = ctypes.c_ssize_t
user32.WindowFromPoint.argtypes = [wt.POINT]
user32.WindowFromPoint.restype = wt.HWND
user32.GetAncestor.argtypes = [wt.HWND, wt.UINT]
user32.GetAncestor.restype = wt.HWND
user32.IsWindow.argtypes = [wt.HWND]
user32.IsWindow.restype = wt.BOOL
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsWindowVisible.restype = wt.BOOL
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int
user32.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.GetClientRect.restype = wt.BOOL
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.GetWindowRect.restype = wt.BOOL
user32.ScreenToClient.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
user32.ScreenToClient.restype = wt.BOOL
user32.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
user32.ClientToScreen.restype = wt.BOOL
user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
user32.GetCursorPos.restype = wt.BOOL
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wt.HWND
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.SetForegroundWindow.restype = wt.BOOL
user32.IsIconic.argtypes = [wt.HWND]
user32.IsIconic.restype = wt.BOOL
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.ShowWindow.restype = wt.BOOL
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
user32.RegisterHotKey.restype = wt.BOOL
user32.UnregisterHotKey.argtypes = [wt.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wt.BOOL
user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
user32.GetMessageW.restype = wt.BOOL
user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.PostThreadMessageW.restype = wt.BOOL
kernel32.GetCurrentThreadId.argtypes = []
kernel32.GetCurrentThreadId.restype = wt.DWORD
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int
user32.SendInput.argtypes = [wt.UINT, ctypes.c_void_p, ctypes.c_int]
user32.SendInput.restype = wt.UINT
user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wt.UINT]

kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD,
                                                wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
kernel32.QueryFullProcessImageNameW.restype = wt.BOOL


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


# --------------------------------------------------------------------
# 小工具
# --------------------------------------------------------------------
def enable_dpi_awareness() -> None:
    """让进程使用物理像素坐标，避免高 DPI 下抓点偏移。"""
    try:
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except Exception:
        pass
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass


def system_dpi() -> int:
    try:
        dpi = user32.GetDpiForSystem()
        if dpi:
            return int(dpi)
    except Exception:
        pass
    return 96


def window_text(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, 512)
    return buf.value


def window_class(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def window_pid(hwnd: int) -> int:
    pid = wt.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def process_path(pid: int) -> str:
    if not pid:
        return ""
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        size = wt.DWORD(1024)
        buf = ctypes.create_unicode_buffer(1024)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return buf.value
        return ""
    finally:
        kernel32.CloseHandle(handle)


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def make_lparam(x: int, y: int) -> int:
    return ((y & 0xFFFF) << 16) | (x & 0xFFFF)


def client_size(hwnd: int) -> tuple[int, int]:
    rect = wt.RECT()
    if user32.GetClientRect(hwnd, ctypes.byref(rect)):
        return max(0, rect.right - rect.left), max(0, rect.bottom - rect.top)
    return 0, 0


def _mouse_input(flags: int, dx: int = 0, dy: int = 0, data: int = 0) -> INPUT:
    inp = INPUT()
    inp.type = INPUT_MOUSE
    inp.mi = MOUSEINPUT(dx, dy, data, flags, 0, 0)
    return inp


def send_mouse_input(flags: int, dx: int = 0, dy: int = 0) -> bool:
    inp = _mouse_input(flags, dx, dy)
    return user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT)) == 1


def screen_to_absolute(x: int, y: int) -> tuple[int, int]:
    vx = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    vy = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    vw = max(1, user32.GetSystemMetrics(SM_CXVIRTUALSCREEN))
    vh = max(1, user32.GetSystemMetrics(SM_CYVIRTUALSCREEN))
    ax = int(round((x - vx) * 65535 / max(1, vw - 1)))
    ay = int(round((y - vy) * 65535 / max(1, vh - 1)))
    return max(0, min(65535, ax)), max(0, min(65535, ay))


# ====================================================================
# 点位 / 配置
# ====================================================================
@dataclass
class ClickPoint:
    """一个点击点位。x/y 为 hwnd 客户区坐标，rx/ry 为顶层窗口客户区坐标。"""
    hwnd: int
    root: int
    x: int
    y: int
    rx: int = 0
    ry: int = 0
    sx: int = 0
    sy: int = 0
    title: str = ""
    cls: str = ""
    exe: str = ""
    pid: int = 0

    @property
    def short_title(self) -> str:
        name = self.title or window_text(self.hwnd) or "(无标题)"
        return name if len(name) <= 26 else name[:25] + "…"

    @property
    def exe_name(self) -> str:
        return os.path.basename(self.exe) if self.exe else ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "ClickPoint":
        kwargs = {}
        for key, value in cls.__dataclass_fields__.items():
            default = value.default
            kwargs[key] = type(default)(data.get(key, default)) if isinstance(default, int) \
                else data.get(key, default)
        return cls(**kwargs)


DEFAULTS = {
    "interval_ms": 100.0,
    "jitter_pct": 0.0,
    "hold_ms": 0.0,
    "max_clicks": 0,
    "max_seconds": 0.0,
    "button": "left",
    "mode": "background",
    "sync": False,
    "move_first": True,
    "to_root": False,
    "restore_cursor": True,
    "activate": True,
    "order": "sequence",
    "capture_minimize": True,
}


def config_path() -> str:
    base = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(base, CONFIG_NAME)
    try:
        with open(path, "a", encoding="utf-8"):
            pass
        return path
    except OSError:
        return os.path.join(os.environ.get("TEMP", base), CONFIG_NAME)


# ====================================================================
# 点击原语
# ====================================================================
BUTTONS = {
    "left": (WM_LBUTTONDOWN, WM_LBUTTONUP, MK_LBUTTON,
             MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
    "right": (WM_RBUTTONDOWN, WM_RBUTTONUP, MK_RBUTTON,
              MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
    "middle": (WM_MBUTTONDOWN, WM_MBUTTONUP, MK_MBUTTON,
               MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
}


def post_message(hwnd: int, msg: int, wparam: int, lparam: int, sync: bool = False) -> bool:
    if sync:
        result = ctypes.c_size_t(0)
        ret = user32.SendMessageTimeoutW(hwnd, msg, wparam, lparam,
                                         SMTO_ABORTIFHUNG, 150, ctypes.byref(result))
        return bool(ret)
    return bool(user32.PostMessageW(hwnd, msg, wparam, lparam))


def _target_hwnd(cfg: dict, point: ClickPoint) -> tuple[int, int, int]:
    """返回 (实际发送的窗口句柄, 客户区x, 客户区y)。"""
    if cfg.get("to_root") and point.root:
        return point.root, point.rx, point.ry
    return point.hwnd, point.x, point.y


def click_background(cfg: dict, point: ClickPoint, cancel: "threading.Event | None" = None) -> tuple[bool, str]:
    hwnd, x, y = _target_hwnd(cfg, point)
    if not hwnd or not user32.IsWindow(hwnd):
        return False, f"目标窗口已关闭或句柄失效：{point.short_title}"
    width, height = client_size(hwnd)
    if width <= 0 or height <= 0:
        return False, "目标窗口不可见或尺寸为 0（已隐藏/最小化到 0x0），该窗口不接受后台点击，请先还原它"
    if not (-2 <= x <= width + 2 and -2 <= y <= height + 2):
        # 只在越界时提醒，坐标仍会发送
        pass

    lparam = make_lparam(x, y)
    sync = bool(cfg.get("sync"))
    if cfg.get("move_first"):
        post_message(hwnd, WM_MOUSEMOVE, 0, lparam, sync)

    hold = max(0.0, float(cfg.get("hold_ms", 0.0))) / 1000.0
    if cfg.get("button") == "double":
        ok = post_message(hwnd, WM_LBUTTONDOWN, MK_LBUTTON, lparam, sync)
        ok = post_message(hwnd, WM_LBUTTONUP, 0, lparam, sync) and ok
        if hold:
            time.sleep(hold)
        ok = post_message(hwnd, WM_LBUTTONDBLCLK, MK_LBUTTON, lparam, sync) and ok
        ok = post_message(hwnd, WM_LBUTTONUP, 0, lparam, sync) and ok
        return (True, "") if ok else (False, "消息投递被系统拒绝（试试以管理员身份运行）")

    down, up, mk, _, _ = BUTTONS.get(cfg.get("button", "left"), BUTTONS["left"])
    ok = post_message(hwnd, down, mk, lparam, sync)
    if hold:
        time.sleep(hold)
    ok = post_message(hwnd, up, 0, lparam, sync) and ok
    if not ok:
        return False, "消息投递被系统拒绝（目标可能是管理员权限运行，请以管理员身份重开本程序）"
    return True, ""


def click_foreground(cfg: dict, point: ClickPoint) -> tuple[bool, str]:
    """真实鼠标点击：先把光标移到目标屏幕坐标，再按下/抬起。"""
    sx, sy = point.sx, point.sy
    if point.hwnd and user32.IsWindow(point.hwnd):
        pt = wt.POINT(point.x, point.y)
        if user32.ClientToScreen(point.hwnd, ctypes.byref(pt)):
            sx, sy = pt.x, pt.y

    if cfg.get("activate", True):
        target = point.root or point.hwnd
        if target and user32.IsWindow(target) and user32.GetForegroundWindow() != target:
            try:
                if user32.IsIconic(target):
                    user32.ShowWindow(target, 9)   # SW_RESTORE
                elif not user32.IsWindowVisible(target):
                    user32.ShowWindow(target, 5)   # SW_SHOW
                user32.SetForegroundWindow(target)
                time.sleep(0.01)
            except Exception:
                pass

    restore = bool(cfg.get("restore_cursor", True))
    origin = wt.POINT()
    if restore:
        user32.GetCursorPos(ctypes.byref(origin))

    ax, ay = screen_to_absolute(sx, sy)
    flags = MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE
    if user32.GetSystemMetrics(SM_CXVIRTUALSCREEN) > user32.GetSystemMetrics(0):
        flags |= MOUSEEVENTF_VIRTUALDESK
    if not send_mouse_input(flags, ax, ay):
        return False, "SendInput 失败（可能被安全软件拦截）"
    time.sleep(0.001)

    button = cfg.get("button", "left")
    if button == "double":
        down, up = MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP
        for _ in range(2):
            send_mouse_input(down)
            time.sleep(0.01)
            send_mouse_input(up)
            time.sleep(0.05)
    else:
        _, _, _, down, up = BUTTONS.get(button, BUTTONS["left"])
        send_mouse_input(down)
        hold = max(0.0, float(cfg.get("hold_ms", 0.0))) / 1000.0
        if hold:
            time.sleep(hold)
        send_mouse_input(up)

    if restore:
        rax, ray = screen_to_absolute(origin.x, origin.y)
        send_mouse_input(flags, rax, ray)
    return True, ""


def perform_click(cfg: dict, point: ClickPoint) -> tuple[bool, str]:
    try:
        if cfg.get("mode") == "foreground":
            return click_foreground(cfg, point)
        return click_background(cfg, point)
    except Exception as exc:  # pragma: no cover
        return False, f"点击异常：{exc}"


# ====================================================================
# 全局热键（RegisterHotKey + 独立收线程）
# ====================================================================
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

HOTKEY_SPECS = [("start", 0x75, "F6"), ("pause", 0x76, "F7"), ("capture", 0x77, "F8")]


class HotkeyListener(threading.Thread):
    """在独立线程里 RegisterHotKey 并跑消息循环，避免轮询丢按键。"""

    def __init__(self, emit):
        super().__init__(name="hotkey-listener", daemon=True)
        self.emit = emit
        self._tid = 0
        self.ready = threading.Event()
        self.failed: list[str] = []

    def run(self) -> None:
        self._tid = kernel32.GetCurrentThreadId()
        ids = {}
        for index, (name, vk, label) in enumerate(HOTKEY_SPECS, start=1):
            if user32.RegisterHotKey(None, index, 0, vk):
                ids[index] = name
            else:
                self.failed.append(label)
        self.ready.set()
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                name = ids.get(int(msg.wParam))
                if name:
                    self.emit(name)
            elif msg.message == WM_QUIT:
                break
        for index in list(ids):
            user32.UnregisterHotKey(None, index)

    def stop(self) -> None:
        if self._tid:
            user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)


# ====================================================================
# 点击线程
# ====================================================================
class ClickWorker(threading.Thread):
    def __init__(self, cfg: dict, emit):
        super().__init__(name="click-worker", daemon=True)
        self.cfg = cfg
        self.emit = emit
        self._stop_flag = threading.Event()
        self._pause_flag = threading.Event()
        self.stats = {
            "clicks": 0, "errors": 0, "t0": 0.0, "t1": 0.0, "running": False,
        }
        self._err_shown = 0

    # -- 控制 --
    def stop(self) -> None:
        self._stop_flag.set()
        self._pause_flag.clear()

    def pause(self) -> None:
        self._pause_flag.set()

    def resume(self) -> None:
        self._pause_flag.clear()

    def is_paused(self) -> bool:
        return self._pause_flag.is_set()

    # -- 内部 --
    def _wait_until(self, when: float) -> bool:
        while True:
            if self._stop_flag.is_set():
                return False
            remaining = when - time.perf_counter()
            if remaining <= 0:
                return True
            if remaining > 0.002:
                time.sleep(min(remaining - 0.001, 0.05))

    def _report(self, msg: str) -> None:
        self._err_shown += 1
        if self._err_shown <= 3 or self._err_shown % 200 == 0:
            self.emit("error", msg)

    def run(self) -> None:
        cfg = self.cfg
        points: list[ClickPoint] = cfg["points"]
        st = self.stats
        st["t0"] = time.perf_counter()
        st["t1"] = st["t0"]
        st["running"] = True
        period_raised = False
        try:
            if winmm:
                try:
                    winmm.timeBeginPeriod(1)
                    period_raised = True
                except Exception:
                    pass

            interval = max(0.001, float(cfg["interval_ms"]) / 1000.0)
            jitter = max(0.0, min(90.0, float(cfg["jitter_pct"]))) / 100.0
            max_clicks = int(cfg["max_clicks"])
            deadline = st["t0"] + float(cfg["max_seconds"]) if cfg["max_seconds"] > 0 else None
            order = cfg.get("order", "sequence")

            index = 0
            streak = 0
            target_time = time.perf_counter()
            paused_notified = False

            while not self._stop_flag.is_set():
                if self._pause_flag.is_set():
                    if not paused_notified:
                        self.emit("info", "已暂停（F7 继续）")
                        paused_notified = True
                    while self._pause_flag.is_set() and not self._stop_flag.is_set():
                        time.sleep(0.02)
                    target_time = time.perf_counter()
                    if self._stop_flag.is_set():
                        break
                    self.emit("info", "继续点击")
                    paused_notified = False

                now = time.perf_counter()
                if now < target_time and not self._wait_until(target_time):
                    break

                if order == "random":
                    point = points[random.randrange(len(points))]
                else:
                    point = points[index % len(points)]
                    index += 1

                ok, err = perform_click(cfg, point)
                if ok:
                    st["clicks"] += 1
                    streak = 0
                else:
                    st["errors"] += 1
                    streak += 1
                    self._report(err)
                    if streak >= 30:
                        self.emit("error", f"连续 {streak} 次投递失败，已自动停止：{err}")
                        break

                if max_clicks and st["clicks"] >= max_clicks:
                    self.emit("info", f"已达到点击次数上限 {max_clicks}，自动停止")
                    break
                if deadline and time.perf_counter() >= deadline:
                    self.emit("info", "已达到时长上限，自动停止")
                    break

                delay = interval
                if jitter:
                    delay *= 1.0 + random.uniform(-jitter, jitter)
                delay = max(0.0005, delay)
                target_time = max(target_time + delay, time.perf_counter() + 0.0002)
        except Exception as exc:  # pragma: no cover
            self.emit("error", f"点击线程异常：{exc}")
            traceback.print_exc()
        finally:
            st["t1"] = time.perf_counter()
            st["running"] = False
            if period_raised and winmm:
                try:
                    winmm.timeEndPeriod(1)
                except Exception:
                    pass
            self.emit("done", "点击线程已结束")


# ====================================================================
# 界面
# ====================================================================
SPEED_PRESETS = [
    ("1 次/秒", 1000), ("2 次/秒", 500), ("5 次/秒", 200), ("10 次/秒", 100),
    ("20 次/秒", 50), ("33 次/秒", 30), ("50 次/秒", 20), ("100 次/秒", 10),
    ("200 次/秒", 5), ("500 次/秒", 2),
]

STATE_IDLE, STATE_RUNNING, STATE_PAUSED = "idle", "running", "paused"


class AutoClickerApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.points: list[ClickPoint] = []
        self.worker: ClickWorker | None = None
        self.state = STATE_IDLE
        self._events: queue.Queue = queue.Queue()
        self._hk_prev: dict[str, bool] = {}
        self._hk_last: dict[str, float] = {}
        self._hk_warned = False
        self._capturing = False
        self._capture_left = 0
        self._initial_states: dict[tk.Widget, str] = {}
        self._closing = False

        dpi_scale = system_dpi() / 96.0
        self.title(f"{APP_NAME} v{APP_VERSION}")

        self._setup_theme()
        self._build_ui()
        self._fit_window(dpi_scale)
        self._load_config()
        self._refresh_tree()
        self._update_estimate()
        self._update_buttons()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._hk_queue: queue.Queue = queue.Queue()
        self._hk = HotkeyListener(self._hk_queue.put)
        self._hk.start()
        self.after(60, self._poll_hotkeys)
        self.after(80, self._drain_events)
        self.after(400, self._tick)

        if not is_admin():
            self._log("warn", "当前非管理员权限：若目标程序以管理员运行，消息会被系统拦截")
        self._log("info", "就绪：F8 抓取点位 → 调好间隔 → F6 开始")

    def _fit_window(self, dpi_scale: float, avail_w: int | None = None,
                    avail_h: int | None = None) -> None:
        """按内容自适应初始大小，屏幕放不下时先压缩点位表和日志，再保证不超出屏幕。"""
        screen_w = avail_w or self.winfo_screenwidth()
        screen_h = avail_h or self.winfo_screenheight()
        avail_h = min(screen_h - 90, screen_h)
        self.update_idletasks()
        for _ in range(10):
            if self.winfo_reqheight() <= avail_h:
                break
            tree_h = int(self.tree.cget("height"))
            log_h = int(self.log_text.cget("height"))
            if tree_h > 2:
                self.tree.configure(height=tree_h - 1)
            elif log_h > 2:
                self.log_text.configure(height=log_h - 1)
            else:
                break
            self.update_idletasks()

        need_w = self.winfo_reqwidth()
        need_h = self.winfo_reqheight()
        width = max(need_w, int(760 * dpi_scale))
        height = max(need_h, int(700 * dpi_scale))
        width = min(width, screen_w - 40)
        height = min(height, avail_h)
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height) // 3)
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.minsize(min(max(need_w, 680), screen_w - 40), min(max(460, need_h // 2), avail_h))

    # ---------------------------------------------------------------- UI
    def _setup_theme(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("vista")
        except tk.TclError:
            pass
        try:
            for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
                tkfont.nametofont(name).configure(family=FONT_FAMILY, size=10)
            tkfont.nametofont("TkFixedFont").configure(family="Consolas", size=9)
        except tk.TclError:
            pass
        style.configure("Hint.TLabel", foreground="#7a7a7a")
        style.configure("Accent.TButton", font=(FONT_FAMILY, 11, "bold"))
        style.configure("Danger.TButton", font=(FONT_FAMILY, 11, "bold"))
        style.configure("Small.TButton", font=(FONT_FAMILY, 9))

    def _build_ui(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(6, weight=1)

        head = ttk.Frame(self, padding=(14, 12, 14, 2))
        head.grid(row=0, column=0, sticky="ew")
        head.columnconfigure(1, weight=1)
        ttk.Label(head, text="连点器", font=(FONT_FAMILY, 15, "bold")).grid(row=0, column=0, sticky="w")
        ttk.Label(head, text=f"v{APP_VERSION} · 后台消息点击 · 多点循环 · 不限时长",
                  style="Hint.TLabel").grid(row=0, column=1, sticky="w", padx=(10, 0))
        ttk.Label(head, text="F6 开始/停止　　F7 暂停/继续　　F8 抓取点位",
                  foreground="#1a6fb5").grid(row=1, column=0, columnspan=2, sticky="w", pady=(5, 0))

        # ---- 点位 ----
        self.points_frame = ttk.LabelFrame(self, text=" 点击点位 ", padding=(10, 6))
        self.points_frame.grid(row=1, column=0, sticky="nsew", padx=12, pady=(8, 4))
        self.points_frame.columnconfigure(0, weight=1)

        self.tree = ttk.Treeview(self.points_frame, columns=("no", "title", "pos", "hwnd"),
                                 show="headings", height=5, selectmode="browse")
        for cid, text, width, anchor, stretch in (
            ("no", "#", 40, "center", False),
            ("title", "目标窗口", 300, "w", True),
            ("pos", "点击位置(客户区)", 130, "center", False),
            ("hwnd", "句柄", 90, "center", False),
        ):
            self.tree.heading(cid, text=text)
            self.tree.column(cid, width=width, anchor=anchor, stretch=stretch)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(self.points_frame, orient="vertical", command=self.tree.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.bind("<Double-1>", lambda _e: self._test_selected())

        bar = ttk.Frame(self.points_frame)
        bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self.btn_capture = ttk.Button(bar, text="＋ 抓取点位 (F8)", style="Small.TButton",
                                      command=self._start_capture)
        self.btn_capture.pack(side="left")
        self.btn_test = ttk.Button(bar, text="测试一次", style="Small.TButton",
                                   command=self._test_selected)
        self.btn_test.pack(side="left", padx=(6, 0))
        self.btn_del = ttk.Button(bar, text="删除选中", style="Small.TButton",
                                  command=self._delete_selected)
        self.btn_del.pack(side="left", padx=(6, 0))
        self.btn_clear = ttk.Button(bar, text="清空", style="Small.TButton",
                                    command=self._clear_points)
        self.btn_clear.pack(side="left", padx=(6, 0))

        order_box = ttk.Frame(bar)
        order_box.pack(side="left", padx=(16, 0))
        self.order_var = tk.StringVar(value="sequence")
        ttk.Label(order_box, text="多点顺序", style="Hint.TLabel").pack(side="left")
        ttk.Radiobutton(order_box, text="依次循环", value="sequence",
                        variable=self.order_var).pack(side="left", padx=(4, 0))
        ttk.Radiobutton(order_box, text="随机", value="random",
                        variable=self.order_var).pack(side="left", padx=(2, 0))

        # ---- 参数 ----
        self.settings_frame = ttk.LabelFrame(self, text=" 点击参数 ", padding=(10, 8))
        self.settings_frame.grid(row=2, column=0, sticky="ew", padx=12, pady=4)
        for col in (1, 3):
            self.settings_frame.columnconfigure(col, weight=1)

        self.button_var = tk.StringVar(value="左键")
        self.interval_var = tk.StringVar(value="100")
        self.jitter_var = tk.StringVar(value="0")
        self.hold_var = tk.StringVar(value="0")
        self.max_clicks_var = tk.StringVar(value="0")
        self.max_seconds_var = tk.StringVar(value="0")

        ttk.Label(self.settings_frame, text="鼠标键").grid(row=0, column=0, sticky="w", pady=3)
        self.button_combo = ttk.Combobox(self.settings_frame, textvariable=self.button_var,
                                         values=["左键", "右键", "中键", "左键双击"],
                                         state="readonly", width=10)
        self.button_combo.grid(row=0, column=1, sticky="w", padx=(6, 18))

        ttk.Label(self.settings_frame, text="常用速度").grid(row=0, column=2, sticky="w", pady=3)
        self.speed_combo = ttk.Combobox(self.settings_frame, state="readonly", width=12,
                                        values=["自定义"] + [p[0] for p in SPEED_PRESETS])
        self.speed_combo.set("自定义")
        self.speed_combo.grid(row=0, column=3, sticky="w", padx=(6, 0))
        self.speed_combo.bind("<<ComboboxSelected>>", self._on_speed_preset)

        ttk.Label(self.settings_frame, text="间隔(毫秒)").grid(row=1, column=0, sticky="w", pady=3)
        self.interval_entry = ttk.Entry(self.settings_frame, textvariable=self.interval_var, width=12)
        self.interval_entry.grid(row=1, column=1, sticky="w", padx=(6, 18))
        self.interval_var.trace_add("write", lambda *_a: self._update_estimate())

        ttk.Label(self.settings_frame, text="随机浮动 ±%").grid(row=1, column=2, sticky="w", pady=3)
        ttk.Entry(self.settings_frame, textvariable=self.jitter_var, width=12).grid(
            row=1, column=3, sticky="w", padx=(6, 0))

        ttk.Label(self.settings_frame, text="按住(毫秒)").grid(row=2, column=0, sticky="w", pady=3)
        ttk.Entry(self.settings_frame, textvariable=self.hold_var, width=12).grid(
            row=2, column=1, sticky="w", padx=(6, 18))

        ttk.Label(self.settings_frame, text="次数上限(0=无限)").grid(row=2, column=2, sticky="w", pady=3)
        ttk.Entry(self.settings_frame, textvariable=self.max_clicks_var, width=12).grid(
            row=2, column=3, sticky="w", padx=(6, 0))

        ttk.Label(self.settings_frame, text="时长上限秒(0=不限)").grid(row=3, column=0, sticky="w", pady=3)
        ttk.Entry(self.settings_frame, textvariable=self.max_seconds_var, width=12).grid(
            row=3, column=1, sticky="w", padx=(6, 18))

        self.estimate_label = ttk.Label(self.settings_frame, text="≈ 10.00 次/秒",
                                        foreground="#217a3c")
        self.estimate_label.grid(row=3, column=2, columnspan=2, sticky="w", pady=3)

        # ---- 方式 ----
        self.mode_frame = ttk.LabelFrame(self, text=" 点击方式 ", padding=(10, 8))
        self.mode_frame.grid(row=3, column=0, sticky="ew", padx=12, pady=4)
        self.mode_var = tk.StringVar(value="background")
        ttk.Radiobutton(self.mode_frame, text="后台消息模式（窗口可最小化，不占用、不移动你的鼠标）",
                        value="background", variable=self.mode_var,
                        command=self._update_mode_hint).grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Radiobutton(self.mode_frame, text="前台模拟模式（会移动真实鼠标并点击，需目标窗口在前台）",
                        value="foreground", variable=self.mode_var,
                        command=self._update_mode_hint).grid(row=1, column=0, columnspan=3,
                                                            sticky="w", pady=(2, 4))

        self.move_first_var = tk.BooleanVar(value=True)
        self.sync_var = tk.BooleanVar(value=False)
        self.to_root_var = tk.BooleanVar(value=False)
        self.restore_var = tk.BooleanVar(value=True)
        self.activate_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(self.mode_frame, text="先发鼠标移动消息（兼容性更好）",
                        variable=self.move_first_var).grid(row=2, column=0, sticky="w")
        ttk.Checkbutton(self.mode_frame, text="同步投递，等窗口处理完（更稳、速度略低）",
                        variable=self.sync_var).grid(row=2, column=1, sticky="w", padx=(12, 0))
        ttk.Checkbutton(self.mode_frame, text="投递到顶层窗口（子窗口不响应时勾选）",
                        variable=self.to_root_var).grid(row=3, column=0, sticky="w")
        ttk.Checkbutton(self.mode_frame, text="模拟模式每轮先把目标窗口切到前台",
                        variable=self.activate_var).grid(row=3, column=1, sticky="w", padx=(12, 0))

        self.capture_min_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(self.mode_frame, text="抓取点位时最小化本窗口",
                        variable=self.capture_min_var).grid(row=4, column=0, sticky="w", pady=(4, 0))
        ttk.Checkbutton(self.mode_frame, text="模拟模式点击后把鼠标移回原位",
                        variable=self.restore_var).grid(row=4, column=1, sticky="w",
                                                        padx=(12, 0), pady=(4, 0))

        # ---- 操作 ----
        action = ttk.Frame(self, padding=(12, 6))
        action.grid(row=4, column=0, sticky="ew")
        action.columnconfigure(4, weight=1)
        self.start_btn = ttk.Button(action, text="开始 (F6)", style="Accent.TButton",
                                    width=16, command=self._toggle_start)
        self.start_btn.grid(row=0, column=0, sticky="w")
        self.pause_btn = ttk.Button(action, text="暂停 (F7)", width=12, command=self._toggle_pause)
        self.pause_btn.grid(row=0, column=1, sticky="w", padx=(8, 0))
        ttk.Button(action, text="保存配置", width=10, command=self._save_config_silent).grid(
            row=0, column=2, sticky="w", padx=(8, 0))
        ttk.Button(action, text="清空日志", width=10, command=self._clear_log).grid(
            row=0, column=3, sticky="w", padx=(8, 0))

        # ---- 状态 ----
        status = ttk.Frame(self, padding=(14, 2))
        status.grid(row=5, column=0, sticky="ew")
        status.columnconfigure(0, weight=1)
        self.status_label = ttk.Label(status, text="状态：待机", foreground="#333")
        self.status_label.grid(row=0, column=0, sticky="w")
        self.counter_label = ttk.Label(status, text="已点击 0 次", foreground="#555")
        self.counter_label.grid(row=0, column=1, sticky="e")

        # ---- 日志 ----
        log_frame = ttk.LabelFrame(self, text=" 运行日志 ", padding=(6, 4))
        log_frame.grid(row=6, column=0, sticky="nsew", padx=12, pady=(4, 10))
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        self.log_text = tk.Text(log_frame, height=7, wrap="word", state="disabled",
                                relief="flat", background="#fbfbfb", padx=6, pady=4)
        self.log_text.grid(row=0, column=0, sticky="nsew")
        log_scroll = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        log_scroll.grid(row=0, column=1, sticky="ns")
        self.log_text.configure(yscrollcommand=log_scroll.set)
        self.log_text.tag_configure("info", foreground="#37474f")
        self.log_text.tag_configure("ok", foreground="#1b7f3b")
        self.log_text.tag_configure("warn", foreground="#b26a00")
        self.log_text.tag_configure("error", foreground="#c0392b")

        self._remember_states(self.points_frame)
        self._remember_states(self.settings_frame)
        self._remember_states(self.mode_frame)

    def _remember_states(self, parent: tk.Widget) -> None:
        for child in parent.winfo_children():
            if isinstance(child, (ttk.Entry, ttk.Combobox, ttk.Button,
                                  ttk.Radiobutton, ttk.Checkbutton, ttk.Spinbox)):
                try:
                    self._initial_states[child] = str(child.cget("state"))
                except tk.TclError:
                    pass
            if isinstance(child, (ttk.Frame, tk.Frame, ttk.LabelFrame, tk.LabelFrame)):
                self._remember_states(child)

    # ------------------------------------------------------------ 参数
    def _num(self, variable: tk.StringVar, name: str, default: float,
             low: float, high: float, integer: bool = False):
        raw = variable.get().strip().replace("，", ",").replace(" ", "")
        if raw == "":
            return int(default) if integer else float(default)
        try:
            value = float(raw)
        except ValueError:
            raise ValueError(f"「{name}」需要填数字，当前填的是：{raw}")
        value = max(low, min(high, value))
        return int(round(value)) if integer else value

    def _collect_cfg(self, quiet: bool = False) -> dict | None:
        try:
            interval = self._num(self.interval_var, "间隔(毫秒)", 100, 0.5, 3_600_000)
            jitter = self._num(self.jitter_var, "随机浮动", 0, 0, 90)
            hold = self._num(self.hold_var, "按住(毫秒)", 0, 0, 600_000)
            max_clicks = self._num(self.max_clicks_var, "次数上限", 0, 0, 10_000_000_000, True)
            max_seconds = self._num(self.max_seconds_var, "时长上限", 0, 0, 31_536_000)
        except ValueError as exc:
            if not quiet:
                messagebox.showerror("参数错误", str(exc), parent=self)
            return None

        button_map = {"左键": "left", "右键": "right", "中键": "middle", "左键双击": "double"}
        return {
            "points": list(self.points),
            "interval_ms": interval,
            "jitter_pct": jitter,
            "hold_ms": hold,
            "max_clicks": max_clicks,
            "max_seconds": max_seconds,
            "button": button_map.get(self.button_var.get(), "left"),
            "mode": self.mode_var.get(),
            "sync": bool(self.sync_var.get()),
            "move_first": bool(self.move_first_var.get()),
            "to_root": bool(self.to_root_var.get()),
            "restore_cursor": bool(self.restore_var.get()),
            "activate": bool(self.activate_var.get()),
            "order": self.order_var.get(),
        }

    def _update_estimate(self) -> None:
        try:
            interval = float(self.interval_var.get().strip() or 0)
        except ValueError:
            self.estimate_label.configure(text="间隔需要是数字")
            self._sync_speed_combo(None)
            return
        if interval <= 0:
            self.estimate_label.configure(text="间隔需 > 0 毫秒")
            self._sync_speed_combo(None)
            return
        cps = 1000.0 / interval
        text = f"≈ {cps:.2f} 次/秒" if cps < 100 else f"≈ {cps:.0f} 次/秒"
        if len(self.points) > 1:
            text += f"　（一轮 {len(self.points)} 点 ≈ {interval * len(self.points) / 1000:.2f} 秒）"
        self.estimate_label.configure(text=text)

        match = None
        for name, ms in SPEED_PRESETS:
            if abs(ms - interval) < 1e-6:
                match = name
                break
        self._sync_speed_combo(match)

    def _sync_speed_combo(self, label) -> None:
        """间隔与某个常用速度一致时，下拉框跟着显示，否则显示「自定义」。"""
        if getattr(self, "_speed_syncing", False):
            return
        combo = getattr(self, "speed_combo", None)
        if combo is None:
            return
        want = label or "自定义"
        if combo.get() == want:
            return
        self._speed_syncing = True
        try:
            combo.set(want)
        finally:
            self._speed_syncing = False

    def _on_speed_preset(self, _event=None) -> None:
        label = self.speed_combo.get()
        for name, ms in SPEED_PRESETS:
            if name == label:
                self.interval_var.set(str(ms))
                break
        self.speed_combo.selection_clear()
    def _update_mode_hint(self) -> None:
        if self.mode_var.get() == "foreground":
            self._log("warn", "前台模拟模式：会真实移动并点击鼠标，请确保目标窗口在这个位置且处于前台")

    # ------------------------------------------------------------ 点位
    def _refresh_tree(self) -> None:
        self.tree.delete(*self.tree.get_children())
        for index, point in enumerate(self.points):
            self.tree.insert("", "end", iid=str(index), values=(
                index + 1,
                point.short_title,
                f"{point.x}, {point.y}",
                hex(point.hwnd) if point.hwnd else "-",
            ))
        self._update_estimate()

    def _selected_index(self) -> int | None:
        selection = self.tree.selection()
        if not selection:
            return None
        try:
            return int(selection[0])
        except ValueError:
            return None

    def _start_capture(self) -> None:
        if self._capturing:
            return
        if self.state != STATE_IDLE:
            self._log("warn", "请先停止点击再抓取点位")
            return
        self._capturing = True
        self._capture_left = 3
        if self.capture_min_var.get():
            self.iconify()
        self._log("info", "3 秒后抓取鼠标所在位置，请把鼠标移到要点击的地方")
        self._countdown()

    def _countdown(self) -> None:
        if not self._capturing or self._closing:
            return
        if self._capture_left > 0:
            self._set_status(f"倒计时 {self._capture_left} 秒：把鼠标移到目标位置…")
            self._capture_left -= 1
            self.after(1000, self._countdown)
        else:
            self._do_capture()

    def _own_windows(self) -> set[int]:
        handles = set()
        try:
            handles.add(int(self.winfo_id()))
        except tk.TclError:
            pass
        try:
            handles.add(int(self.wm_frame(), 16))
        except (tk.TclError, ValueError):
            pass
        return handles

    def _do_capture(self) -> None:
        self._capturing = False
        if self.capture_min_var.get():
            self.deiconify()
            self.lift()
        self._set_status("状态：待机")

        cursor = wt.POINT()
        if not user32.GetCursorPos(ctypes.byref(cursor)):
            self._log("error", "读取鼠标位置失败")
            return
        hwnd = user32.WindowFromPoint(cursor)
        if not hwnd:
            self._log("error", "鼠标下没有可用窗口，请指着目标窗口的点击位置再抓取")
            return
        root = user32.GetAncestor(hwnd, GA_ROOT) or hwnd
        if hwnd in self._own_windows() or root in self._own_windows():
            self._log("warn", "抓到的位置在本程序窗口上，请指向目标程序再试")
            return

        local = wt.POINT(cursor.x, cursor.y)
        if not user32.ScreenToClient(hwnd, ctypes.byref(local)):
            self._log("error", "屏幕坐标转换失败")
            return
        root_local = wt.POINT(cursor.x, cursor.y)
        user32.ScreenToClient(root, ctypes.byref(root_local))

        width, height = client_size(hwnd)
        if not (0 <= local.x < max(1, width) and 0 <= local.y < max(1, height)):
            self._log("warn", f"位置 ({local.x},{local.y}) 不在客户区 {width}x{height} 内，可能抓在标题栏/边框上")

        pid = window_pid(hwnd)
        exe = process_path(pid)
        point = ClickPoint(
            hwnd=int(hwnd), root=int(root),
            x=int(local.x), y=int(local.y),
            rx=int(root_local.x), ry=int(root_local.y),
            sx=int(cursor.x), sy=int(cursor.y),
            title=window_text(root) or window_text(hwnd),
            cls=window_class(hwnd),
            exe=exe, pid=pid,
        )
        self.points.append(point)
        self._refresh_tree()
        self.tree.selection_set(str(len(self.points) - 1))
        self._log("ok", f"已添加点位：{point.short_title} 客户区({point.x}, {point.y})"
                        f"  进程 {point.exe_name or point.pid}")
        self._save_config_silent()

    def _test_selected(self) -> None:
        index = self._selected_index()
        if index is None:
            if not self.points:
                self._log("warn", "还没有点位，先按 F8 抓取一个")
                return
            index = 0
        cfg = self._collect_cfg()
        if cfg is None:
            return
        cfg["points"] = [self.points[index]]
        ok, err = perform_click(cfg, self.points[index])
        if ok:
            self._log("ok", f"测试点击已发出 → {self.points[index].short_title} "
                            f"({self.points[index].x}, {self.points[index].y})")
        else:
            self._log("error", f"测试点击失败：{err}")

    def _delete_selected(self) -> None:
        if self.state != STATE_IDLE:
            return
        index = self._selected_index()
        if index is None:
            self._log("warn", "先在列表里选中要删除的点位")
            return
        point = self.points.pop(index)
        self._refresh_tree()
        self._log("info", f"已删除点位：{point.short_title}")
        self._save_config_silent()

    def _clear_points(self) -> None:
        if self.state != STATE_IDLE:
            return
        if self.points and not messagebox.askyesno("确认", "清空所有点击点位？", parent=self):
            return
        self.points.clear()
        self._refresh_tree()
        self._log("info", "点位已清空")
        self._save_config_silent()

    # ------------------------------------------------------ 运行控制
    def _toggle_start(self) -> None:
        if self.state == STATE_IDLE:
            self._start()
        else:
            self._stop()

    def _start(self) -> None:
        if self.worker is not None:
            return
        if not self.points:
            messagebox.showwarning("还没有点位", "先按 F8 抓取一个点击位置。", parent=self)
            return

        cfg = self._collect_cfg()
        if cfg is None:
            return

        alive, dead = [], []
        for point in self.points:
            (alive if point.hwnd and user32.IsWindow(point.hwnd) else dead).append(point)
        if dead:
            names = "、".join(p.short_title for p in dead[:3])
            self._log("warn", f"{len(dead)} 个目标窗口已失效将被跳过：{names}")
        if not alive:
            messagebox.showerror("目标窗口都关掉了",
                                 "所有点位的目标窗口都已失效，请重新抓取点位。", parent=self)
            return
        cfg["points"] = alive

        if cfg["interval_ms"] < 2:
            self._log("warn", "间隔小于 2 毫秒，实际速度会被系统调度限制，且占用较高 CPU")

        self.worker = ClickWorker(cfg, self._emit)
        self.worker.start()
        self.state = STATE_RUNNING
        self._log("ok", f"开始点击：{len(alive)} 个点位，间隔 {cfg['interval_ms']:g} 毫秒，"
                        f"{'无限次' if not cfg['max_clicks'] else str(cfg['max_clicks']) + ' 次'}")
        self._update_buttons()
        self._save_config_silent()

    def _stop(self) -> None:
        worker, self.worker = self.worker, None
        if worker is not None:
            worker.stop()
            worker.join(timeout=1.5)
            clicks = worker.stats["clicks"]
            elapsed = max(1e-6, worker.stats["t1"] - worker.stats["t0"])
            rate = clicks / elapsed if elapsed > 0 else 0
            self._log("info", f"已停止：共点击 {clicks} 次，用时 {elapsed:.2f} 秒，平均 {rate:.2f} 次/秒")
        self.state = STATE_IDLE
        self._update_buttons()

    def _toggle_pause(self) -> None:
        if self.worker is None:
            return
        if self.state == STATE_RUNNING:
            self.worker.pause()
            self.state = STATE_PAUSED
            self._log("info", "已暂停")
        elif self.state == STATE_PAUSED:
            self.worker.resume()
            self.state = STATE_RUNNING
            self._log("info", "已继续")
        self._update_buttons()

    def _update_buttons(self) -> None:
        running = self.state != STATE_IDLE
        self.start_btn.configure(text="停止 (F6)" if running else "开始 (F6)")
        self.pause_btn.configure(text="继续 (F7)" if self.state == STATE_PAUSED else "暂停 (F7)",
                                 state="normal" if running else "disabled")
        locked = "disabled" if running else "normal"
        for widget in (self.btn_capture, self.btn_test, self.btn_del, self.btn_clear):
            widget.configure(state=locked)
        self._set_frame_locked(self.settings_frame, running)
        self._set_frame_locked(self.mode_frame, running)
        self._set_status({"idle": "状态：待机", "running": "状态：点击中…",
                          "paused": "状态：已暂停"}[self.state])

    def _set_frame_locked(self, parent: tk.Widget, locked: bool) -> None:
        for child in parent.winfo_children():
            if child in self._initial_states:
                try:
                    child.configure(state="disabled" if locked else self._initial_states[child])
                except tk.TclError:
                    pass
            if isinstance(child, (ttk.Frame, tk.Frame, ttk.LabelFrame, tk.LabelFrame)):
                self._set_frame_locked(child, locked)

    # ---------------------------------------------------------- 热键
    def _poll_hotkeys(self) -> None:
        if self._closing:
            return
        try:
            while True:
                name = self._hk_queue.get_nowait()
                self._fire_hotkey(name)
        except queue.Empty:
            pass
        except Exception:
            pass
        if self._hk.ready.is_set() and self._hk.failed and not self._hk_warned:
            self._hk_warned = True
            self._log("warn", "热键被其他程序占用：" + "、".join(self._hk.failed) + "，已改用按键状态检测")
        # 与 RegisterHotKey 并行做键状态检测，两个通道都走 _fire_hotkey 去抖
        try:
            for name, vk, _label in HOTKEY_SPECS:
                pressed = bool(user32.GetAsyncKeyState(vk) & 0x8000)
                if pressed and not self._hk_prev.get(name):
                    self._fire_hotkey(name)
                self._hk_prev[name] = pressed
        except Exception:
            pass
        self.after(40, self._poll_hotkeys)

    def _fire_hotkey(self, name: str) -> None:
        now = time.monotonic()
        if now - self._hk_last.get(name, 0.0) < 0.35:  # 多通道去抖
            return
        self._hk_last[name] = now
        self._on_hotkey(name)

    def _on_hotkey(self, name: str) -> None:
        if name == "start":
            self._toggle_start()
        elif name == "pause":
            self._toggle_pause()
        elif name == "capture":
            self._start_capture()

    # ----------------------------------------------------- 日志/状态
    def _emit(self, level: str, message: str) -> None:
        self._events.put((level, message))

    def _drain_events(self) -> None:
        if self._closing:
            return
        try:
            while True:
                level, message = self._events.get_nowait()
                if level == "done":
                    if self.worker is not None and not self.worker.is_alive():
                        self.worker = None
                        self.state = STATE_IDLE
                        self._update_buttons()
                    continue
                self._log(level, message)
        except queue.Empty:
            pass
        self.after(80, self._drain_events)

    def _log(self, level: str, message: str) -> None:
        prefix = {"info": "·", "ok": "√", "warn": "!", "error": "×"}.get(level, "·")
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"[{time.strftime('%H:%M:%S')}] {prefix} {message}\n", level)
        self.log_text.see("end")
        lines = int(self.log_text.index("end-1c").split(".")[0])
        if lines > 600:
            self.log_text.delete("1.0", f"{lines - 400}.0")
        self.log_text.configure(state="disabled")

    def _clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _set_status(self, text: str) -> None:
        self.status_label.configure(text=text)

    def _tick(self) -> None:
        if self._closing:
            return
        worker = self.worker
        if worker is not None:
            stats = worker.stats
            clicks = stats["clicks"]
            elapsed = max(1e-6, time.perf_counter() - stats["t0"])
            rate = clicks / elapsed
            self.counter_label.configure(
                text=f"已点击 {clicks} 次 · 用时 {elapsed:.1f}s · 实际 {rate:.1f} 次/秒"
                     + (f" · 失败 {stats['errors']}" if stats["errors"] else ""))
        else:
            self.counter_label.configure(text="已点击 0 次")
        self.after(400, self._tick)

    # ---------------------------------------------------------- 配置
    def _save_config_silent(self) -> None:
        try:
            data = dict(DEFAULTS)
            cfg = self._collect_cfg(quiet=True)
            if cfg:
                cfg.pop("points", None)
                data.update(cfg)
            data["points"] = [p.to_dict() for p in self.points]
            with open(config_path(), "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _load_config(self) -> None:
        path = config_path()
        if not os.path.exists(path):
            return
        try:
            with open(path, "r", encoding="utf-8") as handle:
                text = handle.read().strip()
            if not text:
                return
            data = json.loads(text)
            if not isinstance(data, dict):
                return
        except Exception:
            self._log("warn", "配置文件读取失败，已忽略")
            return

        self.points = []
        for item in data.get("points", []) or []:
            try:
                self.points.append(ClickPoint.from_dict(item))
            except Exception:
                continue

        self.interval_var.set(str(data.get("interval_ms", DEFAULTS["interval_ms"])))
        self.jitter_var.set(str(data.get("jitter_pct", DEFAULTS["jitter_pct"])))
        self.hold_var.set(str(data.get("hold_ms", DEFAULTS["hold_ms"])))
        self.max_clicks_var.set(str(data.get("max_clicks", DEFAULTS["max_clicks"])))
        self.max_seconds_var.set(str(data.get("max_seconds", DEFAULTS["max_seconds"])))
        reverse = {v: k for k, v in {"左键": "left", "右键": "right",
                                     "中键": "middle", "左键双击": "double"}.items()}
        self.button_var.set(reverse.get(data.get("button"), "左键"))
        self.mode_var.set(data.get("mode", "background"))
        self.sync_var.set(bool(data.get("sync", False)))
        self.move_first_var.set(bool(data.get("move_first", True)))
        self.to_root_var.set(bool(data.get("to_root", False)))
        self.restore_var.set(bool(data.get("restore_cursor", True)))
        self.activate_var.set(bool(data.get("activate", True)))
        self.order_var.set(data.get("order", "sequence"))
        self.capture_min_var.set(bool(data.get("capture_minimize", True)))
        if self.points:
            self._log("info", f"已从配置恢复 {len(self.points)} 个点位（双击列表项可测试）")

    def _on_close(self) -> None:
        self._closing = True
        self._capturing = False
        try:
            self._hk.stop()
        except Exception:
            pass
        if self.worker is not None:
            self.worker.stop()
            self.worker.join(timeout=1.0)
            self.worker = None
        self._save_config_silent()
        self.destroy()


def main() -> None:
    enable_dpi_awareness()
    try:
        app = AutoClickerApp()
    except Exception:
        traceback.print_exc()
        raise
    app.mainloop()


if __name__ == "__main__":
    main()
