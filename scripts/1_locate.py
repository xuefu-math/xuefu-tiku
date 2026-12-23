"""用法：python3 -I scripts/1_locate.py 五年級
找出每份教材的「小試身手」區塊，並對齊教師版頁碼，寫出 work/<年級>/regions.json"""
import sys, re, json, pathlib, collections
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pdfplumber, pypdfium2 as pdfium
from PIL import Image
ROOT = pathlib.Path(__file__).resolve().parent.parent

def parse(name):
    """檔名 → 代碼、名稱"""
    s = re.sub(r'[(（](學生|教師)[版用][)）]$', '', pathlib.Path(name).stem).strip()
    s = re.sub(r'^([A-Z]+-\d+-\d+-\d+)[~～](?=\d)', r'\1、', s)   # 「NC-1-2-1~2」視同「NC-1-2-1、2」
    m = re.match(r'([A-Z]+-\d+-\d+-\d+(?:、\d+)?)\s*(\(同.*?\)|\(.*?\))?[ _]*(.*)', s)
    code, name = m[1], m[3].strip(' _。') if m[3].count('。') < 2 else m[3].strip(' _')
    # 同一指標分成多份教材，如「…(年齡問題)」→ 代碼 NC-6-9-1_年齡問題
    k = re.search(r'[(（]([^()（）]{1,6}問題)[)）]$', name)
    return (f'{code}_{k[1]}', f'{k[1]}：{name[:k.start()].strip()}') if k else (code, name)

# 沒有橫幅、教師版說明也沒提到的接續頁，看縮圖總覽發現後記在這裡：{"年級/代碼": [學生版頁碼]}
# 負數＝這一頁不是小試身手（誤抓），要排除
MORE = json.loads((ROOT/'scripts'/'補充區塊.json').read_text())

def is_banner(im):
    w, h = im['x1']-im['x0'], im['bottom']-im['top']
    if im['srcsize'][0] in (1472, 1558, 1589, 1594, 1600) and 110 <= im['srcsize'][1] <= 120: return 450 < w < 535 and 33 < h < 42   # 二、三年級較扁的橫幅
    if tuple(im['srcsize']) == (688, 71): return 500 < w < 525 and 50 < h < 56   # 二年級
    if 270 < im['srcsize'][0] < 305 and 88 < im['srcsize'][1] < 91: return 98 < w < 110 and 31 < h < 35 and im['x0'] < 90   # 只有鉛筆和標題、不含紫線的橫幅
    if tuple(im['srcsize']) == (1096, 124) and 57 <= h < 60: return True
    return 405 < w < 535 and 40 < h < 57 and 1040 < im['srcsize'][0] < 1135

def teacher_banner(page):
    """在教師版影像上找小試身手橫幅的紫色長線，回傳 y（點）"""
    a = np.asarray(page.render(scale=2).to_pil().convert('RGB')).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    c = ((b > g+25) & (b > r+5) & (r > g) & (g < 175)).sum(1)
    out = []
    for y in np.where(c > .45*a.shape[1])[0]/2:
        if 60 < y < 780 and (not out or y-out[-1] > 20): out.append(float(y))
    return out

def purple(page, lo, hi, want=None, x=(80, 520)):
    """在 lo～hi（點）之間找橫跨大半頁的紫色細線（橫幅右側的線）；影像顏色較淡的頁面也適用"""
    a = np.asarray(page.render(scale=2).to_pil().convert('RGB')).astype(int)[int(max(lo, 60)*2):int(hi*2), x[0]*2:x[1]*2]
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    c = ((b > g+15) & (r > g+5) & (b > r) & (g < 190)).sum(1)
    ys = np.where(c > .5*a.shape[1])[0]/2+max(lo, 60)
    if len(ys) == 0: return 0
    return float(min(ys, key=lambda v: abs(v-want)) if want else ys[0])

def gray(page, box=None):
    im = page.render(scale=.5).to_pil().convert('L')
    if box: im = im.crop(tuple(int(v*.5) for v in box))
    a = np.asarray(im.resize((120, 170), Image.BILINEAR)).astype(float)
    return (a-a.mean())/(a.std()+1e-6)

def flat(page): return re.sub(r'\s', '', page.get_textpage().get_text_range())

def run(a):
    sf, tf = a
    code, name = parse(sf)
    S, T = pdfium.PdfDocument(sf), pdfium.PdfDocument(tf)
    warn = []
    # 教師版教材頁＝幾乎沒有文字的頁（說明頁文字很多）；若有整頁大圖則取圖框
    tpages, boxes = [], {}
    with pdfplumber.open(tf) as d:
        for i, g in enumerate(d.pages):
            if i >= 1 and len(flat(T[i])) < 90:
                big = [m for m in g.images if m['bottom']-m['top'] > 500]
                m = max(big, key=lambda m: m['bottom']-m['top']) if big else None
                tpages.append(i); boxes[i] = [m['x0'], m['top'], m['x1'], m['bottom']] if m else [0, 60, g.width, 790]
            g.close()
    timg = {i: gray(T[i], boxes[i]) for i in tpages}
    simg = {i: gray(S[i]) for i in range(1, len(S)) if i < len(S)-1 or '學生學習扶助教材' not in flat(S[i])}   # 不含封面、封底
    # 順序對齊：學生頁與教師頁都只能往後走，取總相似度最高者
    si = sorted(simg); C = np.array([[float((simg[i]*timg[t]).mean()) for t in tpages] for i in si])
    D = np.zeros((len(si)+1, len(tpages)+1))
    for x in range(1, len(si)+1):
        for y in range(1, len(tpages)+1):
            D[x, y] = max(D[x-1, y], D[x, y-1], D[x-1, y-1]+C[x-1, y-1]+.05)
    match, x, y = {}, len(si), len(tpages)
    while x and y:
        if D[x, y] == D[x-1, y]: x -= 1
        elif D[x, y] == D[x, y-1]: y -= 1
        else: match[si[x-1]] = tpages[y-1]; x -= 1; y -= 1
    back = {t: i for i, t in match.items()}
    more = MORE.get(f'{pathlib.Path(sf).parts[-3]}/{code}', []); skip = {-n-1 for n in more if n < 0}
    banners = []
    with pdfplumber.open(sf) as d:
        for i, g in enumerate(d.pages[1:], 1):
            b = [m for m in g.images if is_banner(m) and (m['x1']-m['x0'] > 475 or m['srcsize'][0] > 1400 or m['srcsize'][0] < 305 or purple(S[i], m['top'], m['bottom']))]
            if b and i not in skip: banners.append((i, min(m['top'] for m in b), min(m['bottom'] for m in b)))
            if len(b) > 1 and max(m['top'] for m in b)-min(m['top'] for m in b) > 60:
                warn.append(f'學生版第{i+1}頁有多個橫幅')
            g.close()
    # 說明頁提到小試身手 → 對應其前一張教材頁
    noted = set()
    for i in range(len(T)):
        if '小試身手' in flat(T[i]):
            prev = [t for t in tpages if t < i]
            if prev: noted.add(prev[-1])
    # 教師版橫幅：依順序與學生版橫幅一一配對
    tb = [(i, y) for i in range(1, len(T)-1) for y in teacher_banner(T[i])]
    if len(tb) != len(banners): warn.append(f'橫幅數量不符：學生版{len(banners)}、教師版{len(tb)}')
    pair = {b[0]: t for b, t in zip(banners, tb)} if len(tb) == len(banners) else {}
    if f'{pathlib.Path(sf).parts[-3]}/{code}' in MORE.get('教師版檔案錯誤', []): match, pair, back, noted = {}, {}, {}, set(); warn.append('教師版檔案錯誤，不使用')
    regs = []
    def add(i, kind, y):
        t, ty = pair[i] if kind == '橫幅' and i in pair else (match.get(i), 0)
        if not y:   # 橫幅由零碎圖片組成時，改用紫色線找位置
            v = purple(S[i], 60, 780, x=(150, 530)); y = v+20 if v else 0
        if y and not ty and t is not None and boxes.get(t, [0])[0] > 0:
            _, t0, _, t1 = boxes[t]; e = t0+(y-20)*(t1-t0)/842; ty = purple(T[t], e-70, e+70, e)
        if t is not None and t not in timg:
            timg[t] = gray(T[t]); boxes[t] = [0, 60, 595, 790]
        regs.append(dict(學生頁=i+1, 類型=kind, y=y, 教師頁=None if t is None else t+1,
            相似度=round(float((simg[i]*timg[t]).mean()), 3) if t is not None else 0,
            教師圖框=boxes.get(t), 教師y=ty, 說明有提到=t in noted))
        if t is None: warn.append(f'學生版第{i+1}頁對不到教師版頁')
    for i, t, b in banners: add(i, '橫幅', b)
    got = {r['教師頁']-1 for r in regs if r['教師頁']}
    # 有說明、無橫幅 → 反查學生頁（接續頁候選）
    for t in sorted(noted-got):
        if back.get(t) in skip: continue
        if t in back: add(back[t], '接續頁候選', 0)
        else: warn.append(f'教師版第{t+1}頁說明有小試身手，但對不到學生頁')
    for n in more:
        if n > 0 and n not in [r['學生頁'] for r in regs]: add(n-1, '接續頁補充', 0)
    if not banners: warn.append('找不到任何小試身手橫幅')
    regs.sort(key=lambda r: r['學生頁'])
    full = parse(tf)[1]   # 學生版檔名漏字時（如 NC-1-1-4 少了「100」），採用教師版檔名
    if full != name and full.endswith(name): name = full
    return dict(代碼=code, 名稱=name, 學生檔=str(pathlib.Path(sf).relative_to(ROOT)), 教師檔=str(pathlib.Path(tf).relative_to(ROOT)),
                學生頁數=len(S), 區塊=regs, 警告=warn)

if __name__ == '__main__':
    g = sys.argv[1]; base = ROOT/'教材'/g
    for k in ('學生版', '教師版'):
        dup = [c for c, n in collections.Counter(parse(p.name)[0] for p in (base/k).glob('*.pdf')).items() if n > 1]
        if dup: sys.exit(f'!! {k}有多份檔案用同一個代碼，會互相覆蓋：{dup}')
    idx = {k: {parse(p.name)[0]: str(p) for p in (base/k).glob('*.pdf')} for k in ('學生版', '教師版')}
    for c in sorted(set(idx['學生版']) ^ set(idx['教師版'])): print('!! 缺少成對的檔案：', c)
    codes = sorted(set(idx['學生版']) & set(idx['教師版']), key=lambda c: [int(x) if x.isdigit() else x for x in re.split(r'[-、_]', c)])
    with ProcessPoolExecutor() as ex: out = list(ex.map(run, [(idx['學生版'][c], idx['教師版'][c]) for c in codes]))
    (ROOT/'work'/g).mkdir(parents=True, exist_ok=True)
    (ROOT/'work'/g/'regions.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    cnt = collections.Counter(r['類型'] for d in out for r in d['區塊']); print(len(out), '個指標', dict(cnt))
    for d in out:
        print(d['代碼'], d['名稱'][:18], *[f"S{r['學生頁']}/T{r['教師頁']}{'*' if r['類型']!='橫幅' else ''}({r['相似度']})" for r in d['區塊']], *d['警告'])
