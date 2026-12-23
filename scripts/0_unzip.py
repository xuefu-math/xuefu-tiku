"""用法：python3 -I scripts/0_unzip.py <教材.zip> <年級資料夾名，如 五年級>
把壓縮檔中的 PDF 放到 教材/<年級>/{學生版,教師版}/（依資料夾名稱中的「學生」「教師」判斷）"""
import sys, zipfile, pathlib
root = pathlib.Path(__file__).resolve().parent.parent
z = zipfile.ZipFile(sys.argv[1]); n = 0
for i in z.infolist():
    if not i.filename.lower().endswith('.pdf'): continue
    kind = '教師版' if '教師' in i.filename else '學生版' if '學生' in i.filename else None
    if not kind: print('無法判斷師生版：', i.filename); continue
    out = root/'教材'/sys.argv[2]/kind/pathlib.PurePosixPath(i.filename).name
    out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(z.read(i)); n += 1
print('完成', n, '個 PDF')
