/* Evidence and comparison work entirely inside the current library view. */
(() => {
 'use strict';
 const element=(tag,text,cls)=>{
   const el=document.createElement(tag);
   if(text!=null)el.textContent=text;
   if(cls)el.className=cls;
   return el;
 };
 const button=(text,fn,cls)=>{
   const b=element('button',text,cls);
   b.type='button';b.onclick=fn;
   return b;
 };
 function check(text,checked,change) {
   const label=element('label'),box=element('input');
   box.type='checkbox';box.checked=checked;box.onchange=()=>change(box.checked);
   label.append(box,document.createTextNode(text));
   return label;
 }
 const compact=(text,n=180)=>String(text||'').slice(0,n);
 function downloadBlob({base64,name,mime}){
   const bytes=Uint8Array.from(atob(base64),c=>c.charCodeAt(0));
   const href=URL.createObjectURL(new Blob([bytes],{type:mime}));
   const a=element('a');a.href=href;a.download=name;
   document.body.append(a);a.click();a.remove();
   setTimeout(()=>URL.revokeObjectURL(href),60000);
 }
 async function open({ids,api,jump,lang='zh',allowAI=false,download=downloadBlob}){
   const en=lang==='en',T=(zh,other)=>en?other:zh;
   const earlier=document.getElementById('sh-compare');
   if(earlier?.open){earlier.focus();return;}
   const selected=Array.from(new Set(ids));
   const dlg=element('dialog');dlg.id='sh-compare';dlg.setAttribute('aria-labelledby','cmp-h');
   const top=element('div',null,'cmp-bar'),heading=element('h2',T('文献对比','Compare papers'));
   heading.id='cmp-h';
   const count=element('span',selected.length+T(' 篇',' papers'),'cmp-count');
   const tools=element('div',null,'cmp-tools');
   const close=button('×',()=>exit(),'cmp-x');close.setAttribute('aria-label',T('关闭','Close'));
   top.append(heading,count,tools,close);
   const status=element('div',T('正在检索已选论文的正文及 SI…','Collecting evidence from selected papers and SI…'),'cmp-status');
   status.setAttribute('role','status');
   const info=element('div',null,'cmp-info');
   const desk=element('div',null,'cmp-desk'),body=element('div',null,'cmp-scroll');
   const table=element('table'),drawer=element('div',null,'cmp-drawer');
   body.append(table);drawer.hidden=true;desk.append(body,drawer);
   const note=element('div',T('仅对比已选文献。单元格可编辑，关闭前请导出修改。','Edits last until this dialog closes. Export before closing.'),'cmp-foot');
   dlg.append(top,status,info,desk,note);document.body.append(dlg);
   let dirty=false,busy=false,hideAction=null;
   dlg.addEventListener('close',()=>dlg.remove(),{once:true});
   dlg.oncancel=e=>{e.preventDefault();exit();};
   dlg.onkeydown=e=>e.stopPropagation();
   dlg.showModal();
   function tell(msg,error=false){
     status.textContent=msg;status.classList.toggle('cmp-error',error);
     status.hidden=!msg;
   }
   function hideDrawer(){
     drawer.hidden=true;drawer.replaceChildren();hideAction=null;
     desk.classList.remove('cmp-split');
     table.querySelectorAll('.cmp-active').forEach(el=>el.classList.remove('cmp-active'));
   }
   function pane(title,back=hideDrawer){
     hideDrawer();hideAction=back;
     drawer.hidden=false;desk.classList.add('cmp-split');
     const bar=element('div',null,'cmp-pane-heading');
     const stop=button(T('返回','Back'),back);
     bar.append(element('h3',title),stop);drawer.append(bar);
     stop.focus({preventScroll:true});drawer.scrollTop=0;
   }
   function exit(){
     if(hideAction){hideAction();return;}
     if(!dirty){dlg.close();return;}
     pane(T('保留对比修改','Keep your changes'));
     drawer.append(element('p',T('关闭后，本次手动填写的内容将丢失。请先导出表格。','Closing discards manual edits. Export your table first.')),
       button(T('放弃并关闭','Discard and close'),()=>dlg.close()),
       button(T('继续编辑','Keep editing'),hideDrawer,'cmp-solid'));
   }
   if(!selected.length||selected.length>12){
     tell(T('请勾选 1 至 12 篇文献。当前选择未被裁剪，请返回调整。','Select 1–12 papers. Your original selection is unchanged.'),true);
     return;
   }
   let report;
   try{report=await api('compare',{ids:selected});}
   catch(e){tell(e.message,true);return;}
   if(!dlg.open)return;
   const {papers,fields}=report;
   const label=field=>en?field.en:field.zh;
   const source=h=>(h.si?'SI':T('正文','PDF'))+' · '+T('第 '+h.page+' 页','p. '+h.page)+(h.ocr?' · OCR':'');
   const empty=T('未找到依据','No evidence');
   const title=p=>compact(p.title,390);
   const owner=(p,i)=>'['+(i+1)+'] '+title(p);
   const activeFields=new Set(fields.map(f=>f.id));
   const cells=new Map();
   const key=(p,f)=>p.id+'_'+f.id;
   function entry(p,f){
     const id=key(p,f);
     if(!cells.has(id)){
       const proposals=p.candidates[f.id]||[];
       cells.set(id,{proposals,hit:proposals[0]||null,value:proposals[0]?.value||'',kind:proposals.length?'local':'blank'});
     }
     return cells.get(id);
   }
   const kinds={local:T('本地候选','Local candidate'),manual:T('手动填写','Manual'),
     ai:T('AI 筛选','AI selection'),chosen:T('已核选','Reviewed'),blank:empty};
   const missing=papers.filter(p=>!p.pages).length;
   const pages=papers.reduce((n,p)=>n+p.pages,0);
   info.append(element('span',T('本机读取 '+pages+' 页，含 SI。候选值需核对，空白不代表论文未报告。','Scanned '+pages+' local pages including SI. Check sources. Missing matches are inconclusive.')));
   if(papers.some(p=>p.limited))info.append(element('span',T('长文档仅查前 120 个有效页。','Only the first 120 indexed text pages per file were checked.'),'cmp-warn'));
   if(missing)info.append(element('span',T(missing+' 篇暂无可用正文，请更新索引或运行 OCR。',missing+' papers lack indexed text. Update the index or run OCR.'),'cmp-warn'));
   tell('');
   function evidence(p,f,cell,host){
     pane(label(f)+T(' · 证据',' · Evidence'));host.classList.add('cmp-active');
     drawer.append(element('p',title(p),'cmp-muted'));
     for(const h of cell.proposals){
       const block=element('div',null,'cmp-quote');
       const actions=element('div',null,'cmp-choice');
       const quote=element('p'),start=h.quote.indexOf(h.value);
       quote.append(document.createTextNode(h.quote.slice(0,start)),element('mark',h.value),document.createTextNode(h.quote.slice(start+h.value.length)));
       const openPage=button(source(h)+' ↗',async()=>{
         try{await jump(h.doc,h.page);}catch(e){tell(e.message,true);}
       },'cmp-link');
       const use=button(T('采用此值','Use value'),()=>{
         Object.assign(cell,{hit:h,value:h.value,kind:'chosen'});dirty=true;hideDrawer();paint();
       },cell.hit===h?'cmp-solid':'');
       actions.append(openPage,use);block.append(actions,quote);
       drawer.append(block);
     }
     drawer.append(button(T('清空该项','Clear cell'),()=>{
       Object.assign(cell,{hit:null,value:'',kind:'blank'});dirty=true;hideDrawer();paint();
     }));
   }
   function paint(){
     const oldX=body.scrollLeft,oldY=body.scrollTop;
     const head=element('thead'),tr=element('tr'),corner=element('th',T('对比项目','Parameter'));
     corner.scope='col';tr.append(corner);
     papers.forEach((p,i)=>{
       const th=element('th');th.scope='col';
       const details=element('details'),summary=element('summary',owner(p,i));
       summary.title=title(p);
       details.append(summary,element('div',p.doi||T('暂无 DOI','DOI unavailable'),'cmp-muted'));
       th.append(element('div',[p.year,p.journal].filter(Boolean).join(' · ')||T('文献','Paper'),'cmp-venue'),details);
       tr.append(th);
     });
     head.append(tr);
     const tbody=element('tbody');
     for(const f of fields){
       if(!activeFields.has(f.id))continue;
       const row=element('tr'),name=element('th',label(f));
       name.scope='row';row.append(name);
       papers.forEach((p,i)=>{
         const cell=entry(p,f),td=element('td'),inp=element('input');
         inp.type='text';inp.maxLength=220;inp.value=cell.value;inp.placeholder=empty;
         inp.setAttribute('aria-label',label(f)+' · '+(i+1));inp.title=cell.value;
         const line=element('div',null,'cmp-meta');
         function meta(){
           line.replaceChildren();
           if(cell.proposals.length){
             const ref=button(cell.hit?source(cell.hit):T('查看依据','Evidence'),()=>evidence(p,f,cell,td),'cmp-link');
             if(cell.proposals.length>1)ref.append(' ('+cell.proposals.length+')');
             ref.title=T('核对原句及其他候选值','Review quotes and other candidates');
             line.append(ref);
           }
           if(cell.kind!=='blank'&&cell.kind!=='local')line.append(element('span',kinds[cell.kind]));
         }
         inp.oninput=()=>{
           if(!drawer.hidden)hideDrawer();
           cell.value=inp.value;cell.hit=null;cell.kind=inp.value?'manual':'blank';
           inp.title=cell.value;dirty=true;meta();
         };
         inp.onfocus=()=>inp.select();
         meta();td.append(inp,line);row.append(td);
       });
       tbody.append(row);
     }
     table.replaceChildren(head,tbody);body.scrollLeft=oldX;body.scrollTop=oldY;
   }
   function fieldOptions(){
     pane(T('选择对比项目','Choose parameters'));
     const list=element('div',null,'cmp-field-list');
     const addField=f=>{
       list.append(check(label(f),activeFields.has(f.id),on=>{
         if(!on&&activeFields.size===1){tell(T('请至少保留一行。','Keep at least one row.'),true);fieldOptions();return;}
         tell('');if(on)activeFields.add(f.id);else activeFields.delete(f.id);paint();
       }));
     };
     fields.forEach(addField);drawer.append(list);
     const custom=element('input');custom.type='text';custom.maxLength=42;
     custom.placeholder=T('自定义手填项目，如应变','Manual parameter, e.g. strain');
     custom.setAttribute('aria-label',custom.placeholder);
     const add=button(T('添加行','Add row'),()=>{
       const s=custom.value.trim();
       if(!s||fields.some(f=>label(f)===s)||fields.length>=30){tell(T('请输入不同的项目名，总计最多 30 行。','Choose a new name. Up to 30 rows.'),true);return;}
       const f={id:'manual'+fields.length,zh:s,en:s};
       tell('');fields.push(f);activeFields.add(f.id);addField(f);dirty=true;custom.value='';paint();
     });
     custom.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();add.click();}};
     drawer.append(custom,add,button(T('完成','Done'),hideDrawer,'cmp-solid'));
   }
   async function previewAI(){
     if(busy)return;
     busy=true;tell(T('检查本机模型设置…','Checking AI settings locally…'));
     let settings;
     try{settings=await api('compare-ai',{preview:true});}
     catch(e){tell(e.message,true);return;}
     finally{busy=false;}
     if(!dlg.open)return;
     const provider=settings.provider,config=settings.providers[provider],model=config.model;
     if(!config.saved&&!config.env){tell(T('请先在搜索设置中配置模型密钥。','Set a provider key in Search settings first.'),true);return;}
     pane(T('确认发送原文片段','Review excerpts'));
     tell('');
     const providerTitle=provider==='kimi'?'Kimi':'DeepSeek';
     drawer.append(element('p',providerTitle+' · '+model),
       element('p',T('仅发送下方勾选的参数名、候选值、片段和编号。服务可能收费。AI 只能筛选已有值，不会替换手填或已核选内容。','Only checked field names, values, excerpts and numbers are sent. Fees may apply. AI selects existing values and leaves reviewed and manual cells intact.')));
     const actions=element('div',null,'cmp-choice');
     const queue=[];
     const send=button('',submit,'cmp-solid');
     const refresh=()=>{const n=queue.filter(x=>x.checked).length;send.disabled=!n||n>72||busy;send.textContent=T('确认发送','Confirm and send')+' ('+n+'/72)';};
     actions.append(send,button(T('清空勾选','Clear all'),()=>{
       for(const el of drawer.querySelectorAll('input:checked'))el.checked=false;
       queue.forEach(item=>item.checked=false);refresh();
     }));
     drawer.append(actions);
     papers.forEach((p,i)=>{
       const group=element('div',null,'cmp-group');
       for(const f of fields){
         if(!activeFields.has(f.id))continue;
         const cell=entry(p,f);
         if(cell.kind!=='local'&&cell.kind!=='ai')continue;
         for(const hit of cell.proposals){
           const item={id:p.id,field:f.id,hit,cell,checked:false};
           queue.push(item);
           const box=check(label(f)+' · '+hit.value+' · '+source(hit),false,on=>{item.checked=on;refresh();});
           box.append(element('span',hit.quote,'cmp-excerpt'));group.append(box);
         }
       }
       if(group.childElementCount){
         group.prepend(element('h4',owner(p,i)));
         const select=button(T('勾选本文全部片段','Select all for paper'),()=>{
           for(const el of group.querySelectorAll('input:not(:checked)'))el.click();
         });
         drawer.append(select,group);
       }
     });
     if(!queue.length)drawer.append(element('p',T('暂无待筛选的原文候选。','No local candidates for AI review.')));
     refresh();
     async function submit(){
       if(busy)return;
       const selected=queue.filter(item=>item.checked);
       if(!selected.length||selected.length>72)return;
       const items=selected.map(({id,field,hit})=>({id,field,...hit}));
       busy=true;refresh();
       tell(T('AI 正在核对选中的片段…','Reviewing selected excerpts…'));
       drawer.querySelectorAll('button,input').forEach(b=>b.disabled=true);
       try{
         const result=await api('compare-ai',{provider,model,confirm:true,items});
         if(!dlg.open)return;
         for(const index of result.keep){
           const {cell,hit}=selected[index];
           if(cell.kind==='local'||cell.kind==='ai')Object.assign(cell,{value:hit.value,hit,kind:'ai'});
         }
         if(result.keep.length)dirty=true;
         hideDrawer();paint();
         tell(T('AI 已筛选 '+result.keep.length+' 项，未确认项仍为本地候选，请核对原文。','AI selected '+result.keep.length+' values. Other entries remain local candidates.'));
       }catch(e){hideDrawer();tell(e.message,true);}
       finally{busy=false;}
     }
   }
   async function save(format){
     if(busy)return;
     const table=[[T('对比项目','Parameter'),...papers.map(owner)],
                  [T('年份与期刊','Year and journal'),...papers.map(p=>[p.year,p.journal].filter(Boolean).join(' · '))],
                  ['DOI',...papers.map(p=>compact(p.doi,350))]];
     const evidence=[[T('文献','Paper'),T('对比项目','Parameter'),T('原值','Value'),T('来源','Source'),T('位置','Location'),T('原文片段','Quoted text')]];
     for(const f of fields){
       if(!activeFields.has(f.id))continue;
       const row=[label(f)];
       papers.forEach((p,i)=>{
         const {hit,value,kind}=entry(p,f);
         if(!value.trim()){row.push(empty);return;}
         row.push(value+' · '+(hit?source(hit)+' · ':'')+kinds[kind]);
         evidence.push(['['+(i+1)+']',label(f),value,kinds[kind],hit?source(hit):'',hit?.quote||'']);
       });
       table.push(row);
     }
     busy=true;
     try{
       const file=await api('compare-export',{format,table,evidence,lang});
       await download(file);
       tell(T('已生成对比表和引文依据。','Comparison and evidence prepared.'));
     }catch(e){tell(e.message,true);}
     finally{busy=false;}
   }
   tools.append(button(T('调整项目','Fields'),fieldOptions));
   if(allowAI)tools.append(button(T('AI 筛选','AI review'),previewAI));
   tools.append(button('Markdown',()=>save('md')),button(T('导出 Excel','Export Excel'),()=>save('xlsx'),'cmp-solid'));
   paint();
 }
 window.ShanhaiCompare={open};
})();
