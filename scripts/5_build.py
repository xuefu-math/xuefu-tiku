"""用法：python3 -I scripts/5_build.py
合併 data/ 內所有年級，產生 site/index.html。firebase-config.json 不存在時，修改只存在瀏覽器裡"""
import json, re, pathlib, struct, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent; FBV = '13.5.1'
def size(p):
    b = (ROOT/'site'/p).read_bytes()[:24]; return struct.unpack('>II', b[16:24])
key = lambda s: [(int(x), '') if x.isdigit() else (0, x) for x in re.split(r'(\d+)', s)]
cfgp = ROOT/'firebase-config.json'; cfg = json.loads(cfgp.read_text()) if cfgp.exists() else None
if '--test' in sys.argv: cfg = {'apiKey': 'demo', 'projectId': 'demo-xuefu', 'authDomain': 'localhost', 'emulator': True}
if cfg and not all(cfg.get(k) for k in ('apiKey', 'authDomain', 'projectId')): sys.exit('firebase-config.json 缺少 apiKey、authDomain 或 projectId')
Q = []
for f in sorted((ROOT/'data').glob('*/*.json'), key=lambda p: (json.loads(p.read_text())[0]['年級'], ['N','R','S','D'].index(p.name[0]) if p.name[0] in 'NRSD' else 9, key(p.stem))):
    for q in json.loads(f.read_text()): Q.append({k: v for k, v in q.items() if k not in ('待確認', '需附圖')})
figs = {p for q in Q for p in q['附圖']+q['答案附圖']}; miss = [p for q in Q for p in [q['題目原圖'], q['答案原圖'], *q['附圖'], *q['答案附圖']] if not (ROOT/'site'/p).exists()]
if miss: sys.exit(f'缺圖片：{miss[:5]}')
if len({q['id'] for q in Q}) != len(Q): sys.exit('題目編號重複')
js = lambda o: json.dumps(o, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
ZY = json.loads((ROOT/'scripts'/'注音字典.json').read_text())   # [單字讀音, 詞語讀音]
h = (ROOT/'scripts'/'site_template.html').read_text()
for k, v in (('__SZ__', js({p: size(p) for p in sorted(figs)})), ('__CFG__', js(cfg)), ('__FBV__', FBV), ('__ZD__', js(ZY[0])), ('__ZP__', js(ZY[1])), ('__ZJS__', (ROOT/'scripts'/'注音規則.js').read_text()), ('__Q__', js(Q))): h = h.replace(k, v)
out = ROOT/('work/test_index.html' if '--test' in sys.argv else 'site/index.html'); out.write_text(h)
print(out.name, len(Q), '題', round(len(h.encode())/1e3), 'KB', '已連接雲端設定' if cfg else '尚未設定雲端')
