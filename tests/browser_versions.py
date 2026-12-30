"""Drive the standalone UI on synthetic files, including reversible deletion."""
import hashlib
import json
from playwright.sync_api import expect
from test_library import demo_pdf


def check_versions(browser,url,root,base,run):
    folder = root / '铁电与多铁'
    for i in range(12):
        (folder/f'2025-QA-版本{i}.pdf').write_bytes(demo_pdf(f'Paper version {i}'))
    run('update')
    cat = json.loads((root/'.shanhai/catalog.json').read_text('utf8'))
    reviews = []
    for paper in cat:
        title = paper.get('title_zh','')
        if title.startswith('版本'):
            i = int(title[2:])
            reviews.append(dict(id=paper['id'],doi=f'10.1001/demo{i//2}',publication_status='unverified'))
    review = base/'versions.json'
    review.write_text(json.dumps(dict(papers=reviews)),'utf8')
    run('import-review',str(review))
    files = {p:hashlib.sha256(p.read_bytes()).digest() for p in folder.glob('2025-QA-*.pdf')}
    p = browser.new_page(viewport={'width':1360,'height':720})
    p.set_default_timeout(10000)
    errors=[]
    p.on('pageerror',lambda err:errors.append(str(err)))
    p.route('**/*',lambda route:route.continue_() if route.request.url.startswith(url+'/') else route.abort())
    try:
        p.goto(url)
        expect(p.locator('#persistence')).to_contain_text('本地库')
        row=p.locator('#list .paper').nth(1)
        box=row.bounding_box()
        p.mouse.click(box['x']+box['width']*.8,box['y']+box['height']*.78)
        expect(p.locator('#detail h2')).to_have_text(row.locator('.paper-title').inner_text())
        expect(p.locator('#detail')).not_to_contain_text('unverified')
        expect(p.locator('#detail .actions').first).to_contain_text('预览 PDF')
        modal=p.locator('#workspace-modal')
        content=modal.locator('#modal-content')
        close=modal.locator('#close-modal')
        for width,height in [(1360,720),(390,640)]:
            p.set_viewport_size({'width':width,'height':height})
            p.locator('#tool-toggle').click()
            p.locator('#duplicates').click()
            expect(content.locator('.remove-pdf').first).to_have_text('合并 · 删除另一份 PDF')
            expect(content.locator('.remove-pdf').nth(5)).to_be_attached()
            top=close.bounding_box()['y']
            scroll=content.evaluate('(node)=>{node.scrollTop=node.scrollHeight;return node.scrollTop}')
            assert scroll>100 and abs(close.bounding_box()['y']-top)<1
            assert content.evaluate('n=>n.scrollWidth<=n.clientWidth+1')
            close.click()
            expect(modal).to_be_hidden()
        p.set_viewport_size({'width':1360,'height':720})
        p.locator('#tool-toggle').click()
        p.locator('#duplicates').click()
        delete=content.locator('.remove-pdf').first
        p.once('dialog',lambda d:d.dismiss())
        delete.click()
        assert all(f.is_file() for f in files)
        p.once('dialog',lambda d:d.accept())
        delete.click()
        expect(content.locator('.restore-pdf')).to_have_count(1)
        assert sum(not f.is_file() for f in files)==1
        content.locator('.split-version').first.click()
        expect(content.locator('.restore-pdf')).to_have_count(0)
        assert all(hashlib.sha256(f.read_bytes()).digest()==sha for f,sha in files.items())
        assert not errors,errors
        print('Chromium: row selection, pinned modal header, close from bottom, cancel and restore passed.')
    finally:
        p.close()
