# 實測歌聲比對（只用處理器，模擬沒有顯示卡的電腦）：
# 用 Apple 30 秒試聽，辨識歌聲，跟「找到的歌詞」和「別首歌的歌詞」比，看分不分得出來、時間差多少。不存音檔也不存歌詞。
import sys, csv, json, time, io, random, pathlib, statistics
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import requests, numpy as np
from xuegeben import matcher, verify
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from bench import itunes, decode, CATS
OUT = pathlib.Path(sys.argv[1]); PER = int(sys.argv[2]) if len(sys.argv) > 2 else 20
import glob
rows = [r for f in sorted(glob.glob(str(OUT / 'bench_*.csv'))) + ([str(OUT / 'bench.csv')] if (OUT / 'bench.csv').exists() else []) for r in csv.DictReader(open(f, encoding='utf-8-sig'))]
random.seed(7)
res = []
t_load = time.time(); verify.load(); t_load = time.time() - t_load
print('model loaded', verify._device, round(t_load, 1), flush=True)
for cat in CATS:
    pool = [r for r in rows if r['cat'] == cat and r.get('found') == 'True' and r.get('sz_ok_a') == 'True' and r.get('sz_off_a')]
    pick = random.sample(pool, min(PER, len(pool)))
    lyr = {}
    for r in pick:
        m = matcher.find(r['title'], r['artist'], float(r['dur']) if r.get('dur') else None)
        if m['best']: lyr[r['title']] = m['best'].lyric
    titles = list(lyr)
    for r in pick:
        if r['title'] not in lyr: continue
        it = itunes(r['title'], r['artist'], CATS[cat][1])
        pcm = decode(it['previewUrl'])
        a = {'offset': float(r['sz_off_a'])}   # 用實測時 Shazam 給的秒數（試聽片段開頭在歌裡的位置）
        t = time.time(); segs = verify.transcribe(pcm, verify.LANG[cat]); asr_sec = time.time() - t
        good, shift = verify.score(segs, lyr[r['title']], a['offset'], lang=verify.LANG[cat])
        others = [x for x in titles if x != r['title']]
        bad = max(verify.score(segs, lyr[o], None, lang=verify.LANG[cat])[0] for o in random.sample(others, min(5, len(others)))) if others else 0
        row = {'cat': cat, 'title': r['title'], 'asr_sec': round(asr_sec, 1), 'good': round(good, 3), 'bad': round(bad, 3), 'shift': None if shift is None else round(shift, 2),
               'nseg': len(segs), 'src': r['src'], 'kind': r['kind']}
        res.append(row); print(json.dumps(row, ensure_ascii=False), flush=True)
summ = {'device': verify._device, 'model': verify.MODEL, 'load_sec': round(t_load, 1)}
for cat in list(CATS) + ['全部']:
    rs = [x for x in res if cat == '全部' or x['cat'] == cat]
    if not rs: continue
    sh = [abs(x['shift']) for x in rs if x['shift'] is not None]
    summ[cat] = {'n': len(rs), 'good_mean': round(statistics.mean(x['good'] for x in rs), 3), 'bad_mean': round(statistics.mean(x['bad'] for x in rs), 3),
                 'separable_pct': round(100 * sum(1 for x in rs if x['good'] > x['bad'] + 0.1) / len(rs), 1),
                 'asr_sec_mean': round(statistics.mean(x['asr_sec'] for x in rs), 1),
                 'shift_n': len(sh), 'shift_median': round(statistics.median(sh), 2) if sh else None,
                 'shift_within_0_5': round(100 * sum(1 for v in sh if v <= 0.5) / len(sh), 1) if sh else None,
                 'shift_within_1_0': round(100 * sum(1 for v in sh if v <= 1.0) / len(sh), 1) if sh else None}
(OUT / 'asr_summary.json').write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding='utf-8')
with open(OUT / 'asr.csv', 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(res[0].keys())); w.writeheader(); w.writerows(res)
print(json.dumps(summ, ensure_ascii=False, indent=1))
