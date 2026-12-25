'use strict';
(()=>{
const lib=JSON.parse(document.getElementById('data').textContent), papers=lib.papers;
const byId=new Map(papers.map(p=>[p.id,p])), $=id=>document.getElementById(id);
const prefix='shanhai.'+lib.library+'.',pageSize=25;
function load(key, fallback){if(window.shanhaiHost)return lib.prefs[key]??fallback;try{return JSON.parse(localStorage.getItem(prefix+key))??fallback;}catch{return fallback;}}
function save(key,value){if(window.shanhaiHost){if(key!=="revision")window.shanhaiHost.save(key,value,notice);return;}try{localStorage.setItem(prefix+key,JSON.stringify(value));}catch{notice(T('本次更改仅在当前页；请导出备份。','Changes are in this tab only. Export a backup.'));}}
function node(tag,cls='',value){const n=document.createElement(tag);if(cls)n.className=cls;if(value!==undefined)n.textContent=value;return n;}
function button(text,fn,cls=''){const b=node('button',cls,text);b.type='button';b.onclick=fn;return b;}
function option(v,label){const x=node('option','',label);x.value=v;return x;}
let language=load('language','zh'),records=load('reading',{}),page=1,current=null,shown=[],cat='',shelf='all',exporting=false,busy=false;
const chosen=new Set(),selectedTags=new Set();
const T=(zh,en)=>language==='zh'?zh:en;
const rec=id=>records[id]||{};
const labelStatus=s=>({unread:T('未读','Unread'),reading:T('在读','Reading'),read:T('已读','Read')})[s||'unread'];
const themes=p=>rec(p.id).tags??p.tags??[], software=p=>rec(p.id).software??p.software??[];
const title=p=>p.title_en||p.title_zh;
const uniq=xs=>[...new Set(xs.map(v=>v.trim()).filter(Boolean))];
const folded=s=>String(s??'').normalize('NFKC').toLowerCase();
function notice(msg){$('message').textContent=msg;$('message').hidden=!msg;}
function patch(id,delta){metadata.delete(id);records[id]={...rec(id),...delta,updated_at:new Date().toISOString()};if(window.shanhaiHost){window.shanhaiHost.save('record',{id,entry:records[id]},notice);return;}save('reading',records);}
function translate(){
 document.documentElement.lang=language==='zh'?'zh-CN':'en';$('lang').textContent=T('English','中文');
 for(const el of document.querySelectorAll('[data-t]'))el.textContent=T(...el.dataset.t.split('|'));
 $('query').placeholder=T('搜索题名、摘要、作者、标签、文件名或 DOI','Search titles, abstracts, authors, tags, filenames or DOI');
}
/* SEARCH_SCRIPT */
function matches(p,words){
 const r=rec(p.id),tags=themes(p),sw=software(p);
 if(cat&&p.category!==cat||shelf==='star'&&!r.starred||!['all','star'].includes(shelf)&&(r.status||'unread')!==shelf)return false;
 for(const k of selectedTags)if(!(k.startsWith('s:')?sw:tags).includes(k.slice(2)))return false;
 if(!words.length)return true;
 return queryMatch(p,words);
}
function tagBtn(name,isSoftware){
 const key=(isSoftware?'s:':'t:')+name,b=button(name,()=>{if(selectedTags.has(key))selectedTags.delete(key);else selectedTags.add(key);refresh(true);},'chip'+(isSoftware?' software':'')+(selectedTags.has(key)?' active':''));
 b.setAttribute('aria-pressed',String(selectedTags.has(key)));return b;
}
let lastCategory='',lastClick=0;
function editFolder(b,k){
 if(groupBusy||document.getElementById('folder-editor'))return;
 lastCategory='';
 const input=node('input');input.id='folder-editor';input.value=k;
 input.setAttribute('aria-label',T('重命名分类文件夹','Rename category folder'));
 let done=false;
 function finish(cancel=false){
  if(done)return;
  done=true;
  const target=input.value.trim();
  input.replaceWith(b);
  if(!cancel&&target&&target!==k)applyGroup('rename',k,[],target,true);
 }
 input.onkeydown=e=>{
  if(e.isComposing)return;
  if(e.key==='Enter'||e.key==='Escape'){e.preventDefault();finish(e.key==='Escape');}
 };
 input.onblur=()=>finish();
 b.replaceWith(input);input.focus();input.select();
}
function nav(){
 const counts=new Map(lib.categories.map(name=>[name,0])),tags=new Map(),states={unread:0,reading:0,read:0,star:0};
 for(const p of papers){if(counts.has(p.category))counts.set(p.category,counts.get(p.category)+1);const r=rec(p.id);states[r.status||'unread']++;if(r.starred)states.star++;
 for(const [arr,pre] of [[themes(p),'t:'],[software(p),'s:']])for(const n of arr)tags.set(pre+n,(tags.get(pre+n)||0)+1);}
 $('shelves').replaceChildren();$('categories').replaceChildren();
 function add(host,name,n,active,fn){const b=button(name,fn,active?'active':'');b.append(node('span','',n));host.append(b);}
 for(const [k,label] of [['all',T('全部文献','All papers')],['unread',labelStatus('unread')],['reading',labelStatus('reading')],['read',labelStatus('read')],['star',T('我的收藏','Starred')]])
 add($('shelves'),label,k==='all'?papers.length:states[k],shelf===k,()=>{shelf=k;cat='';refresh(true);});
 for(const [k,n] of [...counts].sort((a,b)=>a[0].localeCompare(b[0]))){
  const b=button(k,e=>{
   const now=performance.now();
   if(e.detail&&lastCategory===k&&now-lastClick<500){editFolder(b,k);return;}
   lastCategory=k;lastClick=now;cat=k;refresh(true);
   $('categories').querySelector('.active')?.focus({preventScroll:true});
  },k===cat?'active':'');
  b.title=T('双击或按 F2 重命名文件夹','Double-click or press F2 to rename the folder');
  b.onkeydown=e=>{if(e.key==='F2'){e.preventDefault();editFolder(b,k);}};
  b.append(node('span','',n));$('categories').append(b);
 }
 const select=$('tag-filter');select.replaceChildren(option('',T('添加筛选标签','Filter by tag')));
 for(const [pre,label] of [['t:',T('主题','Topics')],['s:',T('软件','Software')]]){
 const g=node('optgroup');g.label=label;
 for(const k of [...tags.keys()].filter(k=>k.startsWith(pre)).sort((a,b)=>a.localeCompare(b)))g.append(option(k,k.slice(2)+' ('+tags.get(k)+')'));
 if(g.children.length)select.append(g);}
 for(const k of selectedTags)if(!tags.has(k))selectedTags.delete(k);
}
function selectPaper(p){current=p.id;togglePane('info',true);renderList();detail();if(matchMedia('(max-width:850px)').matches)$('detail').scrollIntoView({block:'start'});}
function star(p){const b=button(rec(p.id).starred?'★':'☆',()=>{patch(p.id,{starred:!rec(p.id).starred});refresh();},'');b.setAttribute('aria-label',T('收藏','Star')+' '+title(p));return b;}
function renderList(){
 const list=$('list');list.replaceChildren();const pages=Math.max(1,Math.ceil(shown.length/pageSize));page=Math.max(1,Math.min(page,pages));
 for(const p of shown.slice((page-1)*pageSize,page*pageSize)){
 const row=node('article','paper'+(current===p.id?' selected':'')),head=node('div','row-head');
 {const cb=node('input');cb.type='checkbox';cb.checked=chosen.has(p.id);cb.setAttribute('aria-label',T('勾选文献','Select paper')+' '+title(p));cb.onchange=()=>{if(cb.checked)chosen.add(p.id);else chosen.delete(p.id);exportState();};head.append(cb);}
 head.append(button(title(p),()=>selectPaper(p),'paper-title'),star(p));row.append(head);
 if(p.title_en&&p.title_zh)row.append(node('p','subtitle',p.title_zh));
 row.append(node('p','meta',[p.year,p.journal_abbr||p.journal].filter(Boolean).join(' · ')));
 const tags=node('div','tag-row');for(const t of themes(p).slice(0,2))tags.append(tagBtn(t,false));for(const t of software(p))tags.append(tagBtn(t,true));
 tags.append(node('span','status',labelStatus(rec(p.id).status)));row.append(tags);insertEvidence(row,p);list.append(row);}
 fillEvidence();
 if(!shown.length)list.append(node('p','empty',papers.length?T('没有匹配的文献。','No matching papers.'):T('将命名好的 PDF 放入学科文件夹，再运行 update-index.cmd。','File a named PDF in a category folder, then run update-index.cmd.')));
 $('count').textContent=shown.length+T(' 篇文献',' papers')+(cat?' · '+cat:'');$('page').textContent=page+' / '+pages;$('prev').disabled=page<=1;$('next').disabled=page>=pages;
}
function refresh(reset=false){
 if(reset)page=1;nav();const words=queryWords();
 shown=papers.filter(p=>matches(p,words));
 if($('sort').value==='relevance')shown.sort((a,b)=>ranking.get(b.id)-ranking.get(a.id));
 if($('sort').value==='year')shown.sort((a,b)=>(b.year||'').localeCompare(a.year||''));
 if($('sort').value==='title')shown.sort((a,b)=>title(a).localeCompare(title(b)));
 const bar=$('chips');bar.replaceChildren();
 for(const k of selectedTags)bar.append(button(k.slice(2)+' ×',()=>{selectedTags.delete(k);refresh(true);},'chip active'));
 if(selectedTags.size>1)bar.append(button(T('清空标签','Clear tags'),()=>{selectedTags.clear();refresh(true);}));
 if(!shown.some(p=>p.id===current))current=shown[0]?.id||null;
 renderList();detail();exportState();
}
async function call(action,data){
 if(window.shanhaiHost){const result=await window.shanhaiHost.send(action,{data});return {json:async()=>result};}
 const base='http://127.0.0.1:'+lib.port;let res;
 try{res=await fetch(base+'/action/'+action,{method:'POST',headers:{'X-Library-Token':lib.token},body:JSON.stringify(data)});}
 catch{throw Error(T('请运行 open-library.cmd，并从打开的本地页面重试。','Run open-library.cmd and retry in the local page it opens.'));}
 if(!res.ok)throw Error((await res.text())||('HTTP '+res.status));return res;
}
function detail(){
 const box=$('detail'),p=byId.get(current);box.replaceChildren();
 if(!p){box.append(node('p','empty',T('选择一篇文献查看详情。','Select a paper to see its details.')));return;}
 box.append(node('span','chip',p.category),node('h2','',title(p)));if(p.title_en&&p.title_zh)box.append(node('p','subtitle',p.title_zh));
 const area=node('section');box.append(area);
 function showTags(){
 area.replaceChildren();for(const [arr,sw,label] of [[themes(p),false,T('主题与交叉标签','Topics')],[software(p),true,T('使用的软件','Software')]]){
 if(sw&&!arr.length)continue;const head=node('div','row-head');head.append(node('h3','',label));if(!sw)head.append(button(T('编辑标签','Edit tags'),editTags));area.append(head);
 const tags=node('div','tag-row');arr.forEach(x=>tags.append(tagBtn(x,sw)));area.append(tags);}}
 function editTags(){
 area.replaceChildren();const inputs=[];
 for(const [vals,label] of [[themes(p),T('主题（每行一个）','Topics (one per line)')],[software(p),T('软件（每行一个）','Software (one per line)')]]){
 const wrap=node('label','',label),input=node('textarea');input.value=vals.join('\n');inputs.push(input);wrap.append(input);area.append(wrap);}
 area.append(button(T('保存标签','Save tags'),()=>{patch(p.id,{tags:uniq(inputs[0].value.split('\n')),software:uniq(inputs[1].value.split('\n'))});refresh();},'primary'),button(T('取消','Cancel'),showTags));}
 showTags();
 for(const d of p.docs){const label=d.role==='main'?T('正文','paper'):'SI',actions=node('div','actions');
 for(const [verb,txt] of [['open',T('用本地阅读器打开','Open in reader')+' · '+label],['reveal',T('在资源管理器中定位','Show in folder')]]){
 const b=button(txt,async()=>{try{await call(verb,{id:d.id});notice('');}catch(e){notice(e.message);}},verb==='open'?'primary':'');b.disabled=!!d.missing;actions.append(b);}
 box.append(actions,node('div','file',(d.missing?T('待定位 · ','Missing · '):'')+d.path));}
 const state=node('select');state.setAttribute('aria-label',T('阅读状态','Reading status'));
 for(const s of ['unread','reading','read'])state.append(option(s,labelStatus(s)));state.value=rec(p.id).status||'unread';state.onchange=()=>{patch(p.id,{status:state.value});refresh();};const acts=node('div','actions');acts.append(state,star(p));box.append(acts);
 function field(label,val){if(val)box.append(node('h3','',label),node('div','bodycopy',val));}
 field(T('中文摘要','Chinese abstract'),p.abstract_zh||T('待按原文核实。','Awaiting PDF review.'));if(p.abstract_en)field(T('英文摘要','English abstract'),p.abstract_en);field(T('作者','Authors'),(p.authors||[]).join('; '));
 field(T('来源','Source'),[p.journal||p.journal_abbr,p.year,p.volume,p.issue,p.pages||p.article_number].filter(Boolean).join(' · '));field('DOI',p.doi);
 field('arXiv',p.arxiv_id);field(T('正式发表记录','Publication check'),[p.publication_status,p.publication_doi,p.publication_url].filter(Boolean).join(' · '));
 const notes=node('label','detail-section',T('我的阅读笔记','My reading notes')),ta=node('textarea');ta.value=rec(p.id).note||'';ta.oninput=()=>patch(p.id,{note:ta.value});notes.append(ta);box.append(notes);
}
function exportState(){
 $('move-selected').disabled=!chosen.size;
 $('selection-count').textContent=T('已选 ','Selected ')+chosen.size;$('download').disabled=!chosen.size||busy;$('si-wrap').hidden=$('format').value!=='zip';
 $('export-toggle').textContent=T('导出','Export')+(chosen.size?' ('+chosen.size+')':'');$('export-toggle').setAttribute('aria-expanded',String(exporting));
}
async function saveBlob(blob,name){if(window.shanhaiHost)return window.shanhaiHost.export({name,text:(name.endsWith('.csv')?'\ufeff':'')+await blob.text()});const a=node('a');a.href=URL.createObjectURL(blob);a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),60000);}
const line=s=>String(s??'').replace(/[\r\n\t]+/g,' ').trim();
function ref(p){
 const journal=p.journal||p.journal_abbr||'',arxiv=/^arxiv$/i.test(journal)||/^arxiv$/i.test(p.journal_abbr||'');
 const doi=(!arxiv||/^10\.48550\/arxiv\./i.test(p.doi||''))?(p.doi||''):'';
 return {title:title(p),zh:p.title_zh,authors:p.authors||[],journal,year:p.year,doi,arxiv:arxiv?p.arxiv_id||'':'',preprint:arxiv||/^(chemrxiv|biorxiv|medrxiv)$/i.test(journal),url:arxiv&&p.arxiv_id?'https://arxiv.org/abs/'+p.arxiv_id:doi?'https://doi.org/'+doi:'',
 volume:p.volume,issue:p.issue,pages:p.pages||p.article_number,abstract:p.abstract_zh,tags:themes(p),software:software(p),note:rec(p.id).note,id:p.id};
}
function tagged(r,enw){
 const a=[],put=(k,v)=>{if(v)a.push(k+(enw?' ':'  - ')+line(v));};
 put(enw?'%0':'TY',enw?(r.preprint?'Unpublished Work':'Journal Article'):(r.preprint?'UNPB':'JOUR'));put(enw?'%T':'TI',r.title);
 r.authors.forEach(n=>put(enw?'%A':'AU',n));put(enw?'%D':'PY',r.year);put(enw?'%J':r.preprint?'DB':'JO',r.journal);put(enw?'%V':'VL',r.volume);put(enw?'%N':'IS',r.issue);
 const range=/^([^ –—-]+)\s*[-–—]+\s*([^ –—-]+)$/.exec(r.pages||'');
 if(enw)put('%P',r.pages);else{put('SP',range?range[1]:r.pages);if(range)put('EP',range[2]);}
 put(enw?'%R':'DO',r.doi);put(enw?'%U':'UR',r.url);put(enw?'%X':'AB',r.abstract);for(const t of new Set([...r.tags,...r.software]))put(enw?'%K':'KW',t);
 if(!enw)a.push('ER  - ');return a.join('\r\n');
}
function bib(r){
 const subst={'\\':'\\textbackslash{}','~':'\\textasciitilde{}','^':'\\textasciicircum{}'};
 const esc=v=>line(v).replace(/[\\{}%#&_~$^]/g,c=>subst[c]||'\\'+c);
 const parts=[],add=(k,v)=>{if(v)parts.push('  '+k+' = {'+v+'}');};
 add('title','{'+esc(r.title)+'}');add('author',r.authors.map(esc).join(' and '));add('year',esc(r.year));add(r.preprint?'publisher':'journal',esc(r.journal));
 add('volume',esc(r.volume));add('number',esc(r.issue));add('pages',esc(r.pages).replace(/\s*[-–—]+\s*/g,'--'));if(!/[{}\\]/.test(r.doi))add('doi',r.doi);if(!/[{}\\]/.test(r.url))add('url',r.url);
 if(r.arxiv){add('archivePrefix','arXiv');add('eprint',esc(r.arxiv));}return '@'+(r.preprint?'misc':'article')+'{shanhai'+r.id+',\n'+parts.join(',\n')+'\n}';
}
function report(rows,fmt){
 if(fmt==='ris'||fmt==='enw')return rows.map(r=>tagged(r,fmt==='enw')).join('\r\n\r\n')+'\r\n';
 if(fmt==='bib')return rows.map(bib).join('\n\n')+'\n';
 if(fmt==='md')return '# '+T('文献阅读汇总','Reading digest')+'\n\n'+rows.map((r,i)=>[('## '+(i+1)+'. '+r.title),r.zh!==r.title?r.zh:'',r.authors.join('; '),[r.year,r.journal,r.url].filter(Boolean).join(' · '),r.tags.join(' / '),r.software.join(' / '),r.abstract,r.note?T('我的笔记','My notes')+'\n\n'+r.note:''].filter(Boolean).join('\n\n')).join('\n\n---\n\n')+'\n';
 const table=[['Title','Chinese title','Authors','Year','Journal','DOI','arXiv','Topics','Software','Chinese abstract'],...rows.map(r=>[r.title,r.zh,r.authors.join('; '),r.year,r.journal,r.doi,r.arxiv,r.tags.join('; '),r.software.join('; '),r.abstract])];
 return '\uFEFF'+table.map(row=>row.map(v=>{const s=String(v??'');return '"'+(/^\s*[=+@-]/.test(s)?"'":'')+s.replace(/"/g,'""')+'"';}).join(',')).join('\r\n')+'\r\n';
}
$('download').onclick=async()=>{
 if(busy||!chosen.size)return;busy=true;exportState();const fmt=$('format').value,ids=[...chosen];
 try{if(fmt==='zip'){notice(T('正在本机打包…','Preparing local ZIP…'));if(window.shanhaiHost){await window.shanhaiHost.export({ids,si:$('with-si').checked,name:'ShanHai-'+ids.length+'.zip'});notice('');return;}const res=await call('zip',{ids,si:$('with-si').checked});saveBlob(await res.blob(),'ShanHai-'+ids.length+'.zip');}
 else{const rows=ids.map(id=>ref(byId.get(id)));await saveBlob(new Blob([report(rows,fmt)],{type:'text/plain;charset=utf-8'}),'ShanHai-'+ids.length+'.'+fmt);
 if(['ris','enw','bib'].includes(fmt)&&rows.some(r=>!r.authors.length)){notice(T('已导出。部分条目缺少作者，请在引用前补齐。','Exported. Some records lack authors; complete them before citing.'));return;}}
 if(window.shanhaiHost){notice('');return;}notice(T('已导出 ','Exported ')+ids.length+T(' 篇。',' papers.'));}catch(e){notice(e.message);}finally{busy=false;exportState();}
};
$('backup').onclick=()=>saveBlob(new Blob([JSON.stringify({format:'shanhai-reading',version:1,records},null,2)],{type:'application/json'}),'ShanHai-reading.json').catch(e=>notice(e.message));
$('restore').onclick=()=>$('upload').click();
$('upload').onchange=async e=>{const f=e.target.files[0];if(!f)return;
 try{const b=JSON.parse(await f.text());if(b.format!=='shanhai-reading'||b.version!==1||!b.records||typeof b.records!=='object'||Array.isArray(b.records))throw Error('Invalid backup');
 const incoming={};for(const [id,r] of Object.entries(b.records)){
 if(!/^[0-9a-f]{20}$/.test(id)||!r||!Number.isFinite(Date.parse(r.updated_at))||r.status&&!['read','reading','unread'].includes(r.status)||
 ['tags','software'].some(k=>k in r&&(!Array.isArray(r[k])||r[k].some(v=>typeof v!=='string')))||'note'in r&&typeof r.note!=='string'||'starred'in r&&typeof r.starred!=='boolean')throw Error('Invalid record');
 if(!records[id]||Date.parse(r.updated_at)>Date.parse(records[id].updated_at))incoming[id]=r;}
 Object.assign(records,incoming);save('reading',records);refresh();notice(T('已导入 ','Restored ')+Object.keys(incoming).length);}
 catch(err){notice(err.message);}finally{e.target.value='';}};
function togglePane(which,on,remember=true){document.body.classList.toggle(which+'-off',!on);$(which==='nav'?'nav-toggle':'detail-toggle').setAttribute('aria-expanded',String(on));if(remember)save(which+'-open',on);}
for(const [key,control] of [['nav','nav-toggle'],['info','detail-toggle']]){
 togglePane(key,load(key+'-open',!matchMedia('(max-width:850px)').matches),false);$(control).onclick=()=>togglePane(key,document.body.classList.contains(key+'-off'));}
for(const [id,prop,pane,sign,min] of [['left-grip','--nav','nav',1,150],['right-grip','--info','detail',-1,260]]){
 const grip=$(id);let drag=null;const saved=load(id,null);if(Number.isFinite(saved))document.body.style.setProperty(prop,saved+'px');
 const resize=w=>{const n=Math.round(Math.max(min,Math.min(w,innerWidth*(sign === 1 ? 0.32 : 0.62))));document.body.style.setProperty(prop,n+'px');grip.setAttribute('aria-valuenow',String(n));return n;};
 grip.onpointerdown=e=>{if(e.button||drag)return;drag={x:e.clientX,w:$(pane).getBoundingClientRect().width,id:e.pointerId};grip.setPointerCapture(e.pointerId);};
 grip.onpointermove=e=>{if(drag&&drag.id===e.pointerId)resize(drag.w+(e.clientX-drag.x)*sign);};
 grip.onlostpointercapture=grip.onpointercancel=grip.onpointerup=()=>{if(drag){drag=null;save(id,$(pane).getBoundingClientRect().width);}};
 grip.ondblclick=()=>{document.body.style.removeProperty(prop);save(id,null);};
 grip.onkeydown=e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();save(id,resize($(pane).getBoundingClientRect().width+(e.key==='ArrowRight'?16:-16)*sign));}};
}
$('sort').onchange=()=>refresh(true);$('tag-filter').onchange=e=>{if(e.target.value)selectedTags.add(e.target.value);refresh(true);};
$('prev').onclick=()=>{page--;renderList();$('catalog').scrollIntoView();};$('next').onclick=()=>{page++;renderList();$('catalog').scrollIntoView();};
$('export-toggle').onclick=()=>{const offscreen=exporting&&$('exports').getBoundingClientRect().bottom<52;exporting=!exporting||offscreen;$('exports').hidden=!exporting;if(exporting)window.scrollTo(0,0);renderList();exportState();};
$('pick-page').onclick=()=>{shown.slice((page-1)*pageSize,page*pageSize).forEach(p=>chosen.add(p.id));renderList();exportState();};
$('pick-all').onclick=()=>{shown.forEach(p=>chosen.add(p.id));renderList();exportState();};$('pick-none').onclick=()=>{chosen.clear();renderList();exportState();};
$('format').onchange=exportState;$('lang').onclick=()=>{language=language==='zh'?'en':'zh';save('language',language);translate();setHint();refresh();};
window.addEventListener('storage',e=>{if(e.key===prefix+'reading'){records=load('reading',{});metadata.clear();refresh();}});
const groupDialog=$('category-dialog');
let groupAction='', groupSource='', groupIds=[], groupBusy=false;

function showGroupDialog(action){
 if(groupBusy)return;
 groupAction=action;groupSource=cat;groupIds=[...chosen];
 const moving=action==='move',renaming=action==='rename';
 $('group-title').textContent=moving?T('移动所选文献','Move selected papers'):renaming?T('重命名分类','Rename category'):T('新建分类','New category');
 $('group-description').textContent=moving?T('所选 '+groupIds.length+' 篇文献将与配对的 SI 一起移动。','Move '+groupIds.length+' selected papers with their supporting information.'):renaming?T('将同步重命名文件夹「'+cat+'」。','Rename the folder “'+cat+'”.'):T('将在文献库根目录创建同名文件夹。','Create a folder with this name in your library.');
 $('name-field').hidden=moving;$('group-name').disabled=moving;
 $('target-field').hidden=!moving;$('group-target').disabled=!moving;$('group-target').required=moving;
 $('group-name').value=renaming?cat:'';
 $('group-target').replaceChildren(option('',T('请选择分类','Choose a category')),...lib.categories.map(k=>option(k,k)));
 $('group-feedback').textContent='';
 $('apply-group').textContent=moving?T('移动','Move'):renaming?T('保存','Save'):T('创建','Create');
 groupDialog.showModal();
 (moving?$('group-target'):$('group-name')).focus();
 if(renaming)$('group-name').select();
}
$('new-category').onclick=()=>showGroupDialog('create');
$('move-selected').onclick=()=>showGroupDialog('move');
$('cancel-group').onclick=()=>groupDialog.close();
groupDialog.oncancel=e=>{if(groupBusy)e.preventDefault();};
$('group-form').onsubmit=async e=>{
 e.preventDefault();if(groupBusy)return;
 const target=groupAction==='move'?$('group-target').value:$('group-name').value;
 await applyGroup(groupAction,groupSource,groupIds,target,false);
};
async function applyGroup(groupAction,groupSource,groupIds,target,inline){
 if(groupBusy)return;
 groupBusy=true;$('apply-group').disabled=$('cancel-group').disabled=true;
 $('group-feedback').textContent=T('正在同步文件和索引…','Updating folders and index…');
 try{
  const response=await call('group',{action:groupAction,source:groupSource,target,ids:groupIds,revision:lib.revision});
  const result=await response.json();
  for(const p of result.rows){Object.assign(byId.get(p.id),p);metadata.delete(p.id);}
  lib.categories=result.categories;lib.revision=result.revision;
  if(groupAction==='move')chosen.clear();
  cat=target;current=null;refresh(true);groupDialog.close();
  notice(groupAction==='move'?T('已移动 '+result.rows.length+' 篇文献。',result.rows.length+' papers moved.'):T('分类已保存：','Saved category: ')+target);
  if(result.rows.length||groupAction!=='move')save('revision',result.revision);
 }catch(err){if(inline)notice(err.message);else $('group-feedback').textContent=err.message;}
 finally{groupBusy=false;$('apply-group').disabled=$('cancel-group').disabled=false;}
};
window.addEventListener('storage',e=>{
 if(e.key===prefix+'revision'&&load('revision','')!==lib.revision)location.reload();
});
if(window.shanhaiHost)window.shanhaiHost.selected=()=>chosen.size?[...chosen]:(current?[current]:[]);
translate();bindSearch();refresh();
})();
