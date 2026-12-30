"""今天練歌了沒：主程式（Windows）。視窗用 WebView2 顯示 ui/ 裡的介面，背景跑 engine。"""
import os, sys, json, threading, logging, ctypes
import webview
from xuegeben.engine import Engine

APP = '今天練歌了沒'
VERSION = '0.1.1'
BASE = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__))
RES = getattr(sys, '_MEIPASS', BASE)
DATA = os.environ.get('XGB_DATA') or os.path.join(os.environ.get('LOCALAPPDATA', BASE), APP)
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

def _retext(words, text):
    """繁簡轉換是一字對一字，把逐字時間套到轉好的字上"""
    out, i = [], 0
    for st, du, w in words:
        out.append((st, du, text[i:i + len(w)])); i += len(w)
    return out

def window_size():
    try:
        sc = webview.screens[0]
        return min(1440, int(sc.width * 0.92)), min(900, int(sc.height * 0.88))
    except Exception:
        return 1280, 800

class Api:
    def __init__(self):
        self._cfg = load_cfg(); self._win = None; self._overlay = None
        self._eng = Engine(DATA, self._push, self._cfg)
        self._lastsnap = None

    def _push(self, snap):
        s = json.dumps(snap, ensure_ascii=False, default=str)
        for w in (self._win, self._overlay):
            if w:
                try: w.evaluate_js(f'window.onState && onState({s})')
                except Exception: pass

    # 給畫面呼叫的功能
    def lyric(self):
        s = self._eng.song
        if not s or not s.lyric: return None
        from dataclasses import asdict
        from xuegeben.textnorm import to_trad
        lines = [asdict(l) for l in s.lyric.lines]
        if self._cfg.get('trad', True) and s.lang in ('國語', '台語', '粵語', ''):   # 簡體歌詞轉繁體（日文不轉，會把日文漢字改錯）
            import re as _re
            for d in lines:
                if not _re.search(r'[\u3040-\u30ff]', d['text']):
                    tt = to_trad(d['text'])
                    if tt != d['text']:
                        d['words'] = _retext(d['words'], tt); d['text'] = tt
                d['trans'] = to_trad(d['trans']) if d.get('trans') else ''
        return {'lines': lines, 'kind': s.lyric.kind, 'source': s.lyric.source,
                'cands': [{'source': c.source, 'title': c.title, 'artist': c.artist, 'kind': c.lyric.kind, 'score': round(c.final * 100), 'why': c.why}
                          for c in s.cands]}
    def nudge(self, sec): self._eng.nudge(float(sec))
    def use_candidate(self, i): self._eng.use_candidate(int(i))
    def songs(self, lang='', text='', fav=False): return self._eng.lib.songs(lang, text, fav)
    def update_song(self, sid, field, value): self._eng.lib.update(int(sid), **{field: value})
    def mark(self, sid, idx, state): self._eng.lib.mark(int(sid), int(idx), state)
    def settings(self): return self._cfg
    def set(self, k, v):
        self._cfg[k] = v
        json.dump(self._cfg, open(CFG_PATH, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    def devices(self):
        from xuegeben.capture import list_devices
        d = list_devices(); d['apps'] = self._eng.status.get('apps', []); return d
    def set_input(self, spec):
        self.set('in_dev', spec or ''); self._eng.cap.set_source(spec or ''); return True
    def scan_inputs(self):
        """每個裝置錄 0.8 秒，看哪個有聲音（找機架或播放器實際輸出到哪裡）"""
        from xuegeben.capture import list_devices, level_of
        from concurrent.futures import ThreadPoolExecutor
        d = list_devices()
        specs = [('spk:' + x['id'], x['name']) for x in d['out']] + [('mic:' + x['id'], x['name']) for x in d['in']]
        with ThreadPoolExecutor(8) as ex:
            lv = list(ex.map(lambda sp: level_of(sp[0]), specs))
        return [{'spec': sp, 'name': n, 'level': round(l, 4)} for (sp, n), l in zip(specs, lv)]
    def replay_line(self):
        from xuegeben.capture import play, friendly
        a, txt = self._eng.line_clip()
        if a is None:
            return {'ok': False, 'msg': txt}
        try:
            name = play(a, self._cfg.get('out_dev', ''), self._eng.cap)
            return {'ok': True, 'msg': f'重聽：{txt}（從 {name} 播出）'}
        except Exception as e:
            return {'ok': False, 'msg': '播放失敗：' + friendly(e)}
    def test_output(self):
        import numpy as np
        from xuegeben.capture import play, RATE, friendly
        t = np.arange(int(RATE * 0.6)) / RATE
        tone = (np.sin(2 * np.pi * 660 * t) * np.minimum(1, (0.6 - t) * 8) * 8000).astype(np.int16)
        try:
            import threading, time as _t
            cap = self._eng.cap; before = cap.level(1.0)
            box = {}
            def go():
                try: box['name'] = play(tone, self._cfg.get('out_dev', ''), None)
                except Exception as e: box['err'] = e
            th = threading.Thread(target=go, daemon=True); th.start()
            _t.sleep(0.75); during = cap.level(0.5); th.join(3)
            if 'err' in box:
                raise box['err']
            heard = during > max(0.01, before * 1.5)
            msg = '已從 ' + box.get('name', '輸出裝置') + ' 播出測試音；'
            msg += '辨識音源有收到，設定正確' if heard else '辨識音源沒有收到測試音（如果辨識音源和輸出裝置不是同一條路，這是正常的；用機架時請在播歌時看音量表有沒有動）'
            return {'ok': True, 'heard': heard, 'msg': msg}
        except Exception as e:
            return {'ok': False, 'msg': '播放失敗：' + friendly(e)}
    def toggle_overlay(self):
        if self._overlay:
            self._overlay.destroy(); self._overlay = None; return False
        self._overlay = webview.create_window('桌面歌詞', os.path.join(RES, 'ui', 'overlay.html'), js_api=self, width=760, height=150,
                                             frameless=True, on_top=True, transparent=True, easy_drag=True)
        return True
    def version(self): return VERSION
    def about(self):
        def rd(*parts):
            for base in (RES, BASE):
                f = os.path.join(base, *parts)
                if os.path.exists(f):
                    return open(f, encoding='utf-8').read()
            return ''
        build = {}
        try: build = json.loads(rd('ui', 'build.json') or '{}')
        except Exception: pass
        st = self._eng.status
        return {'app': APP, 'version': VERSION, 'build': build, 'terms': rd('LICENSE.txt'), 'changelog': rd('版本紀錄.md'),
                'third': json.loads(rd('docs', 'third_party.json') or '[]'), 'data_dir': DATA,
                'asr': st.get('asr_device') or st.get('asr_state') or '', 'device': st.get('device', '')}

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
            got = api._win.evaluate_js("JSON.stringify({song: S.song && S.song.title, state: S.song && S.song.state, src: S.song && S.song.source, n: LY ? LY.lines.length : 0, idx: S.idx, cur: (document.querySelector('.ly.cur')||{}).textContent ? 1 : 0, curtext: (document.querySelector('.ly.cur')||{}).textContent || '', first3: LY ? LY.lines.slice(0,3).map(l=>l.text.length) : [], w: innerWidth, lyw: (document.querySelector('#lyr')||{}).clientWidth || 0})")
            if got and '"n":0' not in got and '"cur":1' in got:
                break
        res['flow'] = got
        try:
            api._win.on_top = True; time.sleep(1.5)
            api._win.evaluate_js("go('now')"); time.sleep(2)
            # 專案是公開的：截圖存檔前把歌詞區塊模糊掉，不把歌詞內容留在網路上
            api._win.evaluate_js("document.querySelector('#lyr') && (document.querySelector('#lyr').style.filter='blur(16px)')"); time.sleep(0.5)
            from PIL import ImageGrab
            ImageGrab.grab().save(os.path.join(out_dir, 'gui_flow.png'))
        except Exception:
            pass
        # 音源設定：重聽這句、找出有聲音的裝置、切換辨識音源、跟隨的播放程式
        try:
            time.sleep(3); res['replay'] = api.replay_line()
        except Exception as e:
            res['replay'] = 'error: ' + str(e)
        try:
            api._win.evaluate_js("go('set')"); time.sleep(2.5)
            res['set_ui'] = api._win.evaluate_js("JSON.stringify({in_opts: document.querySelectorAll('.arow select')[0].options.length, app_opts: [...document.querySelectorAll('.arow select')[1].options].map(o=>o.textContent), out_opts: document.querySelectorAll('.arow select')[2].options.length, meter: (document.querySelector('#lvbar')||{style:{}}).style.width, dev: (document.querySelector('#lvtxt')||{}).textContent})")
            api._win.evaluate_js("scanIn()"); time.sleep(6)
            res['scan_ui'] = api._win.evaluate_js("document.querySelectorAll('.srow').length")
            from PIL import ImageGrab
            ImageGrab.grab().save(os.path.join(out_dir, 'gui_audio.png'))
            devs = api.devices()
            if devs['out']:
                api._win.evaluate_js(f"setIn('spk:{devs['out'][0]['id']}')"); time.sleep(3)
                res['switch'] = {'device': api._eng.cap.device, 'err': api._eng.cap.err, 'level': api._eng.cap.level(1.0)}
                api._win.evaluate_js("setIn('')"); time.sleep(2)
                res['switch_back'] = api._eng.cap.device
            res['test_out'] = api.test_output()
        except Exception as e:
            res['set_ui_err'] = str(e)
        ch.kill(); api._win.on_top = False
    except Exception as e:
        res['flow'] = 'error: ' + str(e)
    for p in ('now', 'lib', 'learn', 'set', 'about'):
        try:
            api._win.evaluate_js(f"go('{p}')"); time.sleep(2.5 if p == 'about' else 1.5)
            ok = api._win.evaluate_js("document.querySelector('#main').innerText.length")
            api._win.evaluate_js("document.querySelectorAll('#lyr, .lines').forEach(e => e.style.filter='blur(16px)')"); time.sleep(0.3)
            res[p] = ok
            try:
                from PIL import ImageGrab
                ImageGrab.grab().save(os.path.join(out_dir, f'gui_{p}.png'))
            except Exception as e:
                res[p + '_shot'] = str(e)
        except Exception as e:
            res[p] = 'error: ' + str(e)
    json.dump(res, open(os.path.join(out_dir, 'gui.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    api._win.destroy()

def main():
    if '--selftest' in sys.argv:
        out_dir = sys.argv[sys.argv.index('--selftest') + 1]
        os.makedirs(out_dir, exist_ok=True)
        from xuegeben import selftest
        selftest.run(os.path.join(out_dir, 'selftest.json'))
        if '--noselftest-gui' in sys.argv: return
        api = Api()
        api._win = webview.create_window(APP, os.path.join(RES, 'ui', 'app.html'), js_api=api, width=window_size()[0], height=window_size()[1])
        api._eng.start()
        webview.start(gui_selftest, (api, out_dir), gui='edgechromium')
        api._eng.stop(); return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    api = Api()
    api._win = webview.create_window(APP, os.path.join(RES, 'ui', 'app.html'), js_api=api, width=window_size()[0], height=window_size()[1], min_size=(960, 640), background_color='#07080d')
    api._eng.start()
    webview.start(gui='edgechromium', debug='--debug' in sys.argv)
    api._eng.stop()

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
