"""判斷歌曲語言。實測（排行榜 470 首）：
- 只看歌詞：粵語歌多半用書面中文寫，100 首粵語歌一首都分不出來；台語靠口語用字可以分出約 9 成。
- 語音模型聽聲音：90 首試聽全部判成「中文」，分不出粵語。
- Apple Music 的曲風：香港商店的粵語歌標「廣東歌／香港流行樂」（29 首中 27 首），台灣商店的台語歌標「台灣流行樂」（28 首中 20 首；國語歌只有 1 首）。
所以：日文、英文看字；粵語看香港商店的曲風或粵語口語字；台語看口語用字或台灣商店的曲風。"""
import re
from .providers.base import http
from .textnorm import key, to_simp, to_trad, split_suffix
import time
from rapidfuzz import fuzz

def store_genre(title, artist, country):
    """在 Apple Music（iTunes 搜尋）找這首歌，回傳曲風；找不到回傳空字串"""
    t0 = split_suffix(title)[0] or title
    a0 = re.split(r'[、,&/]| feat\.? | ft\. |\(', artist or '')[0].strip()
    res = []
    for term in (f'{to_trad(t0)} {to_trad(a0)}', f'{t0} {a0}'):      # 香港、台灣商店用繁體搜比較找得到
        for i in range(3):
            try:
                r = http('GET', 'https://itunes.apple.com/search', params={'term': term, 'country': country, 'entity': 'song', 'limit': 8})
                if r.status_code in (403, 429): time.sleep(2 + i * 3); continue
                res = r.json().get('results') or []
            except Exception:
                res = []
            break
        if res: break
    best, bs = None, 0
    for r in res:
        s = fuzz.ratio(key(to_simp(t0)), key(to_simp(split_suffix(r.get('trackName', ''))[0]))) / 100 * 0.6 + \
            fuzz.partial_ratio(key(to_simp(a0)), key(to_simp(r.get('artistName', '')))) / 100 * 0.4
        if s > bs: best, bs = r, s
    return (best or {}).get('primaryGenreName', '') if bs >= 0.6 else ''

YUE_GENRE = ('廣東', '粵', 'Cantopop', 'Cantonese')
NAN_GENRE = ('台灣流行', '台語', 'Hokkien', 'Taiwanese')

def decide(text_lang, title, artist, genres=None):
    """text_lang：只看歌詞判斷的結果；genres：{'hk': 曲風, 'tw': 曲風}（沒給就去查）"""
    if text_lang in ('日文', '英文', '粵語', '台語'):
        if text_lang in ('日文', '英文'):
            return text_lang, {}
    g = genres if genres is not None else {'hk': store_genre(title, artist, 'hk'), 'tw': store_genre(title, artist, 'tw')}
    if text_lang == '粵語' or re.search(r'粵語|粤语|[-－(（\s]粵\s*[)）]?$|[-－(（\s]粤\s*[)）]?$', title or '') \
            or any(w in (g.get('hk') or '') + (g.get('tw') or '') for w in YUE_GENRE):
        return '粵語', g
    if text_lang == '台語' or any(w in (g.get('tw') or '') for w in NAN_GENRE):
        return '台語', g
    return '國語', g
