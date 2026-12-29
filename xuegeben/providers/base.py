from dataclasses import dataclass, field
import requests

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
_s = requests.Session(); _s.headers['User-Agent'] = UA
TIMEOUT = 8

def http(method, url, **kw):
    kw.setdefault('timeout', TIMEOUT)
    return _s.request(method, url, **kw)

@dataclass
class Cand:
    source: str
    id: str
    title: str
    artist: str
    album: str = ''
    duration: float = None      # 秒
    extra: dict = field(default_factory=dict)
    score: float = 0.0
    lyric: object = None
    why: dict = field(default_factory=dict)
