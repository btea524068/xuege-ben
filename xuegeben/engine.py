"""背景流程：讀媒體資訊＋錄電腦聲音 → 辨識是哪首、唱到第幾秒 → 找歌詞 → 歌聲比對確認 → 推給畫面。"""
import threading, time, asyncio, re, io, wave, os, tempfile, logging
import numpy as np
from rapidfuzz import fuzz
from . import media, matcher, verify, langinfo
from .capture import Loopback, RATE
from .library import Library
from .textnorm import key, parse_media_title, split_suffix, to_trad

log = logging.getLogger('engine')
SHAZAM_EVERY = 20        # 秒：沒換歌時多久用聲紋再對一次時間
SHAZAM_BACKOFF = 45      # 秒：聲紋服務沒回應時先等多久再試（實測短時間連續查會被限速約 1 分鐘）
SILENCE = 0.004          # 小於這個音量當成沒聲音

# 粵語、台語的口語用字（繁簡都列）。粵語歌很多用書面語寫，這時要靠歌手或聲音，不能只看字
YUE_MARK = ['嘅', '咗', '唔', '冇', '喺', '啲', '嚟', '佢', '哋', '嗰', '乜嘢', '嘢', '噉', '睇', '搵', '揾', '諗', '谂', '畀', '咪', '囉', '啰', '㗎', '嘞', '喎', '冚', '攰', '嬲', '瞓', '攞']
NAN_MARK = ['毋', '袂', '佇', '恁', '阮', '啥物', '按怎', '遮爾', '足濟', '攏', '拢', '閣', '阁', '囝', '欲', '嘛是', '抑是', '共款', '心肝', '堅心', '无', '甲伊', '予', '乎你', '惦惦', '歹勢', '的確', '遐', '遮', '呣', '嘸', '袜', '伊']

def _count(text, marks):
    return sum(text.count(m) for m in marks)

def detect_lang(text, artist=''):
    han = len(re.findall(r'[\u4e00-\u9fff]', text)); lat = len(re.findall(r'[A-Za-z]', text))
    kana = len(re.findall(r'[\u3040-\u30ff]', text))
    if kana >= 0.05 * (han + kana) and kana >= 5: return '日文'     # 中文歌偶爾夾一兩個假名（製作名單、の）不算日文
    if lat > han * 2: return '英文'
    if han == 0: return '國語'
    y, n = _count(text, YUE_MARK), _count(text, NAN_MARK)
    # 依每百字的出現次數判斷，避免一個字就誤判（台語歌也會出現「咁」「唔」這種字）
    yr, nr = y * 100 / han, n * 100 / han
    if yr >= 1.0 and yr > nr * 1.5: return '粵語'
    if nr >= 1.5 and nr > yr * 1.5: return '台語'
    return '國語'

class Song:
    def __init__(self, title, artist, dur=None, app='', via=''):
        self.title, self.artist, self.dur, self.app, self.via = title, artist, dur, app, via
        self.id = None; self.lyric = None; self.conf = 0; self.cands = []; self.lang = ''
        self.offset = 0.0         # 歌詞整首要再加幾秒
        self.asr_sim = None; self.state = 'searching'
        self.vid_off = 0.0        # 影片版本跟原曲的時間差（影片前奏比較長等），由聲紋自動量出

    def off(self):
        return self.offset + self.vid_off

class Engine:
    def __init__(self, data_dir, on_update, settings):
        self.lib = Library(os.path.join(data_dir, 'library.db'))
        self.on_update = on_update; self.cfg = settings
        self.cap = Loopback(settings.get('in_dev', '')); self.song = None
        self.clock = None          # (歌曲秒數, 當時 time.time()) 用來推算現在唱到哪
        self.playing = True; self.last_sz = 0; self.media_key = None; self.sz_fail = 0; self.sz_wait_until = 0
        self._stop = threading.Event(); self.busy = set(); self.status = {}
        self.np = None             # 目前跟隨的播放程式（媒體資訊）
        self.recognizer = recognize   # 聲紋辨識（自我檢查時可換成假的）
        self.on_save_cfg = None
        self.changed_at = 0.0
        self.ab = None             # A-B 循環：(A, B) 歌詞時間；B 為 None 表示只設了 A
        self.drill = None          # 跟著唸：{'i','n','left','gap','phase','until'}

    # ---------- 對外 ----------
    def start(self):
        self.cap.start()
        threading.Thread(target=self._loop, daemon=True).start()
        threading.Thread(target=self._ui_loop, daemon=True).start()
        threading.Thread(target=self._practice_loop, daemon=True).start()
        if self.cfg.get('asr', 'auto') != 'off':
            threading.Thread(target=self._asr_loop, daemon=True).start()

    def stop(self): self._stop.set(); self.cap.stop()

    def position(self):
        if not self.clock: return None
        p, t = self.clock
        return p + (time.time() - t if self.playing else 0)

    # ---------- 控制播放程式、A-B 循環、重唱這句、跟著唸 ----------
    def caps(self):
        n = self.np
        return {'seek': bool(n and n.can_seek), 'next': bool(n and n.can_next), 'prev': bool(n and n.can_prev), 'pause': bool(n and n.can_pause),
                'app': media.app_label(n.app) if n else ''}

    def control(self, action, arg=None):
        app = self.np.app if self.np else self.cfg.get('media_app', '')
        ok = media.control(app, action, arg)
        if ok and action == 'seek':
            self.clock = (float(arg), time.time())
        if ok and action in ('pause', 'play'):
            self.playing = action == 'play'
        return ok

    def lyr_t(self):
        s = self.song; pos = self.position()
        return None if (not s or pos is None) else pos + s.off()

    def cur_index(self):
        s = self.song; t = self.lyr_t()
        if not (s and s.lyric and t is not None): return -1
        return max([k for k, l in enumerate(s.lyric.lines) if l.t <= t] or [-1])

    def line_span(self, i):
        """第 i 句從幾秒唱到幾秒（逐字歌詞用最後一個字結束的時間，否則用下一句開頭）"""
        L = self.song.lyric.lines
        t0 = L[i].t
        if L[i].words:
            st, du, _ = L[i].words[-1]; t1 = st + du
        elif L[i].end:
            t1 = L[i].end
        else:
            t1 = L[i + 1].t if i + 1 < len(L) else t0 + 6
        return t0, max(t0 + 0.5, min(t1, t0 + 15))

    def seek_lyr(self, t):
        return self.control('seek', max(0.0, t - (self.song.off() if self.song else 0)))

    def ab_step(self):
        """按一下設 A（這句開頭）、再按一下設 B（這句結尾）、第三下取消"""
        i = self.cur_index()
        if i < 0: return {'ok': False, 'msg': '還沒唱到第一句'}
        if self.ab is None:
            self.ab = (self.line_span(i)[0], None); return {'ok': True, 'msg': f'A 點：第 {i + 1} 句，到想停的那句再按一次設 B 點'}
        if self.ab[1] is None:
            b = self.line_span(i)[1]
            if b <= self.ab[0] + 1: return {'ok': False, 'msg': 'B 點要在 A 點後面'}
            self.ab = (self.ab[0], b)
            return {'ok': True, 'msg': 'A-B 循環開始' + ('' if self.caps()['seek'] else '（這個播放程式不能跳回去，只能標出段落）')}
        self.ab = None; return {'ok': True, 'msg': '已取消 A-B 循環'}

    def ab_set(self, i, which):
        """不用播到那裡：直接選某一句當 A 點或 B 點"""
        if not (self.song and self.song.lyric): return {'ok': False, 'msg': '還沒對到歌詞'}
        i = max(0, min(i, len(self.song.lyric.lines) - 1))
        a, b = (self.ab or (None, None))
        if which == 'a':
            a = self.line_span(i)[0]
            if b is not None and b <= a + 1: b = None
        else:
            b = self.line_span(i)[1]
            if a is None: a = self.line_span(0)[0]
            if b <= a + 1: return {'ok': False, 'msg': 'B 點要在 A 點後面'}
        self.ab = (a, b)
        if b is not None and self.caps()['seek'] and not (a - 1 <= (self.lyr_t() or -9) <= b):
            self.seek_lyr(a - 0.4)
        return {'ok': True, 'msg': (f'A 點設在第 {i + 1} 句' if which == 'a' else f'B 點設在第 {i + 1} 句，A-B 循環開始')}

    def again(self):
        """重唱這句：跳回這句開頭；播放程式不能跳時回傳 None，讓畫面改用重聽錄音"""
        i = self.cur_index()
        if i < 0: return {'ok': False, 'msg': '還沒唱到第一句'}
        t = self.lyr_t()
        if t - self.song.lyric.lines[i].t < 1.2 and i > 0: i -= 1
        if self.caps()['seek'] and self.seek_lyr(self.song.lyric.lines[i].t - 0.4):
            return {'ok': True, 'msg': f'重唱第 {i + 1} 句'}
        return None

    def drill_start(self, i, n=3, gap=2.0):
        if not (self.song and self.song.lyric): return {'ok': False, 'msg': '還沒對到歌詞'}
        if not self.caps()['seek']: return {'ok': False, 'msg': '這個播放程式不能跳回某一句（可以改用 YouTube 或 Spotify 網頁版）'}
        i = max(0, min(int(i), len(self.song.lyric.lines) - 1))
        self.drill = {'i': i, 'n': int(n), 'left': int(n), 'gap': float(gap), 'phase': 'play', 'until': 0}
        self.seek_lyr(self.line_span(i)[0] - 0.4); self.control('play')
        if self.song.id: self.lib.q('UPDATE songs SET practice=practice+1 WHERE id=?', (self.song.id,))
        return {'ok': True, 'msg': f'跟著唸第 {i + 1} 句'}

    def drill_stop(self):
        self.drill = None; return {'ok': True, 'msg': '已停止跟著唸'}

    def _practice_loop(self):
        while not self._stop.is_set():
            time.sleep(0.1)
            try:
                s = self.song; t = self.lyr_t()
                if not (s and s.lyric and t is not None):
                    continue
                d = self.drill
                if d:
                    t0, t1 = self.line_span(d['i'])
                    if d['phase'] == 'play' and t >= t1 + 0.15:
                        self.control('pause'); d['phase'] = 'gap'; d['until'] = time.time() + d['gap']
                    elif d['phase'] == 'gap' and time.time() >= d['until']:
                        if d['left'] > 1:
                            d['left'] -= 1; self.seek_lyr(t0 - 0.4)
                        else:
                            if d['i'] + 1 >= len(s.lyric.lines): self.drill = None; continue
                            d['i'] += 1; d['left'] = d['n']; self.seek_lyr(self.line_span(d['i'])[0] - 0.4)
                        d['phase'] = 'play'; self.control('play')
                    continue
                if self.ab and self.ab[1] is not None and self.playing and t >= self.ab[1] + 0.2 and self.caps()['seek']:
                    self.seek_lyr(self.ab[0] - 0.4)
            except Exception:
                log.exception('practice')

    def line_clip(self):
        """重聽這句：找出剛唱過的那一句在錄音裡的位置，回傳 (16kHz 聲音, 句子文字)"""
        s = self.song; pos = self.position()
        if not (s and s.lyric and pos is not None):
            return None, '還沒對到歌詞'
        t = pos + s.off(); L = s.lyric.lines; now = time.time()
        i = max([k for k, l in enumerate(L) if l.t <= t] or [-1])
        if i < 0:
            return None, '還沒唱到第一句'
        if t - L[i].t < 1.5 and i > 0:     # 這句才剛開始，就重聽上一句
            i -= 1
        t0 = L[i].t; t1 = min(L[i + 1].t if i + 1 < len(L) else t0 + 8, t, t0 + 15)
        a = self.cap.between(now - (t - t0) - 0.2, now - (t - t1) + 0.2)
        if len(a) < RATE // 2:
            return None, '這句沒有錄到聲音，先到設定確認辨識音源'
        return a, L[i].text

    def nudge(self, sec):
        if self.song:
            self.song.offset += sec
            if self.song.id: self.lib.set_offset(self.song.id, self.song.offset)

    def _refine_lang(self, s):
        """在背景用 Apple Music 曲風補判粵語／台語（只看歌詞分不出粵語，實測見 langinfo.py）；使用者改過的不動"""
        text_lang = detect_lang(s.lyric.text()) if s.lyric else (s.lang or '國語')
        if text_lang in ('日文', '英文'):
            return
        def go():
            try:
                lang, g = langinfo.decide(text_lang, s.title, s.artist)
            except Exception:
                return
            if s.id:
                _, user = self.lib.song_lang(s.id)
                if user: return
                self.lib.set_auto_lang(s.id, lang)
            if lang != s.lang:
                s.lang = lang; s.lang_note = f'{lang}（Apple Music 曲風：{g.get("hk") or g.get("tw") or "沒有"}）'
        threading.Thread(target=go, daemon=True).start()

    def use_candidate(self, idx):
        s = self.song
        if s and 0 <= idx < len(s.cands):
            c = s.cands[idx]; s.lyric = c.lyric; s.conf = round(c.final * 100); s.offset = 0.0; s.state = 'ready'
            if not s.lang: s.lang = detect_lang(s.lyric.text())
            self.ensure_saved(s)
            self.lib.save_lyric(s.id, s.lyric, s.conf, 0.0, user=True)

    def ensure_saved(self, s):
        """找不到歌詞的歌原本不存；使用者自己選了歌詞或貼上歌詞時才存進歌曲庫"""
        if not s.id:
            s.id = self.lib.upsert_song(s.title, s.artist, '', s.lang, s.dur)
            if getattr(s, 'media_title', ''): self.lib.add_alias(s.media_title, s.id)
        return s.id

    # ---------- 主迴圈 ----------
    def _loop(self):
        while not self._stop.is_set():
            try:
                self._tick()
            except Exception as e:
                log.exception('tick'); self.status['error'] = str(e)
            time.sleep(0.5)

    def _tick(self):
        lv = self.cap.level(1.0)
        self.status.update({'level': round(lv, 4), 'capture_err': self.cap.err, 'device': self.cap.device})
        sessions = media.read() if self.cfg.get('use_media', True) else []
        self.status['apps'] = sorted({(x.app, media.app_label(x.app)) for x in sessions})
        want = self.cfg.get('media_app', '')        # 只跟某一個播放程式（例如機架旁邊同時開著別的播放器時）
        if want:
            sessions = [x for x in sessions if x.app == want]
        np_ = next((s for s in sessions if s.playing), sessions[0] if sessions else None)
        self.np = np_
        if np_:
            self.status['app'] = media.app_label(np_.app)
            self.playing = np_.playing
            mk = (np_.app, np_.title, np_.artist)
            if mk != self.media_key and np_.title:
                self.media_key = mk
                self._new_song_from_media(np_)
            elif np_.has_timeline and self.song and self.song.via.startswith('media'):
                # 媒體資訊有給秒數：用它（每次都對，跳轉也跟得上）
                self.clock = (np_.position, time.time())
        else:
            self.playing = lv > SILENCE
        # 聲紋：換歌後立刻做一次，之後定時再對
        need = self.song is None or self.song.state in ('unknown', 'notfound', 'notsong') or (time.time() - self.last_sz > SHAZAM_EVERY)
        if need and lv > SILENCE and 'sz' not in self.busy and time.time() - self.last_sz > 4 and time.time() > self.sz_wait_until:
            self.busy.add('sz'); threading.Thread(target=self._shazam, daemon=True).start()

    def _new_song_from_media(self, np_):
        guesses = parse_media_title(np_.title, np_.artist)
        t, a = guesses[0] if np_.artist and np_.artist not in np_.title else guesses[0]
        if np_.artist and np_.album:   # 音樂軟體（Spotify 等）給的歌名歌手可直接用
            t, a = np_.title, np_.artist
        s = Song(t, a, np_.duration or None, media.app_label(np_.app), 'media')
        s.guesses = guesses; s.media_title = np_.title
        self.changed_at = time.time()
        self._set_song(s)
        if np_.has_timeline:
            self.clock = (np_.position, time.time())
        else:
            self.clock = None
        self.last_sz = 0   # 讓聲紋馬上確認

    def _set_song(self, s):
        self.song = s; self.ab = None; self.drill = None
        threading.Thread(target=self._find_lyric, args=(s,), daemon=True).start()

    # ---------- 聲紋 ----------
    def _shazam(self):
        try:
            since = time.time() - getattr(self, 'changed_at', 0) - 0.5
            sec = min(10.0, since)
            if sec < 6:          # 換歌後還沒錄滿 6 秒新歌的聲音：先不辨識，免得拿到上一首的聲音
                return
            pcm, t_end = self.cap.last(sec)
            if len(pcm) < RATE * 6:
                return
            self.last_sz = time.time()
            res = self.recognizer(pcm)
            if res is None:            # 沒回應：被限速或網路斷，先等一下
                self.sz_wait_until = time.time() + SHAZAM_BACKOFF; self.status['shazam'] = '聲紋服務忙碌，稍後再試'
                return
            self.status['shazam'] = 'ok'
            s = self.song
            if s is None or time.time() - getattr(self, 'changed_at', 0) < sec:   # 辨識途中換歌了：結果作廢
                return
            if not res.get('title'):
                self.sz_fail += 1
                if s.via == 'shazam' and self.sz_fail >= 3:
                    s.state = 'unknown'
                return
            self.sz_fail = 0
            pos_now = res['offset'] + len(pcm) / RATE + (time.time() - t_end)
            def same_as(song):
                ts = [song.title] + [g[0] for g in getattr(song, 'guesses', [])] + [getattr(song, 'media_title', '')]
                return any(t and (fuzz.partial_ratio(key(res['title']), key(t)) >= 80 or fuzz.partial_ratio(key(t), key(res['title'])) >= 80) for t in ts)
            if same_as(s):
                s.sz = res; s.sz_votes = []
                if s.via == 'media': s.via = 'media+shazam'
                media_tl = self.clock is not None and s.via.startswith('media') and self._media_has_tl()
                if not media_tl:
                    self.clock = (pos_now, time.time())
                else:
                    # 播放程式的秒數是「影片」的秒數；影片前奏長短跟原曲不一樣時，用聲紋量出的差距自動補（連續兩次一致才補）
                    mp = self.position()
                    if mp is not None:
                        d = pos_now - mp
                        prev = getattr(s, 'vid_prev', None); s.vid_prev = d
                        if prev is not None and abs(prev - d) < 0.5 and abs((prev + d) / 2 - s.vid_off) > 0.4 and abs(d) < 60:
                            s.vid_off = round((prev + d) / 2, 2)
                return
            # 聲紋說是別首：媒體資訊有歌名、而且找到可信的歌詞時，以媒體為準（YouTube 影片前奏、伴奏版常被聲紋認錯）
            if s.via.startswith('media') and s.state in ('searching', 'ready') and (s.state == 'searching' or (s.conf or 0) >= 60):
                self.status['shazam_conflict'] = f"聲紋聽到「{res['title']}」，但播放程式顯示的是「{s.title}」，以播放程式為準"
                return
            if re.search(r'instrumental|karaoke|伴奏|純音樂|纯音乐|off vocal', res['title'], re.I) and s.via.startswith('media'):
                return
            # 媒體沒有可信的答案（找不到歌詞、不是歌的標題、或根本沒有媒體資訊）：聲紋連續兩次都說同一首才換
            votes = getattr(s, 'sz_votes', [])
            votes.append(key(res['title'])); s.sz_votes = votes[-2:]
            if s.via == 'shazam' or (len(s.sz_votes) == 2 and s.sz_votes[0] == s.sz_votes[1]):
                ns = Song(res['title'], res['artist'] or '', s.dur if s.via.startswith('media') else None, s.app, 'shazam')
                ns.sz = res; ns.guesses = getattr(s, 'guesses', []); ns.media_title = getattr(s, 'media_title', '')
                self.clock = (pos_now, time.time())
                self.changed_at = time.time() - sec   # 同一段聲音，不必重錄
                self._set_song(ns)
        finally:
            self.busy.discard('sz')

    def _media_has_tl(self):
        ss = media.read()
        return any(x.has_timeline and x.playing for x in ss)

    # ---------- 找歌詞 ----------
    def _find_lyric(self, s):
        row = self.lib.find(s.title, s.artist) or (self.lib.find_alias(s.media_title) if getattr(s, 'media_title', '') else None)
        if row:
            s.id = row['id']; lyr = self.lib.load_lyric(s.id)
            if lyr:
                s.title, s.artist = row['title'], row['artist']
                s.lyric = lyr; s.conf = lyr.meta.get('conf') or 0; s.offset = lyr.meta.get('offset', 0.0); s.lang = row['lang']
                s.state = 'ready'; self.lib.played(s.id, s.app)
                if not (row['lang_user'] if 'lang_user' in row.keys() else 0):
                    self._refine_lang(s)
                if lyr.meta.get('user'):
                    return
                # 存過的歌詞先顯示；背景再查一次，讓「換來源」有候選可選，分數不夠高的就換成更好的
                s.from_lib = True
        # 每一種拆法（「歌手 - 歌名」或「歌名 - 歌手」）都查，取最可信的那組
        tries = []
        for g in ([(s.title, s.artist)] + [tuple(x) for x in getattr(s, 'guesses', [])])[:4]:
            if g[0] and all(key(g[0]) != key(t[0]) or key(g[1]) != key(t[1]) for t in tries):
                tries.append(g)
        sz = getattr(s, 'sz', None)
        if sz and sz.get('title'):
            tries.insert(0, (sz['title'], sz.get('artist') or ''))
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(4) as ex:
            res = list(ex.map(lambda g: (g, matcher.find(g[0], g[1], s.dur)), tries))
        if self.song is not s:
            return
        g, r = max(res, key=lambda x: (x[1]['conf'] if x[1]['best'] else -1))
        s.cands = r['cands']
        if getattr(s, 'from_lib', False):
            if r['best'] and r['conf'] > (s.conf or 0) + 5 and (s.conf or 0) < 80:
                s.lyric = r['best'].lyric; s.conf = r['conf']; s.offset = 0.0
                self.lib.save_lyric(s.id, s.lyric, s.conf)
            return
        if r['best'] and r['conf'] >= 35:
            b = r['best']
            s.title, s.artist = (b.title or g[0]), (b.artist or g[1])      # 顯示歌詞庫裡的正式歌名歌手，不是影片標題
            s.lyric = b.lyric; s.conf = r['conf']; s.state = 'ready'
            s.lang = detect_lang(s.lyric.text())
            s.id = self.lib.upsert_song(s.title, s.artist, b.album, s.lang, s.dur)
            self._refine_lang(s)
            if getattr(s, 'media_title', ''): self.lib.add_alias(s.media_title, s.id)
            self.lib.save_lyric(s.id, s.lyric, s.conf)
            self.lib.played(s.id, s.app)
        else:
            # 找不到歌詞：不存進歌曲庫（可能不是歌，例如新聞、講話的影片）；聲紋會繼續聽，認出是哪首歌再換
            s.state = 'notfound'; s.cands = r['cands']

    # ---------- 歌聲比對 ----------
    def _asr_loop(self):
        self.status['asr_state'] = '準備歌聲比對（第一次要下載語音模型約 1.6 GB）'
        if self.cfg.get('asr') == 'cpu':
            verify.FORCE_CPU = True
        else:
            verify.GPU_OK = self._probe_gpu()
        try:
            verify.load(self.cfg.get('model_dir'))
            self.status['asr_state'] = '歌聲比對已就緒'
            self.status['asr_device'] = verify._device
        except Exception as e:
            self.status['asr_err'] = f'語音模型載入失敗：{e}'; return
        done_for = None; tries = 0
        while not self._stop.is_set():
            time.sleep(1)
            s = self.song; pos = self.position()
            if not s or s.state != 'ready' or pos is None or not self.playing or s.lyric.meta.get('user'):
                continue
            if done_for is s and tries >= 3:
                continue
            if done_for is not s: done_for, tries = s, 0
            pcm, t_end = self.cap.last(15)
            if len(pcm) < RATE * 12 or self.cap.level(15) < SILENCE:
                continue
            clip_start = pos - (time.time() - t_end) - len(pcm) / RATE
            try:
                segs = verify.transcribe(pcm, verify.LANG.get(s.lang))
            except Exception as e:
                self.status['asr_err'] = str(e); continue
            if self.song is not s: continue
            tries += 1
            sims = []
            for c in s.cands or []:
                sim, shift = verify.score(segs, c.lyric, clip_start, lang=verify.LANG.get(s.lang))
                sims.append((sim, shift, c))
            cur_sim, cur_shift = verify.score(segs, s.lyric, clip_start + s.off(), lang=verify.LANG.get(s.lang))
            s.asr_sim = round(cur_sim, 2)
            best = max(sims, key=lambda x: x[0]) if sims else None
            if best and best[2].lyric is not s.lyric and best[0] > cur_sim + 0.15 and best[0] >= 0.5:
                s.lyric = best[2].lyric; s.conf = round(best[2].final * 100); cur_shift = best[1]
                self.lib.save_lyric(s.id, s.lyric, s.conf)
            # 實測：歌聲比對算出的時間差中位數誤差約 0.7 秒，比聲紋／媒體秒數（約 0 秒）差很多，
            # 所以只在「歌詞檔本身的時間跟這個錄音版本差很多」（連續兩次都差 1.5 秒以上且一致）時才調整
            if cur_shift is not None and 1.5 < abs(cur_shift) < 20:
                prev = getattr(s, 'asr_prev_shift', None)
                if prev is not None and abs(prev - cur_shift) < 0.8:
                    s.offset += (prev + cur_shift) / 2; s.asr_prev_shift = None
                    self.lib.set_offset(s.id, s.offset)
                else:
                    s.asr_prev_shift = cur_shift
            else:
                s.asr_prev_shift = None

    def _probe_gpu(self):
        """先用另外一個行程試跑顯示卡：顯示卡驅動或元件不合時，有時會讓整個程式直接關掉，所以不在主程式裡試"""
        import subprocess, sys
        try:
            import ctranslate2
            if ctranslate2.get_cuda_device_count() <= 0:
                self.status['gpu_probe'] = '沒有 NVIDIA 顯示卡，用處理器'; return False
            ver = ctranslate2.__version__
        except Exception as e:
            self.status['gpu_probe'] = f'讀不到顯示卡：{e}'; return False
        saved = self.cfg.get('gpu_probe') or {}
        if saved.get('ver') == ver and 'ok' in saved:
            return saved['ok']
        self.status['asr_state'] = '正在試顯示卡能不能用（只有第一次）'
        cmd = [sys.executable] + ([] if getattr(sys, 'frozen', False) else [os.path.abspath(sys.argv[0])]) + ['--probe-gpu']
        try:
            r = subprocess.run(cmd, timeout=300, capture_output=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            ok = r.returncode == 0
        except Exception:
            ok = False
        self.cfg['gpu_probe'] = {'ver': ver, 'ok': ok}
        try: self.on_save_cfg and self.on_save_cfg()
        except Exception: pass
        self.status['gpu_probe'] = '顯示卡可以用' if ok else '顯示卡跑不起來，改用處理器'
        return ok

    # ---------- 推畫面 ----------
    def _ui_loop(self):
        while not self._stop.is_set():
            try: self.on_update(self.snapshot())
            except Exception: pass
            time.sleep(0.05)

    def snapshot(self):
        s = self.song; pos = self.position()
        d = {'status': dict(self.status), 'playing': self.playing, 'pos': pos, 'caps': self.caps(),
             'ab': list(self.ab) if self.ab else None, 'drill': dict(self.drill) if self.drill else None}
        if s:
            zh = self.cfg.get('trad', True) and not re.search(r'[\u3040-\u30ff]', s.title + s.artist)
            d['song'] = {'title': to_trad(s.title) if zh else s.title, 'artist': to_trad(s.artist) if zh else s.artist, 'app': s.app, 'via': s.via,
                         'state': s.state, 'conf': s.conf, 'lang': s.lang, 'offset': round(s.offset, 2), 'vid_off': round(s.vid_off, 2), 'dur': s.dur, 'asr': s.asr_sim,
                         'source': s.lyric.source if s.lyric else '', 'kind': s.lyric.kind if s.lyric else '', 'id': s.id}
            if s.lyric and pos is not None:
                t = pos + s.off(); lines = s.lyric.lines
                i = max([k for k, l in enumerate(lines) if l.t <= t] or [-1])
                d['idx'] = i; d['t'] = t
        return d

def recognize(pcm16k):
    from shazamio import Shazam
    fd, wav = tempfile.mkstemp(suffix='.wav'); os.close(fd)
    with wave.open(wav, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(pcm16k.tobytes())
    try:
        async def go():
            return await asyncio.wait_for(Shazam(language='zh-TW', endpoint_country='TW').recognize(wav), 8)
        out = asyncio.run(go())
    except Exception:
        return None
    finally:
        try: os.remove(wav)
        except Exception: pass
    tr = out.get('track') or {}; m = (out.get('matches') or [{}])[0]
    if not tr: return {'title': None}
    return {'title': tr.get('title'), 'artist': tr.get('subtitle'), 'offset': m.get('offset') or 0.0, 'cover': (tr.get('images') or {}).get('coverart')}
