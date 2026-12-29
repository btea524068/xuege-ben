"""歌詞格式：LRC、增強型 LRC、網易雲逐字(yrc)、酷狗 KRC，統一轉成 Lyric 物件。"""
import re, base64, zlib, json
from dataclasses import dataclass, field

@dataclass
class Line:
    t: float                 # 開始秒數
    text: str
    end: float = None        # 結束秒數
    words: list = field(default_factory=list)   # [(開始秒, 長度秒, 字)]
    trans: str = ''          # 翻譯
    roman: str = ''          # 拼音

@dataclass
class Lyric:
    lines: list
    kind: str                # word / line / plain
    source: str = ''
    meta: dict = field(default_factory=dict)
    def text(self):
        return '\n'.join(l.text for l in self.lines)

CREDIT = re.compile(r'^\s*(作?词|作?詞|作?曲|编曲|編曲|制作人|製作人|监制|監製|和声|和聲|合声|合聲|吉他|贝斯|貝斯|鼓|键盘|鍵盤|弦乐|弦樂|混音|母带|母帶|录音|錄音|出品|发行|發行|OP|SP|ISRC|策划|策劃|统筹|統籌|制作|製作|演唱|原唱|翻唱|Lyrics?|Composer|Arranger|Producer|Written|Mix|Master)\s*(by)?\s*[:：]', re.I)
TIME = re.compile(r'\[(\d+):(\d+)(?:[.:](\d+))?\]')

def _sec(m, s, f):
    f = f or '0'
    return int(m) * 60 + int(s) + int(f) / (10 ** len(f))

ROLE = re.compile(r'(词|詞|曲|编|編|制作|製作|监制|監製|和声|和聲|合声|合聲|录音|錄音|混音|母带|母帶|吉他|贝斯|貝斯|鼓|键盘|鍵盤|弦乐|弦樂|演奏|配唱|出品|发行|發行|统筹|統籌|策划|策劃|企划|企劃|op|sp|isrc|lyrics|composer|arrang|produc|written|mix|master|vocal|guitar|bass|drum|piano|string|record)', re.I)

def is_credit(text, t=None):
    """製作名單（作詞：某某、合聲編寫：某某、OP：某某…）不是歌詞"""
    if CREDIT.match(text):
        return True
    m = re.match(r'^\s*([^：:]{1,14})\s*[：:]\s*\S', text)
    if m and ROLE.search(m.group(1)) and (t is None or t < 60):
        return True
    return bool(re.match(r'^.{1,40}\s-\s.{1,40}$', text) and t is not None and t < 20)

def parse_lrc(s, source=''):
    lines = []
    for raw in (s or '').splitlines():
        ts = TIME.findall(raw)
        body = TIME.sub('', raw).strip()
        if not ts:
            continue
        words = []
        if '<' in body:   # 增強型 LRC：<mm:ss.xx>字
            parts = re.split(r'<(\d+):(\d+)[.:](\d+)>', body)
            txt = parts[0]; seq = []
            for i in range(1, len(parts), 4):
                st = _sec(parts[i], parts[i + 1], parts[i + 2]); w = parts[i + 3] if i + 3 < len(parts) else ''
                seq.append((st, w)); txt += w
            for j, (st, w) in enumerate(seq):
                nxt = seq[j + 1][0] if j + 1 < len(seq) else st + 0.5
                if w: words.append((st, max(nxt - st, 0.05), w))
            body = re.sub(r'\s+', ' ', txt).strip()
        for m, sec, f in ts:
            lines.append(Line(_sec(m, sec, f), body, words=list(words)))
    lines.sort(key=lambda l: l.t)
    lines = [l for l in lines if l.text and not is_credit(l.text, l.t)]
    _fill_end(lines)
    kind = 'word' if any(l.words for l in lines) else ('line' if lines else 'plain')
    return Lyric(lines, kind, source)

def _fill_end(lines):
    for i, l in enumerate(lines):
        if l.end is None:
            l.end = lines[i + 1].t if i + 1 < len(lines) else l.t + 5

def merge_trans(lyr, trans_lrc):
    tr = parse_lrc(trans_lrc)
    m = {round(l.t, 1): l.text for l in tr.lines}
    for l in lyr.lines:
        l.trans = m.get(round(l.t, 1), '')
    return lyr

def parse_yrc(s, source='網易雲'):
    """網易雲逐字：[開始ms,長度ms](字開始ms,字長度ms,0)字..."""
    lines = []
    for raw in (s or '').splitlines():
        if raw.startswith('{'):
            continue
        m = re.match(r'^\[(\d+),(\d+)\](.*)$', raw)
        if not m:
            continue
        st, du, body = int(m.group(1)) / 1000, int(m.group(2)) / 1000, m.group(3)
        words = [(int(a) / 1000, int(b) / 1000, w) for a, b, _, w in re.findall(r'\((\d+),(\d+),(\d+)\)([^(]*)', body)]
        text = ''.join(w for _, _, w in words).strip()
        if text and not is_credit(text, st):
            lines.append(Line(st, text, st + du, words))
    _fill_end(lines)
    return Lyric(lines, 'word' if lines else 'plain', source)

KRC_KEY = bytes([64, 71, 97, 119, 94, 50, 116, 71, 81, 54, 49, 45, 206, 210, 110, 105])

def decode_krc(b64):
    raw = base64.b64decode(b64)
    if raw[:4] != b'krc1':
        raise ValueError('不是 KRC')
    body = bytes(c ^ KRC_KEY[i % 16] for i, c in enumerate(raw[4:]))
    return zlib.decompress(body).decode('utf-8', 'ignore')

def parse_krc(text, source='酷狗'):
    """KRC：[行開始ms,行長度ms]<字偏移ms,字長度ms,0>字"""
    lines, trans = [], []
    lang = re.search(r'\[language:([^\]]+)\]', text)
    if lang:
        try:
            j = json.loads(base64.b64decode(lang.group(1)).decode('utf-8'))
            for c in j.get('content', []):
                if c.get('type') == 1:
                    trans = [''.join(x) for x in c.get('lyricContent', [])]
        except Exception:
            pass
    for raw in text.splitlines():
        m = re.match(r'^\[(\d+),(\d+)\](.*)$', raw)
        if not m:
            continue
        st, du, body = int(m.group(1)) / 1000, int(m.group(2)) / 1000, m.group(3)
        words = [(st + int(a) / 1000, int(b) / 1000, w) for a, b, _, w in re.findall(r'<(\d+),(\d+),(\d+)>([^<]*)', body)]
        txt = ''.join(w for _, _, w in words).strip()
        lines.append(Line(st, txt, st + du, words))
    for i, l in enumerate(lines):
        if i < len(trans):
            l.trans = trans[i]
    lines = [l for l in lines if l.text and not is_credit(l.text, l.t)]
    _fill_end(lines)
    return Lyric(lines, 'word' if lines else 'plain', source)

def plain_to_lyric(s, source=''):
    ls = [x.strip() for x in (s or '').splitlines() if x.strip() and not is_credit(x.strip())]
    return Lyric([Line(-1, x) for x in ls], 'plain', source)
