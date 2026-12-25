// This module is embedded in the existing UI closure, including the sandboxed DSH panel.
const metadata=new Map(),ranking=new Map(), panel=Boolean(window.shanhaiHost);
const flags={si:true,refs:false,expand:true,topics:false};
let matchesNow=null, proof=new Map(), requestNumber=0, timer=0, controller, settings, preview;
let previousSort='new', activeQuery=false, checkTimer;
const primaryLabel=id=>id==='kimi'?'Kimi':'DeepSeek';
function queryWords(){
 const text=folded($('query').value).trim().replace(/[“”]/g,'"');
 if(Boolean(text)!==activeQuery){
  activeQuery=Boolean(text);
  if(text){previousSort=$('sort').value;$('sort').value='relevance';}
  else $('sort').value=previousSort;
  $('sort').options[0].hidden=!activeQuery;
 }
 return Array.from(text.matchAll(/"([^"]+)"|([^\s"]+)/g),m=>m[1]||m[2]);
}
function queryMatch(p,words){
 if(!metadata.has(p.id))metadata.set(p.id,folded([title(p),p.title_zh,p.abstract_zh,p.abstract_en,p.category,p.year,p.journal,p.journal_abbr,p.doi,p.arxiv_id,...(p.authors||[]),...themes(p),...software(p),...p.docs.map(d=>d.path)].join('\n')));
 const text=metadata.get(p.id);
 const direct=words.every(w=>text.includes(w));
 const hit=matchesNow?.matches[p.id],related=matchesNow?.topics[p.id]||0;
 const meta=direct||matchesNow?.terms.someGroups?.(text);
 if(!meta&&hit===undefined&&!related)return false;
 const exact=folded(title(p)+' '+p.title_zh).includes(words.join(' '));
 ranking.set(p.id,(exact?65:0)+(meta?22:0)+(direct?5:0)+(hit===undefined?0:12+Math.min(35,hit))+related*12);
 return true;
}
function setHint(){
 const mode=$('area').value;
 $('ask').hidden=mode!=='ai';
 $('query').placeholder=mode==='quick'?T('题名、期刊、摘要、DOI','Title, journal, abstract, DOI'):
 mode==='ai'?T('回车发送问题给 ','Send query on Enter to ')+primaryLabel(settings?.provider):
 T('搜索题录、摘要或 PDF 全文','Search records, abstracts and PDF text');
}
function feedback(text=''){
 $('search-info').hidden=!text;$('query-status').textContent=text;
 $('explain').hidden=!matchesNow?.groups?.length;
 $('analyze').hidden=!matchesNow?.ai||!Object.keys(matchesNow.matches).length;
}
async function api(op,data={},signal){
 if(panel)return window.shanhaiHost.send('lookup',{data:{op,request:data}});
 let res;
 try{
  res=await fetch('http://127.0.0.1:'+lib.port+'/action/search/'+op,{
    method:'POST',headers:{'X-Library-Token':lib.token},body:JSON.stringify(data),signal
  });
 }catch{throw Error(T('请先运行 open-library.cmd。','Start open-library.cmd first.'));}
 if(!res.ok)throw Error(res.status===400?(await res.text()).slice(0,200):T('服务不可用，请重启文献库。','Restart the local service.'));
 return res.json();
}
function insertEvidence(row,p){
 if(!matchesNow)return;
 const box=node('div','hit');
 if(Object.hasOwn(matchesNow.matches,p.id)){
  box.dataset.pid=p.id;
  if(proof.has(p.id))paint(box,proof.get(p.id));
 }else box.textContent=matchesNow.topics[p.id]?T('相近主题','Related topic'):T('题录或摘要匹配','Record or abstract');
 row.append(box);
}
function paint(box,items){
 box.replaceChildren();
 for(const hit of items){
  if(!byId.get(box.dataset.pid)?.docs.some(d=>d.id===hit.doc&&!d.missing))continue;
  const label=(hit.si?'SI':T('正文','PDF'))+(hit.refs?T(' · 参考文献',' · References'):'')+
      T(' · 第 '+hit.page+' 页',' · p. '+hit.page)+(hit.ocr?' · OCR':'')+' ↗';
  const line=node('div'),link=node(panel?'button':'a','',label);
  if(panel){
   link.title=T('用本地阅读器打开文件','Open document in reader');
   link.onclick=()=>call('open',{id:hit.doc}).catch(e=>notice(e.message));
  }else{
   link.href='http://127.0.0.1:'+lib.port+'/pdf/'+hit.doc+'#page='+hit.page;
   link.target='_blank';link.rel='noopener noreferrer';
  }
  line.append(link);
  for(const [n,s] of hit.text.split(/[\x02\x03]/).entries())line.append(n%2?node('mark','',s):document.createTextNode(s));
  box.append(line);
 }
}
async function fillEvidence(){
 const currentResult=matchesNow;
 if(!currentResult)return;
 const ids=Array.from($('list').querySelectorAll('[data-pid]'),e=>e.dataset.pid).filter(id=>!proof.has(id));
 if(!ids.length)return;
 try{
  const batch=await api('evidence',{key:currentResult.key,ids,...(panel?{criteria:currentResult.criteria}:{})});
  if(matchesNow!==currentResult)return;
  for(const id of ids)proof.set(id,batch[id]||[]);
  for(const box of $('list').querySelectorAll('[data-pid]'))if(proof.has(box.dataset.pid))paint(box,proof.get(box.dataset.pid));
 }catch(e){if(matchesNow===currentResult)feedback(e.message);}
}
function showHits(data,req,ai){
 const groups=data.groups.map(group=>group.map(folded));
 matchesNow={...data,ai,criteria:req,terms:{someGroups:text=>groups.length&&groups.every(g=>g.some(v=>text.includes(v)))}};
 proof=new Map();
 $('plan').textContent=data.groups.map(group=>group.join(' / ')).join('  +  ');
 refresh(true);
 const timing=data.cached?T('已缓存','Cached'):data.ms+' ms';
 const prefix=ai?primaryLabel(req.provider)+T(' 已扩展检索词 · ',' expanded terms · '):
 $('area').value==='ai'?T('回车发送问题给 ','Enter to send query to ')+primaryLabel(settings?.provider)+' · ':'';
 const documents=papers.reduce((sum,p)=>sum+p.docs.filter(d=>!d.missing).length,0);
 feedback(prefix+(data.indexed<documents?data.indexed+'/'+documents+' PDF · ':'')+T('本地匹配 ','Local search ')+timing);
}
async function searchNow(submit=false){
 const q=$('query').value.trim(),mode=$('area').value,ai=submit&&mode==='ai';
 clearTimeout(timer);controller?.abort();controller=new AbortController();
 const seq=++requestNumber,signal=controller.signal;
 $('ask').disabled=false;$('plan').hidden=true;
 if(!ai||matchesNow?.criteria.q!==q){matchesNow=null;proof=new Map();}
 feedback();
 if(!q||mode==='quick'){refresh(true);return;}
 const req={q,...flags};
 try{
  if(ai){
   if(!settings){await configure();return;}
   const provider=settings.provider,profile=settings.providers[provider];
   if(!profile.saved&&!profile.env){await configure();return;}
   Object.assign(req,{provider,model:profile.model,topics:true});
   $('ask').disabled=true;
  }
  feedback(ai?T('正在扩展检索词…','Expanding search terms…'):T('正在检索 PDF…','Searching PDFs…'));
  const promise=api(ai?'expand':'find',req,signal);
  if(!matchesNow)refresh(true);
  const data=await promise;
  if(seq===requestNumber)showHits(data,req,ai);
 }catch(e){
  if(seq!==requestNumber)return;
  if(ai&&!matchesNow){
   try{
    const fallback=await api('find',{q,...flags},signal);
    if(seq===requestNumber)showHits(fallback,{q,...flags},false);
   }catch{}
  }
  if(seq===requestNumber)feedback((matchesNow?T('保留本地结果。','Showing local results. '):T('仅查题录和摘要。','Metadata only. '))+e.message);
 }finally{if(seq===requestNumber)$('ask').disabled=false;}
}
async function coverage(op='status',ocr=false){
 const s=await api(op,{ocr});
 settings=s.ai;setHint();
 $('coverage').textContent=(s.running?T('更新中 · ','Updating · '):'')+s.indexed+' PDF · '+s.pages+T(' 页',' pages')+
  (s.errors?' · '+s.errors+T(' 份读取失败',' failed'):'')+(s.scans?' · OCR '+s.ocr+'/'+s.scans:'')+
  (!s.available?T(' · 用独立版 enable-search.cmd 创建索引',' · Build with enable-search.cmd in the standalone app'):'')+
  (s.failed?T(' · 更新失败',' · Update failed'):'');
 $('index-actions').hidden=panel||!s.available;
 $('reindex').disabled=$('ocr').disabled=s.running;
 clearTimeout(checkTimer);
 if(s.running&&$('find-settings').open)checkTimer=setTimeout(()=>coverage().catch(e=>$('coverage').textContent=e.message),2000);
}
function keyFields(){
 const cfg=settings.providers[$('provider').value];
 $('secret').value='';$('model').value=cfg.model;$('forget').hidden=!cfg.saved;
 $('key-note').textContent=cfg.saved?T('密钥已加密保存。留空不变。','Encrypted key saved. Leave blank to keep.'):
  cfg.env?T('正在使用环境变量','Using environment variable'):T('可使用环境变量。仅 Windows 支持加密保存。','Environment variables supported. Encrypted storage requires Windows.');
}
async function configure(){
 for(const key of Object.keys(flags))$('include-'+key).checked=flags[key];
 $('config-error').textContent='';$('provider-box').hidden=true;$('index-actions').hidden=true;
 $('save-config').disabled=true;$('find-settings').showModal();
 try{
  await coverage();
  if(!panel){$('provider-box').hidden=false;$('provider').value=settings.provider;keyFields();}
 }catch(e){$('coverage').textContent=e.message;}
 finally{$('save-config').disabled=false;}
}
async function persistSearch(clear=false){
 try{
  if(!$('provider-box').hidden){
   const provider=$('provider').value,secret=clear?'':$('secret').value.trim(),model=$('model').value.trim();
   if(clear||secret||settings.provider!==provider||settings.providers[provider].model!==model){
    settings=await api('settings',{provider,secret,model,clear});
    if(clear){keyFields();return;}
   }
  }
  for(const key of Object.keys(flags))flags[key]=$('include-'+key).checked;
  if(!panel)save('search',flags);
  $('find-settings').close();setHint();searchNow();
 }catch(e){$('config-error').textContent=e.message;}
}
function review(){
 if(!matchesNow?.ai)return;
 const visible=shown.slice((page-1)*pageSize,page*pageSize).filter(p=>proof.get(p.id)?.length);
 const marked=visible.filter(p=>chosen.has(p.id));
 const rows=(marked.length?marked:visible).slice(0,8);
 if(!rows.length){feedback(T('当前页暂无可分析的片段。','No excerpts on this page.'));return;}
 const {q,provider,model}=matchesNow.criteria;
 const items=rows.map(p=>(title(p).slice(0,250)+' · '+proof.get(p.id).map(e=>(e.si?'SI ':'')+'p. '+e.page+' '+e.text.replace(/[\x02\x03]/g,'')).join(' ')).slice(0,1300));
 preview={q,provider,model,items};
 $('destination').textContent=T('将向 '+primaryLabel(provider)+' 发送勾选的片段和问题，可能产生费用。','The checked excerpts and question will be sent to '+primaryLabel(provider)+'. Charges may apply.')+' '+q;
 $('items').replaceChildren();$('answer').textContent='';
 items.forEach((s,i)=>{
  const label=node('label'),box=node('input');box.type='checkbox';box.checked=marked.length>0||i<3;
  label.append(box,document.createTextNode(s));$('items').append(label);
 });
 $('confirm-send').disabled=false;$('deep').showModal();
}
async function analyze(){
 const view=preview;
 const items=view.items.filter((_,i)=>$('items').children[i].firstChild.checked);
 if(!items.length)return;
 $('confirm-send').disabled=true;$('answer').textContent=T('分析中…','Analyzing…');
 try{
  const result=await api('analyze',{...view,items,allowExcerpts:true});
  if(view!==preview)return;
  $('items').replaceChildren(...items.map((s,i)=>node('p','',('['+(i+1)+'] '+s))));
  $('answer').textContent=result.answer;
 }catch(e){if(view===preview){$('answer').textContent=e.message;$('confirm-send').disabled=false;}}
}
function bindSearch(){
 if(panel)$('area').querySelector('[value=ai]').remove();
 else{
  const saved=load('search',{});
  for(const key of Object.keys(flags))if(typeof saved[key]==='boolean')flags[key]=saved[key];
  coverage().catch(()=>{});
 }
 setHint();
 $('area').onchange=()=>{setHint();searchNow();$('query').focus();};
 $('query').oninput=e=>{
  if(e.isComposing)return;
  requestNumber++;controller?.abort();clearTimeout(timer);
  $('ask').disabled=false;timer=setTimeout(()=>searchNow(),panel?320:125);
 };
 $('query').onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing&&!$('ask').disabled){e.preventDefault();searchNow(true);}};
 $('ask').onclick=()=>searchNow(true);
 $('explain').onclick=()=>{$('plan').hidden=!$('plan').hidden;};
 $('preferences').onclick=configure;
 $('provider').onchange=keyFields;
 $('save-config').onclick=()=>persistSearch();
 $('forget').onclick=()=>persistSearch(true);
 $('find-settings').onclose=()=>{clearTimeout(checkTimer);$('secret').value='';};
 for(const b of document.querySelectorAll('[data-close]'))b.onclick=()=>b.closest('dialog').close();
 for(const key of ['ocr','reindex'])$(key).onclick=()=>coverage('update',key==='ocr').catch(e=>$('coverage').textContent=e.message);
 $('analyze').onclick=review;
 $('confirm-send').onclick=analyze;
 $('deep').onclose=()=>{preview=null;};
}
