"""截圖可能拍到歌詞，專案又是公開的，所以截圖不直接存進專案：
全部打包後用公開金鑰加密成 build_check/shots.sealed，只有拿得到私密金鑰的人打得開。"""
import sys, io, zipfile, glob, os, pathlib
from nacl.public import PublicKey, SealedBox
from nacl.encoding import Base64Encoder
root = pathlib.Path(__file__).resolve().parent
pk = PublicKey((root / 'shots_public_key.txt').read_text().strip().encode(), Base64Encoder)
buf = io.BytesIO()
files = []
for d in sys.argv[2:]:
    files += sorted(glob.glob(os.path.join(d, '*.png')))
with zipfile.ZipFile(buf, 'w', zipfile.ZIP_STORED) as z:
    for f in files:
        z.write(f, os.path.basename(os.path.dirname(f)) + '/' + os.path.basename(f))
pathlib.Path(sys.argv[1]).write_bytes(SealedBox(pk).encrypt(buf.getvalue()))
print('sealed', len(files), 'files')
