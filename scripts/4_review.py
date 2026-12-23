"""用法：python3 -I scripts/4_review.py 五年級
產生 校對頁_<年級>.html（單一檔案、圖片內嵌，直接用瀏覽器開）與 待確認清單_<年級>.md"""
import sys, json, base64, io, re, pathlib
from concurrent.futures import ProcessPoolExecutor
from PIL import Image
ROOT = pathlib.Path(__file__).resolve().parent.parent
CATS = ['請你決定', '教師版沒有答案，由 AI 計算', '教師版答案有誤，已更正', '印刷或用詞有誤，已修改']

def b64(p):
    im = Image.open(ROOT/'site'/p).convert('RGB')
    if im.width > 1100: im = im.resize((1100, round(im.height*1100/im.width)), Image.LANCZOS)
    f = io.BytesIO(); im.save(f, 'WEBP', quality=62, method=4); return p, 'data:image/webp;base64,'+base64.b64encode(f.getvalue()).decode()

def main(g):
    codes = [d['代碼'] for d in json.loads((ROOT/'work'/g/'regions.json').read_text())]
    Q = [q for c in codes for q in json.loads((ROOT/'data'/g/f'{c}.json').read_text())]
    paths = sorted({p for q in Q for p in [q['題目原圖'], q['答案原圖'], *q['附圖'], *q['答案附圖']]})
    with ProcessPoolExecutor() as ex: IM = dict(ex.map(b64, paths, chunksize=8))
    js = lambda o: json.dumps(o, ensure_ascii=False).replace('</', '<\\/')
    h = (ROOT/'scripts'/'review_template.html').read_text().replace('__GRADE__', g).replace('__CATS__', js(CATS)).replace('__Q__', js(Q)).replace('__IM__', js(IM))
    out = ROOT/f'校對頁_{g}.html'; out.write_text(h)
    L = [f'# {g}待確認清單', '', f'共 {len(Q)} 題，其中 {sum(bool(q["待確認"]) for q in Q)} 題需要你看一下。原圖請在「校對頁_{g}.html」用題目編號搜尋，或勾選「只看待確認」。', '']
    for i, c in enumerate(CATS, 1):
        it = [(q, w) for q in Q for w in q['待確認'] if w['類別'] == c]
        L += [f'## {i}. {c}（{len(it)} 題）', '', '| 題目編號 | 題目 | 目前答案 | 說明 |', '|---|---|---|---|']
        f = lambda s: re.sub(r'\s*\n\s*', '<br>', s).replace('|', '\\|')
        L += [f"| {q['id']} | {f(q['題目'])} | {f(q['答案'])} | {f(w['說明'])} |" for q, w in it] + ['']
    (ROOT/f'待確認清單_{g}.md').write_text('\n'.join(L)); print(out.name, round(out.stat().st_size/1e6, 1), 'MB')
if __name__ == '__main__': main(sys.argv[1])
