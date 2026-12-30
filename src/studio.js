// Entity state is local to the library. No account or provider is involved.
let workspace={projects:[],saved:[],glossary:'',versions:{},aliases:{}}, connected=false;
let currentProject='',tab='summary',pinned=false,foldedFolders=new Set(),knownFolders=new Set();
let owners=new Map(),folders=new Map(),facetsDirty=true,facet,syncQueue=Promise.resolve(),pending={},saveTimer;
const libraryPort='http://127.0.0.1:'+lib.port;
const tokenHeader=()=>lib.private?{'X-Reader-Token':document.querySelector('meta[name="desktop-token"]')?.content||lib.token}:{'X-Library-Token':lib.token};
const mainDoc=p=>p.docs.find(d=>d.role==='main')||p.docs[0];
const pathOf=p=>mainDoc(p)?.path.split('/').slice(0,-1).join('/')||p.category;
const parts=id=>[id,...(workspace.versions[id]||[])].map(k=>byId.get(k)).filter(Boolean);
const allFiles=p=>parts(p.id).flatMap(x=>x.docs);
const owner=id=>owners.get(id)||id;
const hitsFor=p=>parts(p.id).reduce((n,x)=>n+(matchesNow?.hitCounts?.[x.id]||0),0);
function safe(fn){return async(...args)=>{try{await fn(...args);}catch(e){if($('workspace-modal').open)$('modal-error').textContent=e.message;else notice(e.message);}}}
function modal(title,versions=false){
 $('workspace-modal').classList.toggle('versions-dialog',versions);
 const host=$('modal-content');host.replaceChildren();$('modal-title').textContent=title;$('modal-error').textContent='';
 if(!$('workspace-modal').open)$('workspace-modal').showModal();
 host.scrollTop=0;$('workspace-modal').scrollTop=0;
 return host;
}
function closeModal(){$('workspace-modal').close();}
function normalizeLegacy(value){
 const out={...value?.records};
 for(const [id,edits] of Object.entries(value?.tag_edits||{})){
  const item=out[id]||{};
  for(const k of ['tags','software'])if(Array.isArray(edits[k]?.values)){
   item[k]=edits[k].values;if(!item.updated_at||edits[k].updated_at>item.updated_at)item.updated_at=edits[k].updated_at;
  }
  out[id]=item;
 }
 return out;
}
function onlineState(s){
 const recycled=new Set(s.recycled||[]);
 for(const id of new Set([...(workspace.recycled||[]),...recycled])){
  const p=byId.get(id),doc=p&&mainDoc(p);
  if(doc){
   if(recycled.has(id)){doc.recycled=true;doc.missing=true;}
   else if(doc.recycled){delete doc.recycled;doc.missing=false;}
  }
 }
 if(panel&&Object.hasOwn(s,'recognizedPages')){
  parseInfo={recognizedPages:s.recognizedPages};syncSavedPages();
 }
 workspace=s;owners.clear();
 for(const [id,list] of Object.entries(s.versions||{}))if(byId.has(id))for(const k of list)owners.set(k,id);
 for(const [id,next] of Object.entries(s.aliases||{}))if(byId.has(next))owners.set(id,next);
 for(const id of Array.from(chosen))if(owner(id)!==id){chosen.delete(id);chosen.add(owner(id));}
 if(current)current=owner(current);
 records={...s.records,...Object.fromEntries(Object.entries(pending).map(([id,x])=>[id,{...s.records[id],...x}]))};
 metadata.clear();facetsDirty=true;connected=true;
 $('persistence').textContent=T('本地库 · 自动备份','Local · Auto backup');
}
function enqueue(fn){
 const job=syncQueue.then(fn);
 syncQueue=job.catch(()=>{});
 return job;
}
function persist(extra){
 return enqueue(async()=>{
  const s=await api('write',{...extra,revision:workspace.revision});
  onlineState(s);refresh();return s;
 });
}
function flushRecords(){
 clearTimeout(saveTimer);
 if(!Object.keys(pending).length)return syncQueue;
 const batch=pending;pending={};
 return enqueue(async()=>{
  try{
   const r=await api('write',{records:batch,brief:true,revision:workspace.revision});
   workspace.revision=r.revision;connected=true;
   $('persistence').textContent=T('已保存到本地库','Saved locally');
  }catch(e){
   for(const [id,r] of Object.entries(batch))pending[id]={...r,...pending[id]};
   $('persistence').textContent=T('未同步 · 点击重试','Unsynced · Retry');
   notice(e.message);
  }
 });
}
function recordDelta(id,delta){
 const entry={...delta,updated_at:new Date().toISOString()};
 records[id]={...rec(id),...entry};metadata.delete(id);
 if(!panel)save('reading',records);
 if(!('note' in delta))facetsDirty=true;
 pending[id]={...pending[id],...entry};$('persistence').textContent=T('保存中…','Saving…');
 clearTimeout(saveTimer);saveTimer=setTimeout(flushRecords,'note' in delta?380:20);
}
async function restoreState(){
 const state=await api('state');
 const local={...records};
 if(lib.private&&!panel){
  try{
   const old=normalizeLegacy(JSON.parse(localStorage.getItem('literature-library-reading-v1')||'{}'));
   for(const [id,value] of Object.entries(old))if(!local[id]||value.updated_at>local[id].updated_at)local[id]=value;
  }catch{}
 }
 for(const [id,r] of Object.entries(local)){
  const key=state.aliases[id]||id;
  if(byId.has(key)&&(!state.records[key]||Date.parse(r.updated_at)>Date.parse(state.records[key].updated_at))){
   pending[key]={...r,...pending[key]};
  }
 }
 onlineState(state);
 if(Object.keys(pending).length)await flushRecords();
}
async function ensureFields(ids){
 const list=Array.from(new Set(ids)).filter(k=>byId.get(k)?.lazy);
 while(list.length){
  const result=await api('fields',{ids:list.splice(0,200)});
  for(const r of result.items){Object.assign(byId.get(r.id),r,{lazy:false});metadata.delete(r.id);}
 }
}
async function fillCatalog(){
 if(!lib.total)return;
 try{
  const rows=[];
  for(let i=0;i<lib.total;){
   const r=await api('catalog',{offset:i,limit:panel?220:20000});
   if(!r.items.length||r.total!==lib.total)throw Error(T('题录已变化，请刷新','Catalogue changed, reload'));
   rows.push(...r.items);i+=r.items.length;
  }
  if(rows.length!==lib.total)throw Error('Incomplete catalogue');
  papers.splice(0,papers.length,...rows);
 }catch(e){
  const encoded=$('offline-data').textContent.trim();
  if(!encoded||typeof DecompressionStream==='undefined')throw e;
  const blob=new Blob([Uint8Array.from(atob(encoded),c=>c.charCodeAt(0))]);
  const rows=await new Response(blob.stream().pipeThrough(new DecompressionStream('gzip'))).json();
  papers.splice(0,papers.length,...rows);
 }
 byId.clear();papers.forEach(p=>byId.set(p.id,p));facetsDirty=true;
}
let recentQueries=panel?[]:load('recent',[]),recentTimer;
if(!Array.isArray(recentQueries))recentQueries=[];
function renderRecent(){
 const root=$('recent');root.replaceChildren();$('history-wrap').hidden=!recentQueries.length;
 for(const q of recentQueries){
  const b=button(q,()=>{$('query').value=q;if($('area').value==='ai')$('area').value='full';setHint();searchNow();});
  b.title=q;root.append(b);
 }
 if(recentQueries.length)root.append(button(T('清空记录','Clear history'),()=>{
  clearTimeout(recentTimer);recentQueries=[];if(!panel)save('recent',[]);renderRecent();
 }));
}
function rememberQuery(q){
 clearTimeout(recentTimer);
 if(!q||q.length>512)return;
 recentTimer=setTimeout(()=>{
  if($('query').value.trim()!==q)return;
  recentQueries=[q,...recentQueries.filter(x=>x!==q)].slice(0,10);
  if(!panel)save('recent',recentQueries);
  renderRecent();
 },900);
}
function smartSnapshot(){
 return {q:$('query').value.trim(),flags:{...flags},filters:{cat,yr:$('yr').value,journal:$('journal').value,
  has:$('has').value,progress:$('progress').value,tags:[...selectedTags],shelf,mode:$('area').value==='quick'?'quick':'full'}};
}
function setSearchScope(changes){
 Object.assign(flags,changes);save('search',flags);syncModes();searchNow();
}
function showFilters(open){
 $('filters-menu').hidden=!open;
 $('filters').setAttribute('aria-expanded',String(open));
 if(open){
  closeExamples();showTools(false);
  if(!panel&&!parseWaiting&&!parseInfo?.job.running)parseRequest('parse-info');
  if(innerWidth<=850){
   togglePane('nav',false,false);
   togglePane('info',false,false);
  }
 }
}
function filterDefaults(){
 cat='';shelf='all';currentProject='';selectedTags.clear();
 for(const id of ['yr','journal','has','progress'])$(id).value='';
}
function openSaved(item){
 const f=item.filters||{};filterDefaults();cat=f.cat||'';shelf=f.shelf||'all';
 for(const k of ['yr','journal','has','progress'])$(k).value=f[k]||'';
 for(const k of f.tags||[])selectedTags.add(k);
 Object.assign(flags,{samePage:false,enhanced:true},item.flags||{});$('area').value=f.mode==='quick'?'quick':'full';syncModes();
 $('query').value=item.q;setHint();searchNow();
}
function editItem(kind,item=null,ids=[]){
 const project=kind==='project';
 const host=modal(project?T('课题文献夹','Project folder'):T('智能文献夹','Smart folder'));
 const input=node('input');input.placeholder=project?T('课题名称','Project name'):T('保存搜索名称','Saved search name');
 input.maxLength=96;input.value=item?.name||(!project?$('query').value.trim().slice(0,96):'');
 host.append(input,node('p','hint',project?T('只建立关联，原文件保持原位。','Files stay in place.'):
 T('每次打开按保存的条件重新检索本地库。','Runs against your current library each time.')));
 const saveItem=async()=>{
  const name=input.value.trim();if(!name)throw Error(T('请输入名称','Enter a name'));
  let data=project?{project:{name,...(item?{id:item.id}:{}),addIds:ids}}:{savedItem:{...(item||smartSnapshot()),name}};
  await persist(data);closeModal();
 };
 host.append(button(T('保存','Save'),safe(saveItem),'primary'));
 if(item)host.append(button(T('移除文献夹','Remove folder'),safe(async()=>{
  if(!await confirmAction(host,T('只移除文献夹，保留原文和笔记。','Remove this folder and keep papers and notes?')))return;
  await persist({[project?'deleteProject':'deleteSaved']:item.id});
  if(currentProject===item.id)currentProject='';refresh(true);closeModal();
 })));
 input.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)safe(saveItem)();};input.focus();input.select();
}
function confirmAction(host,msg){
 return new Promise(resolve=>{
  const row=node('div','dialog-row',msg);
  row.append(button(T('确认','Confirm'),()=>{row.remove();resolve(true);},'primary'),button(T('取消','Cancel'),()=>{row.remove();resolve(false);}));
  host.append(row);row.scrollIntoView({block:'nearest'});
 });
}
function projectPicker(ids){
 const host=modal(T('添加到课题 · '+ids.length+' 篇','Add to project · '+ids.length));
 host.append(node('p','hint',T('将文献收录到课题中，PDF 保留在原文件夹。','Papers are linked to projects. Files stay in place.')));
 for(const pr of workspace.projects){
  const all=ids.every(k=>pr.ids.includes(k)),row=node('div','dialog-row');
  row.append(node('strong','',pr.name),button(all?T('从课题移除','Remove from project'):T('加入','Add'),safe(async()=>{
   await persist({project:{id:pr.id,[all?'removeIds':'addIds']:ids}});closeModal();
  })));host.append(row);
 }
 host.append(button(T('＋ 新建课题','＋ New project'),()=>editItem('project',null,ids)));
}
function showPicks(){
 const host=modal(T('已选文献 · ','Selection · ')+chosen.size);
 const actions=node('div','controls');
 actions.append(button(T('科研对比','Compare'),()=>{closeModal();comparePicks();},'primary'),button(T('添加到课题','Add to project'),()=>projectPicker([...chosen])),
 button(T('清空选择','Clear selection'),()=>{chosen.clear();closeModal();renderList();exportState();}));host.append(actions);
 for(const id of chosen){
  const p=byId.get(id);if(!p)continue;
  const row=node('div','dialog-row');row.append(node('span','',title(p)),button('×',()=>{chosen.delete(id);renderList();exportState();if(chosen.size)showPicks();else closeModal();}));
  host.append(row);
 }
}
function comparePicks(){
 if(!chosen.size)return;
 return window.ShanhaiCompare.open({ids:[...chosen],api,jump,lang:language,allowAI:!panel});
}
let versionBusy=false;
async function changeVersions(op,req){
 if(versionBusy)return;
 versionBusy=true;
 try{
  await flushRecords();
  onlineState(await api(op,{...req,revision:workspace.revision,catalogRevision:lib.revision}));
  pinned=false;refresh(true);
  if($('query').value.trim())await searchNow();
  if($('workspace-modal').open)await versionManager(0);
 }finally{versionBusy=false;}
}
async function versionManager(offset=0){
 const host=modal(T('文献查重与合并','Find duplicates'),true);
 const canRecycle=!panel&&!lib.filesReadOnly&&workspace.canRecycle===true;
 host.append(node('p','hint',T('合并后只显示主版本。默认保留全部 PDF，补充材料和各版本笔记始终保留。','Only the main record is shown. Keep all PDFs by default. Supplementary files and notes are always kept.')));
 for(const id of canRecycle?workspace.recycled:[]){
  const p=byId.get(id);if(!p)continue;
  const row=node('div','dialog-row recycled');
  row.append(node('span','',T('回收站 · ','Trash · ')+mainDoc(p).path),button(T('恢复 PDF','Restore PDF'),safe(()=>changeVersions('restore-pdf',{id})),'restore-pdf'));host.append(row);
 }
 for(const [id,others] of Object.entries(workspace.versions)){
  const row=node('div','dialog-row');
  const restore=others.some(k=>workspace.recycled?.includes(k));
  const split=button(restore?T('拆分并恢复 PDF','Separate and restore'):T('拆分','Separate'),safe(()=>changeVersions('unmerge',{id})),'split-version');
  if(restore&&!canRecycle){split.textContent=T('请在独立版恢复','Restore in standalone app');split.disabled=true;}
  row.append(node('span','',parts(id).map(x=>title(x)).join(' · ')),split);host.append(row);
 }
 const loading=node('p','hint',T('正在核对 DOI、arXiv 和题名…','Checking DOI, arXiv and titles…'));host.append(loading);
 const r=await api('duplicates',{limit:15,offset});if(!host.contains(loading))return;
 loading.textContent=T('候选组 · ','Candidates · ')+r.count;
 for(const item of r.items){
  const ids=[item.id,...item.ids].filter(i=>byId.has(i));if(ids.length<2)continue;
  const row=node('div','candidate');row.append(node('small','',item.reason));
  const main=node('select');main.title=T('选择保留展示的主版本','Choose primary version');
  for(const id of ids){
   const p=byId.get(id),label=[p.year,p.journal_abbr||p.journal,title(p)].filter(Boolean).join(' · ');
   row.append(button(label,()=>previewPDF(p),'text-button'));main.append(option(id,label));
  }
  const choose=node('label','main-choice',T('主版本','Main version'));
  choose.append(main);
  const actions=node('div','merge-actions');
  const request=()=>({id:main.value,ids:ids.filter(i=>i!==main.value)});
  actions.append(button(T('合并 · 保留全部 PDF','Merge and keep all PDFs'),safe(()=>changeVersions('merge',request())),'primary keep-pdfs'));
  if(canRecycle&&ids.length===2){
   const remove=button(T('合并 · 删除另一份 PDF','Merge and remove the other PDF'),safe(async()=>{
    const req=request(),other=req.ids[0],keep=mainDoc(byId.get(req.id)),drop=mainDoc(byId.get(other));
    if(!confirm(T('合并后，确认删除下面列出的另一份正文 PDF？\n\n保留\n'+keep.path+'\n\n移入文献库回收站\n'+drop.path+
     '\n\n补充材料和笔记保留。可在此恢复，回收站仍占磁盘空间。',
     'Merge and remove the other main PDF?\n\nKeep\n'+keep.path+'\n\nMove to library trash\n'+drop.path+
     '\n\nNotes and supplements stay. Files in trash still use disk space.')))return;
    await changeVersions('merge-delete',{...req,deletePdf:other,confirmDelete:true});
   }),'remove-pdf');
   const sync=()=>{
    remove.disabled=ids.some(id=>!mainDoc(byId.get(id))||mainDoc(byId.get(id)).missing);
    remove.title=T('确认后移入文献库回收站 · ','Confirm before moving to library trash · ')+(mainDoc(byId.get(request().ids[0]))?.path||'');
   };
   main.onchange=sync;sync();actions.append(remove);
  }
  row.append(choose,actions);
  host.append(row);
 }
 if(offset)host.append(button(T('上一页','Back'),safe(()=>versionManager(offset-15))));
 if(offset+r.items.length<r.count)host.append(button(T('下一页','Next'),safe(()=>versionManager(offset+15))));
}

function facets(){
 if(!facetsDirty)return facet;
 const counts=new Map(lib.categories.map(name=>[name,0])),tags=new Map(),states={unread:0,reading:0,read:0,star:0};
 const years=new Set(),sources=new Set(),kinds=new Set();folders=new Map();
 const collect=path=>{
  const i=path.lastIndexOf('/');if(i<1)return;
  const parent=path.slice(0,i);if(!folders.has(parent))folders.set(parent,new Set());folders.get(parent).add(path);
 };
 for(const p of papers){
  if(owners.has(p.id))continue;
  const r=rec(p.id);states[r.status||'unread']++;if(r.starred)states.star++;
  if(p.year)years.add(String(p.year));
  if(p.journal||p.journal_abbr)sources.add(p.journal||p.journal_abbr);
  if(p.summary_kind||p.processing)kinds.add(p.summary_kind||p.processing);
  let path=pathOf(p);
  while(path){
   collect(path);counts.set(path,(counts.get(path)||0)+1);
   const i=path.lastIndexOf('/');if(i<0)break;path=path.slice(0,i);
  }
  for(const [arr,pre] of [[themes(p),'t:'],[software(p),'s:']])for(const n of arr)tags.set(pre+n,(tags.get(pre+n)||0)+1);
 }
 for(const path of knownFolders)collect(path);
 function options(id,first,values,fmt=s=>s){
  const sel=$(id),old=sel.value;sel.replaceChildren(option('',first),...values.map(k=>option(k,fmt(k))));sel.value=values.includes(old)?old:'';
 }
 options('yr',T('全部年份','Year'),[...years].sort().reverse());
 options('journal',T('全部期刊','Journal'),[...sources].sort());
 options('progress',T('全部摘要','Abstract type'),[...kinds],kindLabel);
 options('tag-filter',T('标签与软件','Tags & tools'),[...tags.keys()].sort(),k=>(k.startsWith('s:')?T('软件 · ','Software · '):'')+k.slice(2)+' ('+tags.get(k)+')');
 facetsDirty=false;return facet={counts,states,total:papers.length-ownersInList()};
}
function ownersInList(){let count=0;for(const key of owners.keys())if(byId.has(key))count++;return count;}
function kindLabel(k){
 return ({full_pdf:T('PDF 摘要译文','Translated PDF abstract'),full_web:T('公开摘要译文','Published abstract'),original_only:T('原文摘要','Original'),original_chinese:T('中文原文','Chinese'),unavailable:T('暂无摘要','Unavailable')})[k]||k;
}
function nav(){
 renderRecent();
 const {counts,states,total}=facets();
 for(const id of ['shelves','categories','projects','saved'])$(id).replaceChildren();
 function item(host,name,count,active,fn){
  const b=button('',fn,active?'active':'');b.append(node('span','item-label',name));
  if(count!=null)b.append(node('span','num',count.toLocaleString()));
  b.setAttribute('aria-pressed',String(active));host.append(b);return b;
 }
 for(const [k,label] of [['all',T('全部文献','All papers')],['unread',labelStatus('unread')],['reading',labelStatus('reading')],['read',labelStatus('read')],['star',T('我的收藏','Starred')]]){
  item($('shelves'),label,k==='all'?total:states[k],shelf===k&&(!(cat||currentProject)||k!=='all'),()=>{
   if(k==='all')filterDefaults();else shelf=shelf===k?'all':k;
   refresh(true);
  });
 }
 for(const pr of workspace.projects){
  const row=node('div','nav-line');$('projects').append(row);
  item(row,pr.name,pr.ids.length,currentProject===pr.id,()=>{const prev=currentProject;filterDefaults();currentProject=prev===pr.id?'':pr.id;refresh(true);});
  row.append(button('⋯',()=>editItem('project',pr),'more'));
  dropZone(row,ids=>persist({project:{id:pr.id,addIds:ids}}));
 }
 for(const s of workspace.saved){
  const row=node('div','nav-line');$('saved').append(row);
  item(row,s.name,null,false,()=>openSaved(s));row.append(button('⋯',()=>editItem('saved',s),'more'));
 }
 if(!workspace.projects.length)$('projects').append(button(T('新建课题文献夹','New project'),()=>editItem('project'),'start-item'));
 if(!workspace.saved.length)$('saved').append(button(T('保存当前搜索','Save current search'),()=>editItem('saved'),'start-item'));
 function folder(k,depth){
  const row=node('div','nav-line tree');row.style.paddingLeft=Math.min(5,depth)*12+'px';$('categories').append(row);
  const open=foldedFolders.has(k);
  const toggle=button(open?'▾':'▸',safe(async()=>{
   if(open)foldedFolders.delete(k);
   else{
    foldedFolders.add(k);
    try{const data=await api('children',{path:k});for(const v of data.items)knownFolders.add(v);facetsDirty=true;}
    catch(e){if(!folders.get(k)?.size)notice(e.message);}
   }
   nav();
  }),'twisty');toggle.setAttribute('aria-expanded',String(open));toggle.title=T('展开子分类','Subfolders');row.append(toggle);
  const b=item(row,k.split('/').pop(),counts.get(k)||0,k===cat,e=>{
   const now=performance.now();
   if(!lib.filesReadOnly&&e.detail&&lastCategory===k&&now-lastClick<510){editFolder(b,k);return;}
   lastCategory=k;lastClick=now;cat=k;currentProject='';refresh(true);
   $('categories').querySelector('.active')?.focus({preventScroll:true});
  });
  b.dataset.folder=k;b.title=k;
  if(!lib.filesReadOnly){
  b.title=k+' · '+T('双击或按 F2 重命名，右键管理','Double click or F2 to rename, right click for options');
  b.onkeydown=e=>{if(e.key==='F2'){e.preventDefault();editFolder(b,k);}};
  b.oncontextmenu=e=>{
   e.preventDefault();const host=modal(k);
   host.append(button(T('新建子分类','New subfolder'),()=>{closeModal();showGroupDialog('create',k);}),
    button(T('重命名','Rename'),()=>{closeModal();editFolder(b,k);}),
    button(T('移动所选文献到这里','Move selection here'),()=>{closeModal();if(chosen.size)showGroupDialog('move',k);}));
  };
  dropZone(row,ids=>showGroupDialog('move',k,ids));
  }
  if(open){
   for(const sub of [...(folders.get(k)||[])].sort())folder(sub,depth+1);
   if(lib.filesReadOnly)return;
   const add=button(T('＋ 子分类','＋ Subfolder'),()=>showGroupDialog('create',k),'start-item');add.style.paddingLeft=(depth+1)*12+15+'px';$('categories').append(add);
  }
 }
 for(const k of lib.categories)folder(k,0);
}
function dropZone(row,fn){
 row.ondragover=e=>{if(e.dataTransfer.types.includes('application/x-shanhai')){e.preventDefault();row.classList.add('drag-over');}};
 row.ondragleave=()=>row.classList.remove('drag-over');
 row.ondrop=safe(async e=>{
  e.preventDefault();row.classList.remove('drag-over');
  const id=e.dataTransfer.getData('application/x-shanhai');if(!byId.has(id))return;
  await fn(chosen.has(id)?[...chosen]:[id]);
 });
}
function resetToTop(){window.scrollTo(0,0);$('list').scrollTop=0;}
function turn(n){
 page=n;const start=(n-1)*pageSize;
 if(!pinned){current=shown[start]?.id||null;tab='summary';}
 renderList();detail();resetToTop();
}
function jump(doc,page=1){
 if(panel)return call('open',{id:doc,page}).catch(e=>notice(e.message));
 const url=libraryPort+'/pdf/'+doc+'#page='+page;
 window.open(url,'_blank','noopener,noreferrer');
}
function previewPDF(p){
 const d=mainDoc(p);if(!d||d.missing)return;
 if(panel)return jump(d.id);
 $('pdf-heading').textContent=title(p);$('pdf-frame').src=libraryPort+'/pdf/'+d.id;
 if(!$('pdf-preview').open)$('pdf-preview').showModal();
}
async function showRelated(host,p){
 host.append(node('p','hint',T('正在匹配本地文献…','Finding related papers…')));
 const {items}=await api('related',{id:p.id,limit:12});
 host.replaceChildren();
 for(const x of items){
  const ref=byId.get(owner(x.id));if(!ref||ref.id===p.id)continue;
  const entry=button(title(ref),()=>{pinned=true;tab='summary';current=ref.id;detail();},'recommend');
  entry.append(node('small','',x.reasons.join(' · ')));host.append(entry);
 }
 if(!host.childNodes.length)host.append(node('p','hint',T('暂无相似文献','No related papers')));
}
async function showEvidence(host,p){
 const search=node('input');search.type='search';search.placeholder=T('在正文和补充材料中搜索，按回车确认','Find in this paper and SI · Enter');
 const lines=node('div','hit');lines.dataset.pid=p.id;host.append(search,lines);
 search.onkeydown=safe(async e=>{
  if(e.key!=='Enter'||e.isComposing||!search.value.trim())return;
  const q=search.value.trim();lines.textContent=T('正在检索…','Searching…');const items=[];
  for(const x of parts(p.id))items.push(...(await api('within',{id:x.id,q,enhanced:flags.enhanced})).items);
  if(q!==search.value.trim())return;
  paint(lines,items);if(!items.length)lines.textContent=T('本篇未找到匹配','No matches here');
 });
 let hits=hitsFor(p);
 if(!matchesNow||!hits){lines.textContent=T('输入关键词，查看原文片段并跳转到对应页。','Search within this paper above.');return;}
 const criteria=matchesNow.criteria,key=matchesNow.key;
 let offset=0;
 const more=button(T('查看更多匹配页','More pages'),safe(loadMore));host.append(more);
 async function loadMore(){
  const ids=parts(p.id).map(x=>x.id);
  const response=await api('evidence',{ids,limit:25,offset,key,...(panel?{criteria}:{})});
  const all=ids.flatMap(k=>response[k]||[]);const batch=node('div','hit');batch.dataset.pid=p.id;
  paint(batch,all);lines.append(batch);offset+=25;more.hidden=!ids.some(k=>(response[k]||[]).length===25);
 }
 await loadMore();
}
function focusQuery(){if($('detail').classList.contains('overlay'))togglePane('info',false);$('query').focus();$('query').select();}
const canWake=lib.private&&location.protocol==='file:'&&document.querySelector('meta[name="foxit-native"]')?.content==='1';
function bindStudio(){
 $('new-category').hidden=Boolean(lib.filesReadOnly);
 const setTheme=()=>{
  const value=$('theme').value;
  document.documentElement.dataset.theme=value==='auto'?(matchMedia('(prefers-color-scheme:dark)').matches?'dark':'light'):value;
 };
 $('theme').value=load('theme','auto');$('theme').onchange=()=>{save('theme',$('theme').value);setTheme();};setTheme();
 matchMedia('(prefers-color-scheme:dark)').addEventListener('change',setTheme);
 $('density').value=load('density','standard');document.body.dataset.density=$('density').value;
 $('density').onchange=()=>{save('density',$('density').value);document.body.dataset.density=$('density').value;renderList();};
 $('close-modal').onclick=closeModal;$('pdf-preview').onclose=()=>$('pdf-frame').removeAttribute('src');$('close-pdf').onclick=()=>$('pdf-preview').close();
 $('filters').onclick=()=>showFilters($('filters-menu').hidden);
 $('apply-filter').onclick=()=>{showFilters(false);$('filters').focus();};
 $('reset').onclick=()=>{
  filterDefaults();showFilters(false);
  if(flags.samePage||!flags.si||!flags.enhanced)setSearchScope({samePage:false,si:true,enhanced:true});else refresh(true);
  $('filters').focus();
 };
 document.addEventListener('click',e=>{
  if(!$('filters-menu').hidden&&!e.target.closest('#filters,#filters-menu'))showFilters(false);
 });
 for(const id of ['yr','journal','has','progress'])$(id).onchange=()=>refresh(true);
 $('add-project').onclick=()=>editItem('project');$('save-query').onclick=()=>editItem('saved');
 $('picked').onclick=showPicks;$('to-project').onclick=()=>projectPicker([...chosen]);
 $('compare').onclick=safe(comparePicks);$('duplicates').onclick=safe(()=>{showTools(false);return versionManager();});
 $('persistence').onclick=()=>safe(async()=>{
  if(!connected&&canWake){
   location.href='shanhai-pdf://search/'+lib.token;
   for(let i=0;i<12;i++){
    await new Promise(resolve=>setTimeout(resolve,650));
    try{await api('state');break;}catch{}
   }
  }
  if(connected)await flushRecords();
  await restoreState();refresh();
 })();
 window.addEventListener('pagehide',flushRecords);
 document.addEventListener('visibilitychange',async()=>{
  if(document.hidden){await flushRecords();return;}
  if(!connected||document.querySelector('dialog[open]')||document.activeElement?.closest('input,textarea'))return;
  await flushRecords();
  if(Object.keys(pending).length)return;
  await enqueue(async()=>{
   const state=await api('state');
   if(state.revision!==workspace.revision&&!Object.keys(pending).length){onlineState(state);refresh();}
  }).catch(()=>{});
 });
 document.addEventListener('keydown',e=>{
  if(e.isComposing||document.querySelector('dialog[open]'))return;
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();focusQuery();return;}
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='f'&&current){
   e.preventDefault();togglePane('info',true);tab='hits';detail();$('detail input[type=search]')?.focus();return;
  }
  if(e.key==='Escape'&&!$('filters-menu').hidden){showFilters(false);$('filters').focus();return;}
  if(e.target.closest('input,textarea,select,[contenteditable]'))return;
  if(e.key==='Escape'&&innerWidth<=850)togglePane('info',false);
  if(!shown.length)return;
  if(e.key===' '&&!e.target.closest('button,a')){e.preventDefault();previewPDF(byId.get(current)||shown[0]);}
  if(['ArrowDown','ArrowUp'].includes(e.key)){
   e.preventDefault();let i=shown.findIndex(p=>p.id===current);i=Math.max(0,Math.min(shown.length-1,i+(e.key==='ArrowDown'?1:-1)));
   page=1+Math.floor(i/pageSize);pinned=false;selectPaper(shown[i]);$('list .selected')?.scrollIntoView({block:'nearest'});
  }
 });
}
async function startStudio(){
 if(lib.total)$('persistence').textContent=T('正在加载题录…','Loading catalogue…');
 try{
  await fillCatalog();
  try{await restoreState();}catch(e){$('persistence').textContent=canWake?T('点击启动全文检索','Click to start local service'):T('离线题录 · 请运行 open-library.cmd','Offline · Run open-library.cmd');}
  if(!document.activeElement?.closest('#detail textarea,#folder-editor'))refresh();
 }catch(e){notice(T('完整题录加载失败，请运行 open-library.cmd。','Run open-library.cmd for the full library. ')+e.message);}
}
