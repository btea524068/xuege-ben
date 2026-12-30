"""歌詞拼音：日文羅馬拼音（SudachiPy 讀音→平文式）、粵語粵拼（ToJyutping）。台語目前沒有可靠的自動台羅拼音工具，先不提供。"""
import re

_K = {}
def _sudachi():
    if 'tok' not in _K:
        from sudachipy import dictionary
        _K['tok'] = dictionary.Dictionary(dict='small').create()
    return _K['tok']

_BASE = dict(zip(
    'アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲンガギグゲゴザジズゼゾダヂヅデドバビブベボパピプペポヴァィゥェォ',
    'a i u e o ka ki ku ke ko sa shi su se so ta chi tsu te to na ni nu ne no ha hi fu he ho ma mi mu me mo ya yu yo ra ri ru re ro wa o n ga gi gu ge go za ji zu ze zo da ji zu de do ba bi bu be bo pa pi pu pe po vu a i u e o'.split()))
_YOON = {'キャ':'kya','キュ':'kyu','キョ':'kyo','シャ':'sha','シュ':'shu','ショ':'sho','チャ':'cha','チュ':'chu','チョ':'cho','ニャ':'nya','ニュ':'nyu','ニョ':'nyo',
         'ヒャ':'hya','ヒュ':'hyu','ヒョ':'hyo','ミャ':'mya','ミュ':'myu','ミョ':'myo','リャ':'rya','リュ':'ryu','リョ':'ryo','ギャ':'gya','ギュ':'gyu','ギョ':'gyo',
         'ジャ':'ja','ジュ':'ju','ジョ':'jo','ビャ':'bya','ビュ':'byu','ビョ':'byo','ピャ':'pya','ピュ':'pyu','ピョ':'pyo','ティ':'ti','ディ':'di','ファ':'fa','フィ':'fi',
         'フェ':'fe','フォ':'fo','ウィ':'wi','ウェ':'we','シェ':'she','ジェ':'je','チェ':'che','トゥ':'tu','ドゥ':'du'}

def kana_romaji(kata):
    out, i = [], 0
    while i < len(kata):
        two = kata[i:i + 2]
        if two in _YOON: out.append(_YOON[two]); i += 2; continue
        c = kata[i]
        if c == 'ッ':
            nx = kata[i + 1:i + 3]; r = _YOON.get(nx) or _BASE.get(kata[i + 1:i + 2], '')
            out.append(r[:1] if r and r[0] not in 'aiueon' else ''); i += 1; continue
        if c == 'ー':
            if out and out[-1]: out[-1] += out[-1][-1]
            i += 1; continue
        out.append(_BASE.get(c, c)); i += 1
    return ''.join(out)

def _hira2kata(s):
    return ''.join(chr(ord(c) + 0x60) if '\u3041' <= c <= '\u3096' else c for c in s)

def ja(text):
    try:
        toks = _sudachi().tokenize(text)
    except Exception:
        return ''
    words = []; pend = False
    for m in toks:
        sf = m.surface()
        if not sf.strip() or m.part_of_speech()[0] == '補助記号':
            continue
        if re.fullmatch(r'[A-Za-z0-9\'\-]+', sf):
            words.append(sf); continue
        r = m.reading_form() or _hira2kata(sf)
        # 助詞「は」「へ」「を」照實際唸法
        if m.part_of_speech()[0] == '助詞' and sf in ('は', 'へ', 'を'):
            words.append({'は': 'wa', 'へ': 'e', 'を': 'o'}[sf]); continue
        if pend and r:
            r = 'ッ' + r; pend = False
        if r.endswith('ッ'):
            r = r[:-1]; pend = True
        words.append(kana_romaji(r))
    return ' '.join(w for w in words if w)

def yue(text):
    try:
        import ToJyutping
        return ToJyutping.get_jyutping_text(text)
    except Exception:
        return ''

def add_roman(lyric, lang):
    """依語言幫每一句加拼音（已經有的不動）"""
    fn = {'日文': ja, '粵語': yue}.get(lang)
    if not fn or not lyric:
        return lyric
    for l in lyric.lines:
        if not l.roman and l.text.strip():
            l.roman = fn(l.text)
    return lyric
