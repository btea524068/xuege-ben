# 實測：KKBOX 各語言排行榜，找歌詞命中率＋Shazam 聲紋辨識率（Apple 30 秒試聽，不存檔）
import sys, json, time, csv, os, io, wave, tempfile, threading, asyncio, traceback, pathlib
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import requests, numpy as np
from xuegeben import matcher
from xuegeben.textnorm import split_suffix, clean_artist, key
from rapidfuzz import fuzz
OUT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path('bench_out'); OUT.mkdir(parents=True, exist_ok=True)
LIMIT = int(sys.argv[2]) if len(sys.argv) > 2 and __name__ == '__main__' else 100
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36'}
CATS = {'國語': (297, 'tw'), '台語': (304, 'tw'), '粵語': (320, 'hk'), '日文': (308, 'jp'), '英文': (390, 'us')}

def chart(cat):
    """KKBOX 該語言的日榜＋週榜（往回 12 週）合併；還不到 100 首就用 Apple Music 同地區熱門榜補（台語沒有對應的 Apple 榜）"""
    import datetime
    songs, seen = [], set()
    def add(t, a, src, rank):
        k = (key(split_suffix(t)[0]), key(a))
        if k not in seen and len(songs) < LIMIT:
            seen.add(k); songs.append({'chart': src, 'rank': rank, 'title': t, 'artist': a})
    urls = [('daily', None), ('weekly', None)]
    today = datetime.date.today()
    urls += [('weekly', (today - datetime.timedelta(days=7 * w)).isoformat()) for w in range(1, 13)]
    for kind, d in urls:
        prm = {'category': CATS[cat][0], 'lang': 'tc', 'limit': 50, 'terr': 'tw', 'type': 'song'}
        if d: prm['date'] = d
        try:
            j = requests.get(f'https://kma.kkbox.com/charts/api/v1/{kind}', params=prm, headers=UA, timeout=20).json()
            for x in j['data']['charts']['song']:
                add(x['song_name'], x['artist_name'], f'KKBOX {kind} {d or ""}'.strip(), x['rankings']['this_period'])
        except Exception as e:
            print('chart', cat, kind, d, repr(e)[:80])
    print(cat, 'KKBOX 合計', len(songs), flush=True)
    if cat != '台語' and len(songs) < LIMIT:
        try:
            feed = requests.get(f'https://rss.applemarketingtools.com/api/v2/{CATS[cat][1]}/music/most-played/100/songs.json', headers=UA, timeout=20).json()
            for i, x in enumerate(feed['feed']['results']):
                add(x['name'], x['artistName'], f'Apple {CATS[cat][1]}', i + 1)
        except Exception as e:
            print('apple', cat, repr(e)[:80])
    return songs[:LIMIT]

def itunes(title, artist, country):
    main = split_suffix(title)[0]; a0 = (clean_artist(artist) or [artist])[0]
    try:
        res = requests.get('https://itunes.apple.com/search', params={'term': f'{main} {a0}', 'country': country, 'entity': 'song', 'limit': 8}, headers=UA, timeout=20).json()['results']
    except Exception:
        return None
    best, bs = None, 0
    for r in res:
        s = fuzz.ratio(key(main), key(r.get('trackName', ''))) / 100 * 0.6 + max(fuzz.partial_ratio(key(a), key(r.get('artistName', ''))) for a in clean_artist(artist) or [artist]) / 100 * 0.4
        if s > bs: best, bs = r, s
    return best if bs >= 0.6 else None

slock = threading.Lock(); last = [0.0]
GAP = float(os.environ.get('SHAZAM_GAP', '12'))   # 每台機器兩次聲紋之間至少隔幾秒（模擬正常使用的頻率）
def shazam(pcm16k):
    from shazamio import Shazam
    fd, wav = tempfile.mkstemp(suffix='.wav'); os.close(fd)
    with wave.open(wav, 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(pcm16k.tobytes())
    with slock:
        wait = GAP - (time.time() - last[0])
        if wait > 0: time.sleep(wait)
        last[0] = time.time()
    t0 = time.time()
    try:
        async def go():
            return await asyncio.wait_for(Shazam(language='zh-TW', endpoint_country='TW').recognize(wav), 10)
        out = asyncio.run(go())
    except asyncio.TimeoutError:
        return {'title': None, 'artist': None, 'offset': None, 'isrc': None, 'timeout': True, 'sec': round(time.time() - t0, 1)}
    finally:
        os.remove(wav)
    tr = out.get('track') or {}
    m = (out.get('matches') or [{}])[0]
    return {'title': tr.get('title'), 'artist': tr.get('subtitle'), 'offset': m.get('offset'), 'isrc': tr.get('isrc'), 'timeout': False, 'sec': round(time.time() - t0, 1)}

def decode(url):
    import av
    data = requests.get(url, headers=UA, timeout=30).content
    pcm = []
    with av.open(io.BytesIO(data)) as c:
        rs = av.AudioResampler(format='s16', layout='mono', rate=16000)
        for fr in c.decode(audio=0):
            for f2 in rs.resample(fr): pcm.append(f2.to_ndarray().reshape(-1))
    return np.concatenate(pcm)

def one(cat, s):
    row = {'cat': cat, **s}
    t_all = time.time()
    try:
        it = itunes(s['title'], s['artist'], CATS[cat][1])
        row['dur'] = it['trackTimeMillis'] / 1000 if it else None
        r = matcher.find(s['title'], s['artist'], row['dur'])
        b = r['best']
        row.update({'found': bool(b), 'conf': r['conf'], 'src': b.source if b else '', 'kind': b.lyric.kind if b else '', 'agree': b.why.get('agree') if b else 0,
                    'title_sim': b.why.get('title') if b else 0, 'artist_sim': b.why.get('artist') if b else 0, 'dur_diff': b.why.get('dur') if b else None,
                    'got_title': b.title if b else '', 'got_artist': b.artist if b else '', 'sec': r['sec'], 'nsrc': len({c.source for c in r['cands']})})
        if it and it.get('previewUrl'):
            pcm = decode(it['previewUrl'])
            a = shazam(pcm[:160000]); bb = shazam(pcm[16000 * 15:16000 * 25])
            row.update({'sz_title': a['title'], 'sz_artist': a['artist'], 'sz_off_a': a['offset'], 'sz_off_b': bb['offset'], 'sz_title_b': bb['title'], 'sz_timeout': a['timeout'] or bb['timeout'], 'sz_sec': a['sec']})
            ok = lambda x: bool(x['title']) and (fuzz.partial_ratio(key(x['title']), key(split_suffix(s['title'])[0])) >= 80 or (x['artist'] and fuzz.partial_ratio(key(x['artist']), key(s['artist'])) >= 80))
            row['sz_ok_a'] = ok(a); row['sz_ok_b'] = ok(bb)
            if a['offset'] is not None and bb['offset'] is not None:
                row['sz_off_err'] = round((bb['offset'] - a['offset']) - 15, 2)
            # 只靠聲紋拿到的歌名歌手去找歌詞（模擬播放軟體沒給歌名）
            if a['title']:
                r2 = matcher.find(a['title'], a['artist'] or '', row['dur'])
                b2 = r2['best']
                row.update({'sz_found': bool(b2), 'sz_conf': r2['conf'], 'sz_same': bool(b and b2 and fuzz.ratio(matcher._text_key(b.lyric), matcher._text_key(b2.lyric)) >= 75)})
    except Exception:
        row['err'] = traceback.format_exc()[-300:]
    row['total_sec'] = round(time.time() - t_all, 1)
    return row

def main():
    only = sys.argv[3] if len(sys.argv) > 3 else ''
    rows = []
    part = open(OUT / f'part_{only or "all"}.jsonl', 'w', encoding='utf-8')
    for cat in [c for c in CATS if not only or c == only]:
        songs = chart(cat); print(cat, len(songs), flush=True)
        with ThreadPoolExecutor(4) as ex:
            for row in ex.map(lambda s: one(cat, s), songs):
                rows.append(row); part.write(json.dumps(row, ensure_ascii=False) + '\n'); part.flush(); print(cat, row.get('rank'), row['title'][:20], row.get('found'), row.get('conf'), row.get('src'), row.get('kind'), row.get('sz_ok_a'), row.get('sz_off_err'), flush=True)
    keys = sorted({k for r in rows for k in r})
    with open(OUT / f'bench_{only or "all"}.csv', 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(rows)
    summ = {}
    for cat in [c for c in list(CATS) + ['全部'] if not only or c == only]:
        rs = [r for r in rows if cat == '全部' or r['cat'] == cat]
        n = len(rs) or 1
        def pct(f): return round(100 * sum(1 for r in rs if f(r)) / n, 1)
        sz = [r for r in rs if 'sz_ok_a' in r]
        errs = [abs(r['sz_off_err']) for r in rs if r.get('sz_off_err') is not None]
        summ[cat] = {'songs': len(rs), 'found_any': pct(lambda r: r.get('found')), 'synced': pct(lambda r: r.get('kind') in ('word', 'line')),
                     'word': pct(lambda r: r.get('kind') == 'word'), 'agree2': pct(lambda r: (r.get('agree') or 0) >= 1), 'conf80': pct(lambda r: (r.get('conf') or 0) >= 80),
                     'with_dur': pct(lambda r: r.get('dur')), 'shazam_tested': len(sz),
                     'shazam_ok': round(100 * sum(1 for r in sz if r['sz_ok_a']) / (len(sz) or 1), 1),
                     'shazam_timeout': sum(1 for r in sz if r.get('sz_timeout')), 'median_total_sec': round(float(np.median([r.get('total_sec', 0) for r in rs])), 1), 'shazam_ok_b': round(100 * sum(1 for r in sz if r.get('sz_ok_b')) / (len(sz) or 1), 1),
                     'offset_err_median': round(float(np.median(errs)), 2) if errs else None, 'offset_err_p90': round(float(np.percentile(errs, 90)), 2) if errs else None,
                     'sz_lyric_same': round(100 * sum(1 for r in sz if r.get('sz_same')) / (len(sz) or 1), 1),
                     'src': {s: sum(1 for r in rs if r.get('src') == s) for s in ('網易雲', 'QQ 音樂', '酷狗', 'LRCLIB')},
                     'errors': sum(1 for r in rs if r.get('err'))}
    (OUT / f'summary_{only or "all"}.json').write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(summ, ensure_ascii=False, indent=1))

if __name__ == '__main__':
    main()
