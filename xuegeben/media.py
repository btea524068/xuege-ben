"""讀 Windows「媒體控制」：目前播放的歌名、歌手、秒數、播放狀態（Spotify、瀏覽器、KKBOX 等有提供的才讀得到）。"""
import asyncio, time, datetime, logging
log = logging.getLogger(__name__)
from dataclasses import dataclass

try:
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as _Mgr
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionPlaybackStatus as _St
    OK = True
except Exception:   # 不是 Windows 或沒裝 winrt
    OK = False

@dataclass
class NowPlaying:
    app: str
    title: str
    artist: str
    album: str
    playing: bool
    position: float      # 秒（已推算到現在）
    duration: float      # 秒，0 = 不知道
    has_timeline: bool
    read_at: float
    can_seek: bool = False
    can_next: bool = False
    can_prev: bool = False
    can_pause: bool = False

def _sec(ts):
    try: return ts.total_seconds()
    except Exception:
        try: return ts.duration / 10_000_000
        except Exception: return 0.0

async def _read_all():
    mgr = await _Mgr.request_async()
    cur = mgr.get_current_session()
    out = []
    for s in mgr.get_sessions():
        try:
            p = await s.try_get_media_properties_async()
            tl = s.get_timeline_properties(); info = s.get_playback_info()
            playing = info.playback_status == _St.PLAYING
            pos, end = _sec(tl.position), _sec(tl.end_time)
            upd = tl.last_updated_time
            has_tl = end > 0
            # 播放軟體只在暫停/跳轉時更新秒數，播放中要自己加上經過的時間
            if playing and has_tl:
                try:
                    now = datetime.datetime.now(datetime.timezone.utc)
                    pos += max(0.0, (now - upd).total_seconds())
                except Exception:
                    pass
            c = info.controls
            def cap(n):
                try: return bool(getattr(c, n))
                except Exception: return False
            out.append((s is not None and cur is not None and s.source_app_user_model_id == cur.source_app_user_model_id,
                        NowPlaying(s.source_app_user_model_id, p.title or '', p.artist or '', p.album_title or '', playing, pos, end, has_tl, time.time(),
                                   cap('is_playback_position_enabled'), cap('is_next_enabled'), cap('is_previous_enabled'), cap('is_pause_enabled') or cap('is_play_pause_toggle_enabled'))))
        except Exception:
            log.exception('讀某個播放程式的媒體資訊失敗')
            continue
    return out

def read():
    """回傳 [NowPlaying]，正在播放、且是系統目前選取的排前面"""
    if not OK:
        return []
    try:
        res = asyncio.run(_read_all())
    except Exception:
        log.exception('讀媒體資訊失敗')
        return []
    res.sort(key=lambda x: (not x[1].playing, not x[0]))
    return [r[1] for r in res]

APP_NAMES = {'chrome': 'Chrome', 'msedge': 'Edge', 'firefox': 'Firefox', 'spotify': 'Spotify', 'kkbox': 'KKBOX', 'music.ui': 'Media Player',
             'zunemusic': 'Media Player', 'applemusic': 'Apple Music', 'youtube': 'YouTube Music', 'foobar': 'foobar2000', 'vlc': 'VLC'}
def app_label(aumid):
    a = (aumid or '').lower()
    for k, v in APP_NAMES.items():
        if k in a:
            return v
    return aumid.split('!')[0].split('.')[-1] if aumid else '未知'


async def _control(app, action, arg=None):
    mgr = await _Mgr.request_async()
    ses = [x for x in mgr.get_sessions() if not app or x.source_app_user_model_id == app] or ([mgr.get_current_session()] if mgr.get_current_session() else [])
    if not ses:
        return False
    s = ses[0]
    if action == 'toggle': return bool(await s.try_toggle_play_pause_async())
    if action == 'play': return bool(await s.try_play_async())
    if action == 'pause': return bool(await s.try_pause_async())
    if action == 'next': return bool(await s.try_skip_next_async())
    if action == 'prev': return bool(await s.try_skip_previous_async())
    if action == 'seek': return bool(await s.try_change_playback_position_async(int(max(0.0, float(arg)) * 10_000_000)))
    return False

def control(app, action, arg=None):
    """控制播放程式：toggle/play/pause/next/prev/seek（秒）。播放程式不支援時回傳 False"""
    if not OK:
        return False
    try:
        return asyncio.run(_control(app, action, arg))
    except Exception:
        return False
