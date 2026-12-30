# 準備「真實情境」測試資料（只在測試機上跑，不存進專案）：
# 從排行榜實測過的歌挑幾首，下載 Apple 官方 30 秒試聽（真人唱歌），配上 YouTube 常見的影片標題寫法。
import sys, csv, glob, json, os, pathlib, random
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent)); sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np, requests
from bench import itunes, decode, CATS
OUT = pathlib.Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
rows = [r for f in glob.glob('bench_out/bench_*.csv') for r in csv.DictReader(open(f, encoding='utf-8-sig'))]
def good(r): return r['found'] == 'True' and r['sz_ok_a'] == 'True' and r['sz_off_a'] and int(r['conf'] or 0) >= 85 and r['dur']
random.seed(11)
want = [('國語', 'word', 2), ('國語', 'line', 1), ('粵語', '', 1), ('日文', '', 1), ('英文', '', 1), ('台語', '', 1)]
pick = []
for cat, kind, n in want:
    pool = [r for r in rows if r['cat'] == cat and good(r) and (not kind or r['kind'] == kind) and r not in pick]
    random.shuffle(pool); got = 0
    for r in pool:
        it = itunes(r['title'], r['artist'], CATS[cat][1])
        if not (it and it.get('previewUrl')): continue
        r['_it'] = it; pick.append(r); got += 1
        if got >= n: break
# YouTube 常見的標題寫法（channel 是上傳的頻道，不是歌手）
FMT = [lambda t, a: (f'{a} - {t}【動態歌詞Lyrics】', 'Music Channel TW'),
       lambda t, a: (f'{t} - {a}【動态歌词版】', 'TXY Music Moments'),           # 歌名在前、歌手在後（你遇到的那種）
       lambda t, a: (f'{t}『真的好想再見你一面』', a),                          # 『』裡是一句話，不是歌名
       lambda t, a: (f'{a}「{t}」Official Music Video', a),
       lambda t, a: (f'{t} (Official Music Video)', a),
       lambda t, a: (f'【{t}】{a} 高音質 4K', '4K Music Make'),
       lambda t, a: (f'{a} {t} 完整版 MV', 'HitMusic')]
tracks = []
for i, r in enumerate(pick):
    it = r['_it']; data = requests.get(it['previewUrl'], timeout=30).content
    import io, av, wave
    pcm = []; st = []
    with av.open(io.BytesIO(data)) as c:
        rs = av.AudioResampler(format='s16', layout='mono', rate=16000)
        rs2 = av.AudioResampler(format='s16', layout='stereo', rate=44100)
        for fr in c.decode(audio=0):
            for f2 in rs.resample(fr): pcm.append(f2.to_ndarray().reshape(-1))
            for f3 in rs2.resample(fr): st.append(f3.to_ndarray().reshape(-1))
    np.save(OUT / f't{i}.npy', np.concatenate(pcm))
    # 測試機（Windows Server）沒有 AAC 解碼元件，Chrome 放不出 m4a，所以轉成 WAV 給 Chrome 播
    with wave.open(str(OUT / f't{i}.wav'), 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100); w.writeframes(np.concatenate(st).astype(np.int16).tobytes())
    title, ch = FMT[i % len(FMT)](r['title'], r['artist'].split(',')[0].split('(')[0].strip())
    tracks.append({'file': f't{i}.wav', 'npy': f't{i}.npy', 'title': title, 'artist': ch, 'expect_title': r['title'], 'expect_artist': r['artist'],
                   'cat': r['cat'], 'kind': r['kind'], 'base': float(r['sz_off_a']), 'dur': float(r['dur']), 'delta': 0.0, 'role': 'song'})
# 特別情境
if len(tracks) >= 3:
    tracks[1]['delta'] = 4.0                    # 影片前奏比原曲長 4 秒：歌詞要自動補時間差
    tracks[2]['sz_override'] = {'title': "How It's Done (Instrumental)", 'artist': 'Piano Dreamers'}   # 聲紋認錯成別首
# 不是歌的影片（講話），以及「標題不是歌名、但其實在放歌」
news = dict(tracks[0]); news.update({'title': '支持美國製造反被勒索1萬3千美金!美國工廠大叔徹底迷上中國製造 #外國人在中國', 'artist': '新聞頻道', 'role': 'nonsong', 'silent_sz': True})
vlog = dict(tracks[0]); vlog.update({'title': '週末去海邊騎車拍夕陽 vlog #12', 'artist': '某個 vlog 頻道', 'role': 'hidden_song'})
tracks.insert(3, news); tracks.append(vlog)
json.dump(tracks, open(OUT / 'tracks.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(json.dumps([{k: t[k] for k in ('title', 'cat', 'role', 'kind')} for t in tracks], ensure_ascii=False, indent=1))
