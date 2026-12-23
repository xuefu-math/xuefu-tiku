"""用法：python3 -I scripts/3_validate.py 五年級
讀題稿/<年級>/*.txt → data/<年級>/<指標代碼>.json、附圖、待確認清單_<年級>.md，並做自動核對：
  1 每個區塊都有題目  2 空格數＝答案數  3 題目數字比對學生版文字層（雙向）  4 能計算的題目與算式重新驗算"""
import sys, re, json, pathlib
from fractions import Fraction as F
from concurrent.futures import ProcessPoolExecutor
import pdfplumber
from PIL import Image, ImageDraw, ImageFont
ROOT = pathlib.Path(__file__).resolve().parent.parent
PLACE = '千兆位,百兆位,十兆位,兆位,千億位,百億位,十億位,億位,千萬位,百萬位,十萬位,萬位,千位,百位,十位,個位'.split(',')
TYPES = '填空 讀數 定位板 倍數 因數 計算 直式 應用題 等值分數 比大小 選擇 是非勾選 連連看 作圖 表格填寫'.split()
NUMCH = {'一':1,'二':2,'三':3,'四':4,'五':5,'六':6}

# ---------- 讀題稿解析 ----------
def parse(files):
    out, errs, bid, stem = {}, [], None, {}
    for f in files:
        for n, line in enumerate(f.read_text().splitlines(), 1):
            line = line.strip(); at = f'{f.name}:{n}'
            if not line: continue
            if line[0] == '#':
                bid = line[1:].strip(); stem = {}
                if bid in out: errs.append(f'{at} 區塊重複 {bid}')
                out[bid] = []; continue
            parts = [p.replace('\\n', '\n') for p in re.split(r'\s*\|\s*', line.lstrip('>').strip())]
            head, opt = [], {}
            for p in parts:
                m = re.match(r'(解|確認|圖|遮|答圖|答遮|來源|定位|表|補字|壓高)=(.*)$', p, re.S)
                if m: opt[m[1]] = m[2].replace('\n', '\\n') if m[1] == '表' else m[2]
                else: head.append(p)
            if line[0] == '>': stem = {'題幹': head[0] if head else '', '圖': opt.get('圖'), '遮': opt.get('遮')}; continue
            if not 3 <= len(head) <= 4 or head[1] not in TYPES: errs.append(f'{at} 格式或題型不對：{line[:40]}'); continue
            out[bid].append(dict(題號=head[0], 題型=head[1], 題目=head[2], 答案=head[3] if len(head) > 3 else '', 題幹=stem.get('題幹', ''), 題幹圖=stem.get('圖'), 題幹遮=stem.get('遮'), opt=opt))
    return out, errs

# ---------- 驗算 ----------
UNIT = {'平方公里':('A',10**6),'公頃':('A',10**4),'公畝':('A',100),'平方公尺':('A',1),'立方公尺':('V',10**6),'立方公分':('V',1),
        '公噸':('W',10**6),'公斤':('W',1000),'公克':('W',1),'小時':('T',3600),'分鐘':('T',60),'秒鐘':('T',1),'日':('T',86400),
        '公里':('L',10**6),'公尺':('L',1000),'公分':('L',10),'毫米':('L',1),'公升':('C',1000),'毫公升':('C',1),'毫升':('C',1)}
def frac(s):
    while True:
        t = re.sub(r'\[(?:([^\[\]又/]+)又)?([^\[\]/]+)/([^\[\]/]+)\]', lambda m: f"(({m[1] or 0})+({m[2]})/({m[3]}))", s)
        if t == s: return s
        s = t
def value(s):
    """把算式換成數值；含單位時換成最小單位。無法計算回傳 None"""
    s = frac(s.replace('×','*').replace('÷','/').replace('＋','+').replace('－','-').replace(' ', ''))
    s = re.sub(r'(\d+(?:\.\d+)?)%', r'(\1/100)', s)
    us = sorted(UNIT, key=len, reverse=True); one = rf"(?:\d+(?:\.\d+)?|\(\(.*?\)\+\(.*?\)/\(.*?\)\))(?:{'|'.join(us)})"
    def grp(m):
        return '(' + '+'.join(f"{q[0]}*{UNIT[q[1]][1]}" for q in re.findall(rf"(\d+(?:\.\d+)?|\(\([^()]*\)\+\([^()]*\)/\([^()]*\)\))({'|'.join(us)})", m[0])) + ')'
    s = re.sub(rf'(?:{one})+', grp, s)
    s = re.sub(r'(\d+)萬(\d*)', lambda m: f"({int(m[1])*10000+int(m[2] or 0)})", s)
    if not re.fullmatch(r'[\d.+\-*/()]+', s) or not re.search(r'\d', s): return None
    try: return eval(re.sub(r'\d+(?:\.\d+)?', lambda m: f"F('{m[0]}')", s), {'F': F})
    except Exception: return None
NUM = r'(?:\d+(?:\.\d+)?|\[[^\[\]]+\])'
def ratio(s):
    """比 a：b 換成 (a÷b)，讓 32：56＝8：14 也能驗算"""
    return re.sub(rf'(?<![\w\]]){NUM}：{NUM}(?![\d.＋])', lambda m: '('+m[0].replace('：', '÷')+')', s)
def remain(seg):
    """a÷b＝q…r 要符合 a＝b×q＋r 且 0≤r＜b；不是這種式子回傳 None"""
    m = re.fullmatch(r'\s*([\d.]+)÷([\d.]+)＝([\d.]+)…([\d.]+)\s*', seg)
    if not m: return None
    a, b, q, r = map(F, m.groups()); return a == b*q+r and 0 <= r < b
def fill(q, ans):
    a = iter(ans); return re.sub(r'\( \)|□', lambda m: next(a, '?'), q)
def chain(s, where):
    """檢查 a＝b＝c 是否全部相等；回傳 (有檢查的個數, 問題)"""
    n, bad = 0, []
    # 直式算式跨行（下一行以＝開頭）接成一行
    for line in s.replace('\n＝', '＝').split('\n'):
        line = ratio(re.sub(r'^或 ', '', re.sub(r'（.*?）', '', line)))
        for seg in re.split(r'[，；：。]', line):
            for op in '＞＜':
                if seg.count(op) == 1 and '＝' not in seg:
                    x, y = map(value, seg.split(op))
                    if x is not None and y is not None:
                        n += 1
                        if (x > y) != (op == '＞') or x == y: bad.append(f'{where}不成立：{seg}')
            ok = remain(seg)
            if ok is not None:
                n += 1
                if not ok: bad.append(f'{where}餘數不對：{seg}')
                continue
            v = [(p, value(p)) for p in seg.split('＝')]; v = [x for x in v if x[1] is not None]
            for x, y in zip(v, v[1:]):
                n += 1
                if x[1] != y[1]: bad.append(f'{where}不相等：{x[0]}≠{y[0]}')
    return n, bad
def big(s):
    v = 0
    for u, k in (('兆', 10**12), ('億', 10**8), ('萬', 10**4), ('', 1)):
        m = re.match(rf'\s*(\d+)\s*{u}', s)
        if m: v += int(m[1])*k; s = s[m.end():]
    return v
def check(q):
    bad, n = [], 0; t, ans = q['題型'], q['答案']; full = q['題目']
    if t in ('是非勾選', '選擇'): return 0, []
    blanks = len(re.findall(r'\( \)|□', full)); parts = ans.split('；') if ans else []
    if blanks and t not in ('表格填寫',) and '□ ' not in full and blanks != len(parts): bad.append(f'空格 {blanks} 個，答案 {len(parts)} 個')
    if t == '定位板':
        m = re.search(r'\d+ (?:兆|億|萬)[\d 兆億萬]*', full); want = big(m[0]) if m else None
        got = int(''.join(x or '0' for x in q['opt']['定位'].split(',')))
        if want is None and (m := re.search(r'將 ?(\d+)', full)): want = int(m[1])
        n += want is not None   # 「1 個萬、3 個百」或國字數字無法自動換算，不核對
        if want is not None and want != got: bad.append(f'定位板 {got} 與題目 {want} 不符')
    if t in ('計算', '直式', '填空', '等值分數', '比大小', '應用題'):
        s = ratio(full); s = re.sub(r'^.*?[：]', '', s, flags=re.S) if t == '計算' else s
        if blanks: k, b = chain(fill(full, parts), '題目代入答案'); n += k; bad += b
        elif t in ('計算', '直式') and '⋯' not in ans and '…' not in ans:
            x, y = value(s), value(ratio(ans))
            if x is not None and y is not None:
                n += 1
                if x != y: bad.append(f'驗算 {x} ≠ 答案 {ans}')
    if q['opt'].get('解'):
        sol = q['opt']['解']; k, b = chain(sol.replace('( )', '?'), '算式'); n += k; bad += b
        nums = set(re.findall(r'\d+(?:\.\d+)?', sol))
        for x in re.findall(r'\d+(?:\.\d+)?', ans):
            if x not in nums: bad.append(f'答案的 {x} 沒有出現在算式裡')
    return n, bad

# ---------- 文字層核對 ----------
def nums(s): return re.findall(r'\d+(?:\.\d+)?', s)
def layer(a):
    """回傳 區塊內學生版文字層的全部數字字串"""
    d, r = a
    with pdfplumber.open(ROOT/d['學生檔']) as p:
        pg = p.pages[r['學生頁']-1]; cs = [c for c in pg.chars if (r['y'] or 55)-12 < c['top'] < 790]
    s = ''.join(c['text'] for c in cs)
    lines = {}
    for c in cs: lines.setdefault(round(c['top']/2), []).append(c)
    s2 = ''
    for k in sorted(lines):
        prev = None
        for c in sorted(lines[k], key=lambda c: c['x0']):
            if prev and c['x0']-prev['x1'] > 1.5: s2 += ' '
            s2 += c['text']; prev = c
        s2 += ' \n '
    return s, s2

def crop(img, box, mask, dst, text='', squash=1):
    # 座標預設是圖寬高的千分比；開頭加 @ 表示「整張圖縮成寬 780 時的像素」（和 work/<年級>/pairs 並排圖左半邊相同）
    im = Image.open(img).convert('RGB')
    f = lambda b: tuple(round(float(v)*im.width/780) for v in b[1:].split(',')) if b[0] == '@' else tuple(round(float(v)*k/1000) for v, k in zip(b.split(','), (im.width, im.height)*2))
    for m in filter(None, (mask or '').split(';')): ImageDraw.Draw(im).rectangle(f(m), fill='white')
    # 補字=@x,y,字;…：修正圖上印錯的字（x、y 是字的中心）；壓高=0.92：原圖被拉長時還原比例
    for m in filter(None, (text or '').split(';')):
        x, y, t = m[1:].split(','); k = im.width/780
        ImageDraw.Draw(im).text((float(x)*k, float(y)*k), t, fill='black', anchor='mm', font=ImageFont.truetype('/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf', round(18*k)))
    im = im.crop(f(box)); im = im.resize((im.width, round(im.height*float(squash)))) if squash != 1 else im
    im.convert('P', palette=Image.ADAPTIVE, colors=128).save(dst, optimize=True)

def main(g):
    R = json.loads((ROOT/'work'/g/'regions.json').read_text()); T, errs = parse(sorted((ROOT/'讀題稿'/g).glob('*.txt')))
    blocks = {f"{d['代碼'].replace('、','_')}_p{r['學生頁']:02d}": (d, r) for d in R for r in d['區塊']}
    errs += [f'缺題目：{b}' for b in blocks if not T.get(b)] + [f'讀題稿有、教材沒有的區塊：{b}' for b in T if b not in blocks]
    img = ROOT/'site'/'images'/g; auto, notes, data, total = [], [], {}, 0
    for old in img.glob('*_fig*.png'): old.unlink()
    with ProcessPoolExecutor() as ex: L = dict(zip(blocks, ex.map(layer, blocks.values(), chunksize=4)))
    for b, (d, r) in blocks.items():
        said = ''; 
        for q in T.get(b, []):
            o = q['opt']; qid = f"{b}_{q['題號']}"; n, bad = check(q); total += n
            auto += [(qid, x) for x in bad]
            tb = None
            if '定位' in o:
                a = [x.strip() for x in o['定位'].split(',')]
                k = len(a)
                if k not in (2, 4, 5, 8, 16): errs.append(f'{qid} 定位板應為 2、4、5、8 或 16 格')
                tb = {'欄位': PLACE[-k:], '題目列': [['']*k], '答案列': [a]}
            if '表' in o:
                tb = json.loads(o['表'])
                if any(len(x) != len(tb['欄位']) for k in ('題目列', '答案列') for x in tb.get(k, [])): errs.append(f'{qid} 表格欄數不一致')
            if not q['答案'] and not tb: errs.append(f'{qid} 沒有答案')
            figs, afigs = [], []
            for key, src, dst in (('題幹圖', 'q', figs), ('圖', 'q', figs), ('答圖', 'a', afigs)):
                box = q['題幹圖'] if key == '題幹圖' else o.get(key)
                if box:
                    name = f"{b}_figS{box.strip('@').replace(',', '-')}.png" if key == '題幹圖' else f"{qid}_fig{src}.png"
                    z = re.match(r'(.+)(@.+)', box)   # 「其他區塊編號@座標」＝借用別頁的圖（例如附件）
                    tch = bool(z) and z[1] == '教師版'   # 「教師版@座標」＝用教師版的圖當題目附圖（座標先減 800）
                    crop(img/f"{b if tch or not z else z[1]}_{'a' if tch else src}.png", z[2] if z else box, {'圖': o.get('遮'), '題幹圖': q['題幹遮'], '答圖': o.get('答遮')}[key], img/name, o.get('補字') if key == '圖' else '', o.get('壓高', 1) if key == '圖' else 1); dst.append(f'images/{g}/{name}')
            conf = o.get('確認', ''); ask = conf.startswith('？'); conf = conf.lstrip('？'); fixed = bool(re.search(r'教師版.*更正', conf))
            text = ' '.join([q['題幹'], q['題目']] + [c for row in (tb or {}).get('題目列', []) for c in row] + ((tb or {}).get('欄位', []) if '表' in o else []))
            said += ' ' + text
            raw, sp = L[b]; pool = set(nums(raw)) | set(nums(sp)); joined = raw + '\n' + sp
            miss = [x for x in nums(text) if x not in pool and x not in joined]
            if miss: auto.append((qid, '學生版文字層找不到數字：' + '、'.join(dict.fromkeys(miss))))
            item = {'id': qid, '年級': NUMCH[g[0]], '指標代碼': d['代碼'], '指標名稱': d['名稱'], '題號': q['題號'], '題型': q['題型'], '共用題幹': q['題幹'], '題目': q['題目'],
                    '表格': tb, '答案': q['答案'], '解題過程': o.get('解', ''), '答案來源': 'AI計算（教師版沒有答案）' if o.get('來源') == 'AI' else '教師版有誤，已更正' if fixed else '教師版',
                    '需附圖': bool(figs), '附圖': figs, '答案附圖': afigs, '題目原圖': f'images/{g}/{b}_q.png', '答案原圖': f'images/{g}/{b}_a.png',
                    '教材位置': {'學生版頁': r['學生頁'], '教師版頁': r['教師頁']}, '待確認': [{'類別': '請你決定' if ask else '教師版沒有答案，由 AI 計算' if o.get('來源') == 'AI' else '教師版答案有誤，已更正' if fixed else '印刷或用詞有誤，已修改', '說明': conf}] if conf else []}
            data.setdefault(d['代碼'], []).append(item)
            if conf: notes.append((item, conf))
        # 反向：文字層有、題目沒提到的多位數
        have = set(nums(said)); left = [x for x in dict.fromkeys(nums(L[b][1])) if len(x.replace('.', '')) >= 2 and x not in have and x not in said.replace(' ', '')]
        if left: auto.append((b, '文字層有、但題目裡沒有的數字：' + '、'.join(left)))
    D = ROOT/'data'/g; D.mkdir(parents=True, exist_ok=True)
    for c, items in data.items():
        ids = [i['id'] for i in items]
        if len(ids) != len(set(ids)): errs.append(f'{c} 題號重複：{[i for i in ids if ids.count(i) > 1]}')
        (D/f'{c}.json').write_text(json.dumps(items, ensure_ascii=False, indent=1))
    allq = [i for v in data.values() for i in v]
    (ROOT/'work'/g/'auto_check.txt').write_text('\n'.join(f'{a}\t{b}' for a, b in auto))
    print(f'區塊 {len(blocks)}、指標 {len(data)}、題目 {len(allq)}、自動驗算 {total} 個等式、附圖 {sum(len(i["附圖"])+len(i["答案附圖"]) for i in allq)}、待確認 {len(notes)}')
    print('錯誤：', *(errs or ['無']), sep='\n  '); print(f'自動核對提醒 {len(auto)}：', *[f'{a}  {b}' for a, b in auto], sep='\n  ')
    return allq, notes

if __name__ == '__main__': main(sys.argv[1])
