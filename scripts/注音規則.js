/* 國字 → 注音。ZD＝單字預設讀音；ZP＝詞語讀音（最長詞優先）；另處理「一、不」變調。
   題目裡寫「長{ㄓㄤˇ}」可以指定某個字的讀音。build 時併入網頁。 */
const ZH=/[\u4e00-\u9fff]/;
const zyTone=z=>z.endsWith('˙')?5:z.endsWith('ˊ')?2:z.endsWith('ˇ')?3:z.endsWith('ˋ')?4:1;
function zhuyin(text){
 const cs=[...text],r=cs.map(()=>''),set=[];
 for(let i=0;i<cs.length;){
  if(!ZH.test(cs[i])){i++;continue}
  let n=1;
  for(let k=Math.min(8,cs.length-i);k>1;k--){const p=ZP[cs.slice(i,i+k).join('')];if(p){p.split(' ').forEach((z,j)=>{r[i+j]=z});n=k;break}}
  if(n===1)r[i]=ZD[cs[i]]||'';
  i+=n}
 cs.forEach((c,i)=>{if(set[i]||(c!=='一'&&c!=='不'))return;
  const a=cs[i-1]||'',b=cs[i+1]||'';let t=r[i+1]?zyTone(r[i+1]):0;if(b==='個')t=4;
  if(c==='不')r[i]=t===4?'ㄅㄨˊ':'ㄅㄨˋ';
  else r[i]=!t||/[第之十百千]/.test(a)||/[二三四五六七八九十月和合]/.test(b)||(/[期圖]/.test(a)&&/[中是的]/.test(b))?'ㄧ':t===4?'ㄧˊ':'ㄧˋ'});
 return r}
const ZFIX=/([\u4e00-\u9fff])\{([\u3105-\u3129ˊˇˋ˙]+)\}/g;
/* 聲調和「ㄧ」用畫的，每台電腦看起來都一樣 */
const ZT={'ˊ':'M15 85L85 15','ˇ':'M10 25L50 80L90 25','ˋ':'M15 15L85 85'};
const zPart=x=>x==='ㄧ'?'<svg class="zi" viewBox="0 0 100 73"><path d="M12 36H88"/></svg>':`<b>${x}</b>`;
/* 把 rich() 產生的 HTML 加上注音；標點和前一個字綁在一起，避免落在行首 */
function zyHtml(h){const own=[];h=h.replace(ZFIX,(m,c,z)=>{own.push(z);return c+'\u0001'});
 const tk=h.match(/<[^>]*>|&#?\w+;|[^]/gu)||[],ix=[];let plain='';const mark=[];
 tk.forEach((t,i)=>{if(t==='\u0001'){mark[plain.length-1]=own.shift();return}if(t[0]==='<'&&t.length>1)return;ix[i]=plain.length;plain+=t.length>1&&t[0]==='&'?'.':t.length>1?'.':t});
 const r=zhuyin(plain);let o='',g='',has=false;const end=()=>{o+=has?`<span class="nb">${g}</span>`:g;g='';has=false};
 tk.forEach((t,i)=>{if(t==='\u0001')return;const k=ix[i],z=k===undefined?'':mark[k]||r[k];
  if(z){if(has)end();const d=z.replace(/[ˊˇˋ˙]/,''),n=z.replace(/[^ˊˇˋ˙]/g,'');
   g+=`<span class="zy">${t}<span class="zs" aria-hidden="true">${n==='˙'?'<svg class="z0" viewBox="0 0 10 10"><circle cx="5" cy="5" r="4.5"/></svg>':''}${[...d].map(zPart).join('')}${n&&n!=='˙'?`<svg class="zt" viewBox="0 0 100 100"><path d="${ZT[n]}"/></svg>`:''}</span></span>`;has=true}
  else if(has&&/^[，。、；：？！」』）》)]$/.test(t))g+=t;
  else if(/^[「『（《]$/.test(t)){end();g=t}
  else{end();o+=t}});
 end();return o}
