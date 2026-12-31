"""今天練歌了沒：主程式（Windows）。視窗用 WebView2 顯示 ui/ 裡的介面，背景跑 engine。"""
import os, sys, json, threading, logging, ctypes, time
import webview
from xuegeben.engine import Engine

APP = '今天練歌了沒'
VERSION = '0.2.1'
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

def log_err(where):
    import traceback; logging.error(where + '\n' + traceback.format_exc())

def documents_dir():
    """Windows「文件」資料夾（有搬到 OneDrive 或 D 槽也找得到）"""
    try:
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
            return buf.value
    except Exception:
        pass
    return os.path.join(os.path.expanduser('~'), 'Documents')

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
        self._eng.on_save_cfg = lambda: json.dump(self._cfg, open(CFG_PATH, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        self._lastsnap = None

    def _push(self, snap):
        if getattr(self, '_freeze', False):     # 自我檢查時暫停推送，改用指定的時間點檢查畫面
            return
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
        from xuegeben.roman import add_roman
        import re as _re
        if getattr(self, '_roman_key', None) != (id(s.lyric), s.lang):
            try: add_roman(s.lyric, s.lang)
            except Exception: log_err('roman')
            self._roman_key = (id(s.lyric), s.lang)
        lines = [asdict(l) for l in s.lyric.lines]
        for i, d in enumerate(lines):
            nxt = lines[i + 1]['t'] if i + 1 < len(lines) else d['t'] + 8
            if d['words']:
                st, du, _ = d['words'][-1]; end = st + du
            elif d.get('end'):
                end = d['end']
            else:
                n = len(_re.sub(r'\s', '', d['text'])) if not _re.search(r'[A-Za-z]{3}', d['text']) else len(d['text'].split()) * 1.6
                end = d['t'] + min(max(2.2, n * 0.42 + 0.8), 9.0)
            d['end'] = round(min(end, nxt - 0.05) if nxt > d['t'] else end, 2)
        trad = self._cfg.get('trad', True)
        import re as _re
        for d in lines:
            if trad and s.lang in ('國語', '台語', '粵語', '') and not _re.search(r'[\u3040-\u30ff]', d['text']):   # 簡體歌詞轉繁體（日文不轉，會把日文漢字改錯）
                tt = to_trad(d['text'])
                if tt != d['text']:
                    d['words'] = _retext(d['words'], tt); d['text'] = tt
            if trad and d.get('trans'):
                d['trans'] = to_trad(d['trans'])      # 翻譯是中文，一律轉繁體
        zh = trad and not _re.search(r'[\u3040-\u30ff]', s.title + s.artist)
        return {'lines': lines, 'kind': s.lyric.kind, 'source': s.lyric.source, 'lang': s.lang,
                'title': to_trad(s.title) if zh else s.title, 'artist': to_trad(s.artist) if zh else s.artist,
                'cands': [{'source': c.source, 'title': c.title, 'artist': c.artist, 'kind': c.lyric.kind, 'score': round(c.final * 100), 'why': c.why}
                          for c in s.cands]}
    def nudge(self, sec): self._eng.nudge(float(sec))
    def use_candidate(self, i): self._eng.use_candidate(int(i))
    def songs(self, lang='', text='', fav=False):
        rows = self._eng.lib.songs(lang, text, fav)
        if self._cfg.get('trad', True):      # 歌曲庫的歌名、歌手也照設定顯示繁體（日文不轉）
            import re as _re
            from xuegeben.textnorm import to_trad
            for r in rows:
                if not _re.search(r'[\u3040-\u30ff]', (r.get('title') or '') + (r.get('artist') or '')):
                    r['title'] = to_trad(r.get('title') or ''); r['artist'] = to_trad(r.get('artist') or '')
        return rows
    def update_song(self, sid, field, value): self._eng.lib.update(int(sid), **{field: value})
    def set_song_lang(self, sid, lang):
        """使用者自己改語言：存起來，正在播的就是這首時也一起改（拼音、歌聲比對都跟著換）"""
        self._eng.lib.update(int(sid), lang=lang, lang_user=1)
        s = self._eng.song
        if s and s.id == int(sid): s.lang = lang; s.lang_user = True; self._roman_key = None
        return True
    def mark(self, sid, idx, state): self._eng.lib.mark(int(sid), int(idx), state)
    def settings(self): return self._cfg
    def set(self, k, v):
        self._cfg[k] = v
        json.dump(self._cfg, open(CFG_PATH, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        return True
    def hotkey_list(self):
        from xuegeben import hotkeys
        reg = getattr(self, '_hotkeys', {}) or {}
        cur = hotkeys.current(self._cfg.get('hotkeys', {}))
        return [{'action': a, 'keys': hotkeys.pretty(cur[a]), 'combo': cur[a], 'desc': d, 'ok': reg.get(a)} for a, d in hotkeys.ACTIONS]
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
        e = self._eng
        paused = False
        if e.playing and e.caps()['pause']:
            paused = e.control('pause')            # 先讓播放程式停下來，免得兩個聲音疊在一起
        try:
            name = play(a, self._cfg.get('out_dev', ''), e.cap)
            msg, ok = f'重聽：{txt}（從 {name} 播出）', True
        except Exception as ex:
            msg, ok = '播放失敗：' + friendly(ex), False
        finally:
            if paused:
                time.sleep(0.3); e.control('play')
                def recheck():       # 播放程式偶爾沒接到「繼續播放」（暫停和繼續太接近時），再確認一次
                    time.sleep(1.5)
                    if not e.playing: e.control('play')
                threading.Thread(target=recheck, daemon=True).start()
        if ok and not paused and e.playing:
            msg += '；這個播放程式不能暫停，會和原曲一起出聲'
        return {'ok': ok, 'msg': msg, 'paused_player': paused}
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
            try: self._overlay.destroy()
            except Exception: pass
            self._overlay = None; self._locked = False; self._backdrop_close(); return False
        lines = int(self._cfg.get('ov_lines', 2)); fs = int(self._cfg.get('ov_font', 40))
        self._overlay = webview.create_window('桌面歌詞', os.path.join(RES, 'ui', 'overlay.html'), js_api=self, width=int(fs * 18), height=int(fs * (1.9 if lines == 1 else 3.3)) + 46,
                                             frameless=True, on_top=True, transparent=True, easy_drag=True)
        self._overlay.events.shown += lambda: self._ov_native()
        self._overlay.events.closed += lambda: self._backdrop_close()
        return True
    def overlay_cfg(self):
        c = self._cfg
        return {'font': c.get('ov_font', 40), 'lines': c.get('ov_lines', 2), 'color': c.get('ov_color', '#ffb15c'), 'outline': c.get('ov_outline', True),
                'bg': c.get('ov_bg', 'color'), 'bg_color': c.get('ov_bg_color', '#101018'), 'opacity': c.get('ov_opacity', 0.55), 'locked': getattr(self, '_locked', False)}
    def _ov_native(self):
        """桌面歌詞真的透明：網頁沒畫東西的地方用「透明色鍵」挖空；
        要半透明背景時，另外放一個只有底色、可調透明度的底板在字的後面（字本身保持清楚）"""
        try:
            import clr
            clr.AddReference('System.Windows.Forms'); clr.AddReference('System.Drawing')
            from System import Action
            from System.Drawing import Color, ColorTranslator, Rectangle
            from System.Drawing.Drawing2D import GraphicsPath
            import System.Windows.Forms as WF
            form = self._overlay.native
            c = self.overlay_cfg()
            def ui():
                key = Color.FromArgb(255, 1, 2, 3)
                form.BackColor = key; form.TransparencyKey = key
                if c['bg'] == 'color' and float(c['opacity']) > 0.01:
                    bd = getattr(self, '_bd', None)
                    if bd is None or bd.IsDisposed:
                        bd = WF.Form(); bd.FormBorderStyle = getattr(WF.FormBorderStyle, 'None'); bd.ShowInTaskbar = False
                        bd.StartPosition = WF.FormStartPosition.Manual; bd.TopMost = True; bd.Text = '桌面歌詞底板'
                        self._bd = bd
                        def follow(*_):
                            try:
                                bd.Bounds = form.Bounds
                                r = Rectangle(0, 0, form.Width, form.Height); gp = GraphicsPath(); d = 36
                                gp.AddArc(r.X, r.Y, d, d, 180, 90); gp.AddArc(r.Right - d, r.Y, d, d, 270, 90)
                                gp.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90); gp.AddArc(r.X, r.Bottom - d, d, d, 90, 90); gp.CloseFigure()
                                from System.Drawing import Region as _Rg; bd.Region = _Rg(gp)
                            except Exception:
                                log_err('backdrop follow')
                        form.LocationChanged += follow; form.SizeChanged += follow
                        def drag(sender, e):      # 在底板上按住也能拖動桌面歌詞
                            try:
                                u = ctypes.windll.user32; u.ReleaseCapture(); u.SendMessageW(form.Handle.ToInt32(), 0xA1, 2, 0)
                            except Exception:
                                log_err('backdrop drag')
                        bd.MouseDown += drag
                        bd.Show(); form.Owner = bd; follow()
                    bd.BackColor = ColorTranslator.FromHtml(c['bg_color']); bd.Opacity = max(0.02, min(1.0, float(c['opacity'])))
                    bd.Visible = True
                else:
                    self._backdrop_close()
                form.Refresh()
            form.Invoke(Action(ui))
            self._ov_ready = True
        except Exception:
            log_err('overlay native')
    def _backdrop_close(self):
        bd = getattr(self, '_bd', None)
        if bd is None: return
        try:
            from System import Action
            bd.Invoke(Action(lambda: bd.Close()))
        except Exception:
            pass
        self._bd = None
    def overlay_apply(self):
        """改了桌面歌詞設定後馬上套用（大小要重開才會變）"""
        if self._overlay: self._ov_native()
        return True
    def lock_overlay(self, on=None):
        """鎖定：滑鼠可以直接點到下面的視窗（解鎖用快速鍵 Ctrl+Alt+K 或主視窗按鈕）"""
        if not self._overlay: return False
        on = (not getattr(self, '_locked', False)) if on is None else bool(on)
        try:
            u = ctypes.windll.user32
            GWL_EXSTYLE, WS_EX_LAYERED, WS_EX_TRANSPARENT = -20, 0x80000, 0x20
            hw = [u.FindWindowW(None, '桌面歌詞'), u.FindWindowW(None, '桌面歌詞底板')]
            for hwnd in hw:
                if not hwnd: continue
                st = u.GetWindowLongW(hwnd, GWL_EXSTYLE)
                st = (st | WS_EX_LAYERED | WS_EX_TRANSPARENT) if on else (st & ~WS_EX_TRANSPARENT)
                u.SetWindowLongW(hwnd, GWL_EXSTYLE, st)
            self._locked = on
        except Exception:
            log_err('lock_overlay')
        return self._locked
    # ---------- 播放控制、練習 ----------
    def ctl(self, action, arg=None): return self._eng.control(action, arg)
    def ab(self): return self._eng.ab_step()
    def ab_set(self, i, which): return self._eng.ab_set(int(i), which)
    def delete_song(self, sid):
        sid = int(sid); e = self._eng
        e.lib.delete(sid)
        if e.song and e.song.id == sid: e.song.id = None
        return True
    def delete_notfound(self):
        rows = [r for r in self._eng.lib.songs() if not r.get('kind')]
        for r in rows: self._eng.lib.delete(r['id'])
        return len(rows)
    def set_hotkey(self, action, combo):
        from xuegeben import hotkeys
        hk = dict(self._cfg.get('hotkeys', {})); hk[action] = combo
        self.set('hotkeys', hk)
        self._hotkeys = hotkeys.reload(hk)
        return self.hotkey_list()
    def again(self):
        r = self._eng.again()
        return r if r is not None else self.replay_line()
    def seek_line(self, i):
        e = self._eng
        if not (e.song and e.song.lyric): return False
        return e.seek_lyr(e.line_span(int(i))[0] - 0.3)
    def drill_start(self, i, n=3, gap=2): return self._eng.drill_start(i, n, gap)
    def drill_stop(self): return self._eng.drill_stop()
    def song_info(self):
        s = self._eng.song
        if not (s and s.id): return None
        r = dict(self._eng.lib.q('SELECT * FROM songs WHERE id=?', (s.id,), one=True))
        r['marks'] = self._eng.lib.marks(s.id); return r
    def set_mark(self, idx, state):
        s = self._eng.song
        if not (s and s.id and s.lyric): return None
        self._eng.lib.mark(s.id, int(idx), state or '')
        m = self._eng.lib.marks(s.id); n = len([l for l in s.lyric.lines if l.text.strip()]) or 1
        mastery = round(5 * sum(1 for v in m.values() if v == 'ok') / n)
        self._eng.lib.update(s.id, mastery=mastery); return m
    def toggle_fav(self):
        s = self._eng.song
        if not (s and s.id): return None
        r = self._eng.lib.q('SELECT fav FROM songs WHERE id=?', (s.id,), one=True); v = 0 if r['fav'] else 1
        self._eng.lib.update(s.id, fav=v); return v
    def save_note(self, text):
        s = self._eng.song
        if s and s.id: self._eng.lib.update(s.id, note=str(text)[:2000]); return True
        return False
    def export_lyric(self, kind='lrc'):
        s = self._eng.song
        if not (s and s.lyric): return {'ok': False, 'msg': '還沒對到歌詞'}
        d = self.lyric(); docs = os.path.join(documents_dir(), APP, '匯出歌詞'); os.makedirs(docs, exist_ok=True)
        import re as _re
        name = _re.sub(r'[\\/:*?"<>|]', '_', f"{d['title']} - {d['artist']}")
        off = s.off()
        if kind == 'txt':
            body = '\r\n'.join(l['text'] + ('\r\n' + l['roman'] if l.get('roman') else '') + ('\r\n' + l['trans'] if l.get('trans') else '') for l in d['lines'])
        else:
            def ts(t):
                t = max(0.0, t - off); return f'[{int(t // 60):02d}:{t % 60:05.2f}]'
            body = '\r\n'.join([f"[ti:{d['title']}]", f"[ar:{d['artist']}]"] + [ts(l['t']) + l['text'] for l in d['lines']])
        path = os.path.join(docs, name + '.' + kind)
        open(path, 'w', encoding='utf-8-sig').write(body)
        return {'ok': True, 'msg': '已存到 ' + path, 'path': path}
    def open_folder(self, path):
        try: os.startfile(os.path.dirname(path) if os.path.isfile(path) else path); return True
        except Exception: return False
    # ---------- 自己校正 ----------
    def align_paste(self, text):
        """貼上的歌詞，對到最可信的有時間軸候選：逐句找最像的那句（照順序），找不到的用前後插補"""
        from rapidfuzz import fuzz
        from xuegeben.textnorm import key
        s = self._eng.song
        lines = [x.strip() for x in str(text).splitlines() if x.strip()]
        if not lines: return {'ok': False, 'msg': '沒有貼上任何文字'}
        ref = None
        for c in ([s.lyric] if s and s.lyric and s.lyric.kind != 'plain' else []) + [c.lyric for c in (s.cands if s else []) if c.lyric and c.lyric.kind != 'plain']:
            ref = c; break
        out = []; j = 0
        if ref:
            R = ref.lines
            for x in lines:
                best, bi = 0, None
                for k in range(j, min(len(R), j + 12)):
                    sc = fuzz.ratio(key(x), key(R[k].text))
                    if sc > best: best, bi = sc, k
                if bi is not None and best >= 60:
                    out.append({'t': R[bi].t, 'text': x, 'ok': True}); j = bi + 1
                else:
                    out.append({'t': None, 'text': x, 'ok': False})
        else:
            out = [{'t': None, 'text': x, 'ok': False} for x in lines]
        # 插補沒對到的
        known = [i for i, o in enumerate(out) if o['t'] is not None]
        for i, o in enumerate(out):
            if o['t'] is None:
                a = max([k for k in known if k < i], default=None); b = min([k for k in known if k > i], default=None)
                if a is not None and b is not None: o['t'] = out[a]['t'] + (out[b]['t'] - out[a]['t']) * (i - a) / (b - a)
                elif a is not None: o['t'] = out[a]['t'] + 3.5 * (i - a)
                elif b is not None: o['t'] = max(0, out[b]['t'] - 3.5 * (b - i))
                else: o['t'] = 3.5 * i
        n_ok = sum(o['ok'] for o in out)
        return {'ok': True, 'lines': out, 'msg': f'{n_ok}／{len(out)} 句自動對到時間' + ('，其他的請邊聽邊按空白鍵對準' if n_ok < len(out) else '')}
    def save_user_lyric(self, lines):
        from xuegeben.lyricfmt import Lyric, Line
        s = self._eng.song
        if not s: return {'ok': False, 'msg': '目前沒有在播的歌'}
        self._eng.ensure_saved(s)
        old = {round(l.t, 2): l for l in (s.lyric.lines if s.lyric else [])}
        L = []
        for d in sorted(lines, key=lambda d: float(d['t'])):
            o = old.get(round(float(d['t']), 2))
            words = o.words if (o and o.text == d['text']) else []
            L.append(Line(float(d['t']), str(d['text']), None, words, o.trans if o else '', ''))
        lyr = Lyric(L, 'word' if all(l.words for l in L) else 'line', '我校正過'); lyr.meta = {'user': True, 'conf': 100, 'offset': 0.0}
        self._eng.lib.save_lyric(s.id, lyr, 100, 0.0, user=True)
        s.lyric = lyr; s.conf = 100; s.offset = 0.0; s.state = 'ready'; self._eng.lib.set_offset(s.id, 0.0)
        if not s.lang:
            from xuegeben.engine import detect_lang
            s.lang = detect_lang(lyr.text()); self._eng.lib.update(s.id, lang=s.lang)
        self._roman_key = None
        return {'ok': True, 'msg': '已存成你的版本，以後這首都優先用它'}
    def toggle_overlay_ui(self): return self.toggle_overlay()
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

# 主視窗和啟動參數：平常開啟和自我檢查共用同一份，測到的就是實際用的
# （不傳 icon：WinForms 版只吃 .ico，傳 PNG 會讓程式一開就關掉；視窗和工作列圖示用 EXE 本身的圖示）
START_ARGS = dict(gui='edgechromium')
def main_window(api):
    w, h = window_size()
    return webview.create_window(APP, os.path.join(RES, 'ui', 'app.html'), js_api=api, width=w, height=h, min_size=(960, 640), background_color='#07080d')

def gui_selftest(api, out_dir):
    """開視窗、等畫面載入、檢查每一頁都畫得出來，截圖存檔後關掉"""
    import time
    res = {}
    t_load = time.time()
    try: api._win.events.loaded.wait(180)    # 測試機有時第一次開畫面要比較久
    except Exception: pass
    res['load_sec'] = round(time.time() - t_load, 1)
    time.sleep(6)
    scen = os.environ.get('XGB_SCEN')
    if scen and os.path.exists(os.path.join(scen, 'tracks.json')):
        from xuegeben import scenario
        def stuck():     # 情境測試 20 分鐘還沒跑完：記下每個執行緒停在哪裡再結束，方便找卡住的原因
            try:
                import faulthandler
                with open(os.path.join(out_dir, 'stuck_stack.txt'), 'w') as f: faulthandler.dump_traceback(f, all_threads=True)
            finally:
                os._exit(5)
        wd = threading.Timer(1200, stuck); wd.daemon = True; wd.start()
        try:
            R = scenario.run(api, out_dir, scen)
            res['scenario'] = f"{R.get('passed')}/{R.get('total')}"
        except Exception as e:
            res['scenario'] = 'error: ' + str(e)
        for p in ('now', 'lib', 'learn', 'set', 'about'):
            try:
                api._win.evaluate_js(f"go('{p}')"); time.sleep(1.5)
                res[p] = api._win.evaluate_js("document.querySelector('#main').innerText.length")
            except Exception as e:
                res[p] = 'error: ' + str(e)
        res['flow'] = '"cur":1' if res.get('scenario', '').split('/')[0] == res.get('scenario', '').split('/')[-1] else 'scenario failed'
        json.dump(res, open(os.path.join(out_dir, 'gui.json'), 'w', encoding='utf-8'), ensure_ascii=False)
        api._win.destroy(); return
    # 模擬在 Chrome 播「晴天」：檢查有沒有自動認出、找到歌詞、歌詞跟著時間走
    try:
        from xuegeben.selftest import chrome_session
        ch = chrome_session(); t0 = time.time(); got = None
        while time.time() - t0 < 60:
            time.sleep(2)
            if api._win.evaluate_js("!!(S.song&&S.song.state==='ready'&&LY&&LY.lines&&LY.lines.length)") and api._eng.cur_index() < 0:
                continue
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
        # 練習功能：跳轉、A-B、重唱、跟著唸、標記、收藏、筆記、匯出、自己校正
        P = {}
        def chk(name, fn):
            try: P[name] = fn()
            except Exception as e: P[name] = 'error: ' + str(e)[:200]
        try:
            time.sleep(2)
            chk('caps', lambda: api._eng.caps())
            def seek_test():
                ok = api.ctl('seek', 40); time.sleep(2.5)
                np_ = [x for x in __import__('xuegeben.media', fromlist=['read']).read() if 'hrome' in x.app]
                return {'ok': ok, 'pos_after': round(np_[0].position, 1) if np_ else None, 'engine_pos': round(api._eng.position() or -1, 1)}
            chk('seek', seek_test)
            chk('pause', lambda: (api.ctl('pause'), time.sleep(1.5), api._eng.playing)[2])
            chk('play', lambda: (api.ctl('play'), time.sleep(1.5), api._eng.playing)[2])
            chk('ab1', lambda: api.ab()); time.sleep(4); chk('ab2', lambda: api.ab()); chk('ab_state', lambda: api._eng.ab); chk('ab3', lambda: api.ab())
            chk('again', lambda: api.again())
            def drill_test():
                r = api.drill_start(2, 2, 1); seen = set()
                for _ in range(40):
                    time.sleep(0.5); d = api._eng.drill
                    if d: seen.add((d['i'], d['phase'], d['left']))
                api.drill_stop(); return {'start': r, 'states': sorted(seen)[:12]}
            chk('drill', drill_test)
            chk('mark', lambda: api.set_mark(1, 'hard')); chk('mark_ok', lambda: api.set_mark(2, 'ok'))
            chk('fav', lambda: api.toggle_fav()); chk('note', lambda: api.save_note('副歌換氣早一點'))
            chk('info', lambda: {k: v for k, v in (api.song_info() or {}).items() if k in ('plays', 'practice', 'mastery', 'fav', 'note', 'marks')})
            def export_test():
                r1 = api.export_lyric('lrc'); r2 = api.export_lyric('txt')
                ok = all(os.path.exists(r['path']) and os.path.getsize(r['path']) > 50 for r in (r1, r2))
                for r in (r1, r2): os.remove(r['path'])
                return ok
            chk('export', export_test)
            def align_test():
                L = api._eng.song.lyric.lines
                txt = '\n'.join(l.text for l in L[:12] if l.text.strip())
                r = api.align_paste(txt); return {'msg': r['msg'], 'n': len(r['lines'])}
            chk('align', align_test)
            def user_save_test():
                L = api.lyric()['lines']
                r = api.save_user_lyric([{'t': l['t'] + 0.5, 'text': l['text']} for l in L])
                ok = api._eng.lib.load_lyric(api._eng.song.id).meta['user']
                return {'msg': r['msg'], 'saved_as_user': ok, 'source': api._eng.song.lyric.source}
            chk('user_save', user_save_test)
            chk('roman_ja', lambda: __import__('xuegeben.roman', fromlist=['ja']).ja('明日はきっと晴れる'))
            chk('roman_yue', lambda: __import__('xuegeben.roman', fromlist=['yue']).yue('海闊天空'))
            chk('hotkeys', lambda: api.hotkey_list())
            def ov_test():
                on = api.toggle_overlay(); time.sleep(3); lk = api.lock_overlay(True); time.sleep(0.5); ul = api.lock_overlay(False)
                api._overlay.evaluate_js("document.querySelectorAll('#a,#b').forEach(e=>e.style.filter='blur(9px)')")
                api._win.evaluate_js("document.querySelector('#lyr') && (document.querySelector('#lyr').style.filter='blur(16px)')"); time.sleep(0.5)
                from PIL import ImageGrab
                ImageGrab.grab().save(os.path.join(out_dir, 'gui_overlay.png'))
                off = api.toggle_overlay(); return {'opened': on, 'locked': lk, 'unlocked': not ul, 'closed': not off}
            chk('overlay', ov_test)
            for pg in ('learn', 'src'):
                api._win.evaluate_js(f"go('{pg}')"); time.sleep(2.5)
                P[pg + '_len'] = api._win.evaluate_js("document.querySelector('#main').innerText.length")
                api._win.evaluate_js("document.querySelectorAll('.lines .o, .lines .rm, .lines .zh, .coach h3, .tls, .cand > div:nth-child(2)').forEach(e => e.style.filter='blur(7px)')"); time.sleep(0.4)
                from PIL import ImageGrab
                ImageGrab.grab().save(os.path.join(out_dir, f'gui_{pg}_v2.png'))
            api._win.evaluate_js("go('now')"); time.sleep(1)
        except Exception as e:
            P['error'] = str(e)
        res['practice'] = P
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

def start_hotkeys(api):
    from xuegeben import hotkeys
    def say(m):
        try: api._win.evaluate_js('toast(' + json.dumps(m, ensure_ascii=False) + ')')
        except Exception: pass
    def h(act):
        if act == 'overlay': say('桌面歌詞：' + ('開' if api.toggle_overlay() else '關'))
        elif act == 'lock': say('桌面歌詞' + ('已鎖定，滑鼠可點到下面的視窗' if api.lock_overlay() else '已解鎖，可以拖動'))
        elif act == 'again': say((api.again() or {}).get('msg', ''))
        elif act == 'ab': say(api.ab()['msg'])
        elif act == 'earlier': api.nudge(-0.1)
        elif act == 'later': api.nudge(0.1)
        elif act == 'toggle': api.ctl('toggle')
    api._hotkeys = hotkeys.start(h, api._cfg.get('hotkeys', {}))

def probe_gpu():
    import numpy as np
    from faster_whisper import WhisperModel
    from xuegeben.verify import MODEL
    m = WhisperModel(MODEL, device='cuda', compute_type='float16')
    list(m.transcribe(np.zeros(16000 * 2, np.float32), beam_size=1)[0])

def single_instance():
    """同時只開一個（開兩個會搶快速鍵、歌曲庫）"""
    try:
        k = ctypes.windll.kernel32
        h = k.CreateMutexW(None, False, 'JinTianLianGeLeMei_single')
        if k.GetLastError() == 183:
            ctypes.windll.user32.MessageBoxW(0, '今天練歌了沒已經開著了，請看工作列或右下角。', '今天練歌了沒', 0x40)
            return False
        return h
    except Exception:
        return True

def main():
    if '--probe-gpu' in sys.argv:
        try: probe_gpu(); os._exit(0)
        except Exception: os._exit(3)
    if '--selftest' in sys.argv:
        out_dir = sys.argv[sys.argv.index('--selftest') + 1]
        os.makedirs(out_dir, exist_ok=True)
        from xuegeben import selftest
        selftest.run(os.path.join(out_dir, 'selftest.json'))
        # 自我檢查前段每分鐘記錄一次所有執行緒的狀態（找卡住用）；這個記錄工具在程式忙的時候去讀別的執行緒，
        # 實測會讓程式整個關掉（第 12 輪），所以畫面測試前關掉，只保留「真的當掉才記錄」
        import faulthandler; faulthandler.cancel_dump_traceback_later()
        if '--noselftest-gui' in sys.argv: return
        api = Api()
        api._win = main_window(api)     # 跟平常開啟用同一個設定
        api._eng.start(); start_hotkeys(api)
        webview.start(gui_selftest, (api, out_dir), **START_ARGS)
        api._eng.stop(); return
    _mutex = single_instance()
    if not _mutex: return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    api = Api()
    api._win = main_window(api)
    def on_main_closed():
        if api._overlay:
            try: api._overlay.destroy()
            except Exception: pass
    api._win.events.closed += on_main_closed
    api._eng.start()
    start_hotkeys(api)
    webview.start(debug='--debug' in sys.argv, **START_ARGS)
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
