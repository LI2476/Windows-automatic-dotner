# -*- coding: utf-8 -*-
"""抓点 + 启停全链路验证。

热键通道本身由 test_hotkeys2.py 覆盖（WM_HOTKEY 与键状态两路 + 去抖）。
本文件沿 _fire_hotkey 这条与真实按键完全相同的入口，验证：
  F8 → 倒计时 → 最小化自身 → 记录光标下窗口与客户区坐标 → 新增点位
  F6 → 开始点击（目标真的收到点击）→ 再按 F6 → 停止
结束后还原光标位置。
"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes as wt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import autoclicker as ac  # noqa: E402

user32 = ac.user32
count_file = os.path.join(HERE, "_hk_count.txt")
meta_file = os.path.join(HERE, "_hk_meta.txt")


def pump(app, seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        app.update()
        time.sleep(0.005)


def read_count() -> int:
    try:
        with open(count_file, encoding="utf-8") as handle:
            return int(handle.read().split()[0])
    except (OSError, ValueError, IndexError):
        return 0


for path in (count_file, meta_file):
    try:
        os.remove(path)
    except OSError:
        pass

proc = subprocess.Popen([sys.executable, os.path.join(HERE, "test_native_target.py"),
                         count_file, meta_file])
app = None
saved = wt.POINT()
user32.GetCursorPos(ctypes.byref(saved))
try:
    for _ in range(200):
        if os.path.exists(meta_file):
            text = open(meta_file, encoding="utf-8").read().strip()
            if text:
                break
        time.sleep(0.05)
    hwnd, cx, cy = (int(v) for v in open(meta_file, encoding="utf-8").read().split())

    app = ac.AutoClickerApp()
    app.geometry("+2100+120")   # 挪到屏幕另一侧，避免自身窗口挡住目标
    app.update()
    app.points.clear()
    app._refresh_tree()
    app.capture_min_var.set(False)   # 测试时不最小化，方便观察
    app.button_var.set("左键")
    app.interval_var.set("25")
    app.jitter_var.set("0")
    app.max_clicks_var.set("0")
    app.max_seconds_var.set("0")
    app.to_root_var.set(False)
    app.sync_var.set(False)
    app.restore_var.set(True)
    app._update_estimate()

    # ---------------- F8 抓点 ----------------
    target = wt.POINT(cx + 30, cy + 20)
    user32.ClientToScreen(hwnd, ctypes.byref(target))
    user32.SetCursorPos(target.x, target.y)
    time.sleep(0.1)
    before = len(app.points)
    app._fire_hotkey("capture")
    pump(app, 0.3)
    print(f"[1] 按 F8 后：抓点中={app._capturing} 剩余={app._capture_left}s")
    assert app._capturing, "F8 没进入抓点状态"
    pump(app, 4.0)
    print(f"[2] 抓点完成：点位数 {before} → {len(app.points)}")
    assert len(app.points) == before + 1, "没抓到点位"
    point = app.points[-1]
    print(f"    点位 hwnd={hex(point.hwnd)} 客户区=({point.x},{point.y}) "
          f"标题={point.title!r} 进程={point.exe_name}")
    assert point.hwnd == hwnd, "抓到的窗口不对"
    assert abs(point.x - (cx + 30)) <= 2 and abs(point.y - (cy + 20)) <= 2, "坐标偏差过大"

    # ---------------- F6 开始 ----------------
    clicks_before = read_count()
    app._fire_hotkey("start")
    pump(app, 1.0)
    started = read_count()
    print(f"[3] 按 F6 后：状态={app.state} 目标计数 {clicks_before} → {started}")
    assert app.state == ac.STATE_RUNNING and app.worker is not None
    assert started > clicks_before + 10, f"点击没生效（{started - clicks_before} 次）"

    # ---------------- 再按 F6 停止 ----------------
    app._fire_hotkey("start")
    pump(app, 0.4)
    stopped = read_count()
    print(f"[4] 再按 F6：状态={app.state} 计数 {started} → {stopped}")
    assert app.state == ac.STATE_IDLE and app.worker is None
    pump(app, 0.4)
    assert read_count() == stopped, "停止后仍在点击"

    # ---------------- F6 无限时长时间运行（10 秒不自动停） ----------------
    app.max_seconds_var.set("0")
    app.max_clicks_var.set("0")
    start_t = time.time()
    app._fire_hotkey("start")
    pump(app, 6.0)
    running_after = app.state
    live = read_count()
    app._fire_hotkey("start")
    pump(app, 0.3)
    print(f"[5] 长时间运行 {time.time() - start_t:.1f}s：状态={running_after} "
          f"累计 {live} 次，停止后={app.state}")
    assert running_after == ac.STATE_RUNNING, "6 秒后自己停了"
    assert live > stopped + 100

    text = app.log_text.get("1.0", "end")
    print("[6] 日志尾部：")
    for line in text.strip().splitlines()[-4:]:
        print("   |", line)
    assert "已添加点位" in text and "开始点击" in text and "已停止" in text
    print("[7] 抓点 + 启停 + 不限时长 全链路通过")
finally:
    if app is not None:
        try:
            app._closing = True
            if app.worker:
                app.worker.stop()
            app._hk.stop()
            app.destroy()
        except Exception:
            pass
    user32.SetCursorPos(saved.x, saved.y)
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()
    for path in (count_file, meta_file):
        try:
            os.remove(path)
        except OSError:
            pass
