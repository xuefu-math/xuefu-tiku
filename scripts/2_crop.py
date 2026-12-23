"""用法：python3 -I scripts/2_crop.py 五年級
依 regions.json 裁切題目圖、答案圖到 site/images/<年級>/，並在 work/<年級>/pairs/ 產生並排對照圖"""
import sys, json, pathlib
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pdfplumber, pypdfium2 as pdfium
from PIL import Image, ImageDraw
ROOT = pathlib.Path(__file__).resolve().parent.parent
# 少數附圖超出一般裁切範圍時，在這裡指定裁切範圍（單位：點）與要塗白的範圍
ADJ = json.loads((ROOT/'scripts'/'裁切調整.json').read_text())
PW, PH, FOOT = 595.3, 841.9, 795   # A4 點數；頁尾頁碼位置

def trim(im, pad=12):
    a = np.asarray(im.convert('L')) < 235
    ys, xs = np.where(a.any(1))[0], np.where(a.any(0))[0]
    if len(ys) == 0: return im
    return im.crop((max(0, xs[0]-pad), max(0, ys[0]-pad), min(im.width, xs[-1]+pad), min(im.height, ys[-1]+pad)))

def drop_pageno(im, k):
    """去掉底部孤立、置中的頁碼（k＝每點像素）"""
    a = np.asarray(im.convert('L')) < 200; rows = np.where(a.any(1))[0]
    if len(rows) == 0: return im
    gaps = np.where(np.diff(rows) > 6*k)[0]
    if len(gaps) == 0: return im
    top = rows[gaps[-1]+1]; xs = np.where(a[top:].any(0))[0]
    small = rows[-1]-top < 14*k and xs[-1]-xs[0] < 22*k
    mid = abs((xs[0]+xs[-1])/2-im.width/2) < 45*k
    return im.crop((0, 0, im.width, top-1)) if small and mid else im

def save(im, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    im.convert('P', palette=Image.ADAPTIVE, colors=128).save(path, optimize=True)

def tops(path, i, y):
    """被裁切線 y 切到的文字的上緣（讓裁切線讓開，避免切字）"""
    with pdfplumber.open(path) as d:
        return [c['top'] for c in d.pages[i].chars if c['text'].strip() and c['top'] < y < c['bottom'] and c['top'] > y-16 and c['top'] > 55]

def cut(page, k, a):
    im = page.render(scale=k).to_pil().convert('RGB'); f = lambda b: tuple(int(v*k) for v in b)
    if a.get('塗白'): ImageDraw.Draw(im).rectangle(f(a['塗白']), fill='white')
    return trim(drop_pageno(im.crop(f(a['範圍'])), k))

def run(a):
    g, d = a; S = pdfium.PdfDocument(ROOT/d['學生檔']); T = pdfium.PdfDocument(ROOT/d['教師檔']); n = 0
    code = d['代碼'].replace('、', '_')
    for r in d['區塊']:
        rid = f"{code}_p{r['學生頁']:02d}"; k = 200/72
        y0 = r['y']+3 if r['y'] else 66; y0 = min([y0]+[t+2 for t in tops(ROOT/d['學生檔'], r['學生頁']-1, y0)])
        adj = ADJ.get(f'{g}/{rid}', {})
        q = cut(S[r['學生頁']-1], k, adj['q']) if 'q' in adj else trim(drop_pageno(S[r['學生頁']-1].render(scale=k).to_pil().convert('RGB').crop((int(20*k), int((y0-2)*k), int(575*k), int(FOOT*k))), k))
        save(q, ROOT/'site'/'images'/g/f'{rid}_q.png')
        t = None
        if r['教師頁']:
            x0, t0, x1, t1 = r['教師圖框']; s = T[r['教師頁']-1].get_width()/PW; s = s if s > 1.2 else 1; k2 = 220/72/s   # 少數頁面尺寸特別大
            # 有整頁大圖時裁到圖框底（去掉圖內頁碼）；否則裁到內頁頁碼上方
            top = r['教師y']+15*s if r['教師y'] else (t0+57*(t1-t0)/PH if x0 > 0 else 118*s)
            bot = t0+800*(t1-t0)/PH if x0 > 0 else 685*s
            p = T[r['教師頁']-1].render(scale=k2).to_pil().convert('RGB')
            t = trim(drop_pageno(p.crop((int(max(x0, 65*s)*k2), int(top*k2), int(min(x1, 530*s)*k2) if x0 > 0 else int(560*s*k2), int(bot*k2))), k2))
            if 'a' in adj: t = cut(T[r['教師頁']-1], k2, adj['a'])
            save(t, ROOT/'site'/'images'/g/f'{rid}_a.png')
        else: save(Image.open(ROOT/'scripts'/'無教師版.png').convert('RGB'), ROOT/'site'/'images'/g/f'{rid}_a.png')
        # 並排圖
        W = 780; f = lambda im: im.resize((W, int(im.height*W/im.width)), Image.LANCZOS)
        ims = [f(q)]+([f(t)] if t else [])
        c = Image.new('RGB', (W*len(ims)+20*(len(ims)-1), max(i.height for i in ims)), 'white')
        for j, im in enumerate(ims): c.paste(im, (j*(W+20), 0))
        o = ROOT/'work'/g/'pairs'/f'{rid}.png'; o.parent.mkdir(parents=True, exist_ok=True); c.save(o); n += 1
    return n

if __name__ == '__main__':
    g = sys.argv[1]; D = json.loads((ROOT/'work'/g/'regions.json').read_text())
    with ProcessPoolExecutor() as ex: print('裁切', sum(ex.map(run, [(g, d) for d in D])), '個區塊')
