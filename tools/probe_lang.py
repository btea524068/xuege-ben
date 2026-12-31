"""探測：哪個資料來源能分出粵語／台語／國語（不看歌詞）。每類 40 首，記下 QQ 音樂的 language 欄位、Apple 的曲風，只存代碼和分類，不存歌詞。"""
import sys, json, csv, pathlib, collections
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import requests
from rapidfuzz import fuzz
from xuegeben.textnorm import key, to_simp, split_suffix
REF = {'Referer': 'https://y.qq.com/', 'User-Agent': 'Mozilla/5.0'}
def qq(title, artist):
    b = {'comm': {'ct': '19', 'cv': '1859', 'uin': '0'}, 'req': {'module': 'music.search.SearchCgiService', 'method': 'DoSearchForQQMusicDesktop',
         'param': {'grp': 1, 'num_per_page': 10, 'page_num': 1, 'query': f'{title} {artist}', 'search_type': 0}}}
    try:
        j = requests.post('https://u.y.qq.com/cgi-bin/musicu.fcg', json=b, headers=REF, timeout=15).json()
        L = j['req']['data']['body']['song']['list']
        best = max(L, key=lambda x: fuzz.ratio(key(to_simp(x.get('name', ''))), key(to_simp(title))), default=None)
        if not best: return None
        return {'language': best.get('language'), 'genre': best.get('genre'), 'keys': sorted(best.keys())[:60], 'sim': fuzz.ratio(key(to_simp(best.get('name', ''))), key(to_simp(title)))}
    except Exception as e:
        return {'err': repr(e)[:80]}
def itunes(title, artist):
    try:
        j = requests.get('https://itunes.apple.com/search', params={'term': f'{title} {artist}', 'country': 'tw', 'entity': 'song', 'limit': 5}, timeout=15).json()
        r = j.get('results') or []
        return r[0].get('primaryGenreName') if r else None
    except Exception:
        return None
rows = []
for cat in ('國語', '台語', '粵語'):
    rs = [r for r in csv.DictReader(open(f'bench_out/bench_{cat}.csv', encoding='utf-8-sig'))][:40]
    rows += [(cat, split_suffix(r['title'])[0], r['artist']) for r in rs]
def one(x):
    cat, t, a = x
    return {'cat': cat, 'title': t, 'qq': qq(t, a), 'itunes': itunes(t, a)}
with ThreadPoolExecutor(6) as ex:
    out = list(ex.map(one, rows))
summ = {}
for cat in ('國語', '台語', '粵語'):
    xs = [x for x in out if x['cat'] == cat]
    summ[cat] = {'qq_language': collections.Counter(str((x['qq'] or {}).get('language')) for x in xs).most_common(),
                 'itunes_genre': collections.Counter(str(x['itunes']) for x in xs).most_common()}
pathlib.Path('bench_out').mkdir(exist_ok=True)
json.dump({'summary': summ, 'sample_keys': next(((x['qq'] or {}).get('keys') for x in out if (x['qq'] or {}).get('keys')), None),
           'rows': [{'cat': x['cat'], 'title': x['title'], 'qq_lang': (x['qq'] or {}).get('language'), 'qq_sim': (x['qq'] or {}).get('sim'), 'itunes': x['itunes']} for x in out]},
          open('bench_out/probe_lang.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(json.dumps(summ, ensure_ascii=False, indent=1))
