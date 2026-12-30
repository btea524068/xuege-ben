"""歌聲比對：用語音辨識聽電腦放出的歌聲，跟候選歌詞比，算出「吻合度」和「時間差」。
有顯示卡就用顯示卡，沒有就用處理器；兩者用同一個模型，只差速度。"""
import time, re
import numpy as np
from rapidfuzz import fuzz
from .textnorm import key, to_simp, nfkc
from rapidfuzz.distance import Indel

MODEL = 'large-v3-turbo'
_model = None
_device = None
FORCE_CPU = False

GPU_OK = None      # 由另外一個行程先試跑過顯示卡：True 能用、False 不能用、None 還沒試
def pick_device():
    if FORCE_CPU or GPU_OK is False:
        return 'cpu', 'int8'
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
    global _model, _device, FORCE_CPU
    m, _ = load()
    a = pcm16k.astype(np.float32) / 32767
    # 歌聲有伴奏，語音偵測（VAD）常把整段當成沒人講話而丟掉，實測 75 首有很多 0 段，所以不用 VAD
    try:
        segs, _ = m.transcribe(a, language=lang, beam_size=1, vad_filter=False, condition_on_previous_text=False, without_timestamps=False)
        segs = list(segs)
    except Exception:
        if _device != 'cuda':
            raise
        # 顯示卡跑不起來（驅動或元件不合）：改用處理器，同樣的方法再跑一次
        FORCE_CPU = True; _model = None; m, _ = load()
        segs, _ = m.transcribe(a, language=lang, beam_size=1, vad_filter=False, condition_on_previous_text=False, without_timestamps=False)
        segs = list(segs)
    out = []
    for s in segs:
        t = s.text.strip()
        if not t or s.no_speech_prob > 0.8 or _hallu(t):
            continue
        out.append((s.start, s.end, t))
    return out

HALLU = ('字幕', '訂閱', '订阅', 'subtitles', 'subscribe', 'thank you for watching', 'ご視聴', '請不吝點贊', '请不吝点赞', 'amara')
def _hallu(t):
    tl = t.lower()
    if any(h in tl for h in HALLU): return True
    k = key(t)
    return len(k) >= 6 and len(set(k)) <= 2      # 一直重複同一個字

JA_MODE = 'sudachi'      # 日文轉讀音的方法：sudachi（Apache-2.0 授權）、chars（直接比字）；kakasi 只在實測比較用（GPL 授權，不放進軟體）
_ja = {}
def _hira(s):
    return ''.join(chr(ord(c) - 0x60) if '\u30a1' <= c <= '\u30f6' else c for c in s)
def _ja_phon(raw):
    mode = JA_MODE
    if mode == 'sudachi':
        try:
            if 'tok' not in _ja:
                from sudachipy import dictionary
                _ja['tok'] = dictionary.Dictionary(dict='small').create()
            t = ''.join(m.reading_form() for m in _ja['tok'].tokenize(raw) if m.surface().strip() and m.part_of_speech()[0] != '補助記号')
            return tuple(c for c in _hira(t) if re.match(r'[\u3040-\u309f\w]', c))
        except Exception:
            mode = 'chars'
    if mode == 'kakasi':
        if 'kks' not in _ja:
            import pykakasi; _ja['kks'] = pykakasi.kakasi()
        t = ''.join(x['hira'] for x in _ja['kks'].convert(raw))
        return tuple(c for c in t if re.match(r'[\u3040-\u309f\w]', c) and not c.isspace())
    return tuple(c for c in _hira(raw) if re.match(r'[\u3040-\u309f\u4e00-\u9fff\w]', c))

def phon(text, lang=None):
    """轉成「讀音的音節序列」再比：中文每個字一個拼音、日文每個假名一個、英文每個單字一個。
    用音節比可以避免同音不同字、漢字假名寫法不同，也不會因為字母重複造成「隨便兩句都像」"""
    raw = nfkc(text).lower()
    t = to_simp(raw)
    try:
        if lang == 'ja' or re.search(r'[\u3040-\u30ff]', t):
            return _ja_phon(raw)
        if re.search(r'[\u4e00-\u9fff]', t):
            from pypinyin import lazy_pinyin
            out = []
            for tok in re.findall(r'[\u4e00-\u9fff]+|[a-z0-9]+', t):
                out += lazy_pinyin(tok) if re.match(r'[\u4e00-\u9fff]', tok) else [tok]
            return tuple(out)
    except Exception:
        pass
    return tuple(re.findall(r"[a-z0-9']+", t)) or tuple(c for c in key(t))

def _sim(a, b):
    return Indel.normalized_similarity(a, b)

def _partial(short, long_):
    """短的那段，在長的裡面找最像的一段"""
    n = len(short)
    if n >= len(long_):
        return _sim(short, long_)
    return max(_sim(short, long_[i:i + n]) for i in range(0, len(long_) - n + 1))

def score(segs, lyric, clip_start=None, window=40, lang=None):
    """segs 跟歌詞比：
    吻合度 = 辨識出的每段文字，在歌詞裡找最像的一句（用讀音比）的平均相似度（0~1）
    時間差 = 如果知道這段音訊是從歌曲第幾秒開始（clip_start），算歌詞時間要再加多少秒才對得上"""
    if not segs or not lyric or not lyric.lines:
        return 0.0, None
    lines = lyric.lines
    keys = [phon(l.text, lang) for l in lines]
    sims, shifts = [], []
    for st, en, tx in segs:
        k = phon(tx, lang)
        if len(k) < 3:
            continue
        best, bi = 0, -1
        for i, lk in enumerate(keys):
            if not lk: continue
            two = lk + (keys[i + 1] if i + 1 < len(keys) else ())
            s = max(_sim(k, lk), _sim(k, two), _partial(k, two) * 0.95 if len(k) >= 0.6 * len(lk) else 0)
            if clip_start is not None and lines[i].t >= 0 and abs((clip_start + st) - lines[i].t) > window:
                s *= 0.5
            if s > best: best, bi = s, i
        sims.append(best)
        if clip_start is not None and best >= 0.6 and lines[bi].t >= 0:
            shifts.append((clip_start + st) - lines[bi].t)
    if not sims:
        return 0.0, None
    sims.sort()
    sim = float(np.mean(sims[len(sims) // 4:]))   # 去掉最差的 1/4（間奏、和聲）
    shift = float(np.median(shifts)) if len(shifts) >= 2 else None
    return sim, shift
