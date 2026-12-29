"""找歌詞：同時查多個歌詞庫，依歌名、歌手、長度、版本、各家是否一致來打分，挑最可信的一份。"""
import time
from concurrent.futures import ThreadPoolExecutor
from rapidfuzz import fuzz
from .textnorm import key, split_suffix, clean_artist, version_flags
from .providers import lrclib, netease, qq, kugou

PROVIDERS = [netease, qq, kugou, lrclib]
KIND_BONUS = {'word': 1.0, 'line': 0.8, 'plain': 0.0}

def _title_sim(qs, ct):
    ck = key(split_suffix(ct)[0]) or key(ct)
    best = 0
    for q in qs:
        qk = key(q)
        if not qk or not ck: continue
        s = 1.0 if qk == ck else (0.92 if (qk in ck or ck in qk) and min(len(qk), len(ck)) >= 2 else fuzz.ratio(qk, ck) / 100)
        best = max(best, s)
    return best

def _artist_sim(qa, ca):
    cparts = [key(x) for x in clean_artist(ca)] or [key(ca)]
    best = 0
    for q in qa:
        qk = key(q)
        for c in cparts:
            if not qk or not c: continue
            s = 1.0 if qk == c else (0.9 if qk in c or c in qk else fuzz.ratio(qk, c) / 100)
            best = max(best, s)
    return best

def _dur_score(qd, cd):
    if not qd or not cd: return None
    d = abs(qd - cd)
    return 1.0 if d <= 2 else max(0.0, 1 - (d - 2) / 13)

def meta_score(c, titles, artists, duration, qflags):
    ts = _title_sim(titles, c.title)
    alias = c.extra.get('alias', '').strip()
    if alias: ts = max(ts, _title_sim(titles, alias))
    as_ = _artist_sim(artists, c.artist)
    ds = _dur_score(duration, c.duration)
    extra_flags = version_flags(c.title + ' ' + c.album + ' ' + alias) - qflags
    pen = 0.35 * len(extra_flags)
    if not artists:          # 不知道歌手（例如「Various Artists」）：只看歌名和長度
        s = ts if ds is None else 0.6 * ts + 0.4 * ds
    elif ds is None:
        s = 0.6 * ts + 0.4 * as_
    else:
        s = 0.45 * ts + 0.3 * as_ + 0.25 * ds
    if artists and as_ < 0.5:   # 同名不同歌手：很可能是別首歌或翻唱，大扣分
        s *= 0.55
    c.why = {'title': round(ts, 2), 'artist': round(as_, 2), 'dur': None if ds is None else round(abs(duration - c.duration), 1), 'flags': sorted(extra_flags)}
    return max(0.0, s - pen)

def _text_key(lyr):
    return key(''.join(l.text for l in lyr.lines))[:900]

def find(title, artist, duration=None, alt_titles=(), alt_artists=(), per_source=2, timeout=10):
    t0 = time.time()
    main, notes = split_suffix(title)
    titles = [main, title] + list(alt_titles)
    artists = clean_artist(artist) + list(alt_artists)
    qflags = version_flags(title)
    # 1. 各家搜尋
    cands = []
    with ThreadPoolExecutor(8) as ex:
        futs = []
        for p in PROVIDERS:
            a0 = clean_artist(artist)
            futs.append(ex.submit(p.search, main, a0[0] if a0 else '', duration))
            if len(a0) > 1:
                futs.append(ex.submit(p.search, main, a0[1], duration))
            for at in alt_titles[:1]:
                futs.append(ex.submit(p.search, at, (list(alt_artists) or [artist])[0], duration))
        for f in futs:
            try: cands += f.result(timeout=timeout)
            except Exception: pass
    uniq = {}
    for c in cands:
        uniq.setdefault((c.source, c.id), c)
    cands = list(uniq.values())
    for c in cands:
        c.score = meta_score(c, titles, artists, duration, qflags)
    # 2. 每家取分數最高的幾首去抓歌詞
    picks = []
    for p in PROVIDERS:
        mine = sorted([c for c in cands if c.source == p.NAME and c.score >= 0.55], key=lambda c: -c.score)[:per_source]
        picks += [(p, c) for c in mine]
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(lambda pc: (pc[1], _safe_fetch(pc[0], pc[1])), picks))
    got = [c for c, l in res if l is not None and l.lines]
    for c, l in res:
        c.lyric = l
    # 3. 各家歌詞是否一致
    keys = {id(c): _text_key(c.lyric) for c in got}
    for c in got:
        agree = 0; best_sim = 0
        for o in got:
            if o is c or o.source == c.source: continue
            sim = fuzz.ratio(keys[id(c)], keys[id(o)]) / 100
            best_sim = max(best_sim, sim)
            if sim >= 0.75: agree += 1
        c.why['agree'] = agree; c.why['agree_sim'] = round(best_sim, 2)
        nsrc = len({o.source for o in got}) - 1
        agree_n = min(agree, 2) / 2 if nsrc > 0 else 0.5
        # 歌詞最後一句時間不能超過歌曲長度太多（版本不同的跡象）
        tail_ok = 1.0
        if duration and c.lyric.kind != 'plain' and c.lyric.lines[-1].t > duration + 8:
            tail_ok = 0.6
        c.final = (0.55 * c.score + 0.35 * agree_n + 0.10 * KIND_BONUS[c.lyric.kind]) * tail_ok
    got.sort(key=lambda c: -c.final)
    best = got[0] if got else None
    # 主歌名找不到時，改用附註裡的名字再找一次（例如「A - B」其實 B 才是歌名）
    if (not best or best.final < 0.6) and _retry_notes(notes) and not alt_titles:
        r2 = find(_retry_notes(notes)[0], artist, duration, alt_titles=(main,), per_source=per_source, timeout=timeout)
        if r2['best'] and (not best or r2['best'].final > best.final):
            r2['sec'] = round(time.time() - t0, 2); r2['retried'] = True
            return r2
    return {'best': best, 'cands': got, 'all': cands, 'sec': round(time.time() - t0, 2),
            'conf': round(best.final * 100) if best else 0}

SKIP_NOTE = ('主題曲', '主题曲', '片尾曲', '片頭曲', '片头曲', '插曲', '電影', '电影', '戲劇', '戏剧', 'feat', 'ft.', 'edit', 'version', 'remaster', 'from')
def _retry_notes(notes):
    return [n for n in notes if len(n) >= 2 and not any(w in n.lower() for w in SKIP_NOTE) and not version_flags(n)]

def _safe_fetch(p, c):
    try: return p.fetch(c)
    except Exception: return None
