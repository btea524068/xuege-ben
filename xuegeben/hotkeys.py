"""全域快速鍵（在別的程式裡也能按）：用 Windows RegisterHotKey。"""
import threading, ctypes, logging
from ctypes import wintypes
log = logging.getLogger('hotkeys')
MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x1, 0x2, 0x4000
VK = {'L': 0x4C, 'R': 0x52, 'A': 0x41, 'K': 0x4B, 'LEFT': 0x25, 'RIGHT': 0x27, 'SPACE': 0x20}
DEFAULT = [('L', 'overlay', '開關桌面歌詞'), ('K', 'lock', '桌面歌詞鎖定／解鎖（鎖定後滑鼠可點到下面的視窗）'),
           ('R', 'again', '重唱這句'), ('A', 'ab', 'A-B 循環'), ('LEFT', 'earlier', '歌詞提早 0.1 秒'), ('RIGHT', 'later', '歌詞延後 0.1 秒'),
           ('SPACE', 'toggle', '播放／暫停')]

def start(handler):
    """handler(action)；回傳 {action: 是否註冊成功}（被別的程式佔用就會失敗）"""
    res = {}; ready = threading.Event()
    def run():
        try:
            u = ctypes.windll.user32
            for n, (k, act, _) in enumerate(DEFAULT, 1):
                res[act] = bool(u.RegisterHotKey(None, n, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK[k]))
            ready.set()
            msg = wintypes.MSG()
            while u.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
                if msg.message == 0x0312 and 1 <= msg.wParam <= len(DEFAULT):
                    try: handler(DEFAULT[msg.wParam - 1][1])
                    except Exception: log.exception('hotkey')
        except Exception:
            log.exception('hotkeys'); ready.set()
    threading.Thread(target=run, daemon=True).start()
    ready.wait(3)
    return res
