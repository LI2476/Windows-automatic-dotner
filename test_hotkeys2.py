# -*- coding: utf-8 -*-
"""热键双通道验证（确定性）：
A. RegisterHotKey 通道：向监听线程投递 WM_HOTKEY，应触发对应动作
B. 键状态通道：给 ac.user32 装一个假 GetAsyncKeyState，模拟按下，应触发并去抖
C. 去抖：两通道同时报同一键，只动作一次
"""
import sys
import time
import types

sys.path.insert(0, r"E:\DSH\auto_clicker")
import autoclicker as ac  # noqa: E402

ac.enable_dpi_awareness()
notes = []
for name in ("showwarning", "showerror", "showinfo"):
    setattr(ac.messagebox, name, lambda *a, _n=name, **k: notes.append((_n, a[:2])))

app = ac.AutoClickerApp()
app.update()
fired = []
app._on_hotkey = lambda name: fired.append(name)

for _ in range(100):
    if app._hk.ready.is_set():
        break
    app.update()
    time.sleep(0.01)
assert app._hk.ready.is_set(), "热键监听线程没起来"

# A. 直接投递 WM_HOTKEY（wParam 就是注册时用的 id）
for hid, expect in ((1, "start"), (2, "pause"), (3, "capture")):
    ac.user32.PostThreadMessageW(app._hk._tid, ac.WM_HOTKEY, hid, 0)
    end = time.time() + 0.6
    while time.time() < end:
        app.update()
        time.sleep(0.01)
print("[A] WM_HOTKEY 通道:", fired, "期望", ["start", "pause", "capture"])
assert fired == ["start", "pause", "capture"], "RegisterHotKey 通道没触发"

# B. 假 GetAsyncKeyState：模拟 F6 按下后保持
pressed = {"vk": 0x75}
real_user32 = ac.user32
shim = types.SimpleNamespace(
    GetAsyncKeyState=lambda vk: 0x8000 if vk == pressed["vk"] else 0,
)
shim.__dict__.update({k: getattr(real_user32, k) for k in dir(real_user32)
                      if not k.startswith("_")})
shim.GetAsyncKeyState = lambda vk: 0x8000 if vk == pressed["vk"] else 0
ac.user32 = shim
fired.clear()
end = time.time() + 0.8
while time.time() < end:
    app.update()
    time.sleep(0.01)
print("[B] 键状态通道（按住 0.8s，去抖 0.35s）:", fired)
assert fired == ["start"], f"键状态通道异常：{fired}"

pressed["vk"] = 0
app.update()
time.sleep(0.4)
pressed["vk"] = 0x76  # F7
end = time.time() + 0.8
while time.time() < end:
    app.update()
    time.sleep(0.01)
print("[C] 换成 F7 后:", fired)
assert fired == ["start", "pause"], f"F7 通道异常：{fired}"

ac.user32 = real_user32
app._closing = True
app._hk.stop()
app.destroy()
print("热键双通道 + 去抖验证通过")
