"""用法：python3 -I scripts/6_注音字典.py <資料夾>
產生 scripts/注音字典.json＝[單字預設讀音, 詞語讀音]，給 注音規則.js 使用。
資料夾要有小麥注音（McBopomofo，MIT 授權）的 BPMFBase.txt、BPMFMappings.txt、phrase.occ、heterophony1.list：
https://github.com/openvanilla/McBopomofo/tree/master/Source/Data
讀音有誤時，修改下面的 ZD.update 或詞語表再重跑。"""
import json,sys,glob,pathlib
ROOT=pathlib.Path(__file__).resolve().parent.parent; M=sys.argv[1].rstrip('/')+'/'
D={}
for l in open(M+'BPMFBase.txt'):
    p=l.split()
    if len(p)>4 and p[4]=='big5' and len(p[0])==1 and '\u4e00'<=p[0]<='\u9fff': D.setdefault(p[0],[]).append(p[1])
H={}
for l in open(M+'heterophony1.list'):
    p=l.split()
    if len(p)==2: H[p[0]]=p[1]
occ={}
for l in open(M+'phrase.occ'):
    p=l.split()
    if len(p)==2:
        try: occ[p[0]]=int(p[1])
        except: pass
ZD={c:H.get(c) or r[0] for c,r in D.items()}
keep=sorted(D,key=lambda c:-occ.get(c,0))[:5500]
used=set(''.join(json.dumps(json.load(open(f)),ensure_ascii=False) for f in glob.glob(str(ROOT/'data'/'*'/'*.json'))))
ZD={c:ZD[c] for c in D if c in set(keep)|used}
cand=[]
BAN={'大家','獨角','比比','空白','比比看','和美'}
for l in open(M+'BPMFMappings.txt'):
    p=l.split()
    w,z=p[0],p[1:]
    if not set(w)&set('一不的個數共') and w not in BAN and 2<=len(w)<=5 and len(z)==len(w) and all(c in ZD for c in w) and any(ZD[c]!=y for c,y in zip(w,z)): cand.append((occ.get(w,0),w,z))
print(len(ZD),len(cand),[c for c in used if '\u4e00'<=c<='\u9fff' and c not in ZD],file=sys.stderr)
cand.sort(key=lambda x:-x[0])
ZP={}
for o,w,z in cand[:4500]: ZP.setdefault(w,' '.join(z))
ZP={w:z.replace('ㄇㄛ˙','ㄇㄜ˙').replace('ㄕㄜˊ ㄇㄜ˙','ㄕㄣˊ ㄇㄜ˙').replace('ㄗㄜˇ ㄇㄜ˙','ㄗㄣˇ ㄇㄜ˙').replace('ㄅㄧˇ ㄐㄧㄠˇ','ㄅㄧˇ ㄐㄧㄠˋ') for w,z in ZP.items()}
ZD.update({'麼':'ㄇㄜ˙','嗎':'ㄇㄚ˙','較':'ㄐㄧㄠˋ','鋪':'ㄆㄨ','呢':'ㄋㄜ˙','吧':'ㄅㄚ˙','個':'ㄍㄜ˙','和':'ㄏㄢˋ','數':'ㄕㄨˋ'})
for l in '''什麼 ㄕㄣˊ ㄇㄜ˙
怎麼 ㄗㄣˇ ㄇㄜ˙
為什麼 ㄨㄟˋ ㄕㄣˊ ㄇㄜ˙
比較 ㄅㄧˇ ㄐㄧㄠˋ
個位 ㄍㄜˋ ㄨㄟˋ
和平 ㄏㄜˊ ㄆㄧㄥˊ
數數 ㄕㄨˇ ㄕㄨˇ
數數看 ㄕㄨˇ ㄕㄨˇ ㄎㄢˋ
數一數 ㄕㄨˇ ㄧˋ ㄕㄨˇ
數看 ㄕㄨˇ ㄎㄢˋ
一數 ㄧˋ ㄕㄨˇ
往右數 ㄨㄤˇ ㄧㄡˋ ㄕㄨˇ
往左數 ㄨㄤˇ ㄗㄨㄛˇ ㄕㄨˇ
數到 ㄕㄨˇ ㄉㄠˋ
數起 ㄕㄨˇ ㄑㄧˇ
大家 ㄉㄚˋ ㄐㄧㄚ
空白 ㄎㄨㄥˋ ㄅㄞˊ
空格 ㄎㄨㄥˋ ㄍㄜˊ
填空 ㄊㄧㄢˊ ㄎㄨㄥˋ
最長 ㄗㄨㄟˋ ㄔㄤˊ
多長 ㄉㄨㄛ ㄔㄤˊ
周長 ㄓㄡ ㄔㄤˊ
倒在 ㄉㄠˋ ㄗㄞˋ
獨角仙 ㄉㄨˊ ㄐㄧㄠˇ ㄒㄧㄢ
星星 ㄒㄧㄥ ㄒㄧㄥ˙'''.split('\n'):
    w,*z=l.split(); ZP[w]=' '.join(z)
json.dump([ZD,ZP],open(ROOT/'scripts'/'注音字典.json','w'),ensure_ascii=False,separators=(',',':'))
