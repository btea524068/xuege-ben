"""全域快速鍵（在別的程式裡也能按）：用 Windows RegisterHotKey。可以在設定裡自己改按鍵。"""
import threading, ctypes, logging
from ctypes import wintypes
log = logging.getLogger('hotkeys')
MOD = {'CTRL': 0x2, 'ALT': 0x1, 'SHIFT': 0x4, 'WIN': 0x8}
MOD_NOREPEAT = 0x4000
VK = {'LEFT': 0x25, 'UP': 0x26, 'RIGHT': 0x27, 'DOWN': 0x28, 'SPACE': 0x20, 'HOME': 0x24, 'END': 0x23, 'PAGEUP': 0x21, 'PAGEDOWN': 0x22}
VK.update({chr(c): c for c in range(0x41, 0x5B)}); VK.update({str(d): 0x30 + d for d in range(10)}); VK.update({f'F{n}': 0x6F + n for n in range(1, 13)})
ACTIONS = [('overlay', '開關桌面歌詞'), ('lock', '桌面歌詞鎖定／解鎖（鎖定後滑鼠可點到下面的視窗）'), ('again', '重唱這句'), ('ab', 'A-B 循環'),
           ('earlier', '歌詞提早 0.1 秒'), ('later', '歌詞延後 0.1 秒'), ('toggle', '播放／暫停')]
# 預設避開 Ctrl+Alt+R、Ctrl+Alt+空白鍵（常被顯示卡、輸入法軟體佔用）
DEFAULT = {'overlay': 'CTRL+ALT+L', 'lock': 'CTRL+ALT+K', 'again': 'CTRL+ALT+SHIFT+R', 'ab': 'CTRL+ALT+A',
           'earlier': 'CTRL+ALT+LEFT', 'later': 'CTRL+ALT+RIGHT', 'toggle': 'CTRL+ALT+SHIFT+P'}
NAMES = {'CTRL': 'Ctrl', 'ALT': 'Alt', 'SHIFT': 'Shift', 'WIN': 'Win', 'LEFT': '←', 'RIGHT': '→', 'UP': '↑', 'DOWN': '↓', 'SPACE': '空白鍵'}
_st = {'tid': None, 'handler': None, 'res': {}, 'want': {}, 'ev': threading.Event()}

def current(user):
    d = dict(DEFAULT); d.update({k: v for k, v in (user or {}).items() if k in d and v}); return d

def pretty(combo):
    return [NAMES.get(p, p) for p in combo.split('+')]

def _parse(combo):
    mods, vk = 0, None
    for p in combo.upper().split('+'):
        if p in MOD: mods |= MOD[p]
        elif p in VK: vk = VK[p]
    return mods, vk

def _register(u):
    for n in range(1, len(ACTIONS) + 1):
        u.UnregisterHotKey(None, n)
    res = {}
    for n, (act, _) in enumerate(ACTIONS, 1):
        mods, vk = _parse(_st['want'].get(act, ''))
        res[act] = bool(vk and mods and u.RegisterHotKey(None, n, mods | MOD_NOREPEAT, vk))
    _st['res'] = res

def start(handler, user=None):
    """handler(action)；回傳 {action: 是否註冊成功}（被別的程式佔用就會失敗）"""
    _st['handler'] = handler; _st['want'] = current(user); ready = threading.Event()
    def run():
        try:
            u = ctypes.windll.user32; k = ctypes.windll.kernel32
            _st['tid'] = k.GetCurrentThreadId()
            _register(u); ready.set()
            msg = wintypes.MSG()
            while u.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
                if msg.message == 0x0312 and 1 <= msg.wParam <= len(ACTIONS):
                    try: _st['handler'](ACTIONS[msg.wParam - 1][0])
                    except Exception: log.exception('hotkey')
                elif msg.message == 0x8001:      # 重新註冊（設定改了）
                    _register(u); _st['ev'].set()
        except Exception:
            log.exception('hotkeys'); ready.set()
    threading.Thread(target=run, daemon=True).start()
    ready.wait(3)
    return dict(_st['res'])

def reload(user):
    _st['want'] = current(user); _st['ev'].clear()
    try:
        ctypes.windll.user32.PostThreadMessageW(_st['tid'], 0x8001, 0, 0); _st['ev'].wait(3)
    except Exception:
        log.exception('reload')
    return dict(_st['res'])
