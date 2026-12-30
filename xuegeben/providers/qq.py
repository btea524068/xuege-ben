import html, base64
from .base import http, Cand
from ..lyricfmt import parse_lrc, merge_trans
NAME = 'QQ 音樂'
REF = {'Referer': 'https://y.qq.com/'}

def search(title, artist, duration=None):
    q = f'{title} {artist}'
    out = []
    bodies = [
        {'comm': {'ct': '19', 'cv': '1859', 'uin': '0'}, 'req': {'module': 'music.search.SearchCgiService', 'method': 'DoSearchForQQMusicDesktop',
                  'param': {'grp': 1, 'num_per_page': 15, 'page_num': 1, 'query': q, 'search_type': 0}}},
        {'comm': {'ct': 24, 'cv': 0}, 'req': {'module': 'music.search.SearchCgiService', 'method': 'search_for_qq_cp',
                  'param': {'remoteplace': 'txt.yqq.top', 'searchid': '1', 'search_type': 0, 'query': q, 'page_num': 1, 'num_per_page': 15}}},
    ]
    for b in bodies:
        try:
            j = http('POST', 'https://u.y.qq.com/cgi-bin/musicu.fcg', json=b, headers=REF).json()
            for x in j['req']['data']['body']['song']['list']:
                out.append(Cand(NAME, x['mid'], x.get('name') or x.get('title', ''), '、'.join(s['name'] for s in x.get('singer', [])),
                                (x.get('album') or {}).get('name', ''), x.get('interval') or None))
            if out:
                return out
        except Exception:
            continue
    try:  # 備用：輸入提示接口（沒有長度）
        j = http('GET', 'https://c.y.qq.com/splcloud/fcgi-bin/smartbox_new.fcg', params={'key': q, 'format': 'json'}, headers=REF).json()
        for x in j['data']['song']['itemlist']:
            out.append(Cand(NAME, x['mid'], x.get('name', ''), x.get('singer', ''), '', None))
    except Exception:
        pass
    return out

def fetch(c):
    try:
        j = http('GET', 'https://c.y.qq.com/lyric/fcgi-bin/fcg_query_lyric_new.fcg', params={'songmid': c.id, 'format': 'json', 'nobase64': 1, 'g_tk': 5381}, headers=REF).json()
    except Exception:
        return None
    lrc = html.unescape(j.get('lyric') or '')
    if lrc and not lrc.lstrip().startswith('['):
        try: lrc = base64.b64decode(lrc).decode('utf-8', 'ignore')
        except Exception: pass
    lyr = parse_lrc(lrc, NAME) if lrc else None
    tr = html.unescape(j.get('trans') or '')
    if lyr and tr:
        merge_trans(lyr, tr)
    return lyr if lyr and lyr.lines else None
