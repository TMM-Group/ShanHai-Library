// This module is embedded in the existing UI closure, including the sandboxed DSH panel.
const metadata=new Map(),ranking=new Map(), panel=Boolean(window.shanhaiHost);
const flags={si:true,refs:false,expand:true,topics:false,samePage:false,enhanced:true};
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
 if(matchesNow?.authoritative){
  if(!Object.hasOwn(matchesNow.matches,p.id))return false;
  ranking.set(p.id,matchesNow.matches[p.id]);return true;
 }
 if(matchesNow){
  const hit=matchesNow.matches[p.id],similar=matchesNow.topics[p.id]||0,meta=matchesNow.metaIds.has(p.id);
  if(hit===undefined&&!similar&&!meta)return false;
  ranking.set(p.id,(matchesNow.boosts?.[p.id]||0)+(meta?22:0)+(hit===undefined?0:12+Math.min(35,hit))+similar*12);
  return true;
 }
 if(!metadata.has(p.id))metadata.set(p.id,folded([title(p),p.title_zh,p.abstract_zh,p.abstract_en,p.category,p.year,p.journal,p.journal_abbr,p.doi,p.arxiv_id,...(p.authors||[]),...themes(p),...software(p),...p.docs.map(d=>d.path)].join('\n')));
 const text=metadata.get(p.id);
 const direct=words.every(w=>text.includes(w));
 if(!direct)return false;
 const exact=folded(title(p)+' '+p.title_zh).includes(words.join(' '));
 ranking.set(p.id,exact?65:5);
 return true;
}
const smallScreen=matchMedia('(max-width:600px)');
function setHint(){
 const mode=$('area').value;
 const compact=smallScreen.matches;
 $('ask').hidden=mode!=='ai';
 $('query').placeholder=compact?(mode==='quick'?T('搜索题录','Metadata'):mode==='ai'?T('输入问题','Ask a question'):T('搜索全文','Search text')):
 mode==='quick'?T('题名、期刊、摘要、DOI','Title, journal, abstract, DOI'):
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
  res=await fetch(libraryPort+(lib.private?'/search/':'/action/search/')+op,{
    method:'POST',headers:tokenHeader(),body:JSON.stringify(data),keepalive:op==='write'&&JSON.stringify(data).length<14000,signal:signal||AbortSignal.timeout(op==='compare-ai'?95000:40000)
  });
 }catch{throw Error(T('请先运行 open-library.cmd。','Start open-library.cmd first.'));}
 if(!res.ok)throw Error(res.status===400?(await res.text()).slice(0,200):T('服务不可用，请重启文献库。','Restart the local service.'));
 return res.json();
}
function insertEvidence(row,p){
 if(!matchesNow)return;
 const box=node('div','hit');
 if(hitsFor(p)){
  box.dataset.pid=p.id;
  if(proof.has(p.id))paint(box,proof.get(p.id));
 }else box.textContent=matchesNow.topics[p.id]?T('相近主题','Related topic'):T('题录或摘要匹配','Record or abstract');
 row.append(box);
}
function paint(box,items){
 box.replaceChildren();
 for(const hit of items){
  if(!allFiles(byId.get(box.dataset.pid)).some(d=>d.id===hit.doc&&!d.missing))continue;
  const label=(hit.si?'SI':T('正文','PDF'))+(hit.refs?T(' · 参考文献',' · References'):'')+
      T(' · 第 '+hit.page+' 页',' · p. '+hit.page)+(hit.engines?.length?' · '+hit.engines.join(' + '):hit.ocr?' · OCR':'')+' ↗';
  const line=node('div'),link=node(panel?'button':'a','',label);
  if(panel){
   link.title=T('用本地阅读器打开文件','Open document in reader');
   link.onclick=()=>call('open',{id:hit.doc,page:hit.page}).catch(e=>notice(e.message));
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
  const batch=await api('evidence',{key:currentResult.key,ids:ids.flatMap(id=>parts(id).map(p=>p.id)).slice(0,100),limit:2,...(panel?{criteria:currentResult.criteria}:{})});
  if(matchesNow!==currentResult)return;
  for(const id of ids)proof.set(id,parts(id).flatMap(x=>batch[x.id]||[]));
  for(const box of $('list').querySelectorAll('[data-pid]'))if(proof.has(box.dataset.pid))paint(box,proof.get(box.dataset.pid));
 }catch(e){if(matchesNow===currentResult)feedback(e.message);}
}
function showHits(data,req,ai){
 rememberQuery(req.q);
 matchesNow={...data,metaIds:new Set(data.metadata||[]),mixIds:new Set(data.combined||[]),ai,criteria:req};
 proof=new Map();
 $('plan').textContent=data.groups.map(group=>group.join(' / ')).join('  +  ');
 refresh(true);
 const timing=data.cached?T('已缓存','Cached'):data.ms+' ms';
 const prefix=req.metadataOnly?T('题录与摘要 · ','Metadata · '):ai?primaryLabel(req.provider)+T(' 已扩展检索词 · ',' expanded terms · '):
 $('area').value==='ai'?T('回车发送问题给 ','Enter to send query to ')+primaryLabel(settings?.provider)+' · ':'';
 const documents=papers.reduce((sum,p)=>sum+p.docs.filter(d=>!d.missing).length,0);
 let extraHint='';
 if(/(?:^|[\s(])(?:table|formula|表格|公式)[:：]/i.test(req.q)){
  extraHint=!data.enhanced&&parseInfo?.recognizedPages===0?
   T('请先到「文献工具」中识别 PDF 页面 · ','Recognize PDF pages under Tools first · '):
   !req.enhanced?T('请在高级筛选中勾选「搜索手动识别的内容」 · ','Include recognized pages in Filters · '):
   !data.enhanced?T('尚无可搜索的手动识别结果 · ','No saved page results · '):T('仅搜索已识别的表格或公式 · ','Recognized tables and formulas only · ');
 }
 if(data.samePage&&!Object.keys(data.matches).length&&/(?:^|[\s(])(?:body|main|正文)[:：]/i.test(req.q)&&/(?:^|[\s(])(?:si|附件)[:：]/i.test(req.q))
  extraHint+=T('正文和 SI 分属不同文件，可在「高级筛选」中取消「同页匹配」 · ','Main PDF and SI are separate. Try disabling Same page · ');
 if(data.enhancedWarning)extraHint=T('暂时无法读取手动识别结果，仍可搜索原文 · ','Enhanced index unavailable. Showing original results · ');
 const mixed=data.combined?.length?T(' · '+data.combined.length+' 篇跨题录与原文',' · '+data.combined.length+' mixed matches'):'';
 feedback(prefix+extraHint+(!req.metadataOnly&&documents&&!data.indexed?T('未建全文索引，仅检索题录和摘要 · ','No PDF index, metadata only · '):!req.metadataOnly&&data.indexed<documents?data.indexed+'/'+documents+' PDF · ':'')+T('本地匹配 ','Local search ')+timing+mixed);
}
async function searchNow(submit=false){
 const q=$('query').value.trim(),mode=$('area').value,ai=submit&&mode==='ai';
 clearTimeout(timer);controller?.abort();controller=new AbortController();
 const seq=++requestNumber,signal=controller.signal;
 $('ask').disabled=false;$('plan').hidden=true;
 if(!ai||matchesNow?.criteria.q!==q){matchesNow=null;proof=new Map();}
 feedback();
 if(!q){refresh(true);return;}
 if(mode==='quick'&&/(?:^|[\s(])(?:table|formula|表格|公式|body|正文|全文|fulltext)[:：]/i.test(q)){
   refresh(true);feedback(T('请切换到「本地全文」查询 PDF 字段。','Choose Full text to query PDF fields.'));return;
 }
 const req={q,...flags,glossary:workspace.glossary||'',metadataOnly:mode==='quick'};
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
  if(!matchesNow&&!connected)refresh(true);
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
  if(seq===requestNumber&&!matchesNow)refresh(true);
  if(seq===requestNumber)feedback((matchesNow?T('保留本地结果。','Showing local results. '):T('仅查题录和摘要。','Metadata only. '))+e.message);
 }finally{if(seq===requestNumber)$('ask').disabled=false;}
}
async function coverage(op='status',ocr=false){
 const s=await api(op,{ocr});
 if($('parse-open'))$('parse-open').hidden=panel;
 if($('scan-summary'))$('scan-summary').textContent=T(s.indexed.toLocaleString()+' 份 PDF · '+s.pages.toLocaleString()+' 页 · '+s.scans+' 页疑似扫描或乱码 · 已识别 '+s.ocr+' 页',s.indexed.toLocaleString()+' PDFs · '+s.pages.toLocaleString()+' pages · '+s.scans+' OCR candidates · '+s.ocr+' original OCR pages');
 settings=s.ai;setHint();
 scanCoverage=s;
 if($('parse-dialog').open)parseForm();
 $('coverage').textContent=(s.running?T('更新中 · ','Updating · '):'')+s.indexed+' PDF · '+s.pages+T(' 页',' pages')+
  (s.errors?' · '+s.errors+T(' 份读取失败',' failed'):'')+(s.scans?' · OCR '+s.ocr+'/'+s.scans:'')+
  (!s.available?T(' · 用独立版 enable-search.cmd 创建索引',' · Build with enable-search.cmd in the standalone app'):'')+
  (s.failed?T(' · 更新失败',' · Update failed'):'');
 $('index-actions').hidden=panel||!s.available;
 $('reindex').disabled=s.running;
 $('ocr').disabled=s.running||(s.pending!=null&&s.pending+s.pendingSI===0);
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
 $('glossary').value=workspace.glossary||'';
 for(const key of Object.keys(flags))if(!pdfFlags.includes(key))$('include-'+key).checked=flags[key];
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
  for(const key of Object.keys(flags))if(!pdfFlags.includes(key))flags[key]=$('include-'+key).checked;
  syncModes();
  const glossary=$('glossary').value.trim();
  if(glossary!==(workspace.glossary||''))await persist({glossary});
  save('search',flags);
  $('find-settings').close();setHint();searchNow();
 }catch(e){$('config-error').textContent=e.message;}
}
async function review(){
 if(!matchesNow?.ai)return;
 const snapshot=matchesNow;
 if(chosen.size>8)return feedback(T('一次最多分析 8 篇，请在已选清单中调整。','Choose up to eight papers.'));
 const marked=[...chosen].map(id=>byId.get(id)).filter(Boolean);
 const rows=marked.length?marked:shown.slice((page-1)*pageSize,page*pageSize).filter(hitsFor).slice(0,8);
 if(!rows.length||rows.some(p=>!hitsFor(p)))return feedback(T('所选文献中有论文缺少本次查询的原文命中。请调整选择。','Some papers have no excerpt for this search. Adjust the selection.'));
 const ids=rows.flatMap(p=>parts(p.id).map(x=>x.id));
 const data=await api('evidence',{key:snapshot.key,ids,limit:3});
 if(matchesNow!==snapshot)return;
 for(const p of rows)proof.set(p.id,parts(p.id).flatMap(x=>data[x.id]||[]));
 if(rows.some(p=>!proof.get(p.id)?.length))return feedback(T('部分片段不可用，请重新检索。','Some excerpts are unavailable. Search again.'));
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
 if(panel){$('area').querySelector('[value=ai]').remove();Object.assign(flags,load('search',{}));}
 else{
  const saved=load('search',{});
  for(const key of Object.keys(flags))if(typeof saved[key]==='boolean')flags[key]=saved[key];
  coverage().catch(()=>{});
 }
 bindParsing();
 smallScreen.addEventListener('change',setHint);
 setHint();
 $('area').onchange=()=>{setHint();syncModes();searchNow();$('query').focus();};
 $('query').oninput=e=>{
  if(e.isComposing)return;
  requestNumber++;controller?.abort();clearTimeout(timer);
  $('ask').disabled=false;timer=setTimeout(()=>searchNow(),panel?320:215);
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
 $('analyze').onclick=safe(review);
 $('confirm-send').onclick=analyze;
 $('deep').onclose=()=>{preview=null;};
}
