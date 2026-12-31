"""實測語言判斷：拿排行榜每首歌找到的歌詞，用舊規則和新規則判斷語言，和排行榜的分類比對。
只輸出統計和判錯的歌名，不存歌詞。"""
import sys, json, csv, pathlib, re
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from xuegeben import matcher
from xuegeben.engine import detect_lang, _count, YUE_MARK, NAN_MARK

def old_lang(text):
    if re.search(r'[\u3040-\u30ff]', text): return '日文'
    han = len(re.findall(r'[\u4e00-\u9fff]', text)); lat = len(re.findall(r'[A-Za-z]', text))
    if lat > han * 2: return '英文'
    if re.search(r'[嘅咗唔冇喺啲嚟佢哋嗰乜嘢咁]', text): return '粵語'
    if re.search(r'毋|袂|佇|恁|阮|咧|啥物|按怎|遮爾|足濟|予|轉來|攏|閣|囝|伊講|甲你|欲去', text): return '台語'
    return '國語'

rows = []
for cat in ('國語', '台語', '粵語', '日文', '英文'):
    f = pathlib.Path('bench_out') / f'bench_{cat}.csv'
    rows += [r for r in csv.DictReader(open(f, encoding='utf-8-sig')) if r.get('found') in ('1', 'True', 'true')]
print('songs', len(rows), flush=True)
def one(r):
    try:
        res = matcher.find(r['title'], r['artist'], float(r['dur']) if r.get('dur') else None)
        b = res['best']
        if not b: return None
        t = b.lyric.text(); han = max(1, len(re.findall(r'[\u4e00-\u9fff]', t)))
        return {'cat': r['cat'], 'title': r['title'], 'artist': r['artist'], 'old': old_lang(t), 'new': detect_lang(t),
                'yue_per100': round(_count(t, YUE_MARK) * 100 / han, 2), 'nan_per100': round(_count(t, NAN_MARK) * 100 / han, 2)}
    except Exception as e:
        return None
with ThreadPoolExecutor(8) as ex:
    out = [x for x in ex.map(one, rows) if x]
summ = {}
for v in ('old', 'new'):
    for cat in ('國語', '台語', '粵語', '日文', '英文'):
        xs = [x for x in out if x['cat'] == cat]
        summ.setdefault(v, {})[cat] = f"{sum(x[v] == cat for x in xs)}/{len(xs)}"
pathlib.Path('bench_out').mkdir(exist_ok=True)
json.dump({'summary': summ, 'wrong_new': [x for x in out if x['new'] != x['cat']], 'all': [{k: x[k] for k in ('cat', 'old', 'new', 'yue_per100', 'nan_per100')} for x in out]},
          open('bench_out/lang.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(json.dumps(summ, ensure_ascii=False, indent=1))
