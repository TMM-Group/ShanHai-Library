from pathlib import Path
import json, os, shutil, socket, subprocess, sys, tempfile, time, urllib.request
from zipfile import ZipFile
from playwright.sync_api import sync_playwright
APP=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(APP/"tests"))
from test_library import demo_pdf
with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp);app=base/'program 中文';root=base/'library student';app.mkdir()
    shutil.copy(APP/'shanhai.py',app/'shanhai.py')
    for name in ('src','templates'): shutil.copytree(APP/name,app/name)
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    def run(*args):subprocess.run([sys.executable,str(app/'shanhai.py'),*args],check=True,capture_output=True)
    exe=base/'reader test';log=base/'reader.log'
    exe.write_text('#!/bin/sh\nprintf "%s" "$1" > "'+str(log)+'"\n');exe.chmod(0o700)
    reader=sys.executable if os.name=='nt' else str(exe)
    run('configure','--library',str(root),'--reader',reader,'--port',str(port))
    names=['示例一','示例二','示例一-SI']
    for i,n in enumerate(names):(root/'铁电与多铁'/('2026-PRB-'+n+'.pdf')).write_bytes(demo_pdf('Sample '+str(i)))
    run('update');papers=json.loads((root/'.shanhai/catalog.json').read_text())
    review=base/'reviews.json';review.write_text(json.dumps({'papers':[{'id':p['id'],'authors':['Doe, Jane'],'tags':['铁电'],'software':['VASP'],'title_en':'Study '+p['title_zh'],'abstract_zh':'测试摘要'} for p in papers]}));run('import-review',str(review))
    server=subprocess.Popen([sys.executable,str(app/'shanhai.py'),'open','--no-browser','--no-index'],stdout=subprocess.DEVNULL)
    try:
        url=f'http://127.0.0.1:{port}'
        for i in range(100):
            try: urllib.request.urlopen(url+'/health',timeout=1).close();break
            except OSError:time.sleep(.05)
        with sync_playwright() as pw:
            br=pw.chromium.launch(headless=True,executable_path=os.environ.get('SHANHAI_TEST_BROWSER'))
            p=br.new_page(viewport={'width':1400,'height':900});err=[];p.on('pageerror',lambda e:err.append(str(e)));p.goto(url)
            assert p.locator('.paper').count()==2
            if os.name!='nt':
                p.get_by_role('button',name='用本地阅读器打开 · 正文').click()
                for i in range(30):
                    if log.exists():break
                    time.sleep(.05)
                assert Path(log.read_text()).is_file()
            p.locator('#detail textarea').fill('我的笔记');p.reload();assert p.locator('#detail textarea').input_value()=='我的笔记'
            p.get_by_role('button',name='编辑标签').click();p.locator('#detail textarea').nth(1).fill('VASP\nMACE');p.get_by_role('button',name='保存标签').click()
            p.locator('#tag-filter').select_option('s:MACE');assert p.locator('.paper').count()==1
            p.locator('#chips .chip').click();p.locator('#export-toggle').click();p.locator('#pick-all').click()
            for fmt in ['ris','enw','bib','md','csv','zip']:
                p.locator('#format').select_option(fmt)
                if fmt=='zip':p.locator('#with-si').check()
                with p.expect_download(timeout=7000) as dl:p.locator('#download').click()
                f=base/('actual.'+fmt);dl.value.save_as(str(f))
                if fmt=='zip':
                    with ZipFile(f) as z:
                        assert len(z.namelist())==3
                        for n in z.namelist():assert z.read(n)==(root/n).read_bytes()
                else:
                    data=f.read_text('utf-8-sig')
                    assert all(n in data for n in names[:2])
                    if fmt=='md':assert '我的笔记' in data
            p.locator('#lang').click();assert p.locator('#download').text_content()=='Export selection'
            p.reload();assert p.locator('#lang').inner_text()=='中文'
            p.goto((root/'index.html').as_uri());assert p.locator('.paper').count()==2
            p.goto(url)
            p.locator('#new-category').click()
            name=p.locator('#group-name')
            label=p.locator('label[for=group-name]')
            gap=name.bounding_box()['y']-label.bounding_box()['y']-label.bounding_box()['height']
            assert gap>=9, f"Category label too close to focused input: {gap}px"
            name.fill("Nitride papers");p.locator('#apply-group').click()
            p.locator('#category-dialog').wait_for(state='hidden')
            assert (root/'Nitride papers').is_dir()
            p.locator('#categories button').filter(has_text="铁电与多铁").click()
            for cb in p.locator('#list input[type=checkbox]').all(): cb.check()
            p.locator('#move-selected').click();p.locator('#group-target').select_option('Nitride papers')
            p.locator('#apply-group').click();p.locator('#category-dialog').wait_for(state='hidden')
            assert len(list((root/'Nitride papers').glob('*.pdf')))==3
            p.locator('#categories .active').press("F2")
            editor=p.locator('#folder-editor')
            editor.press('Escape')
            p.locator('#categories .active').dblclick()
            editor.fill("Polar nitrides");editor.press("Enter")
            p.locator('#categories .active').filter(has_text="Polar nitrides").wait_for()
            assert len(list((root/'Polar nitrides').glob('*.pdf')))==3
            p.reload();assert len(p.locator('.paper').all())==2
            assert any(p.locator('.paper-title').nth(i).click() is None and p.locator('#detail textarea').input_value()=='我的笔记' for i in range(2))
            assert not err,err
            br.close()
        print('Chromium: real desktop dispatch to configured test reader, notes reload, tag edit/filter, bilingual UI, static HTML, six browser downloads and byte-identical PDF ZIP passed.')
    finally:server.terminate();server.wait(timeout=5)
