"""文字整理：繁簡轉換、歌名清理、比對用正規化。"""
import re, unicodedata
from opencc import OpenCC

_t2s = OpenCC('t2s'); _s2t = OpenCC('s2twp')

def to_simp(s): return _t2s.convert(s or '')
def to_trad(s): return _s2t.convert(s or '')

# 會讓歌詞不一樣的版本字眼（有就扣分，除非播放中的歌名本身也有）
VERSION_WORDS = ['live', 'remix', 'dj', 'cover', 'acoustic', 'piano', 'instrumental', 'karaoke', 'inst', 'off vocal',
                 '伴奏', '純音樂', '纯音乐', '鋼琴', '钢琴', '翻唱', '女聲', '女声', '男聲', '男声', '現場', '现场', '演唱會', '演唱会',
                 '抖音', '0.8x', '1.2x', '加速', '降調', '降调', '慢速', '片段', '童聲', '童声', '原唱', '吉他版', '弹唱', '彈唱', 'demo']
# 只是附註、不影響歌詞的字眼（歌名清理時拿掉）
NOISE_PAT = [
    r'[【\[(（][^】\])）]*(歌詞|歌词|lyrics|音質|音质|\bmv\b|字幕|版|hd|4k|official|audio)[^】\])）]*[】\])）]', r'#\S+',
    r'\b(official|music|lyric|lyrics)\s*(video|mv|audio)?\b', r'\bmv\b', r'\bhd\b', r'\b4k\b', r'\bvisualizer\b',
    r'(官方|完整|高畫質|高画质|動態|动态)?\s*(版\s*)?(mv|歌詞|歌词|字幕|音檔|音档)', r'\b(album|radio|single)\s*(version|edit)\b',
    r'\bremaster(ed)?\b', r'\bedit\b', r'\bfeat\.?.*$', r'\bft\.?.*$',
]

def nfkc(s):
    return unicodedata.normalize('NFKC', s or '')

def split_suffix(title):
    """KKBOX、YouTube 常見「歌名 - 附註」「歌名 (附註)」：回傳 (主歌名, [附註])"""
    t = nfkc(title).strip()
    notes = []
    for pat in [r'[\(（\[【《〈「]([^\)）\]】》〉」]*)[\)）\]】》〉」]']:
        notes += re.findall(pat, t)
        t = re.sub(pat, ' ', t)
    if ' - ' in t:
        a, *rest = t.split(' - ')
        t = a; notes += rest
    return re.sub(r'\s+', ' ', t).strip(), [n.strip() for n in notes if n.strip()]

VA = {'variousartists', 'va', '群星', '羣星', '合輯', '合辑', '多位歌手', '原聲帶', '原声带', 'soundtrack', 'ost'}

def is_va(a):
    return key(a) in VA or key(a).startswith('variousartist')

def clean_artist(a):
    a = nfkc(a)
    if is_va(a):
        return []
    # 「BTS防彈少年團」這種中英黏在一起的，拆成英文、中文兩個名字
    a = re.sub(r'(?<=[A-Za-z0-9.])(?=[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af])|(?<=[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af])(?=[A-Za-z])', ' / ', a)
    # 「張三 (Zhang San)」→ 取括號外；多位歌手只取第一位比對
    a = re.sub(r'(?<=[A-Za-z.])\s+(?=[\u4e00-\u9fff\u3040-\u30ff])|(?<=[\u4e00-\u9fff\u3040-\u30ff])\s+(?=[A-Za-z])', ' / ', a)
    main = re.sub(r'[\(（][^\)）]*[\)）]', '', a).strip()
    eng = re.findall(r'[\(（]([^\)）]*)[\)）]', a)
    parts = re.split(r'\s*(?:,|、|&|＆|/|／|\s[xX]\s|\bfeat\.?(?=\s)|\bft\.?(?=\s)|與|与)\s*', main)
    return [p for p in parts if p] + [e for e in eng if e]

def version_flags(text):
    t = nfkc(text).lower()
    return {w for w in VERSION_WORDS if w in t}

def key(s):
    """比對用：轉簡體、小寫、去掉標點空白"""
    s = to_simp(nfkc(s)).lower()
    return re.sub(r'[\W_]+', '', s)

def parse_media_title(title, artist):
    """把播放軟體給的標題（例如 YouTube 影片標題）拆成歌名、歌手的猜測（可能多組）"""
    t = nfkc(title)
    # 「」『』裡可能是歌名（日文標題常見：歌手「歌名」），也可能是一句歌詞（中文標題常見：歌名『一句歌詞』）：兩種都試
    quoted = re.findall(r'[「『]([^」』]{1,40})[」』]', t)
    t = re.sub(r'[「『][^」』]*[」』]', ' ', t)
    for pat in NOISE_PAT:
        t = re.sub(pat, ' ', t, flags=re.I)
    t = re.sub(r'\s+', ' ', t).strip()
    guesses = []
    rest = t
    for q in quoted:
        q2 = re.sub('|'.join(NOISE_PAT), ' ', q, flags=re.I).strip()
        if q2 and rest and len(rest) <= 24 and not re.search(r'[-–—｜|]', rest):
            guesses.append((q2, rest))
    m = re.match(r'^\s*(.+?)\s*[-–—｜|]\s*(.+?)\s*$', t)
    core, notes = split_suffix(t)
    if m:
        a, b = m.group(1), m.group(2)
        a2, _ = split_suffix(a); b2, _ = split_suffix(b)
        guesses += [(b2, a2), (a2, b2)]
    for n in notes:  # 【歌名】放在括號裡的情況
        guesses.append((n, core))
    guesses.append((core, artist or ''))
    for q in quoted:
        guesses.append((q, artist or ''))
    out, seen = [], set()
    for g in guesses:
        if g[0] and (key(g[0]), key(g[1])) not in seen:
            seen.add((key(g[0]), key(g[1]))); out.append(g)
    return out
