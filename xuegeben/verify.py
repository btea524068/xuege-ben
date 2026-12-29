"""歌聲比對：用語音辨識聽電腦放出的歌聲，跟候選歌詞比，算出「吻合度」和「時間差」。
有顯示卡就用顯示卡，沒有就用處理器；兩者用同一個模型，只差速度。"""
import time
import numpy as np
from rapidfuzz import fuzz
from .textnorm import key

MODEL = 'large-v3-turbo'
_model = None
_device = None

def pick_device():
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() > 0:
            return 'cuda', 'float16'
    except Exception:
        pass
    return 'cpu', 'int8'

def load(model_dir=None):
    global _model, _device
    if _model is None:
        from faster_whisper import WhisperModel
        dev, ct = pick_device()
        try:
            _model = WhisperModel(model_dir or MODEL, device=dev, compute_type=ct)
        except Exception:
            dev, ct = 'cpu', 'int8'
            _model = WhisperModel(model_dir or MODEL, device=dev, compute_type=ct)
        _device = dev
    return _model, _device

LANG = {'國語': 'zh', '台語': 'zh', '粵語': 'yue', '日文': 'ja', '英文': 'en'}

def transcribe(pcm16k, lang=None):
    """回傳 [(開始秒, 結束秒, 文字)]，秒數以這段音訊開頭為 0"""
    m, _ = load()
    a = pcm16k.astype(np.float32) / 32767
    segs, _ = m.transcribe(a, language=lang, beam_size=1, vad_filter=True, condition_on_previous_text=False, without_timestamps=False)
    return [(s.start, s.end, s.text.strip()) for s in segs if s.text.strip()]

def score(segs, lyric, clip_start=None, window=40):
    """segs 跟歌詞比：
    吻合度 = 辨識出的每段文字，在歌詞裡找最像的一句的平均相似度（0~1）
    時間差 = 如果知道這段音訊是從歌曲第幾秒開始（clip_start），算歌詞時間要再加多少秒才對得上"""
    if not segs or not lyric or not lyric.lines:
        return 0.0, None
    lines = lyric.lines
    keys = [key(l.text) for l in lines]
    sims, shifts = [], []
    for st, en, tx in segs:
        k = key(tx)
        if len(k) < 2:
            continue
        best, bi = 0, -1
        for i, lk in enumerate(keys):
            if not lk: continue
            # 一段辨識結果可能跨兩句：也比對「這句＋下一句」
            s1 = fuzz.partial_ratio(k, lk) if len(k) < len(lk) else fuzz.ratio(k, lk)
            s2 = fuzz.ratio(k, lk + (keys[i + 1] if i + 1 < len(keys) else ''))
            s = max(s1, s2) / 100
            if clip_start is not None and lines[i].t >= 0 and abs((clip_start + st) - lines[i].t) > window:
                s *= 0.5
            if s > best: best, bi = s, i
        sims.append(best * min(1.0, len(k) / 6))
        if clip_start is not None and best >= 0.6 and lines[bi].t >= 0:
            shifts.append((clip_start + st) - lines[bi].t)
    if not sims:
        return 0.0, None
    sim = float(np.mean(sorted(sims)[len(sims) // 4:]))   # 去掉最差的 1/4（間奏、和聲）
    shift = float(np.median(shifts)) if len(shifts) >= 2 else None
    return sim, shift
