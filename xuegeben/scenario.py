"""真實情境測試（在測試機上跑 EXE 本身）：
用 Apple 官方 30 秒試聽（真人唱歌）在 Chrome 播，標題照 YouTube 常見寫法，照實際用法操作：
認歌、換歌、聲紋認錯、不是歌的影片、影片前奏比較長、歌詞填色與換行、間奏、桌面歌詞（透明、截字）、
重聽、A-B 選句、快速鍵改鍵、歌曲庫刪除。每一項都記下時間、數值與判斷，存成 scenario.json。
測試機沒有音效卡，所以「電腦錄到的聲音」改由程式直接讀同一段試聽音檔，位置跟著 Chrome 的播放秒數走；
聲紋辨識改成照試聽片段在原曲的位置回答（真的 Shazam 在測試機房會被限速，另外單獨測）。"""
import os, json, time, threading, subprocess, tempfile
import numpy as np
from rapidfuzz import fuzz
from .textnorm import key, to_simp

RATE = 16000

PAGE = r'''<!DOCTYPE html><html><head><meta charset="utf-8"><title>假的 YouTube</title></head><body style="margin:0;background:#202020;color:#fff;font:14px sans-serif">
<audio id=a autoplay></audio><div id=info></div><script>
const T = __TRACKS__; let i = 0;
function load(k){ i=k; const t=T[i]; a.src=t.file; a.currentTime=0; a.play().catch(e=>info.textContent='err '+e);
  navigator.mediaSession.metadata = new MediaMetadata({title:t.title, artist:t.artist, album:''}); info.textContent=i+' '+t.title; }
for (const [k,f] of [['play',()=>a.play()],['pause',()=>a.pause()],['seekto',d=>{const t=T[i]; a.currentTime=Math.max(0,Math.min(29.5,d.seekTime-t.base-t.delta));}],
  ['nexttrack',()=>load((i+1)%T.length)],['previoustrack',()=>load((i-1+T.length)%T.length)]]) { try{ navigator.mediaSession.setActionHandler(k,f) }catch(e){} }
a.addEventListener('ended',()=>{ a.currentTime=0; a.play(); });
setInterval(()=>{ const t=T[i]; try{ navigator.mediaSession.setPositionState({duration:t.dur+t.delta, position:Math.min(t.dur+t.delta-0.1, t.base+t.delta+a.currentTime), playbackRate:1}); }catch(e){} }, 300);
window.goto = k => load(k);
load(0);
</script></body></html>'''

class FakeCapture:
    """代替「電腦錄到的聲音」：讀正在播的那段試聽，位置跟著播放程式的秒數"""
    def __init__(self, eng, tracks, pcms):
        self.eng, self.tracks, self.pcms = eng, tracks, pcms
        self.err = ''; self.device = '測試用：直接讀試聽音檔'; self.mute_until = 0; self.spec = ''
        self.buf = [1]
    def start(self): pass
    def stop(self): pass
    def set_source(self, spec): pass
    def _cur(self):
        n = self.eng.np
        if not n: return None, None
        tr = next((k for k, t in enumerate(self.tracks) if t['title'] == n.title), None)
        if tr is None: return None, None
        pos = n.position + ((time.time() - n.read_at) if n.playing else 0)
        return tr, pos - self.tracks[tr]['base'] - self.tracks[tr]['delta']
    def last(self, sec):
        tr, ct = self._cur()
        if tr is None or ct is None: return np.zeros(0, np.int16), time.time()
        p = self.pcms[tr]; e = int(max(0, min(len(p), ct * RATE))); s = int(max(0, e - sec * RATE))
        return p[s:e], time.time()
    def between(self, t0, t1):
        a, end = self.last(40)
        st = end - len(a) / RATE
        return a[int(max(0, (t0 - st) * RATE)):int(max(0, (t1 - st) * RATE))]
    def level(self, sec=1.0):
        a, _ = self.last(sec)
        return float(np.sqrt(np.mean((a.astype(np.float32) / 32767) ** 2))) if len(a) else 0.0

def run(api, out_dir, scen_dir):
    from . import engine as E, media
    R = {'started': time.strftime('%Y-%m-%d %H:%M:%S'), 'checks': []}
    log = []
    logf = open(os.path.join(out_dir, 'scenario_log.txt'), 'w', encoding='utf-8')
    def note(msg):
        line = f"{time.strftime('%H:%M:%S')} {msg}"
        log.append(line); print(msg, flush=True)
        try: logf.write(line + '\n'); logf.flush()      # 一行一行寫，卡住時也看得到停在哪一步
        except Exception: pass
    def check(name, ok, **detail):
        n = eng.np
        detail['media_seen'] = (n.title[:30], n.playing, round(n.position, 1)) if n else None
        R['checks'].append({'name': name, 'ok': bool(ok), **detail}); note(('通過 ' if ok else '沒過 ') + name + ' ' + json.dumps(detail, ensure_ascii=False, default=str)[:300])
        json.dump(R, open(os.path.join(out_dir, 'scenario.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)
    def shot(name, mask=True):
        try:
            # 專案是公開的：截圖裡不能有歌詞。先加一層一直有效的模糊（畫面重畫也不會掉），再把字換成方塊
            MASK_CSS = "#lyw,.lyw,.lines,.ly,.tr2,.np-title,.coach h3,.tls,.cand,.ed,.editor,#editor,textarea{filter:blur(9px)!important}"
            api._win.evaluate_js("(()=>{let s=document.getElementById('xgbmask'); if(!s){s=document.createElement('style'); s.id='xgbmask'; document.head.appendChild(s);} s.textContent=%s;})()" % json.dumps(MASK_CSS))
            if api._overlay:
                api._overlay.evaluate_js("(()=>{let s=document.getElementById('xgbmask'); if(!s){s=document.createElement('style'); s.id='xgbmask'; document.head.appendChild(s);} s.textContent='#a,#b,.w{filter:blur(9px)!important}';})()")
            if mask:   # 專案是公開的：截圖前把歌詞的每個字換成方塊（保留填色狀態），不留下歌詞內容
                js = "document.querySelectorAll('.w').forEach(e=>{e.dataset.o=e.dataset.o||e.textContent; e.textContent='■'.repeat([...e.dataset.o].length)});document.querySelectorAll('.tr2,.np-title,.lines .o,.lines .rm,.lines .zh,.coach h3,.tls,.trow .nm,.cand > div:nth-child(2)').forEach(e=>e.style.filter='blur(8px)')"
                api._win.evaluate_js(js)
                if api._overlay:
                    api._overlay.evaluate_js("document.querySelectorAll('.w').forEach(e=>{e.textContent='■'.repeat([...e.textContent].length)});document.getElementById('b').style.filter='blur(8px)'")
                time.sleep(0.3)
            from PIL import ImageGrab
            ImageGrab.grab().save(os.path.join(out_dir, f'scen_{name}.png'))
        except Exception as e:
            note('截圖失敗 ' + str(e))
    tracks = json.load(open(os.path.join(scen_dir, 'tracks.json'), encoding='utf-8'))
    pcms = [np.load(os.path.join(scen_dir, t['npy'])) for t in tracks]
    eng = api._eng
    eng.cap = FakeCapture(eng, tracks, pcms)
    E.SHAZAM_EVERY = 8
    def stub(pcm):
        n = eng.np; tr = next((t for t in tracks if n and t['title'] == n.title), None)
        if tr is None or tr.get('silent_sz'): return {'title': None}
        pos = n.position + ((time.time() - n.read_at) if n.playing else 0) - tr['delta']
        off = pos - len(pcm) / RATE
        if tr.get('sz_override'): return {**tr['sz_override'], 'offset': 30.0}
        if tr['role'] == 'hidden_song': return {'title': tracks[0]['expect_title'], 'artist': tracks[0]['expect_artist'], 'offset': off}
        return {'title': tr['expect_title'], 'artist': tr['expect_artist'], 'offset': off}
    eng.recognizer = stub
    open(os.path.join(scen_dir, 'page.html'), 'w', encoding='utf-8').write(PAGE.replace('__TRACKS__', json.dumps(tracks, ensure_ascii=False)))
    exe = next((p for p in [r'C:\Program Files\Google\Chrome\Application\chrome.exe', r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'] if os.path.exists(p)), None)
    prof = tempfile.mkdtemp()
    try:
        import ctypes; SW, SH = ctypes.windll.user32.GetSystemMetrics(0), ctypes.windll.user32.GetSystemMetrics(1)
    except Exception:
        SW, SH = 1024, 768
    R['screen'] = [SW, SH]
    ch = subprocess.Popen([exe, '--autoplay-policy=no-user-gesture-required', f'--user-data-dir={prof}', '--no-first-run', '--new-window', f'--window-position={SW - 470},{SH - 330}', '--window-size=460,280',
                           'file:///' + os.path.join(scen_dir, 'page.html').replace('\\', '/')])
    def same(a, b):
        a, b = key(to_simp(a or '')), key(to_simp(b or ''))
        return bool(a and b) and (fuzz.ratio(a, b) >= 80 or (len(a) >= 2 and a in b) or (len(b) >= 2 and b in a))
    def wait_song(tr, limit=45):
        t0 = time.time(); last = None
        while time.time() - t0 < limit:
            s = eng.song
            if s and s.state == 'ready' and same(s.title, tr['expect_title']):
                return round(time.time() - t0, 1), s
            last = (s.title, s.state) if s else None
            time.sleep(0.5)
        return None, last
    def ui(js):
        try: return api._win.evaluate_js(js)
        except Exception as e: return 'error: ' + str(e)
    def go_track(k):
        # 用「下一首」按鈕（跟使用者一樣）一路切到第 k 首
        cur = next((j for j, t in enumerate(tracks) if eng.np and t['title'] == eng.np.title), 0)
        for _ in range((k - cur) % len(tracks)):
            eng.control('next'); time.sleep(1.2)
    try:
        try: api._win.move(0, 0); api._win.resize(min(1400, SW - 480) if SW >= 1400 else SW - 20, min(900, SH - 60))
        except Exception: pass
        api._win.evaluate_js("go('now')")
        # ---------- 0. 先確認讀得到播放程式（Chrome）的歌名和秒數 ----------
        t0 = time.time(); seen = None
        while time.time() - t0 < 30:
            n = eng.np
            if n and n.title == tracks[0]['title'] and n.playing: seen = n; break
            time.sleep(0.5)
        p1 = seen.position if seen else None; time.sleep(3); p2 = eng.np.position + (time.time() - eng.np.read_at) if eng.np else None
        try:
            raw = [(x.app, x.title, x.playing, round(x.position, 1)) for x in media.read()]
        except Exception as e:
            raw = 'error ' + repr(e)
        check('讀得到 Chrome 正在播的影片標題、播放中、秒數會往前走', seen is not None and p2 is not None and 2 < p2 - p1 < 4.5,
              seconds=round(time.time() - t0, 1), pos=[p1, p2], media_read_now=raw, chrome_alive=ch.poll() is None,
              engine_status={k: v for k, v in eng.status.items() if k in ('error', 'app', 'apps', 'level', 'device', 'state')},
              engine_thread=[t.name for t in threading.enumerate()], scen_files=sorted(os.listdir(scen_dir))[:12], expect=tracks[0]['title'])
        shot('start', mask=False)
        if not seen:
            raise RuntimeError('讀不到 Chrome 的播放資訊，後面的測試沒有意義')
        # ---------- 1. 每一首都要認對、標題要乾淨、歌詞要找到 ----------
        time.sleep(1)
        LYS = {}
        for k, tr in enumerate(tracks):
            if k > 0: go_track(k)
            t0 = time.time()
            if tr['role'] == 'nonsong':
                time.sleep(25); s = eng.song
                in_lib = any(same(r['title'], tr['title'][:10]) for r in eng.lib.songs())
                check(f'不是歌的影片不會被當成歌：{tr["title"][:12]}…', s and s.state in ('notfound', 'searching') and not in_lib,
                      state=s and s.state, shown_title=s and s.title[:20], saved_in_library=in_lib)
                shot('nonsong'); continue
            sec, s = wait_song(tr)
            if tr['role'] == 'hidden_song':
                check('標題不是歌名、但其實在放歌：聽兩次聲紋後換成那首歌', sec is not None, seconds=sec, final=str(s)[:60]); continue
            ok = sec is not None
            shown = None; t_ui = time.time()
            while time.time() - t_ui < 8:    # 歌詞要真的出現在畫面上
                shown = ui("JSON.stringify({title:S.song&&S.song.title, artist:S.song&&S.song.artist, n:LY?LY.lines.length:0, rows:document.querySelectorAll('#lyw .ly').length})")
                try:
                    if json.loads(shown)['rows'] > 0: break
                except Exception: pass
                time.sleep(0.5)
            try: ui_rows = json.loads(shown)['rows']
            except Exception: ui_rows = 0
            if ok:
                try:
                    LYS[k] = {'kind': s.lyric.kind, 'lines': api.lyric()['lines']}
                except Exception as e:
                    LYS[k] = {'err': repr(e)}
            ok = ok and ui_rows > 0
            check(f'第 {k + 1} 首（{tr["cat"]}，標題「{tr["title"][:18]}」）認對歌並找到歌詞', ok, seconds=sec, expect=tr['expect_title'],
                  got=(s.title if ok else s), conf=(s.conf if sec is not None else None), lyric_kind=(s.lyric.kind if sec is not None else None), ui=shown, ui_wait=round(time.time() - t_ui, 1), lyric_api=('ok' if 'lines' in LYS.get(k, {}) else LYS.get(k)))
            if ok:
                clean = not any(c in (s.title + s.artist) for c in '【】『』「」#')
                check(f'第 {k + 1} 首顯示的歌名是正式歌名，不是影片標題', clean, shown_title=s.title, shown_artist=s.artist)
            if tr.get('sz_override'):
                time.sleep(20); s2 = eng.song
                check(f'第 {k + 1} 首：聲紋說是「{tr["sz_override"]["title"]}」時，不會被換掉', s2 is not None and s2 is s and same(s2.title, tr['expect_title']),
                      title_after_20s=s2 and s2.title, conflict_note=eng.status.get('shazam_conflict'))
            if tr['delta']:
                t1 = time.time()
                # 影片秒數比原曲多 delta 秒 → 歌詞要往回補 delta 秒（vid_off = -delta）
                while time.time() - t1 < 40 and abs((eng.song.vid_off if eng.song else 0) + tr['delta']) > 0.5: time.sleep(1)
                check(f'第 {k + 1} 首：影片前奏比原曲長 {tr["delta"]} 秒，歌詞時間自動補上', bool(eng.song) and abs(eng.song.vid_off + tr['delta']) <= 0.5,
                      vid_off=eng.song and eng.song.vid_off, seconds=round(time.time() - t1, 1))
            # 換歌後 20 秒內不能被換回上一首（v0.2.0 的錯誤）
            if k > 0 and ok:
                time.sleep(12); s3 = eng.song
                check(f'第 {k + 1} 首：切過來 12 秒後還是這首（不會被聲紋換回上一首）', s3 is not None and same(s3.title, tr['expect_title']), now=s3 and s3.title)
            if k == 0 and ok:
                # 實際播放中連續看 10 秒：只有「正在唱」那一句有填色，而且正在唱的是對的那句
                bad = []; lagged = []; n_s = 0
                fps = ui("new Promise(r=>{let n=0;const t0=performance.now();(function f(){n++; if(performance.now()-t0<2000) requestAnimationFrame(f); else r(n/2);})()})")
                for _ in range(20):
                    r = ui("(()=>{const w=document.querySelector('#lyw'); if(!w) return null; const ls=[...w.querySelectorAll('.ly')]; const ci=ls.findIndex(e=>e.classList.contains('cur')); const other=ls.filter((e,k)=>k!==ci).reduce((n,e)=>n+e.querySelectorAll('.w.d,.w.p').length,0); const t=lyrT(); const c=curLine(LY.lines,t); return JSON.stringify({ci, exp:c.gap?-1:c.i, other, t:Math.round(t*100)/100, since:c.i>=0?Math.round((t-LY.lines[c.i].t)*100)/100:null});})()")
                    try:
                        d = json.loads(r); n_s += 1
                        # 換句的那一瞬間，畫面最多晚一個畫面更新（0.3 秒內，人眼看不出來）才算正常
                        if d['other'] or (d['ci'] != d['exp'] and d['ci'] != -1 and d['exp'] != -1 and not (d['since'] is not None and d['since'] < 0.3)): bad.append(d)
                        elif d['ci'] != d['exp']: lagged.append(d)
                    except Exception: bad.append(r)
                    time.sleep(0.5)
                check('實際播放中連續看 10 秒：只有正在唱的那句有填色，而且是對的那句（換句時最多晚 0.3 秒）', n_s >= 18 and not bad, samples=n_s, bad=bad[:5], lagged_at_switch=lagged[:5], fps=fps)
                eng.control('pause'); time.sleep(1.5); shot('first_song'); eng.control('play')
        # ---------- 2. 歌詞填色：用真的歌詞資料，在不同視窗寬度、不同時間點檢查 ----------
        good = [k for k in LYS if 'lines' in LYS[k] and LYS[k]['lines']]
        pick = sorted(good, key=lambda k: (LYS[k]['kind'] != 'word', -max(len(l['text']) for l in LYS[k]['lines'])))
        FK = pick[0] if pick else 0
        note(f'填色測試用第 {FK + 1} 首（{LYS.get(FK, {}).get("kind")}）')
        go_track(FK); sec, s = wait_song(tracks[FK])
        if s and getattr(s, 'lyric', None):
            ctl_pause = eng.control('pause'); time.sleep(1)
            L = api.lyric()['lines']
            longest = max(range(len(L)), key=lambda i: len(L[i]['text']))
            api._freeze = True
            res = []; LW = []
            for w in (640, 820, 1280, 1700):
                api._win.resize(w, 860); time.sleep(1.2)
                for frac in (0.15, 0.5, 0.85):
                    ln = L[longest]; t = ln['t'] + (ln['end'] - ln['t']) * frac
                    snap = eng.snapshot(); snap['t'] = t; snap['playing'] = False
                    ui(f"onState({json.dumps(snap, ensure_ascii=False, default=str)})"); time.sleep(0.6)
                    r = ui(f"""(()=>{{const el=document.querySelectorAll('#lyw .ly')[{longest}]; if(!el) return null; const sp=[...el.querySelectorAll('.w')];
                      const st=sp.map(x=>x.classList.contains('d')?2:x.classList.contains('p')?1:0); let mono=true; for(let k=1;k<st.length;k++) if(st[k]>st[k-1]) mono=false;
                      const exp=sp.filter(x=>+x.dataset.e<={t}).length; const lh=parseFloat(getComputedStyle(el).lineHeight)||60;
                      const others=[...document.querySelectorAll('#lyw .ly')].filter((e,k)=>k!=={longest}).reduce((n,e)=>n+e.querySelectorAll('.w.d,.w.p').length,0);
                      return JSON.stringify({{cur:el.classList.contains('cur'), done:st.filter(v=>v==2).length, expected:exp, mono, rows:Math.round(el.getBoundingClientRect().height/lh), others}}); }})()""")
                    d = json.loads(r) if r and r[0] == '{' else {'err': r}
                    d.update({'width': w, 'frac': frac}); res.append(d)
                lw = ui("JSON.stringify({ly:document.querySelector('#lyw').getBoundingClientRect().width, win:innerWidth, over:[...document.querySelectorAll('.bar button, .bar .offset, .bar .prog span, .top *')].filter(e=>{const r=e.getBoundingClientRect(); return r.width>0 && (r.right>innerWidth+1 || r.left<-1)}).map(e=>(e.textContent||e.className).trim().slice(0,12)), barH:document.querySelector('.bar').getBoundingClientRect().height, lyrBottom:Math.max(...[...document.querySelectorAll('.np > *')].filter(e=>e.offsetWidth>0).map(e=>e.getBoundingClientRect().bottom)), barTop:document.querySelector('.bar').getBoundingClientRect().top})")
                try: LW.append({'width': w, **json.loads(lw)})
                except Exception: LW.append({'width': w, 'err': lw})
                shot(f'fill_{w}')
            ok = all(x.get('cur') and x.get('mono') and abs(x.get('done', -9) - x.get('expected', 0)) <= 1 and x.get('others') == 0 for x in res)
            wrapped = any(x.get('rows', 1) >= 2 and x.get('cur') for x in res)
            check(f'歌詞一個字一個字填色：只亮唱到的字、其他句不會亮（第 {FK + 1} 首，最長一句 {len(L[longest]["text"])} 字，4 種寬度 × 3 個時間點）', ok,
                  line=longest, samples=res)
            check('視窗很窄時，左邊選單縮成圖示，歌詞區至少佔視窗寬度一半', all(x.get('ly', 0) >= 0.5 * x.get('win', 1) for x in LW if x['width'] <= 820), widths=LW)
            check('每種寬度下，播放列的按鈕都在視窗內、歌詞區不會被播放列蓋住', all(not x.get('over') and x.get('lyrBottom', 9e9) <= x.get('barTop', 0) + 2 for x in LW), widths=LW)
            check('窄視窗時最長那句真的換行了，換行後填色仍然對（你回報的「陪你去／皮影」問題）', wrapped and ok,
                  wrapped_at=[x['width'] for x in res if x.get('rows', 1) >= 2])
            # 間奏：這句唱完、下一句還很久
            gaps = [i for i in range(len(L) - 1) if L[i + 1]['t'] - L[i]['end'] > 4]
            if not gaps:
                gk = next((k for k in good if any(LYS[k]['lines'][i + 1]['t'] - LYS[k]['lines'][i]['end'] > 4 for i in range(len(LYS[k]['lines']) - 1))), None)
                if gk is not None:
                    note(f'間奏測試改用第 {gk + 1} 首')
                    api._freeze = False; eng.control('play'); go_track(gk); wait_song(tracks[gk]); eng.control('pause'); time.sleep(1); api._freeze = True
                    L = api.lyric()['lines']
                    gaps = [i for i in range(len(L) - 1) if L[i + 1]['t'] - L[i]['end'] > 4]
            if gaps:
                i = gaps[0]; t = L[i]['end'] + 1.0
                snap = eng.snapshot(); snap['t'] = t; snap['playing'] = False
                ui(f"onState({json.dumps(snap, ensure_ascii=False, default=str)})"); time.sleep(0.6)
                r = ui(f"JSON.stringify({{cur: document.querySelectorAll('#lyw .ly.cur').length, gap: getComputedStyle(document.getElementById('gapm')).display}})")
                d = json.loads(r)
                snap['t'] = L[i + 1]['t'] - 0.8
                ui(f"onState({json.dumps(snap, ensure_ascii=False, default=str)})"); time.sleep(0.6)
                d2 = json.loads(ui("JSON.stringify({cur: document.querySelectorAll('#lyw .ly.cur').length})"))
                check('唱完一句進間奏時，不會還顯示「這句還沒唱完」，會顯示間奏；快到下一句時也不會跳回上一句', d['cur'] == 0 and d['gap'] == 'block' and d2['cur'] == 0,
                      line=i, gap_sec=round(L[i + 1]['t'] - L[i]['end'], 1), ui=d, near_next=d2)
            else:
                check('間奏檢查：所有測試歌曲的歌詞都沒有超過 4 秒的空檔，沒辦法測', False, note='沒測到就算沒過')
            # 桌面歌詞：最長那句不能被截掉、背景要能真的透明
            api._win.resize(1280, 860)
            ui("setOv('ov_bg','none')"); time.sleep(1)
            check('設定頁按鈕真的會存設定（桌面歌詞背景選「透明」）', api.settings().get('ov_bg') == 'none', ov_bg=api.settings().get('ov_bg'))
            api.toggle_overlay(); time.sleep(4)
            snap = eng.snapshot(); ln = L[longest]; snap['t'] = ln['t'] + 0.3; snap['playing'] = False
            api._overlay.evaluate_js(f"onState({json.dumps(snap, ensure_ascii=False, default=str)})"); time.sleep(1.2)
            r = api._overlay.evaluate_js("JSON.stringify({sw:a.scrollWidth, cw:a.clientWidth, sh:a.scrollHeight, ch:a.clientHeight, wrap:a.classList.contains('wrap'), len:[...a.textContent].length, font:a.style.fontSize, bh:document.body.scrollHeight, wh:innerHeight})")
            d = json.loads(r)
            full = d['len'] == len([c for c in ln['text'] if c.strip()]) + ln['text'].count(' ')
            check('桌面歌詞：最長的一句完整顯示（自動縮小或換行，不會變成「…」）', d['sw'] <= d['cw'] + 1 and d['bh'] <= d['wh'] + 2 and full, ui=d, line_chars=len(ln['text']))
            # 透明：在桌面歌詞後面放一個純紫色的視窗，截圖看桌面歌詞空白處是不是透出紫色
            bgp = os.path.join(scen_dir, 'magenta.html'); open(bgp, 'w').write('<body style="margin:0;background:#ff00ff"></body>')
            note('步驟：開紫色背景視窗')
            mg = subprocess.Popen([exe, f'--user-data-dir={tempfile.mkdtemp()}', '--no-first-run', '--new-window', '--window-position=0,0', '--window-size=1920,1080', '--app=file:///' + bgp.replace('\\', '/')])
            time.sleep(4)
            note('步驟：移動桌面歌詞到 300,300')
            api._overlay.move(300, 300); note('步驟：桌面歌詞置頂'); api._overlay.on_top = True; time.sleep(1)
            api._overlay.evaluate_js("LY=null;a.textContent='';b.textContent=''"); time.sleep(0.5)
            def sample(tag):
                from PIL import ImageGrab
                im = ImageGrab.grab(); x0, y0 = 300, 300; W, H = api._overlay.width, api._overlay.height
                pts = [(x0 + 22, y0 + 22), (x0 + W - 24, y0 + 22), (x0 + 22, y0 + H - 24), (x0 + W - 24, y0 + H - 24)]
                im.crop((x0 - 20, y0 - 20, x0 + W + 20, y0 + H + 20)).save(os.path.join(out_dir, f'scen_overlay_{tag}.png'))
                return [im.getpixel(p)[:3] for p in pts]
            note('步驟：截圖量透明'); px_none = sample('transparent')
            ui("setOv('ov_bg','color')"); time.sleep(0.5); ui("setOv('ov_bg_color','#000000')"); time.sleep(0.5); ui("setOv('ov_opacity',0.5)"); time.sleep(2)
            api._overlay.evaluate_js("LY=null;a.textContent='';b.textContent=''"); time.sleep(0.3)
            note('步驟：截圖量 50%'); px_half = sample('half')
            ui("setOv('ov_opacity',1)"); time.sleep(2)
            note('步驟：截圖量 100%'); px_full = sample('solid')
            mg.kill()
            near = lambda p, q, tol: all(abs(a - b) <= tol for a, b in zip(p, q))
            check('桌面歌詞「透明」：字以外的地方完全透明（後面紫色視窗看得到）', all(near(p, (255, 0, 255), 30) for p in px_none), corners=px_none)
            check('桌面歌詞「黑色底、透明度 50%」：底色半透明', all(near(p, (128, 0, 128), 40) for p in px_half), corners=px_half)
            check('桌面歌詞「黑色底、透明度 100%」：底色不透明', all(near(p, (0, 0, 0), 30) for p in px_full), corners=px_full)
            api.toggle_overlay(); api._freeze = False
            eng.control('play'); time.sleep(1)
        # ---------- 3. 練習功能 ----------
        go_track(0); sec, s = wait_song(tracks[0])
        if s:
            L = s.lyric.lines; tr = tracks[0]
            inwin = [i for i, l in enumerate(L) if tr['base'] + 1 < l.t - s.off() < tr['base'] + 27]
            if len(inwin) >= 3:
                ia, ib = inwin[0], inwin[1]
                eng.seek_lyr(L[inwin[-1]].t); time.sleep(2)
                r = api.ab_set(ia, 'a'); r2 = api.ab_set(ib, 'b')
                a_t, b_t = eng.ab; jumped = False; seen = []
                for _ in range(60):
                    time.sleep(0.25); t = eng.lyr_t(); seen.append(round(t, 1))
                    if len(seen) > 8 and t < b_t - 1 and max(seen) >= b_t: jumped = True; break
                check('A-B 循環：直接選句子設 A、B（不用播到那裡），播到 B 會跳回 A', r['ok'] and r2['ok'] and jumped, a=a_t, b=b_t, positions=seen[-12:], msg=[r['msg'], r2['msg']])
                api.ab(); api.ab()
                eng.ab = None
            else:
                check('A-B 循環：這段試聽裡句子不夠', False, lines_in_window=len(inwin))
            # 重聽：要先讓播放程式暫停，播完再繼續
            time.sleep(4)
            st_before = eng.playing; r = api.replay_line(); time.sleep(3.5)
            check('重聽這句：會先暫停播放程式（不會兩個聲音疊在一起），之後恢復播放', r.get('paused_player') and eng.playing,
                  result=r, playing_before=st_before, playing_after=eng.playing, note='測試機沒有喇叭，聲音本身播不出來，只能檢查暫停與恢復')
            # 跟著唸
            if len(inwin) >= 2:
                # 選試聽範圍內、下一句也在範圍內、長度最短的一句
                cand = [i for i in inwin[:-1] if i + 1 in inwin]
                di = min(cand, key=lambda i: L[i + 1].t - L[i].t) if cand else inwin[0]
                api.drill_start(di, 2, 1); states = set(); t_d = time.time()
                while time.time() - t_d < 60:
                    time.sleep(0.3); d = eng.drill
                    if d: states.add((d['i'], d['phase'], d['left']))
                    if d and d['i'] > di and d['phase'] == 'play': time.sleep(1); break
                api.drill_stop()
                check('跟著唸：播一句、停、再播一次、換下一句', any(p == 'gap' for _, p, _ in states) and len({i for i, _, _ in states}) >= 2, line=di, line_sec=round(L[di + 1].t - L[di].t, 1) if di + 1 < len(L) else None, seconds=round(time.time() - t_d, 1), states=sorted(states)[:12])
        # ---------- 4. 快速鍵改鍵、歌曲庫刪除 ----------
        hk = api.set_hotkey('again', 'CTRL+ALT+SHIFT+Y'); it = next(h for h in hk if h['action'] == 'again')
        check('快速鍵可以改：重唱這句改成 Ctrl+Alt+Shift+Y', it['ok'] and it['combo'] == 'CTRL+ALT+SHIFT+Y', now=it)
        rows = eng.lib.songs(); n0 = len(rows)
        if rows:
            api.delete_song(rows[-1]['id']); n1 = len(eng.lib.songs())
            check('歌曲庫可以刪除一首', n1 == n0 - 1, before=n0, after=n1)
        # 歌曲庫：語言標對、繁體顯示、打繁體也搜得到
        rows = api.songs(); lang_res = []
        for k, tr in enumerate(tracks):
            if tr['role'] in ('nonsong', 'hidden_song') or 'lines' not in LYS.get(k, {}): continue
            r = next((x for x in rows if same(x['title'], tr['expect_title'])), None)
            if r: lang_res.append({'title': tr['expect_title'][:12], 'expect': tr['cat'], 'got': r.get('lang')})
        # KKBOX 華語榜裡也有台語歌（例如茄子蛋），所以華語榜的歌標國語或台語都算對；台語、粵語、日文、英文榜要完全一致
        ok_lang = lambda x: x['got'] in ({'國語', '台語'} if x['expect'] == '國語' else {x['expect']})
        check('歌曲庫每首歌的語言標對（台語榜→台語、粵語榜→粵語，華語榜可以是國語或台語）', lang_res and all(ok_lang(x) for x in lang_res), songs=lang_res)
        simp_left = [x['artist'] for x in rows if x.get('artist') and to_simp(x['artist']) == x['artist'] and any(c != d for c, d in zip(x['artist'], __import__('xuegeben.textnorm', fromlist=['to_trad']).to_trad(x['artist'])))]
        check('歌曲庫的歌名、歌手照設定顯示繁體', not simp_left, still_simplified=simp_left)
        tr0 = tracks[0]; q = __import__('xuegeben.textnorm', fromlist=['to_trad']).to_trad(tr0['expect_artist'])
        hit = [x['title'] for x in api.songs('', q)]
        check(f'歌曲庫打繁體歌手名「{q}」搜得到', any(same(h, tr0['expect_title']) for h in hit), query=q, found=hit[:5])
        api._win.evaluate_js("go('lib')"); time.sleep(2); shot('library')
        r = ui("JSON.stringify({rows:document.querySelectorAll('.trow').length, del:document.querySelectorAll('.trow .del').length, overflow:[...document.querySelectorAll('.trow')].some(r=>r.scrollWidth>r.clientWidth+2)})")
        d = json.loads(r); check('歌曲庫：每一列都有刪除按鈕、長標題不會撐破表格', d['rows'] == d['del'] and not d['overflow'], ui=d)
        # ---------- 5. 每一頁的每個按鈕都按一次，畫面不能出現任何錯誤 ----------
        cfg_keep = json.loads(json.dumps(api.settings()))
        ui("window.__errs=[]; window.addEventListener('error',e=>__errs.push('error: '+e.message)); window.addEventListener('unhandledrejection',e=>__errs.push('reject: '+(e.reason&&e.reason.message||e.reason)))")
        clicked = {}
        for pg in ('now', 'lib', 'learn', 'src', 'set', 'about'):
            api._win.evaluate_js(f"go('{pg}')"); time.sleep(2)
            total = ui("document.querySelectorAll('#main button, #main .sw, #main .seg button, #main [onclick]').length")
            total = total if isinstance(total, int) else 0; n_ok = 0
            for i in range(min(total, 150)):
                api._win.evaluate_js(f"go('{pg}')") if ui("page") != pg else None
                lab = ui(f"(()=>{{const b=[...document.querySelectorAll('#main button, #main .sw, #main .seg button, #main [onclick]')][{i}]; if(!b) return null; return (b.textContent||b.title||b.getAttribute('onclick')||'').trim().slice(0,24);}})()")
                if lab is None: continue
                if any(w in lab for w in ('刪除', '清除', '匯出', '開啟資料夾', '桌面歌詞')): continue   # 刪除另外測；匯出、開資料夾會開檔案總管；桌面歌詞另外測
                ui(f"(()=>{{const b=[...document.querySelectorAll('#main button, #main .sw, #main .seg button, #main [onclick]')][{i}]; b&&b.click();}})()"); time.sleep(0.7)
                n_ok += 1
            clicked[pg] = [total, n_ok]
        errs = ui("JSON.stringify(window.__errs||[])")
        try: errs = json.loads(errs)
        except Exception: errs = [errs]
        api.drill_stop(); eng.ab = None
        ui("libLang='';libText='';libFav=false")     # 按鈕全按會切到某個語言或只看收藏，改回全部
        for kk in ('use_media', 'asr', 'trad', 'autosave', 'media_app', 'ov_bg', 'ov_bg_color', 'ov_opacity', 'ov_color', 'ov_outline'):   # 按鈕全按會改到設定，改回原本的
            if kk in cfg_keep: api.set(kk, cfg_keep[kk])
        api._win.evaluate_js("go('set')"); time.sleep(1.5)
        check('每一頁的每個按鈕都按過一次，沒有任何錯誤（設定按鈕沒反應這類問題會在這裡抓到）', clicked and not errs, pages=clicked, errors=errs[:10])
        # 繁體／簡體切換要真的改變歌詞
        api._win.evaluate_js("go('set')"); time.sleep(1.5)
        ui("setKey('trad',false)"); time.sleep(1); t_off = api.settings().get('trad')
        ui("setKey('trad',true)"); time.sleep(1); t_on = api.settings().get('trad')
        check('設定頁「繁體」開關會存起來', t_off is False and t_on is True, off=t_off, on=t_on)
        # 歌聲比對模式的選項（v0.2.0 起這幾個選項按了會出錯）
        ui("[...document.querySelectorAll('.opt')].find(e=>e.textContent.includes('只用處理器')).click()"); time.sleep(1); m1 = api.settings().get('asr')
        ui("[...document.querySelectorAll('.opt')].find(e=>e.textContent.includes('自動（建議）')).click()"); time.sleep(1); m2 = api.settings().get('asr')
        check('設定頁「歌聲比對」選項按了會存起來（只用處理器 → 自動）', m1 == 'cpu' and m2 == 'auto', first=m1, then=m2)
        for pg in ('now', 'lib', 'learn', 'src', 'set', 'about'):
            api._win.evaluate_js(f"go('{pg}')"); time.sleep(2.5)
            n = ui("document.querySelector('#main').innerText.length")
            err = ui("JSON.stringify([...document.querySelectorAll('#main *')].filter(e=>e.clientWidth>0 && e.scrollWidth>e.clientWidth+40 && getComputedStyle(e).overflowX==='visible' && e.children.length===0 && getComputedStyle(e).display!=='inline').length)")
            # 按鈕、輸入框不能超出它所在的卡片
            spill = ui("JSON.stringify([...document.querySelectorAll('#main .glass')].flatMap(g=>{const R=g.getBoundingClientRect(); return [...g.querySelectorAll('button,input,select,.tag,.pill')].filter(b=>{const r=b.getBoundingClientRect(); return r.width>0 && (r.right>R.right+1 || r.left<R.left-1)}).map(b=>(b.textContent||b.className).trim().slice(0,14));}))")
            check(f'「{pg}」頁畫得出來、沒有超出畫面或超出卡片的元素', isinstance(n, int) and n > 100 and err == '0' and spill == '[]', text_len=n, overflow_elems=err, out_of_card=spill)
            shot(f'page_{pg}')
        api._win.evaluate_js("go('now')")
    except Exception:
        import traceback
        check('情境測試途中出錯', False, error=traceback.format_exc()[-1500:])
    finally:
        try: ch.kill()
        except Exception: pass
        R['passed'] = sum(c['ok'] for c in R['checks']); R['total'] = len(R['checks'])
        json.dump(R, open(os.path.join(out_dir, 'scenario.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)
        try: logf.close()
        except Exception: pass
    return R
