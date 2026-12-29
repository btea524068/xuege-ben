# 探測第 4 輪：照正常使用的頻率（每 10／20 秒一次）連續打 Shazam，看會不會卡住
import time, asyncio, io, os, tempfile, wave, json
import requests, numpy as np, av
from shazamio import Shazam
UA = {'User-Agent': 'Mozilla/5.0'}
r = requests.get('https://itunes.apple.com/search', params={'term': '周杰倫 晴天', 'country': 'tw', 'entity': 'song', 'limit': 1}, headers=UA, timeout=20)
data = requests.get(r.json()['results'][0]['previewUrl'], headers=UA, timeout=30).content
pcm = []
with av.open(io.BytesIO(data)) as c:
    rs = av.AudioResampler(format='s16', layout='mono', rate=16000)
    for fr in c.decode(audio=0):
        for f2 in rs.resample(fr): pcm.append(f2.to_ndarray().reshape(-1))
pcm = np.concatenate(pcm)[:160000]
fd, wav = tempfile.mkstemp(suffix='.wav'); os.close(fd)
with wave.open(wav, 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(pcm.tobytes())
out = {}
for gap in (20, 10):
    res = []
    for i in range(15):
        t = time.time()
        try:
            o = asyncio.run(asyncio.wait_for(Shazam(language='zh-TW', endpoint_country='TW').recognize(wav), 8)); ok = bool(o.get('track'))
        except asyncio.TimeoutError: ok = 'timeout'
        except Exception as e: ok = repr(e)[:60]
        d = round(time.time() - t, 2); res.append((d, ok)); print(gap, i, d, ok, flush=True)
        time.sleep(max(0, gap - d))
    out[f'gap{gap}'] = res
os.makedirs('probe_out', exist_ok=True); open('probe_out/probe4.json', 'w').write(json.dumps(out))
print(json.dumps(out))
