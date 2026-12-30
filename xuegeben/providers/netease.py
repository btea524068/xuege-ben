from .base import http, Cand
from ..lyricfmt import parse_lrc, parse_yrc, merge_trans
from ..textnorm import to_simp
NAME = '網易雲'
REF = {'Referer': 'https://music.163.com/'}

def search(title, artist, duration=None):
    q = to_simp(f'{title} {artist}')   # 網易雲用繁體搜常常找不到原唱
    out = []
    for method, url in (('POST', 'https://music.163.com/api/cloudsearch/pc'), ('GET', 'https://music.163.com/api/search/get')):
        try:
            r = http(method, url, params={'s': q, 'type': 1, 'limit': 15, 'offset': 0}, headers=REF)
            for s in r.json()['result'].get('songs', []):
                ar = s.get('ar') or s.get('artists') or [{}]
                al = s.get('al') or s.get('album') or {}
                dur = (s.get('dt') or s.get('duration') or 0) / 1000
                out.append(Cand(NAME, str(s['id']), s.get('name', ''), '、'.join(a.get('name', '') for a in ar), al.get('name', ''), dur or None,
                                extra={'alias': ' '.join(s.get('alia') or []) + ' ' + ' '.join(s.get('tns') or [])}))
            if out:
                break
        except Exception:
            continue
    return out

def fetch(c):
    try:
        j = http('GET', 'https://music.163.com/api/song/lyric/v1', params={'id': c.id, 'cp': 'false', 'lv': 0, 'tv': 0, 'rv': 0, 'kv': 0, 'yv': 0, 'ytv': 0, 'yrv': 0}, headers=REF).json()
    except Exception:
        return None
    yrc = (j.get('yrc') or {}).get('lyric')
    lrc = (j.get('lrc') or {}).get('lyric')
    tl = (j.get('tlyric') or {}).get('lyric')
    lyr = None
    if yrc:
        lyr = parse_yrc(yrc, NAME)
    if (not lyr or not lyr.lines) and lrc:
        lyr = parse_lrc(lrc, NAME)
    if lyr and tl:
        merge_trans(lyr, tl)
    if j.get('nolyric') or j.get('pureMusic'):
        return None
    return lyr if lyr and lyr.lines else None
