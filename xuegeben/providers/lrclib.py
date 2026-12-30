from .base import http, Cand
from ..lyricfmt import parse_lrc, plain_to_lyric
NAME = 'LRCLIB'
H = {'Lrclib-Client': 'xuegeben/0.1'}

def search(title, artist, duration=None):
    out = []
    for prm in ({'track_name': title, 'artist_name': artist}, {'q': f'{title} {artist}'}):
        try:
            r = http('GET', 'https://lrclib.net/api/search', params=prm, headers=H)
            for j in r.json()[:10]:
                c = Cand(NAME, str(j['id']), j.get('trackName') or '', j.get('artistName') or '', j.get('albumName') or '', j.get('duration'))
                c.extra = {'synced': j.get('syncedLyrics'), 'plain': j.get('plainLyrics'), 'instrumental': j.get('instrumental')}
                out.append(c)
        except Exception:
            pass
        if out:
            break
    seen, res = set(), []
    for c in out:
        if c.id not in seen:
            seen.add(c.id); res.append(c)
    return res

def fetch(c):
    if c.extra.get('synced'):
        return parse_lrc(c.extra['synced'], NAME)
    if c.extra.get('plain'):
        return plain_to_lyric(c.extra['plain'], NAME)
    return None
