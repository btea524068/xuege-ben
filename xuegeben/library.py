"""歌曲庫：存歌、存歌詞（含你校正過的版本）、聽歌紀錄、練習進度。用 SQLite，一個檔案。"""
import sqlite3, json, time, threading, os
from dataclasses import asdict
from .lyricfmt import Lyric, Line
from .textnorm import key

SCHEMA = """
CREATE TABLE IF NOT EXISTS songs(id INTEGER PRIMARY KEY, k TEXT UNIQUE, title TEXT, artist TEXT, album TEXT, lang TEXT, dur REAL,
  first_seen REAL, last_played REAL, plays INTEGER DEFAULT 0, practice INTEGER DEFAULT 0, mastery INTEGER DEFAULT 0, fav INTEGER DEFAULT 0, note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS lyrics(song_id INTEGER PRIMARY KEY, source TEXT, kind TEXT, data TEXT, offset REAL DEFAULT 0, user_edited INTEGER DEFAULT 0, conf INTEGER, updated REAL);
CREATE TABLE IF NOT EXISTS marks(song_id INTEGER, idx INTEGER, state TEXT, PRIMARY KEY(song_id, idx));
CREATE TABLE IF NOT EXISTS history(song_id INTEGER, ts REAL, app TEXT);
CREATE TABLE IF NOT EXISTS alias(k TEXT PRIMARY KEY, song_id INTEGER);
"""

def song_key(title, artist):
    return key(title) + '|' + key(artist)

class Library:
    def __init__(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        with self.lock:
            self.db.executescript(SCHEMA); self.db.commit()
            try: self.db.execute('ALTER TABLE songs ADD COLUMN lang_user INTEGER DEFAULT 0'); self.db.commit()   # 舊資料庫補欄位：語言是不是使用者自己改的
            except sqlite3.OperationalError: pass

    def q(self, sql, args=(), one=False):
        with self.lock:
            cur = self.db.execute(sql, args); rows = cur.fetchall(); self.db.commit()
        return (rows[0] if rows else None) if one else rows

    def upsert_song(self, title, artist, album='', lang='', dur=None):
        k = song_key(title, artist); now = time.time()
        r = self.q('SELECT id FROM songs WHERE k=?', (k,), one=True)
        if r:
            self.q('UPDATE songs SET last_played=?, lang=CASE WHEN lang_user=1 THEN lang ELSE COALESCE(NULLIF(?,""),lang) END, dur=COALESCE(?,dur) WHERE id=?', (now, lang, dur, r['id']))
            return r['id']
        self.q('INSERT INTO songs(k,title,artist,album,lang,dur,first_seen,last_played) VALUES(?,?,?,?,?,?,?,?)', (k, title, artist, album, lang, dur, now, now))
        return self.q('SELECT id FROM songs WHERE k=?', (k,), one=True)['id']

    def played(self, song_id, app=''):
        self.q('UPDATE songs SET plays=plays+1, last_played=? WHERE id=?', (time.time(), song_id))
        self.q('INSERT INTO history VALUES(?,?,?)', (song_id, time.time(), app))

    def save_lyric(self, song_id, lyr, conf, offset=0.0, user=False):
        cur = self.q('SELECT user_edited FROM lyrics WHERE song_id=?', (song_id,), one=True)
        if cur and cur['user_edited'] and not user:
            return   # 你校正過的不蓋掉
        data = json.dumps([asdict(l) for l in lyr.lines], ensure_ascii=False)
        self.q('INSERT OR REPLACE INTO lyrics VALUES(?,?,?,?,?,?,?,?)', (song_id, lyr.source, lyr.kind, data, offset, int(user), conf, time.time()))

    def load_lyric(self, song_id):
        r = self.q('SELECT * FROM lyrics WHERE song_id=?', (song_id,), one=True)
        if not r:
            return None
        lines = [Line(**{**d, 'words': [tuple(w) for w in d.get('words', [])]}) for d in json.loads(r['data'])]
        lyr = Lyric(lines, r['kind'], r['source'])
        lyr.meta = {'offset': r['offset'] or 0.0, 'user': bool(r['user_edited']), 'conf': r['conf']}
        return lyr

    def find(self, title, artist):
        return self.q('SELECT * FROM songs WHERE k=?', (song_key(title, artist),), one=True)

    def add_alias(self, media_title, song_id):
        """記住影片標題對到哪首歌，下次同一支影片直接用"""
        if media_title: self.q('INSERT OR REPLACE INTO alias VALUES(?,?)', (key(media_title), song_id))

    def find_alias(self, media_title):
        r = self.q('SELECT song_id FROM alias WHERE k=?', (key(media_title),), one=True)
        return self.q('SELECT * FROM songs WHERE id=?', (r['song_id'],), one=True) if r else None

    def delete(self, song_id):
        for t in ('songs WHERE id=?', 'lyrics WHERE song_id=?', 'marks WHERE song_id=?', 'history WHERE song_id=?', 'alias WHERE song_id=?'):
            self.q('DELETE FROM ' + t, (song_id,))

    def set_offset(self, song_id, off):
        self.q('UPDATE lyrics SET offset=? WHERE song_id=?', (off, song_id))

    def mark(self, song_id, idx, state):
        if state:
            self.q('INSERT OR REPLACE INTO marks VALUES(?,?,?)', (song_id, idx, state))
        else:
            self.q('DELETE FROM marks WHERE song_id=? AND idx=?', (song_id, idx))

    def marks(self, song_id):
        return {r['idx']: r['state'] for r in self.q('SELECT idx,state FROM marks WHERE song_id=?', (song_id,))}

    def update(self, song_id, **kw):
        ok = {'fav', 'mastery', 'note', 'practice', 'lang', 'lang_user'}
        for k, v in kw.items():
            if k in ok:
                self.q(f'UPDATE songs SET {k}=? WHERE id=?', (v, song_id))

    def set_auto_lang(self, song_id, lang):
        """程式自己判斷出的語言：使用者改過的不蓋掉"""
        self.q('UPDATE songs SET lang=? WHERE id=? AND COALESCE(lang_user,0)=0', (lang, song_id))

    def song_lang(self, song_id):
        r = self.q('SELECT lang, lang_user FROM songs WHERE id=?', (song_id,), one=True)
        return (r['lang'], bool(r['lang_user'])) if r else ('', False)

    def songs(self, lang='', text='', fav=False):
        sql = 'SELECT s.*, l.kind, l.conf, l.user_edited, l.source FROM songs s LEFT JOIN lyrics l ON l.song_id=s.id WHERE 1=1'
        args = []
        if lang: sql += ' AND s.lang=?'; args.append(lang)
        if fav: sql += ' AND s.fav=1'
        if text:
            # 歌詞庫多半存簡體：打繁體也要搜得到（繁、簡兩種都找）
            from .textnorm import to_simp, to_trad
            vs = list(dict.fromkeys([text, to_simp(text), to_trad(text)]))
            sql += ' AND (' + ' OR '.join(['(s.title LIKE ? OR s.artist LIKE ? OR l.data LIKE ?)'] * len(vs)) + ')'
            for v in vs: args += [f'%{v}%'] * 3
        sql += ' ORDER BY s.last_played DESC'
        return [dict(r) for r in self.q(sql, args)]
