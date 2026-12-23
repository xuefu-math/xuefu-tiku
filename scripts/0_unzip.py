"""用法：python3 -I scripts/0_unzip.py <教材.zip 或 .rar> <年級資料夾名，如 五年級>
把壓縮檔中的 PDF 放到 教材/<年級>/{學生版,教師版}/（依資料夾名稱中的「學生」「教師」判斷）
RAR 需要 bsdtar（apt-get install libarchive-tools）"""
import sys, os, zipfile, pathlib, subprocess, tempfile
root = pathlib.Path(__file__).resolve().parent.parent
def files(path):
    if zipfile.is_zipfile(path):
        z = zipfile.ZipFile(path)
        for i in z.infolist(): yield i.filename, lambda i=i: z.read(i)
    else:
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(['bsdtar', '-xf', str(pathlib.Path(path).resolve()), '-C', d], check=True, env={**os.environ, 'LC_ALL': 'C.UTF-8'})
            for p in sorted(pathlib.Path(d).rglob('*')):
                if p.is_file() and not p.is_symlink(): yield str(p.relative_to(d)), p.read_bytes
n = 0
for name, read in files(sys.argv[1]):
    if not name.lower().endswith('.pdf'): continue
    kind = '教師版' if '教師' in name else '學生版' if '學生' in name else None
    if not kind: print('無法判斷師生版：', name); continue
    out = root/'教材'/sys.argv[2]/kind/pathlib.PurePosixPath(name).name
    out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(read()); n += 1
print('完成', n, '個 PDF')
