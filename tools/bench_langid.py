"""實測：用語音模型聽 Apple 30 秒試聽，判斷是粵語還是國語（台語模型沒有，看會被判成什麼）。
每類抽 PER 首，只存判斷結果，不存音檔。"""
import sys, csv, json, random, pathlib, collections, os
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np
from xuegeben import verify
from bench import itunes, decode, CATS
PER = int(os.environ.get('PER', '30'))
rows = [r for c in ('國語', '台語', '粵語') for r in csv.DictReader(open(f'bench_out/bench_{c}.csv', encoding='utf-8-sig'))]
random.seed(11)
m, _ = verify.load()
out = []
for cat in ('國語', '台語', '粵語'):
    pool = [r for r in rows if r['cat'] == cat and r.get('found') == 'True']
    for r in random.sample(pool, min(PER, len(pool))):
        try:
            it = itunes(r['title'], r['artist'], CATS[cat][1])
            if not it: continue
            pcm = decode(it['previewUrl'])
            a = pcm.astype(np.float32) / 32767
            _, info = m.transcribe(a, language=None, beam_size=1, vad_filter=False)
            probs = dict(info.all_language_probs or [])
            out.append({'cat': cat, 'title': r['title'], 'genre': it.get('primaryGenreName'), 'top': info.language, 'p_top': round(info.language_probability, 3),
                        'p_yue': round(probs.get('yue', 0), 3), 'p_zh': round(probs.get('zh', 0), 3)})
            print(out[-1], flush=True)
        except Exception as e:
            print('err', r['title'], repr(e)[:80], flush=True)
summ = {}
for cat in ('國語', '台語', '粵語'):
    xs = [x for x in out if x['cat'] == cat]
    summ[cat] = {'n': len(xs), 'top': collections.Counter(x['top'] for x in xs).most_common(),
                 'yue_gt_zh': sum(x['p_yue'] > x['p_zh'] for x in xs), 'genre': collections.Counter(x.get('genre') for x in xs).most_common()}
json.dump({'summary': summ, 'rows': out}, open('bench_out/langid.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(json.dumps(summ, ensure_ascii=False, indent=1))
