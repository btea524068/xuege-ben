"""錄電腦的聲音給聲紋辨識和歌聲比對用（保留最近 40 秒，16kHz 單聲道）。

音源可選：
- 自動：跟著 Windows 預設喇叭（回送錄音，不是麥克風）
- spk:<id>：錄某一個播放裝置的聲音（例如機架軟體或別的播放器輸出到的那張音效卡、虛擬音效線）
- mic:<id>：錄某一個錄音裝置（例如虛擬音效線的輸出端、立體聲混音、機架的虛擬輸出）
"""
import threading, time, collections
import numpy as np

RATE = 16000
KEEP = 40          # 秒

def friendly(e):
    t = str(e)
    if '0x80070490' in t: return '找不到音效裝置（0x80070490），請確認喇叭或虛擬音效線有接上並啟用'
    if '0x88890004' in t: return '音效裝置被拔掉或停用了（0x88890004）'
    if '0x8889000a' in t: return '音效裝置正被別的程式獨占使用（0x8889000A），請關掉該程式的「獨占模式」'
    return t

def _sc():
    import soundcard as sc
    return sc

def list_devices():
    """回傳 {'out': [{id,name}], 'in': [{id,name}], 'default_out': name, 'err': ''}"""
    r = {'out': [], 'in': [], 'default_out': '', 'err': ''}
    try:
        sc = _sc()
        r['out'] = [{'id': s.id, 'name': s.name} for s in sc.all_speakers()]
        r['in'] = [{'id': m.id, 'name': m.name} for m in sc.all_microphones(include_loopback=False)]
        try: r['default_out'] = sc.default_speaker().name
        except Exception: pass
    except Exception as e:
        r['err'] = '讀不到音效裝置：' + friendly(e)
    return r

def _open(spec):
    """依設定找出要錄的裝置，回傳 (soundcard 錄音物件, 顯示名稱, 是否跟著預設喇叭)"""
    sc = _sc()
    if spec.startswith('spk:'):
        sid = spec[4:]
        spk = next((s for s in sc.all_speakers() if s.id == sid), None)
        if spk is None:
            raise RuntimeError('選的播放裝置找不到（可能拔掉了），先改回自動')
        return sc.get_microphone(id=spk.id, include_loopback=True), '錄 ' + spk.name, False
    if spec.startswith('mic:'):
        mid = spec[4:]
        mic = next((m for m in sc.all_microphones() if m.id == mid), None)
        if mic is None:
            raise RuntimeError('選的錄音裝置找不到（可能拔掉了），先改回自動')
        return mic, mic.name, False
    spk = sc.default_speaker()
    return sc.get_microphone(id=str(spk.name), include_loopback=True), '錄 ' + spk.name + '（Windows 預設）', True

def level_of(spec, sec=0.8):
    """錄一小段，回傳音量（給「找出有聲音的裝置」用）"""
    try:
        mic, _, _ = _open(spec)
        ch = max(1, min(2, getattr(mic, 'channels', 2) or 2))
        with mic.recorder(samplerate=48000, channels=ch) as rec:
            d = rec.record(numframes=int(48000 * sec))
        return float(np.sqrt(np.mean(d.astype(np.float32) ** 2)))
    except Exception:
        return -1.0

class Loopback:
    def __init__(self, spec=''):
        self.buf = collections.deque(maxlen=RATE * KEEP // 1600)   # 每塊 0.1 秒
        self.t_end = 0.0           # 最後一塊錄完的時間（time.time）
        self.err = ''
        self.device = ''
        self.spec = spec or ''
        self.mute_until = 0.0      # 自己在同一個裝置放聲音時暫停收錄，免得錄到自己
        self._stop = threading.Event()
        self._restart = threading.Event()
        self._th = None

    def start(self):
        self._th = threading.Thread(target=self._run, daemon=True); self._th.start()

    def stop(self):
        self._stop.set()

    def set_source(self, spec):
        self.spec = spec or ''
        self.buf.clear()
        self._restart.set()

    def _run(self):
        try:
            sc = _sc()
        except Exception as e:
            self.err = f'無法載入錄音元件：{e}'; return
        while not self._stop.is_set():
            self._restart.clear()
            try:
                mic, name, follow = _open(self.spec)
                self.device = name
                ch = max(1, min(2, getattr(mic, 'channels', 2) or 2))
                with mic.recorder(samplerate=48000, channels=ch, blocksize=4800) as rec:
                    self.err = ''
                    while not self._stop.is_set() and not self._restart.is_set():
                        if follow and '錄 ' + sc.default_speaker().name + '（Windows 預設）' != self.device:
                            break       # 換了預設喇叭（插耳機）就跟著換
                        d = rec.record(numframes=4800)               # 0.1 秒
                        mono = d.mean(axis=1) if d.ndim > 1 else d
                        x = mono.reshape(-1, 3).mean(axis=1)         # 48k → 16k
                        if time.time() < self.mute_until:
                            x = np.zeros_like(x)
                        self.buf.append((np.clip(x, -1, 1) * 32767).astype(np.int16))
                        self.t_end = time.time()
            except Exception as e:
                self.err = '錄音失敗：' + friendly(e)
                self._restart.wait(2)

    def last(self, sec):
        """取最近 sec 秒，回傳 (int16 陣列, 這段結束的時間)"""
        n = int(sec * 10)
        chunks = list(self.buf)[-n:]
        if not chunks:
            return np.zeros(0, np.int16), self.t_end
        return np.concatenate(chunks), self.t_end

    def between(self, t0, t1):
        """取牆上時間 t0～t1 之間錄到的聲音（重聽這句用）"""
        a, end = self.last(KEEP)
        if not len(a):
            return a
        start = end - len(a) / RATE
        i0 = int(max(0, (t0 - start) * RATE)); i1 = int(max(0, min(len(a), (t1 - start) * RATE)))
        return a[i0:i1]

    def level(self, sec=1.0):
        a, _ = self.last(sec)
        return float(np.sqrt(np.mean((a.astype(np.float32) / 32767) ** 2))) if len(a) else 0.0

def play(samples, out_id='', cap=None):
    """用選的輸出裝置放一段 16kHz 聲音；放到錄音來源同一個裝置時，暫停收錄避免錄到自己"""
    sc = _sc()
    spk = next((s for s in sc.all_speakers() if s.id == out_id), None) if out_id else None
    spk = spk or sc.default_speaker()
    dur = len(samples) / RATE
    if cap is not None and (spk.name in cap.device):
        cap.mute_until = time.time() + dur + 0.3
    x = samples.astype(np.float32) / 32767
    spk.play(np.repeat(x, 3) * 0.9, samplerate=48000)
    return spk.name
