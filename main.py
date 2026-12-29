"""今天練歌了沒：主程式（Windows）。視窗用 WebView2 顯示 ui/ 裡的介面，背景跑 engine。"""
import os, sys, json, threading, logging, ctypes
import webview
from xuegeben.engine import Engine

APP = '今天練歌了沒'
VERSION = '0.1.0'
BASE = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__))
RES = getattr(sys, '_MEIPASS', BASE)
DATA = os.path.join(os.environ.get('LOCALAPPDATA', BASE), APP)
os.makedirs(DATA, exist_ok=True)
if sys.stdout is None or sys.stderr is None:   # 沒有主控台視窗時，把輸出導到記錄檔
    _lf = open(os.path.join(DATA, 'console.txt'), 'w', encoding='utf-8', buffering=1); sys.stdout = sys.stdout or _lf; sys.stderr = sys.stderr or _lf
for _s in (sys.stdout, sys.stderr):   # 中文 Windows 主控台預設不是 UTF-8，印中文會出錯讓程式當掉
    try: _s.reconfigure(encoding='utf-8', errors='replace')
    except Exception: pass
logging.basicConfig(filename=os.path.join(DATA, 'log.txt'), level=logging.INFO, format='%(asctime)s %(name)s %(message)s', encoding='utf-8')
CFG_PATH = os.path.join(DATA, 'settings.json')
DEFAULT = {'asr': 'auto', 'use_media': True, 'trad': True, 'autosave': True, 'overlay': False, 'font': 48, 'overlay_opacity': 0.62}

def load_cfg():
    try:
        return {**DEFAULT, **json.load(open(CFG_PATH, encoding='utf-8'))}
    except Exception:
        return dict(DEFAULT)

class Api:
    def __init__(self):
        self.cfg = load_cfg(); self.win = None; self.overlay = None
        self.eng = Engine(DATA, self._push, self.cfg)
        self._last = None

    def _push(self, snap):
        s = json.dumps(snap, ensure_ascii=False, default=str)
        for w in (self.win, self.overlay):
            if w:
                try: w.evaluate_js(f'window.onState && onState({s})')
                except Exception: pass

    # 給畫面呼叫的功能
    def lyric(self):
        s = self.eng.song
        if not s or not s.lyric: return None
        from dataclasses import asdict
        return {'lines': [asdict(l) for l in s.lyric.lines], 'kind': s.lyric.kind, 'source': s.lyric.source,
                'cands': [{'source': c.source, 'title': c.title, 'artist': c.artist, 'kind': c.lyric.kind, 'score': round(c.final * 100), 'why': c.why}
                          for c in s.cands]}
    def nudge(self, sec): self.eng.nudge(float(sec))
    def use_candidate(self, i): self.eng.use_candidate(int(i))
    def songs(self, lang='', text='', fav=False): return self.eng.lib.songs(lang, text, fav)
    def update_song(self, sid, field, value): self.eng.lib.update(int(sid), **{field: value})
    def mark(self, sid, idx, state): self.eng.lib.mark(int(sid), int(idx), state)
    def settings(self): return self.cfg
    def set(self, k, v):
        self.cfg[k] = v
        json.dump(self.cfg, open(CFG_PATH, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    def toggle_overlay(self):
        if self.overlay:
            self.overlay.destroy(); self.overlay = None; return False
        self.overlay = webview.create_window('桌面歌詞', os.path.join(RES, 'ui', 'overlay.html'), js_api=self, width=760, height=150,
                                             frameless=True, on_top=True, transparent=True, easy_drag=True)
        return True
    def version(self): return VERSION

def gui_selftest(api, out_dir):
    """開視窗、等畫面載入、檢查每一頁都畫得出來，截圖存檔後關掉"""
    import time
    res = {}
    time.sleep(6)
    # 模擬在 Chrome 播「晴天」：檢查有沒有自動認出、找到歌詞、歌詞跟著時間走
    try:
        from xuegeben.selftest import chrome_session
        ch = chrome_session(); t0 = time.time(); got = None
        while time.time() - t0 < 60:
            time.sleep(2)
            got = api.win.evaluate_js("JSON.stringify({song: S.song && S.song.title, state: S.song && S.song.state, src: S.song && S.song.source, n: LY ? LY.lines.length : 0, idx: S.idx, cur: (document.querySelector('.ly.cur')||{}).textContent ? 1 : 0})")
            if got and '"n":0' not in got and '"cur":1' in got:
                break
        res['flow'] = got
        try:
            from PIL import ImageGrab
            ImageGrab.grab().save(os.path.join(out_dir, 'gui_flow.png'))
        except Exception:
            pass
        ch.kill()
    except Exception as e:
        res['flow'] = 'error: ' + str(e)
    for p in ('now', 'lib', 'learn', 'set'):
        try:
            api.win.evaluate_js(f"go('{p}')"); time.sleep(1.5)
            ok = api.win.evaluate_js("document.querySelector('#main').innerText.length")
            res[p] = ok
            try:
                from PIL import ImageGrab
                ImageGrab.grab().save(os.path.join(out_dir, f'gui_{p}.png'))
            except Exception as e:
                res[p + '_shot'] = str(e)
        except Exception as e:
            res[p] = 'error: ' + str(e)
    json.dump(res, open(os.path.join(out_dir, 'gui.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    api.win.destroy()

def main():
    if '--selftest' in sys.argv:
        out_dir = sys.argv[sys.argv.index('--selftest') + 1]
        os.makedirs(out_dir, exist_ok=True)
        from xuegeben import selftest
        selftest.run(os.path.join(out_dir, 'selftest.json'))
        if '--noselftest-gui' in sys.argv: return
        api = Api()
        api.win = webview.create_window(APP, os.path.join(RES, 'ui', 'app.html'), js_api=api, width=1440, height=900)
        api.eng.start()
        webview.start(gui_selftest, (api, out_dir), gui='edgechromium')
        api.eng.stop(); return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    api = Api()
    api.win = webview.create_window(APP, os.path.join(RES, 'ui', 'app.html'), js_api=api, width=1440, height=900, min_size=(1200, 720), background_color='#07080d')
    api.eng.start()
    webview.start(gui='edgechromium', debug='--debug' in sys.argv)
    api.eng.stop()

if __name__ == '__main__':
    try:
        main()
    except Exception:
        import traceback
        logging.error('程式錯誤\n' + traceback.format_exc())
        if '--selftest' not in sys.argv:
            try:
                ctypes.windll.user32.MessageBoxW(0, '今天練歌了沒 發生錯誤，詳細記錄在：\n' + os.path.join(DATA, 'log.txt'), '今天練歌了沒', 0x10)
            except Exception:
                pass
        sys.exit(1)
