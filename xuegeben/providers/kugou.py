from .base import http, Cand
from ..lyricfmt import decode_krc, parse_krc, parse_lrc
from ..textnorm import to_simp
NAME = '酷狗'

def search(title, artist, duration=None):
    out = []
    ms = int((duration or 0) * 1000)
    for kw in (to_simp(f'{artist} - {title}'), f'{artist} - {title}', to_simp(f'{title} {artist}')):
        try:
            prm = {'ver': 1, 'man': 'yes', 'client': 'pc', 'keyword': kw}
            if ms: prm['duration'] = ms
            j = http('GET', 'https://lyrics.kugou.com/search', params=prm).json()
            for c in j.get('candidates', [])[:8]:
                out.append(Cand(NAME, str(c['id']), c.get('song', ''), c.get('singer', ''), '', (c.get('duration') or 0) / 1000 or None,
                                extra={'accesskey': c['accesskey']}))
        except Exception:
            continue
        if out:
            break
    return out

def fetch(c):
    try:
        j = http('GET', 'https://lyrics.kugou.com/download', params={'ver': 1, 'client': 'pc', 'id': c.id, 'accesskey': c.extra['accesskey'], 'fmt': 'krc', 'charset': 'utf8'}).json()
        if j.get('content'):
            lyr = parse_krc(decode_krc(j['content']), NAME)
            if lyr.lines:
                return lyr
        j = http('GET', 'https://lyrics.kugou.com/download', params={'ver': 1, 'client': 'pc', 'id': c.id, 'accesskey': c.extra['accesskey'], 'fmt': 'lrc', 'charset': 'utf8'}).json()
        import base64
        lyr = parse_lrc(base64.b64decode(j.get('content', '')).decode('utf-8', 'ignore'), NAME)
        return lyr if lyr.lines else None
    except Exception:
        return None
