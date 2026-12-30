"""Browser-level research workflows, using the smoke test's synthetic library."""
from importlib.util import find_spec
from zipfile import ZipFile

from playwright.sync_api import expect
from test_library import demo_pdf


def check_studio(browser,url,root,base,run):
    # Cross the compact startup boundary (100) and the 25-row page boundary.
    folder=root/"铁电与多铁"/"方法测试"
    folder.mkdir()
    for i in range(103):
        year=2023 if i<3 else 2024
        file=folder/f"{year}-APL-测试材料{i:03d}.pdf"
        file.write_bytes(demo_pdf(f"BaTiO3 VASP {i}"))
    run("update")
    before={p.relative_to(root):p.stat().st_size for p in root.rglob("*.pdf")}
    p=browser.new_page(viewport={"width":1440,"height":930})
    p.set_default_timeout(7500)
    errors,blocked=[],[]
    p.on("pageerror",lambda err:errors.append(str(err)))

    def guard(route):
        target=route.request.url
        if not target.startswith(url+"/") or target.endswith(("/expand","/analyze","/compare-ai")):
            blocked.append(target)
            route.abort()
        else:
            route.continue_()
    p.route("**/*",guard)
    count=p.locator("#count")
    detail=p.locator("#detail h2")
    papers=p.locator("#list .paper")
    modal=p.locator("#modal-content")
    query=p.locator("#query")

    def save_folder(name):
        modal.locator("input").fill(name)
        modal.locator("button.primary").click()
        expect(p.locator("#workspace-modal")).to_be_hidden()

    def local_search(value,expected):
        with p.expect_response(lambda r:r.url.endswith("/search/find")) as response:
            query.fill(value)
        assert response.value.ok, response.value.status
        expect(count).to_have_text(f"{expected} 篇文献")

    def select_first():
        title=papers.first.locator(".paper-title").inner_text()
        papers.first.locator('input[type="checkbox"]').check()
        return title

    try:
        p.goto(url)
        expect(count).to_have_text("105 篇文献")
        expect(p.locator("#persistence")).to_contain_text("本地库")
        expect(papers).to_have_count(25)
        # Pick papers on two different pages. A pinned record survives pagination.
        p.locator("#sort").select_option("title")
        papers.first.locator(".paper-title").click()
        first=select_first()
        p.locator("#detail").get_by_role("button",name="固定当前文献",exact=True).click()
        p.locator("#next").click()
        expect(p.locator("#page")).to_have_text("2 / 5")
        expect(detail).to_have_text(first)
        second=select_first()
        assert first!=second
        p.locator("#detail").get_by_role("button",name="取消固定",exact=True).click()
        p.locator("#picked").click()
        expect(modal.locator(".dialog-row")).to_have_count(2)
        for title in (first,second):
            expect(modal).to_contain_text(title)
        p.locator("#close-modal").click()

        # View and export both selected papers on one comparison sheet.
        p.locator("#compare").click()
        compare=p.locator("#sh-compare")
        expect(compare.locator("thead summary")).to_have_count(2)
        assert set(compare.locator("thead summary").evaluate_all("xs=>xs.map(x=>x.title)"))=={first,second}
        assert compare.locator("tbody tr").count()>=2
        if find_spec("pypdfium2"):
            compare.locator("tbody .cmp-link").first.click()
            expect(compare.locator(".cmp-quote").first).to_be_visible()
            compare.get_by_role("button",name="返回",exact=True).click()
            expect(compare.locator(".cmp-drawer")).to_be_hidden()
        with p.expect_download(timeout=10000) as download:
            compare.get_by_role("button",name="导出 Excel",exact=True).click()
        xlsx=base/"comparison.xlsx"
        download.value.save_as(str(xlsx))
        with ZipFile(xlsx) as workbook:
            assert {"xl/workbook.xml","xl/worksheets/sheet1.xml"}<=set(workbook.namelist())
        compare.locator(".cmp-x").click()
        expect(compare).to_be_hidden()

        # A project is a virtual collection. It must not relocate a PDF.
        p.locator("#to-project").click()
        modal.get_by_text("＋ 新建课题",exact=True).click()
        save_folder("合成示例课题")
        project=p.locator("#projects button").filter(has_text="合成示例课题")
        project.click()
        expect(papers).to_have_count(2)
        assert set(p.locator("#list .paper-title").all_inner_texts())=={first,second}
        p.locator("#shelves button").first.click()
        expect(count).to_have_text("105 篇文献")
        assert before=={f.relative_to(root):f.stat().st_size for f in root.rglob("*.pdf")}

        # Browse an existing child and create a new one through the context menu.
        parent=p.locator('#categories button[data-folder="铁电与多铁"]')
        parent.locator("..").locator(".twisty").click()
        child=p.locator('#categories button[data-folder="铁电与多铁/方法测试"]')
        child.click()
        expect(count).to_have_text("103 篇文献")
        parent.click(button="right")
        modal.get_by_text("新建子分类",exact=True).click()
        p.locator("#group-name").fill("新建目录")
        p.locator("#apply-group").click()
        expect(p.locator("#category-dialog")).to_be_hidden()
        assert (folder.parent/"新建目录").is_dir()
        p.locator("#shelves button").first.click()

        # Saved filters must restore after a reload, independently of selection.
        p.locator("#area").select_option("quick")
        local_search("year:2023",3)
        p.locator("#save-query").click()
        save_folder("年度智能夹")
        for mode in ("compact","standard","detailed"):
            p.locator("#density").select_option(mode)
            expect(p.locator("body")).to_have_attribute("data-density",mode)
            expect(papers).to_have_count(3)
        p.locator("#theme").select_option("dark")
        p.reload()
        expect(p.locator("#density")).to_have_value("detailed")
        expect(p.locator("html")).to_have_attribute("data-theme","dark")
        expect(project).to_be_visible()
        p.locator("#saved button").filter(has_text="年度智能夹").click()
        expect(query).to_have_value("year:2023")
        expect(p.locator("#area")).to_have_value("quick")
        expect(count).to_have_text("3 篇文献")
        # Merely entering AI mode and typing must not trigger an AI or external request.
        query.clear()
        expect(count).to_have_text("105 篇文献")
        p.locator("#area").select_option("ai")
        local_search("year:2024",100)
        expect(p.locator("#ask")).to_be_visible()
        assert not blocked,blocked
        assert not errors,errors
        print("Chromium: compact startup, selection across pages, pin, projects, saved queries, nested folders, layout, offline comparison and AI guard passed.")
    except BaseException:
        print("Studio diagnostics",errors,blocked)
        raise
    finally:
        p.close()
