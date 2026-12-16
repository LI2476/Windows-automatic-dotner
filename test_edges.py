# -*- coding: utf-8 -*-
"""边界场景验证：多点顺序/随机、双击按钮、目标中途关闭自动停止、配置重载、非法参数。"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import autoclicker as ac  # noqa: E402

count_file = os.path.join(HERE, "_e_count.txt")
meta_file = os.path.join(HERE, "_e_meta.txt")


def reset():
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
            return [int(v) for v in parts]
    except (OSError, ValueError):
        pass
    return [0, 0, 0]


def start_target():
    reset()
    proc = subprocess.Popen([sys.executable, os.path.join(HERE, "test_native_target.py"),
                             count_file, meta_file])
    for _ in range(200):
        if os.path.exists(meta_file) and open(meta_file, encoding="utf-8").read().strip():
            break
        time.sleep(0.05)
    hwnd, x, y = (int(v) for v in open(meta_file, encoding="utf-8").read().split())
    return proc, hwnd, x, y


# ---------- A. 多点 / 双击 / 顺序 ----------
proc, hwnd, x, y = start_target()
try:
    p1 = ac.ClickPoint(hwnd=hwnd, root=hwnd, x=x, y=y, rx=x, ry=y, title="T1")
    p2 = ac.ClickPoint(hwnd=hwnd, root=hwnd, x=x + 50, y=y, rx=x + 50, ry=y, title="T2")
    cfg = dict(ac.DEFAULTS, points=[p1, p2], interval_ms=5.0, max_clicks=6, mode="background")
    ac.ClickWorker(cfg, lambda l, m: None).run()  # 同步跑完
    time.sleep(0.35)  # 目标进程异步消费消息队列
    print("[A1] 6 次多点循环后 左键计数 =", read_counts()[0], "(应为 6)")
    assert read_counts()[0] == 6

    before = read_counts()[0]
    cfg = dict(ac.DEFAULTS, points=[p1], interval_ms=5.0, max_clicks=3,
               mode="background", button="double")
    ac.ClickWorker(cfg, lambda l, m: None).run()
    time.sleep(0.35)
    after = read_counts()[0]
    print(f"[A2] 双击按钮 3 次：左键按下计数 {before} → {after}（每次双击 1 次 DOWN）")
    assert after - before == 3

    cfg = dict(ac.DEFAULTS, points=[p1, p2], interval_ms=5.0, max_clicks=30,
               mode="background", order="random")
    ac.ClickWorker(cfg, lambda l, m: None).run()
    time.sleep(0.5)
    print("[A3] 随机顺序 30 次：计数 =", read_counts()[0], "(6+3+30 = 39)")
    assert read_counts()[0] == 39

    # ---------- B. 目标中途关闭 → 连续失败自动停止 ----------
    before = read_counts()[0]
    cfg = dict(ac.DEFAULTS, points=[p1], interval_ms=5.0, max_clicks=0,
               max_seconds=0, mode="background")
    events = []
    worker = ac.ClickWorker(cfg, lambda l, m: events.append((l, m)))
    worker.start()
    time.sleep(0.3)
    proc.terminate()
    proc.wait(timeout=5)
    worker.join(timeout=5)
    time.sleep(0.2)
    print(f"[B1] 目标关闭后自动结束={not worker.is_alive()} 失败={worker.stats['errors']} "
          f"异常事件={[e for e in events if e[0] == 'error'][:2]}")
    assert not worker.is_alive()
    assert worker.stats["errors"] >= 30
    assert any("自动停止" in m for _l, m in events)
finally:
    try:
        proc.terminate()
        proc.wait(timeout=3)
    except Exception:
        proc.kill()
    reset()

# ---------- C. 配置往返 ----------
proc, hwnd, x, y = start_target()
app = None
try:
    app = ac.AutoClickerApp()
    app.points = [ac.ClickPoint(hwnd=hwnd, root=hwnd, x=x, y=y, rx=x, ry=y,
                                 title="配置测试", cls="C", exe="C:\\x.exe", pid=42)]
    app.interval_var.set("33")
    app.jitter_var.set("12")
    app.max_seconds_var.set("90")
    app.button_var.set("右键")
    app.sync_var.set(True)
    app.to_root_var.set(True)
    app.activate_var.set(False)
    app.order_var.set("random")
    app._save_config_silent()
    app.destroy()
    app = None

    data = json.load(open(ac.config_path(), encoding="utf-8"))
    print(f"[C1] 保存：interval={data['interval_ms']} jitter={data['jitter_pct']} "
          f"max_s={data['max_seconds']} button={data['button']} sync={data['sync']} "
          f"to_root={data['to_root']} activate={data['activate']} order={data['order']} "
          f"points={len(data['points'])}")
    assert data["interval_ms"] == 33 and data["jitter_pct"] == 12
    assert data["button"] == "right" and data["sync"] is True
    assert data["to_root"] is True and data["activate"] is False
    assert data["order"] == "random" and data["points"][0]["title"] == "配置测试"
    assert data["points"][0]["exe"] == "C:\\x.exe"

    app2 = ac.AutoClickerApp()
    print(f"[C2] 重载：interval={app2.interval_var.get()} 右键={app2.button_var.get()} "
          f"点位={len(app2.points)} 表格行={len(app2.tree.get_children())} "
          f"随机={app2.order_var.get()} activate={app2.activate_var.get()}")
    assert app2.interval_var.get() == "33.0" and app2.button_var.get() == "右键"
    assert len(app2.points) == 1 and len(app2.tree.get_children()) == 1
    assert app2.order_var.get() == "random"

    # 非法数字提示
    app2.interval_var.set("12abc")
    result = app2._collect_cfg(quiet=True)
    print("[C3] 非法间隔 -> cfg =", result, "| 提示 =", app2.estimate_label.cget("text"))
    assert result is None
    app2.interval_var.set("50")
    assert app2._collect_cfg(quiet=True)["interval_ms"] == 50.0
    print("[C4] 合法参数通过校验")
    app2.destroy()
finally:
    if app is not None:
        try:
            app.destroy()
        except Exception:
            pass
    try:
        proc.terminate()
        proc.wait(timeout=3)
    except Exception:
        proc.kill()
    reset()

print("[D] 边界场景全部通过")
