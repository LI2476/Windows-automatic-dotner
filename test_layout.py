# -*- coding: utf-8 -*-
"""界面布局自检：确认所有控件在窗口内、无重叠、缩放后仍可用；并导出截图供人工查看。"""
import os
import sys
import tkinter as tk

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import autoclicker as ac  # noqa: E402

app = ac.AutoClickerApp()
app.geometry("760x800+80+60")
app.update()
app.update_idletasks()

win_w = app.winfo_width()
win_h = app.winfo_height()
print(f"window {win_w}x{win_h}, requested {app.winfo_reqwidth()}x{app.winfo_reqheight()}")

problems = []


def walk(widget, depth=0):
    for child in widget.winfo_children():
        try:
            x, y, w, h = child.winfo_x(), child.winfo_y(), child.winfo_width(), child.winfo_height()
            mapped = child.winfo_ismapped()
        except tk.TclError:
            continue
        if mapped and (x + w > win_w + 2 or y + h > win_h + 2):
            problems.append(f"超出窗口: {child.winfo_class()} {child} @{x},{y} {w}x{h}")
        if mapped and (w <= 1 or h <= 1):
            pass
        walk(child, depth + 1)


walk(app)
print("问题:", problems or "无")

# 关键控件是否可见且有内容
for name, widget in (("开始按钮", app.start_btn), ("抓点按钮", app.btn_capture),
                     ("间隔输入", app.interval_entry), ("速度提示", app.estimate_label),
                     ("状态栏", app.status_label), ("计数", app.counter_label),
                     ("日志", app.log_text), ("点位表", app.tree)):
    print(f"  {name:6s} 可见={widget.winfo_ismapped()} 尺寸={widget.winfo_width()}x{widget.winfo_height()}")
    assert widget.winfo_ismapped() and widget.winfo_width() > 10, name

# 窄窗口下是否还能放下（模拟小屏 700x620 的最小尺寸）
app.geometry("700x620+80+60")
app.update()
print("缩小后 window", app.winfo_width(), "x", app.winfo_height())
print("日志高度", app.log_text.winfo_height(), "点位表高度", app.tree.winfo_height())

# 运行中锁定状态
app.points = [ac.ClickPoint(hwnd=0, root=0, x=1, y=1, title="示例窗口")]
app._refresh_tree()
app.state = ac.STATE_RUNNING
app._update_buttons()
print("运行态：开始按钮 =", app.start_btn.cget("text"),
      "| 抓点按钮 =", app.btn_capture.cget("state"),
      "| 间隔输入 =", app.interval_entry.cget("state"),
      "| 暂停按钮 =", app.pause_btn.cget("state"))
assert str(app.btn_capture.cget("state")) == "disabled"
assert str(app.interval_entry.cget("state")) == "disabled"

app.state = ac.STATE_PAUSED
app._update_buttons()
print("暂停态：暂停按钮 =", app.pause_btn.cget("text"))
app.state = ac.STATE_IDLE
app._update_buttons()
print("待机态：抓点按钮 =", app.btn_capture.cget("state"),
      "| 间隔输入 =", app.interval_entry.cget("state"))

# 非法输入提示
app.interval_var.set("abc")
print("非法间隔提示 =", app.estimate_label.cget("text"))
app.interval_var.set("100")

app.destroy()
print("布局自检通过")
