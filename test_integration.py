# -*- coding: utf-8 -*-
"""端到端集成测试：真实目标窗口 + 完整界面 + 开始/暂停/继续/停止 + 热键轮询。"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import autoclicker as ac  # noqa: E402

count_file = os.path.join(HERE, "_i_count.txt")
meta_file = os.path.join(HERE, "_i_meta.txt")
for path in (count_file, meta_file):
    try:
        os.remove(path)
    except OSError:
        pass


def read_count() -> int:
    try:
        with open(count_file, encoding="utf-8") as handle:
            return int(handle.read().split()[0])
    except (OSError, ValueError, IndexError):
        return 0


proc = subprocess.Popen([sys.executable, os.path.join(HERE, "test_native_target.py"),
                         count_file, meta_file])
app = None
try:
    for _ in range(200):
        if os.path.exists(meta_file) and open(meta_file, encoding="utf-8").read().strip():
            break
        time.sleep(0.05)
    hwnd, x, y = (int(v) for v in open(meta_file, encoding="utf-8").read().split())

    app = ac.AutoClickerApp()
    app.points = [ac.ClickPoint(hwnd=hwnd, root=hwnd, x=x, y=y, rx=x, ry=y,
                                title=ac.window_text(hwnd), pid=ac.window_pid(hwnd))]
    app._refresh_tree()
    app.interval_var.set("20")
    app.jitter_var.set("0")
    app.max_clicks_var.set("0")
    app.max_seconds_var.set("0")
    app.button_var.set("左键")
    app.mode_var.set("background")
    app.to_root_var.set(False)
    app.sync_var.set(False)
    app.move_first_var.set(True)
    app.order_var.set("sequence")
    app.update()

    log = []
    app._start()
    print("[1] 启动后状态 =", app.state, "| 按钮 =", app.start_btn.cget("text"),
          "| 计时文本 =", app.counter_label.cget("text"))
    assert app.state == ac.STATE_RUNNING
    assert str(app.btn_capture.cget("state")) == "disabled"

    # 让事件循环跑一会儿（这是真实的主循环驱动，不是 sleep）
    end = time.time() + 1.2
    while time.time() < end:
        app.update()
        time.sleep(0.01)
    during = read_count()
    print("[2] 运行 ~1.2s 后：目标计数 =", during, "| 状态栏文本 =", app.counter_label.cget("text"))
    assert during >= 20, f"点击次数太少：{during}"

    # 暂停
    app._toggle_pause()
    assert app.state == ac.STATE_PAUSED
    time.sleep(0.15)
    frozen_at = read_count()
    end = time.time() + 0.6
    while time.time() < end:
        app.update()
        time.sleep(0.01)
    print(f"[3] 暂停 0.6s：目标计数 {frozen_at} → {read_count()}")
    assert read_count() - frozen_at <= 2, "暂停后仍在点击"
    print("    暂停按钮文本 =", app.pause_btn.cget("text"))

    # 继续
    app._toggle_pause()
    assert app.state == ac.STATE_RUNNING
    end = time.time() + 0.6
    while time.time() < end:
        app.update()
        time.sleep(0.01)
    after_resume = read_count()
    print(f"[4] 继续 0.6s：目标计数 {frozen_at} → {after_resume}")
    assert after_resume > frozen_at + 5

    # 停止
    app._stop()
    print("[5] 停止后状态 =", app.state, "| 按钮 =", app.start_btn.cget("text"))
    assert app.state == ac.STATE_IDLE
    assert app.worker is None
    stopped_at = read_count()
    end = time.time() + 0.4
    while time.time() < end:
        app.update()
        time.sleep(0.01)
    print(f"[6] 停止后 0.4s：目标计数 {stopped_at} → {read_count()}（应不变）")
    assert read_count() == stopped_at

    # 热键轮询不应崩溃，且能识别按下状态
    app._poll_hotkeys()
    app._on_hotkey("capture")
    print("[7] 热键回调正常，_capturing =", app._capturing)
    app._capturing = False

    # 次数上限自动停止
    app.points = [app.points[0]]
    app.max_clicks_var.set("15")
    app.interval_var.set("10")
    app._start()
    end = time.time() + 3.0
    while time.time() < end and app.worker is not None:
        app.update()
        time.sleep(0.01)
    print("[8] 次数上限：worker =", app.worker, "| 状态 =", app.state)
    assert app.worker is None and app.state == ac.STATE_IDLE

    # 日志里有内容
    text = app.log_text.get("1.0", "end")
    for line in text.strip().splitlines()[-6:]:
        print("   |", line)
    assert "开始点击" in text and "已停止" in text

    print("[9] 端到端集成测试通过")
finally:
    if app is not None:
        try:
            app._closing = True
            if app.worker:
                app.worker.stop()
            app.destroy()
        except Exception:
            pass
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
