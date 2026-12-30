"""靜態檢查：畫面（ui/*.js、ui/*.html）呼叫的每個 api().xxx，Python 那邊的 Api 都要有。
v0.2.1 修改時不小心刪掉 Api.set，所有設定按鈕都沒反應，這個檢查就是防這種錯。"""
import ast, re, sys, pathlib
root = pathlib.Path(__file__).resolve().parent.parent
tree = ast.parse((root / 'main.py').read_text(encoding='utf-8'))
cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'Api')
have = {n.name for n in cls.body if isinstance(n, ast.FunctionDef)}
used = {}
for f in list((root / 'ui').glob('*.js')) + list((root / 'ui').glob('*.html')):
    for m in re.finditer(r'(?:api\(\)|pywebview\.api)\.([A-Za-z_]\w*)', f.read_text(encoding='utf-8')):
        used.setdefault(m.group(1), set()).add(f.name)
missing = sorted(k for k in used if k not in have)
print(f'畫面用到 {len(used)} 個功能，Python 有 {len(have)} 個')
for k in missing:
    print('缺少：', k, '（', '、'.join(sorted(used[k])), '）')
# 畫面按鈕（onclick 等）呼叫的 JS 函式都要有定義
js = (root / 'ui' / 'app.js').read_text(encoding='utf-8')
defined = set(re.findall(r'function\s+(\w+)', js)) | set(re.findall(r'(?:const|let|var)\s+(\w+)\s*=', js)) | set(re.findall(r'window\.(\w+)\s*=', js))
builtin = {'api', 'event', 'parseInt', 'parseFloat', 'Number', 'String', 'JSON', 'Math', 'setTimeout', 'encodeURIComponent', 'alert', 'confirm', 'if', 'return', 'Promise'}
calls = set()
for m in re.finditer(r'on(?:click|change|input|keydown|dblclick|contextmenu)="([^"]*)"', js):
    calls |= set(re.findall(r'(?<![\w.$])([A-Za-z_]\w*)\s*\(', m.group(1)))
nojs = sorted(c for c in calls if c not in defined and c not in builtin)
print(f'按鈕呼叫 {len(calls)} 個畫面函式')
for k in nojs: print('畫面函式缺少：', k)
# 按鈕裡直接塞 JSON.stringify(字串) 會產生雙引號，把 onclick="..." 提早結束（v0.2.0 歌聲比對選項按了會出錯）
bad = [m.group(0)[:60] for m in re.finditer(r'on\w+="[^"]*\$\{JSON\.stringify\(', js)]
for b in bad: print('按鈕內引號會壞掉：', b)
sys.exit(1 if (missing or nojs or bad) else 0)
