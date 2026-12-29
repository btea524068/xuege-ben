"""錄「電腦正在播放的聲音」（WASAPI 回送錄音，不是麥克風），保留最近 40 秒，轉成 16kHz 單聲道。"""
import threading, time, collections
import numpy as np

RATE = 16000
KEEP = 40          # 秒

class Loopback:
    def __init__(self):
        self.buf = collections.deque(maxlen=RATE * KEEP // 1600)   # 每塊 0.1 秒
        self.t_end = 0.0           # 最後一塊錄完的時間（time.time）
        self.err = ''
        self.device = ''
        self._stop = threading.Event()
        self._th = None

    def start(self):
        self._th = threading.Thread(target=self._run, daemon=True); self._th.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        try:
            import soundcard as sc
        except Exception as e:
            self.err = f'無法載入錄音元件：{e}'; return
        while not self._stop.is_set():
            try:
                spk = sc.default_speaker(); self.device = spk.name
                mic = sc.get_microphone(id=str(spk.name), include_loopback=True)
                with mic.recorder(samplerate=48000, channels=2, blocksize=4800) as rec:
                    self.err = ''
                    while not self._stop.is_set():
                        if sc.default_speaker().name != self.device:   # 換了喇叭（插耳機）就重開
                            break
                        d = rec.record(numframes=4800)               # 0.1 秒
                        mono = d.mean(axis=1)
                        x = mono.reshape(-1, 3).mean(axis=1)         # 48k → 16k
                        self.buf.append((np.clip(x, -1, 1) * 32767).astype(np.int16))
                        self.t_end = time.time()
            except Exception as e:
                self.err = f'錄音失敗：{e}'
                time.sleep(2)

    def last(self, sec):
        """取最近 sec 秒，回傳 (int16 陣列, 這段結束的時間)"""
        n = int(sec * 10)
        chunks = list(self.buf)[-n:]
        if not chunks:
            return np.zeros(0, np.int16), self.t_end
        return np.concatenate(chunks), self.t_end

    def level(self, sec=1.0):
        a, _ = self.last(sec)
        return float(np.sqrt(np.mean((a.astype(np.float32) / 32767) ** 2))) if len(a) else 0.0
