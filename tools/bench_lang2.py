"""實測新的語言判斷（歌詞用字＋Apple Music 曲風），全部排行榜歌曲。只存結果，不存歌詞。
先用多執行緒找歌詞、判斷用字；Apple 搜尋一次一個（太快會被擋），每 50 首存一次結果。"""
import sys, json, csv, pathlib, collections, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from xuegeben import matcher, langinfo
from xuegeben.engine import detect_lang
rows = []
for cat in ('國語', '台語', '粵語', '日文', '英文'):
    rows += [r for r in csv.DictReader(open(f'bench_out/bench_{cat}.csv', encoding='utf-8-sig')) if r.get('found') == 'True']
def one(r):
    try:
        b = matcher.find(r['title'], r['artist'], float(r['dur']) if r.get('dur') else None)['best']
        if not b: return None
        return {'cat': r['cat'], 'title': r['title'], 'artist': r['artist'], 'bt': b.title or r['title'], 'ba': b.artist or r['artist'], 'text': detect_lang(b.lyric.text())}
    except Exception:
        return None
with ThreadPoolExecutor(8) as ex:
    out = [x for x in ex.map(one, rows) if x]
print('lyrics done', len(out), flush=True)
def save():
    done = [x for x in out if 'final' in x]
    summ = {cat: {'text_only': sum(x['text'] == cat for x in done if x['cat'] == cat), 'final': sum(x['final'] == cat for x in done if x['cat'] == cat),
                  'n': sum(x['cat'] == cat for x in done), 'final_dist': collections.Counter(x['final'] for x in done if x['cat'] == cat).most_common()} for cat in ('國語', '台語', '粵語', '日文', '英文')}
    json.dump({'summary': summ, 'done': len(done), 'wrong': [{k: x.get(k) for k in ('cat', 'title', 'artist', 'text', 'final', 'hk', 'tw')} for x in done if x['final'] != x['cat']]},
              open('bench_out/lang2.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return summ
t0 = time.time()
for i, x in enumerate(out):
    lang, g = langinfo.decide(x['text'], x['bt'], x['ba'])
    x['final'], x['hk'], x['tw'] = lang, g.get('hk'), g.get('tw')
    if i % 50 == 49: print(i + 1, round(time.time() - t0), flush=True); save()
    if time.time() - t0 > 2400: break
print(json.dumps(save(), ensure_ascii=False, indent=1))
