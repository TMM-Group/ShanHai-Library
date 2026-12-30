// Search shortcuts and the local page recognition dialog.
const engineNames={mineru:'MinerU 4.5',dtocr:'DT-OCR 1.0',paddle:'PaddleOCR-VL 1.8',local:'RapidOCR'};
const servicePorts={mineru:8003,dtocr:8080,paddle:8081};
const servicePaths={mineru:'/v1/file_parse',dtocr:'/parse',paddle:'/layout-parsing'};
let parseTimer,parseInfo,scanCoverage,parseWaiting=false,parseNonce=0;
const engineKey=()=>document.querySelector('#parse-dialog input[name=engine]:checked').value;
const isHttp=()=>engineKey()!=='local'&&$('engine-mode').value==='service';
const parsePort=()=>isHttp()?Number($('engine-port').value):0;
const pdfFlags=['si','samePage','enhanced'];
function syncSavedPages(){
 const total=parseInfo?.recognizedPages;
 const available=Number.isInteger(total)?total>0:!panel&&!!parseInfo;
 $('saved-toggle').hidden=!available;
 $('include-enhanced').checked=available&&flags.enhanced;
 const hint=$('saved-hint');
 if(!available){
  hint.textContent=panel?T('在独立版识别页面后刷新侧栏。','Recognize pages in the standalone app, then refresh the panel.'):total===0?T('尚无手动识别结果。可在「文献工具」中识别指定页。','No saved pages yet. Use Tools to recognize PDF pages.'):T('暂未获取手动识别记录','Recognition status unavailable');
 }else{
  const count=Number.isInteger(total)?T('已保存 '+total.toLocaleString()+' 页。','Saved pages: '+total.toLocaleString()+'. '):'';
  hint.textContent=count+T('此选项只影响搜索范围，不会启动识别。','This option only changes the search scope. No OCR is started.');
 }
}
function syncModes(){
 const quick=$('area').value==='quick';
 $('pdf-search-options').hidden=quick;
 $('syntax-open').hidden=quick;
 for(const k of pdfFlags)$('include-'+k).checked=flags[k];
 syncSavedPages();
 if(quick)closeExamples();
}
function showTools(open){
 $('tool-list').hidden=!open;
 $('tool-toggle').setAttribute('aria-expanded',String(open));
 if(open){closeExamples();showFilters(false);}
}
function closeExamples(){
 $('examples').hidden=true;$('syntax-open').setAttribute('aria-expanded','false');
}
function showExamples(){
 if(!$('examples').hidden){closeExamples();return;}
 showFilters(false);showTools(false);
 const examples=$('examples'); examples.replaceChildren();
 for(const [q,desc] of [
  ['body:VASP AND si:VASP',T('正文和附件均有命中','Both main PDF and SI')],
  ['SrRuO₃ 软模',T('化学式与双语术语','Formula and bilingual terms')],
  ['title:BaTiO3 AND year:2020-2026',T('题名与年份范围','Title and year range')],
  ['(MACE OR DeepMD) NOT review',T('布尔组合','Boolean logic')],
  ['table:520',T('已识别的表格','Recognized tables')],
  ['formula:BaTiO3',T('已识别的公式','Recognized formulas')]
 ]){
  const item=button('',()=>{closeExamples();$('query').value=q;$('query').focus();searchNow();});
  item.append(node('code','',q),node('small','',desc));examples.append(item);
 }
 examples.hidden=false;$('syntax-open').setAttribute('aria-expanded','true');
}
function parseSelection(){
 const mode=$('parse-scope').value;
 if(mode==='pending')return [];
 const ids=mode==='chosen'?[...chosen]:current?[current]:[];
 return [...new Set(ids.flatMap(id=>parts(id).map(x=>x.id)))];
}
function parseForm(){
 const k=engineKey(),http=isHttp(),mode=$('parse-scope').value, pending=mode==='pending';
 const info=parseInfo||{},job=info.job||{},busy=!!job.running||parseWaiting,ready=!!parseInfo;
 const available=name=>info.local?.[name]??(name==='local');
 const missing=ready&&!http&&!available(k);
 $('install-hint').hidden=!missing;
 $('install-command').textContent=k==='local'?'python -m pip install rapidocr-onnxruntime':'python install_optional.py '+k;
 $('service-config').hidden=k==='local';$('engine-endpoint').hidden=!http;
 $('service-tip').textContent=http?T('仅发送单页图像到本机 '+servicePaths[k]+'。请确认服务的上游也在本机。','Only a page image is sent to localhost '+servicePaths[k]+'. Verify that its upstream is local.') :
  missing?T('尚未安装，可切换到本机 HTTP 服务。','Not installed. A loopback service is also supported.'):T('使用本地模型，建议先试一页。','Offline weights only. Try one page first on CPU.');
 $('engine-summary').textContent=engineNames[k]+' · '+(http?'127.0.0.1:'+parsePort():missing?T('未安装','Not installed'):T('本机离线 · CPU','Offline · CPU'))+
  (!missing&&info.checked?.[k]===parsePort()?T(' · 样例通过',' · Sample passed'):'');
 for(const name of Object.keys(engineNames)){
  const label=$('stat-'+name),n=info.counts?.[name]||0;
  label.textContent=!ready?'…':available(name)?T('已安装','Installed'):T('未安装','Not installed');
  label.title=n?T('已保存 '+n+' 页，卸载后仍可检索。',n+' saved pages remain searchable after uninstall.'):'';
  label.classList.toggle('ready',!!available(name));
 }
 $('range-row').hidden=pending;
 const range=$('parse-range').value.trim(),ids=parseSelection();
 const subject=mode==='chosen'?T('已选 '+ids.length+' 篇（含关联版本）',ids.length+' papers incl. versions'):
  current&&byId.has(current)?title(byId.get(current)):T('请先在列表中选择一篇论文','Select a paper first');
 const scans=(scanCoverage?.pending||0)+($('parse-si').checked?scanCoverage?.pendingSI||0:0);
 $('scope-hint').textContent=pending&&scanCoverage?.pending!=null&&scans===0?
  T('当前范围内没有待识别页。','No scans need recognition in this scope.'):
  pending?(scanCoverage?.pending!=null?T('有 '+scans+' 页待识别。','Scan candidates: '+scans+'. '):'')+
  T('默认跳过该引擎已处理的页面。批量任务可能持续数小时。','Pages already processed with this engine are skipped by default. Large jobs can take hours.'):
  subject+' · '+(range?T('留空处理全部页','Blank for all pages'):T('处理全部页','All pages'));
 for(const el of $('parse-dialog').querySelectorAll('input,select'))el.disabled=busy;
 const valid=(!http||($('engine-port').value&&$('engine-port').checkValidity()))&&(http||available(k));
 $('parse-run').disabled=busy||!ready||!valid||(!pending&&!ids.length)||(pending&&scanCoverage?.pending!=null&&scans===0);
 $('parse-test').disabled=busy||!ready||!valid;
 $('parse-stop').hidden=!job.running;$('parse-stop').disabled=job.state==='stopping';
 $('parse-hide').textContent=job.running?T('后台运行','Run in background'):T('关闭','Close');
}
function renderParse(info){
 const job=info.job;
 const previous=parseInfo?.job;
 if(!parseInfo&&!job.running&&!isHttp()&&engineKey()!=='local'&&!info.local?.[engineKey()]){
  document.querySelector('#parse-dialog input[value="local"]').checked=true;
 }
 parseInfo=info;parseForm();
 syncSavedPages();
 $('tool-toggle').classList.toggle('working',job.running);
 const progress=$('parse-progress');
 progress.hidden=!job.running;
 if(job.total&&job.scope!=='test'){progress.max=job.total;progress.value=job.done;}else progress.removeAttribute('value');
 const label={running:T('正在识别','Processing'),testing:T('正在识别合成样例','Reading sample'),starting:T('准备中','Starting'),stopping:T('正在停止','Stopping'),
  error:T('任务未完成','Incomplete'),finished:T('已完成','Finished'),cancelled:T('已停止','Stopped')}[job.state];
 const box=$('parse-status');box.replaceChildren();box.classList.toggle('failed',job.state==='error'||!!job.failed);
 const show=job.state!=='idle'&&(job.running||job.engine===engineKey()&&job.port===parsePort());
 if(show){
  const s=Math.max(0,Math.round((job.finished||Date.now()/1000)-job.started));
  box.append(node('b','',engineNames[job.engine]+' · '+label+' · '+s+' s'));
  if(job.scope!=='test')box.append(node('div','',job.done+' / '+job.total+T(' 页 · 写入 '+job.saved+' · 跳过 '+job.skipped+' · 无文字 '+job.empty+' · 失败 '+job.failed,' pages · saved '+job.saved+' · skipped '+job.skipped+' · empty '+job.empty+' · failed '+job.failed)));
  if(job.message)box.append(node('div','',job.message));
 }
 box.hidden=!show;
 if(previous?.running&&!job.running&&job.saved&&$('query').value.trim()&&$('area').value==='full')searchNow();
 if(job.running)parseTimer=setTimeout(()=>parseRequest('parse-info'),1600);
}
async function parseRequest(op,body={}){
 clearTimeout(parseTimer);const seq=++parseNonce;
 parseWaiting=true;parseForm();
 try{
  const info=await api(op,body);
  if(seq!==parseNonce)return;
  parseWaiting=false;renderParse(info);
 }catch(e){
  if(seq!==parseNonce)return;
  parseWaiting=false;parseForm();const box=$('parse-status');box.hidden=false;box.classList.add('failed');box.textContent=e.message;
  if(parseInfo?.job.running)parseTimer=setTimeout(()=>parseRequest('parse-info'),4500);
 }
}
function startParsing(test){
 const engine=engineKey(),scope=$('parse-scope').value,ids=parseSelection();
 const range=$('parse-range').value.trim();
 if(!test&&(scope==='pending'||!range||ids.length>1||$('parse-force').checked)&&
    !confirm(T('将使用 '+engineNames[engine]+' 处理指定范围，可能需要较长时间。继续吗？','This job may take a long time. Continue with '+engineNames[engine]+'?')))return;
 const port=parsePort();
 save('parsing-choice',{engine,port});
 parseRequest('parse-start',{engine,port,scope:test?'test':scope==='pending'?'pending':'papers',ids,range,si:$('parse-si').checked,force:$('parse-force').checked});
}
function bindParsing(){
 syncModes();
 for(const key of pdfFlags)$('include-'+key).onchange=e=>setSearchScope({[key]:e.target.checked});
 $('tool-toggle').onclick=()=>showTools($('tool-list').hidden);
 $('syntax-open').onclick=showExamples;
 document.addEventListener('keydown',event=>{
  if(event.key!=='Escape')return;
  if(!$('tool-list').hidden){showTools(false);$('tool-toggle').focus();}
  closeExamples();
 });
 document.addEventListener('click',event=>{
  if(!event.target.closest('#syntax-open,#examples'))closeExamples();
  if(!event.target.closest('.library-tools'))showTools(false);
 });
 document.addEventListener('focusin',event=>{
  if(!event.target.closest('.library-tools'))showTools(false);
 });
 if(panel)return;
 const saved=load('parsing-choice',{});
 if(Object.hasOwn(engineNames,saved.engine)){
  document.querySelector('#parse-dialog input[value="'+saved.engine+'"]').checked=true;
  $('engine-mode').value=saved.port?'service':'offline';
 }
 $('engine-port').value=saved.port||servicePorts[engineKey()]||8080;
 $('parse-open').onclick=()=>{
  showTools(false);
  $('parse-scope').value=chosen.size?'chosen':'current';
  $('parse-force').checked=false;
  $('parse-range').value='1';$('parse-si').checked=false;
  $('parse-dialog').showModal();
  coverage().catch(()=>{});parseRequest('parse-info');
 };
 $('parse-settings').onclick=()=>{$('find-settings').close();$('parse-open').click();};
 for(const radio of document.querySelectorAll('[name=engine]'))radio.onchange=()=>{
  $('engine-port').value=servicePorts[engineKey()]||8080;$('engine-mode').value='offline';
  if(parseInfo){clearTimeout(parseTimer);renderParse(parseInfo);}else parseForm();
 };
 for(const key of ['engine-mode','engine-port','parse-scope','parse-range','parse-si'])$(key).oninput=()=>{parseForm();if(!parseInfo?.job.running)$('parse-status').hidden=true;};
 $('parse-test').onclick=()=>startParsing(true);
 $('parse-run').onclick=()=>startParsing(false);
 $('parse-stop').onclick=()=>parseRequest('parse-stop');
 parseRequest('parse-info');
}
