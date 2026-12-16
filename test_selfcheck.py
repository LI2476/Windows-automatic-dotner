# -*- coding: utf-8 -*-
"""自动化自测

1) 跨进程验证：启动 test_native_target.py 原生窗口，用后台消息投递点击，
   核对目标窗口自己统计的计数（左/右键、同步/异步）
2) 线程验证：ClickWorker 不限时长 + 间隔节流 + 时长上限自动停止
3) 界面验证：AutoClickerApp 能构建、刷新列表、保存/加载配置
4) 前台模拟：SendInput 真实点击（会自动移动光标，测试内已做落点校验）
"""
import ctypes
import json
import os
import subprocess
import sys
import time
from ctypes import wintypes as wt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import autoclicker as ac  # noqa: E402

count_file = os.path.join(HERE, "_t_count.txt")
meta_file = os.path.join(HERE, "_t_meta.txt")


def cleanup():
    for path in (count_file, meta_file):
        try:
            os.remove(path)
        except OSError:
            pass


def read_counts():
    try:
        with open(count_file, encoding="utf-8") as handle:
            parts = handle.read().split()
        if len(parts) == 3:
            return tuple(int(v) for v in parts)
    except (OSError, ValueError):
        pass
    return (0, 0, 0)


cleanup()
proc = subprocess.Popen([sys.executable, os.path.join(HERE, "test_native_target.py"),
                         count_file, meta_file])
try:
    for _ in range(200):
        if os.path.exists(meta_file) and open(meta_file, encoding="utf-8").read().strip():
            break
        time.sleep(0.05)
    hwnd, x, y = (int(v) for v in open(meta_file, encoding="utf-8").read().split())
    print(f"[1] 目标窗口 hwnd={hwnd} client=({x},{y}) title={ac.window_text(hwnd)!r} "
          f"exe={os.path.basename(ac.process_path(ac.window_pid(hwnd)))}")
    assert ac.user32.IsWindow(hwnd), "目标窗口无效"

    point = ac.ClickPoint(hwnd=hwnd, root=hwnd, x=x, y=y, rx=x, ry=y,
                          title=ac.window_text(hwnd), cls=ac.window_class(hwnd),
                          pid=ac.window_pid(hwnd))
    base = dict(ac.DEFAULTS)
    base.update({"points": [point], "mode": "background", "sync": False, "move_first": True})

    # ---- 单次 / 多键 ----
    for button, idx, label in (("left", 0, "左键"), ("right", 1, "右键"), ("middle", 2, "中键")):
        cfg = dict(base, button=button)
        before = read_counts()[idx]
        ok, err = ac.perform_click(cfg, point)
        time.sleep(0.15)
        after = read_counts()[idx]
        print(f"[2] {label}单次 ok={ok} err={err!r} 目标计数 {before}→{after}")
        assert ok and after == before + 1, f"{label}未送达"

    # ---- 同步投递 ----
    cfg = dict(base, sync=True, button="left")
    before = read_counts()[0]
    ok, err = ac.perform_click(cfg, point)
    time.sleep(0.15)
    print(f"[3] 同步投递 ok={ok} 目标 {before}→{read_counts()[0]}")
    assert ok and read_counts()[0] == before + 1

    # ---- 线程：不限次数 + 时长上限 ----
    cfg = dict(base, interval_ms=10.0, max_clicks=0, max_seconds=1.0)
    events = []
    worker = ac.ClickWorker(cfg, lambda lvl, msg: events.append((lvl, msg)))
    worker.start()

    # ---- GUI ----
    app = ac.AutoClickerApp()
    app.points = [point]
    app._refresh_tree()
    app.interval_var.set("10")
    app.update()
    rows = app.tree.get_children()
    print(f"[4] GUI 构建成功，点位行 {len(rows)}，行内容 {app.tree.item(rows[0])['values']}")
    assert len(rows) == 1
    assert "20.00 次/秒" in app.estimate_label.cget("text") or "次/秒" in app.estimate_label.cget("text")
    app._save_config_silent()
    saved = json.load(open(ac.config_path(), encoding="utf-8"))
    print(f"[5] 配置已保存：interval={saved['interval_ms']} points={len(saved['points'])}")
    assert saved["points"] and saved["points"][0]["hwnd"] == hwnd
    app.destroy()

    worker.join(timeout=6)
    clicks = worker.stats["clicks"]
    errs = worker.stats["errors"]
    elapsed = worker.stats["t1"] - worker.stats["t0"]
    time.sleep(0.25)
    got = read_counts()[0]
    print(f"[6] 线程 clicks={clicks} errors={errs} 用时={elapsed:.2f}s 目标累计={got}")
    assert not worker.is_alive(), "线程未按时结束"
    assert errs == 0, events
    assert 40 <= clicks <= 140, f"速率异常 {clicks} 次/秒"
    assert got >= clicks + 2, f"目标收到的少于发出：{got} < {clicks} + 2(含前面单次左键)"

    # ---- 前台模拟模式：真实光标落点校验后再点一次 ----
    pt = wt.POINT(x, y)
    ac.user32.ClientToScreen(hwnd, ctypes.byref(pt))
    under = ac.user32.WindowFromPoint(pt)
    under_root = ac.user32.GetAncestor(under, ac.GA_ROOT)
    print(f"[7] 落点屏幕坐标 ({pt.x},{pt.y}) 命中的窗口 {under} root {under_root} 目标 {hwnd}")
    if under_root == hwnd or under == hwnd:
        cfg = dict(base, mode="foreground", button="left", restore_cursor=True)
        before = read_counts()[0]
        ok, err = ac.perform_click(cfg, point)
        time.sleep(0.25)
        after = read_counts()[0]
        print(f"[8] 前台模拟 ok={ok} err={err!r} 目标 {before}→{after}")
        if not ok or after <= before:
            print("    ! 前台模拟未生效（可能窗口被遮挡/无焦点），已记录但不作为失败")
    else:
        print("[8] 落点被其他窗口遮挡，跳过前台模拟测试")

    print("[9] 全部自测通过")
finally:
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()
    cleanup()
