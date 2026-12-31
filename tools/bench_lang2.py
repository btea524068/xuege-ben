"""實測新的語言判斷（歌詞用字＋Apple Music 曲風），全部排行榜歌曲。只存結果，不存歌詞。"""
import sys, json, csv, pathlib, collections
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
        tl = detect_lang(b.lyric.text())
        lang, g = langinfo.decide(tl, b.title or r['title'], b.artist or r['artist'])
        return {'cat': r['cat'], 'title': r['title'], 'artist': r['artist'], 'searched': (b.title or '')[:20], 'text': tl, 'final': lang, 'hk': g.get('hk'), 'tw': g.get('tw')}
    except Exception as e:
        return None
with ThreadPoolExecutor(3) as ex:
    out = [x for x in ex.map(one, rows) if x]
summ = {cat: {'text_only': sum(x['text'] == cat for x in out if x['cat'] == cat), 'final': sum(x['final'] == cat for x in out if x['cat'] == cat),
              'n': sum(x['cat'] == cat for x in out), 'final_dist': collections.Counter(x['final'] for x in out if x['cat'] == cat).most_common()} for cat in ('國語', '台語', '粵語', '日文', '英文')}
json.dump({'summary': summ, 'wrong': [x for x in out if x['final'] != x['cat']]}, open('bench_out/lang2.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(json.dumps(summ, ensure_ascii=False, indent=1))
