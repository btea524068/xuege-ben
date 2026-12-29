"""自我檢查（建置機器上跑）：元件載得進來、讀得到媒體資訊、找得到歌詞、歌曲庫能存能讀、畫面能開。"""
import json, os, sys, time, traceback, tempfile, wave, math, threading

def _tone_wav(path, sec=20):
    with wave.open(path, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes(b''.join(int(8000 * math.sin(2 * math.pi * 440 * i / 16000)).to_bytes(2, 'little', signed=True) for i in range(16000 * sec)))

def fake_session(title, artist):
    """用 Windows 內建播放器元件放一段聲音，並設定歌名歌手，模擬 Spotify 之類的播放軟體"""
    from winrt.windows.media.playback import MediaPlayer, MediaPlaybackItem
    from winrt.windows.media.core import MediaSource
    from winrt.windows.foundation import Uri
    from winrt.windows.media import MediaPlaybackType
    p = os.path.join(tempfile.gettempdir(), 'xgb_tone.wav'); _tone_wav(p)
    item = MediaPlaybackItem(MediaSource.create_from_uri(Uri('file:///' + p.replace('\\', '/'))))
    props = item.get_display_properties(); props.type = MediaPlaybackType.MUSIC
    props.music_properties.title = title; props.music_properties.artist = artist
    item.apply_display_properties(props)
    mp = MediaPlayer(); mp.source = item; mp.play()
    return mp

def chrome_session():
    import subprocess, shutil
    html = os.path.join(tempfile.gettempdir(), 'xgb_media.html'); wav = os.path.join(tempfile.gettempdir(), 'xgb_tone.wav'); _tone_wav(wav, 60)
    open(html, 'w', encoding='utf-8').write('''<audio id=a src="xgb_tone.wav" autoplay loop></audio><script>
navigator.mediaSession.metadata = new MediaMetadata({title:'晴天', artist:'周杰倫', album:'葉惠美'});
a.play().catch(e=>document.title='err '+e); setInterval(()=>{try{navigator.mediaSession.setPositionState({duration:269, position:a.currentTime%269, playbackRate:1})}catch(e){}},1000);
</script>''')
    exe = next((p for p in [r'C:\Program Files\Google\Chrome\Application\chrome.exe', r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'] if os.path.exists(p)), None)
    prof = tempfile.mkdtemp()
    return subprocess.Popen([exe, '--autoplay-policy=no-user-gesture-required', f'--user-data-dir={prof}', '--no-first-run', '--new-window', '--window-position=1000,600', '--window-size=300,200', 'file:///' + html.replace('\\', '/')])

def run(out_path):
    import faulthandler
    _fh = open(out_path + '.stack.txt', 'w'); faulthandler.dump_traceback_later(60, repeat=True, file=_fh); faulthandler.enable(_fh, all_threads=True)
    R = {}
    def step(name, fn, limit=120):
        t = time.time(); box = {}
        def w():
            try: box['r'] = {'ok': True, 'detail': fn()}
            except Exception: box['r'] = {'ok': False, 'detail': traceback.format_exc()[-600:]}
        th = threading.Thread(target=w, daemon=True); th.start(); th.join(limit)
        R[name] = box.get('r', {'ok': False, 'detail': f'超過 {limit} 秒沒回應'}); R[name]['sec'] = round(time.time() - t, 2)
        print(name, R[name]['ok'], str(R[name]['detail'])[:200], flush=True)
        json.dump(R, open(out_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)
    step('import_core', lambda: __import__('xuegeben.engine') and 'ok')
    step('import_asr', lambda: (__import__('faster_whisper'), __import__('ctranslate2')) and 'ok')
    step('import_shazam', lambda: __import__('shazamio') and 'ok')
    step('import_audio', lambda: __import__('soundcard') and 'ok')

    def lyric_test():
        from xuegeben import matcher
        out = []
        for t, a, d in [('晴天', '周杰倫', 269), ('海闊天空', 'Beyond', 326), ('Shape of You', 'Ed Sheeran', 234)]:
            r = matcher.find(t, a, d); b = r['best']
            out.append((t, bool(b), r['conf'], b.source if b else '', b.lyric.kind if b else '', r['sec']))
        assert all(x[1] for x in out), out
        return out
    step('lyrics', lyric_test)
    def lib_test():
        from xuegeben.library import Library
        from xuegeben.lyricfmt import parse_lrc
        d = tempfile.mkdtemp(); L = Library(os.path.join(d, 'x', 'lib.db'))
        sid = L.upsert_song('測試歌', '測試歌手', '', '國語', 200)
        L.save_lyric(sid, parse_lrc('[00:01.00]第一句\n[00:05.00]第二句', 'test'), 90)
        l2 = L.load_lyric(sid); L.mark(sid, 1, 'hard')
        assert l2.lines[1].text == '第二句' and L.marks(sid) == {1: 'hard'}
        return 'ok'
    step('library', lib_test)
    def media_test():
        from xuegeben import media
        out = {}
        try:
            mp = fake_session('晴天', '周杰倫'); time.sleep(3)
            out['winrt_player'] = [(r.app, r.title, r.artist, r.playing, round(r.position, 1), r.duration) for r in media.read()]
            mp.pause()
        except Exception as e:
            out['winrt_player_err'] = repr(e)[:200]
        try:
            ch = chrome_session(); time.sleep(8)
            rs = media.read(); time.sleep(3); rs2 = media.read()
            out['chrome'] = [(r.app, r.title, r.artist, r.playing, round(r.position, 1), r.duration, r.has_timeline) for r in rs]
            out['chrome_3s_later'] = [(r.title, round(r.position, 1)) for r in rs2]
            ch.kill()
        except Exception as e:
            out['chrome_err'] = repr(e)[:200]
        return out
    step('media_read', media_test, 60)
    def capture_test():
        from xuegeben.capture import Loopback
        c = Loopback(); c.start(); time.sleep(4); c.stop()
        return {'device': c.device, 'err': c.err, 'chunks': len(c.buf)}
    step('capture', capture_test)
    R['all_ok'] = all(v['ok'] for k, v in R.items() if isinstance(v, dict))
    json.dump(R, open(out_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return R
