# <img src="assets/shanhai-logo.svg" width="48" height="48" align="center" alt=""> ShanHai Library · 山海

**20261225 版**　[本地全文检索与 MCP 配置](docs/Search-MCP.md) · [DSH 侧栏安装](docs/DSH.md) · [English](README.en.md)

山海可在本机检索正文和支持材料，显示命中片段与页码。Windows 用户首次运行 `enable-search.cmd` 安装检索依赖，再运行 `open-library.cmd`。本地查询无需密钥。复杂问题可选 DeepSeek 或 Kimi，只有主动提交 AI 搜索才会联网。

## 山海文献库 · DeepSeek Harness 桌面插件 v0.2.0

打开 **插件 → 添加插件**，将下面整行粘贴到输入框，点 **安装 → 立即启用**。DSH 会自动获取插件，无需手动下载或解压。点击左侧的 **山海文献库**，选择文献目录。若入口尚未出现，请重启桌面版。

```text
https://github.com/TMM-Group/ShanHai-Library/archive/refs/heads/main.tar.gz
```

也可以使用桌面版自带的命令。请先启动过一次桌面版，再完全退出应用后执行。

```powershell
dsh plugin --profile desktop add "github:TMM-Group/ShanHai-Library#main"
```

主分支同时提供独立版、DSH 插件和 MCP 服务。普通 npm 版 `dsh` 无法管理桌面配置。首次连接建议先用几个 PDF 的副本，旧版「_文献整理」目录需要另行迁移。

[插件使用指南与自定义索引](docs/DSH.md) · [English plugin instructions](README.en.md) · [山海独立版](https://github.com/TMM-Group/ShanHai-Library/tree/main)

## 独立版使用说明

[English](#english-guide) · [中文说明](#中文说明) · [AI update prompt](#ai-update-en) · [用 AI 更新新文献](#ai-update-zh) · [Download ZIP / 下载学生版](https://github.com/TMM-Group/ShanHai-Library/archive/refs/heads/main.zip)

[![ShanHai Library showing bilingual paper titles, topic tags, and software tags](docs/images/library-preview.webp)](docs/images/library-preview.webp)

*A local library showing paper titles in English and Chinese, with topic and software tags.*  
*本地文献库效果图。每篇论文列出中英文题名，下方显示主题和所用软件。*

## English guide

Build a searchable library from the PDFs on your own computer. A paper and its supporting information (SI) share one record. Filter by topic or simulation software, open the actual PDF in your desktop reader, take notes, and export references or selected files for a collaborator.

### First run on Windows

1. Install **Python 3.10 or newer** with the Python launcher or add Python to PATH. Basic cataloguing uses the standard library. PDF indexing requires the optional search dependencies. [Python for Windows](https://www.python.org/downloads/windows/)
2. Download the repository ZIP and **extract it** to a permanent application folder, for example `D:\Tools\shanhai-library`.
3. Double-click **`open-library.cmd`**. Choose a folder for your papers, for example `D:\Papers`, then choose your PDF reader. Keeping the application and library folders separate makes upgrades easier.
4. Place one PDF in a category folder and name it as shown below. Double-click **`update-index.cmd`**, then **`open-library.cmd`**. Select the paper and click **Open in reader**. Use **English / 中文** at the top to switch languages.

Both launchers are in the application folder. Source files are in `src/`, the HTML template in `templates/` and guides in `docs/`. To run setup again use `py -3 shanhai.py setup`. Setup creates eleven research categories, an `Inbox`, a generated `index.html`, and a private `.shanhai` data folder. Open Library scans for changes and starts a loopback service. Keep its console open while reading; press Ctrl+C there to stop it. You can also double-click the generated HTML to browse offline. For desktop-reader actions, file location and PDF ZIP exports, use the page opened by `open-library.cmd`.

### Add papers and update the index

| File | Where to put it and how to name it |
|---|---|
| Main paper | Use a category folder and `Year-Journal abbreviation-Chinese title.pdf`, e.g. `铁电与多铁/2026-Phys. Rev. B-示例铁电畴壁研究.pdf`. An English working title is also accepted. |
| Supporting information | Use the same folder and full basename as the main paper, followed by `-SI.pdf`. For multiple files use `-SI1.pdf`, `-SI2.pdf`, etc. |
| Unreviewed download | Drop it in `Inbox`. File it manually or ask a local AI assistant to prepare a filing plan. |
| arXiv preprint | Use `arXiv` as its source. Keep the preprint identifier and year separate from a verified journal publication. |

After filing, double-click **`update-index.cmd`** and press **Ctrl+F5** in the open index. A regular update scans in place. Use **＋** beside Categories to create a folder. Double-click the category or press **F2** to rename the folder. Press Enter to save or Esc to cancel. Tick one or more papers and click **Move to…** to move the main PDFs and all linked SI. A filename collision or missing attachment stops the batch. Empty categories are shown. After changes in Explorer, run `update-index.cmd`. SHA-256 content identity keeps the same record when you rename or move files. Identical copies count once. The update console reports missing documents, invalid filenames and unmatched SI. Editing PDF bytes, including saving annotations inside a PDF, changes its identity.

<a id="ai-update-en"></a>

### Ask AI to file new PDFs

Place the PDFs in `Inbox`, open the **application folder** in a desktop assistant that can read local files and run commands (for example, Codex), and paste this request. The assistant prepares the templates and runs the commands for you.

```text
I put new PDFs in my ShanHai Library Inbox. From the ShanHai application folder, read
settings.local.json to find my library, then inspect its category folders. Please file this batch and
update my searchable index.

1. Generate a fresh intake template. Work only on PDFs in Inbox. Read each title page,
abstract and methods. Match SI to its paper, including papers already in the library.
Identify exact duplicates by SHA-256 and distinguish arXiv preprints from journal
versions.
2. Preview the proposed moves with file-inbox. Show each original name and its planned
Category/Year-Journal abbreviation-Chinese title.pdf. Use the paper's basename plus -SI
or -SI1, -SI2 for attachments. Keep duplicates and leave uncertain files in place. Wait
for my confirmation before applying the moves.
3. After I confirm, apply the plan. Use the review template to fill only this batch's
records: original English title, Chinese title, a 3–5 sentence Chinese abstract,
authors, DOI and topic tags. Add software tags such as VASP or MACE only when the
authors used them. Record the supporting PDF pages. If public lookup is authorized,
verify any journal publication of an arXiv paper and record it separately. Keep the PDFs
local.
4. Import the reviewed records and update the HTML index. Check the links for this batch
and test Open in reader and Show in folder on one paper. Report the numbers of main
papers, SI files, duplicates and unresolved files, and list anything you could not
verify.
```

For the individual commands and sample metadata, see the [English AI prompt guide](docs/AI-prompts.en.md).

### Configure Foxit or another reader

In the second setup dialog, choose **Yes** to select the reader's **executable on your machine**. One possible installation is `C:\Program Files\Foxit Software\Foxit PDF Editor\FoxitPDFEditor.exe`. Foxit Reader, Adobe Acrobat and SumatraPDF also accept a PDF path. To find the actual executable, right-click the reader's Windows shortcut and inspect **Properties → Target**. Choose **No** to use the system PDF association. If that association opens a browser, select the desktop reader's executable explicitly.

Alternatively, open PowerShell in the application folder. Replace the example paths below. If your installation provides `python` instead of `py -3`, substitute that command.

```powershell
py -3 shanhai.py configure --library "D:\Papers" --reader "D:\Applications\Foxit PDF Editor\FoxitPDFEditor.exe"
py -3 shanhai.py configure --add-category "Quantum materials"
py -3 shanhai.py open
```

Use `py -3 shanhai.py configure --system-reader` to restore the OS default. After switching readers or libraries, close the previous server console and reopen the library. The command-line setup also works when Tk's folder picker is unavailable. On macOS/Linux use `python3` and the same CLI; the OS default opens PDFs, and Linux file location opens the containing folder.

### AI-assisted intake and metadata review

Use an assistant with authorized access to your local PDFs. Start with two or three papers. [Copy-ready prompts and example JSON](docs/AI-prompts.en.md)

1. Put downloads in `Inbox`. From the application folder run `py -3 shanhai.py inbox-template intake.json`. It records each source path and SHA-256.
2. Ask the assistant to read the paper and fill in a category and destination filename. Preview with `py -3 shanhai.py file-inbox intake.json`. Check titles, SI matches and duplicates. Apply the reviewed plan with `py -3 shanhai.py file-inbox intake.json --apply`. Applying also updates the index.
3. Run `py -3 shanhai.py review-template review.json`. Ask the assistant to fill English and Chinese titles, Chinese abstract, author list, bibliographic page range or article number, DOI, topics, software and page-level evidence. Keep only this batch’s records in the import file. Inspect the result and run `py -3 shanhai.py import-review review.json`. Refresh the browser.
4. Each template needs a fresh output filename; use `intake-02.json` or `review-02.json` for later batches. By default, review templates omit papers with completed evidence. Use `--all` to revisit them. Import matches stable IDs; omitted or empty fields preserve existing values.

You can file a new paper using its filename alone and enrich it later. Search matches indexed titles, abstracts, tags, authors, sources, filenames and DOI text. A human or AI reviewer supplies the Chinese abstract and verifies software use from the paper. If both the journal abbreviation and title contain hyphens, set both fields explicitly in the review template.

### Reading and exporting

- Combine topic and software tags to find records that match every selected tag. Remove one with ×. Add, rename or delete either kind of tag in the detail pane. Both side panels collapse. On wide screens drag a divider to resize it or double-click to reset it.
- Click **Export**, then select papers individually, the current page, or all filtered results. Selections survive paging and filtering; a page reload starts a fresh selection.
- Export **RIS** for EndNote or Zotero, **ENW** for EndNote Tagged or **BibTeX** for LaTeX. In EndNote's file import dialog choose **Reference Manager (RIS)** for RIS or **EndNote Import** for ENW. Check missing authors, volume/issue and page information before citing.
- **Markdown** includes abstracts, tags and your personal notes. **CSV** is a comparison table. **ZIP** contains independent, original PDF files under their category/archive names. Main papers are included by default. Select **Include supporting information (SI)** to include attachments.

### Backup, upgrade and troubleshoot

The library folder holds PDFs, reviewed metadata and the generated index. Reading status, favorites, personal tags and notes are stored by the browser. Use **Export → Reading data and tag backup** to save a JSON copy, then restore it when changing browsers, entry points or ports. A complete backup includes **the library folder with its `.shanhai` directory and that JSON backup**. Machine-specific paths and port settings live in `settings.local.json` in the application folder. To upgrade, extract a fresh application folder and point Setup at the same library and reader.

If Python is missing, open a new PowerShell and check `py -3 --version` or `python --version`. For an empty index, check whether files are still in Inbox, whether their category is configured and whether names match the convention. Read the update console for specific filenames. To resolve a port conflict, run `py -3 shanhai.py configure --port 18765` and open the library again. The generated `index.html` contains your catalogue and a local service token. Keep it private and share selected exports with collaborators.

## 中文说明

山海把自己电脑上的论文整理成可以搜索的文献索引。一篇论文和它的支持材料（SI）共用一个条目。你可以按主题和计算软件筛选，用福昕等本地软件阅读，记笔记，把选中的几篇导入 EndNote，或打包 PDF 给合作者。

### 第一次使用（Windows）

1. 安装 **Python 3.10 或更高版本**，安装时启用 Python Launcher 或将 Python 加入 PATH。基础题录管理只需标准库。PDF 全文检索需要额外安装检索依赖。[Python 官方下载](https://www.python.org/downloads/windows/)
2. 下载本仓库 ZIP，**先解压**到固定目录，例如 `D:\Tools\shanhai-library`。下面把它称为“程序目录”。
3. 双击 **`open-library.cmd`**。先选择存文献的目录，例如 `D:\Papers`，再选择 PDF 阅读器。建议程序和论文分开放，之后可以单独升级程序。
4. 把一份 PDF 放到刚创建的学科文件夹里，使用下节的命名方式。双击 **`update-index.cmd`**，再双击 **`open-library.cmd`**。在列表选中它，点 **用本地阅读器打开**。页顶 **English / 中文** 可切换界面语言。

两个启动器都在程序目录。`src/` 存放源码，`templates/` 存放 HTML 模板，`docs/` 存放说明。再次配置可运行 `py -3 shanhai.py setup`。首次配置会创建 11 个分类文件夹、收件箱 `Inbox`、索引 `index.html` 和数据目录 `.shanhai`。打开文献库时会先扫描，再在浏览器中打开本机页面。阅读时保留启动器窗口，结束后按 Ctrl+C 关闭。直接双击生成的 HTML 也可以离线检索；打开本机软件、定位文件和导出 PDF 压缩包时，请使用 `open-library.cmd`。

### 每天添加文献

| 你手里的文件 | 放在哪里、怎样命名 |
|---|---|
| 正文 PDF | 放入对应学科目录，命名为 `年份-期刊缩写-中文题名.pdf`，例如 `铁电与多铁/2026-Phys. Rev. B-示例铁电畴壁研究.pdf` |
| 支持材料 | 与正文同目录、同文件名前缀，在扩展名前加 `-SI`。多份使用 `-SI1`、`-SI2` |
| 尚未核对的下载文件 | 先放入 `Inbox`。可以手工整理，也可以让 AI 按提示词起草归档方案 |
| arXiv 预印本 | 来源写 `arXiv`。单独保留其 arXiv ID、预印本年份和核实过的正式发表记录 |

手工放好文件后，双击 **`update-index.cmd`**，在已打开的索引按 **Ctrl+F5**。日常扫描不会移动 PDF。点左侧学科分类旁的 **＋** 可创建同名文件夹。双击分类名或选中后按 **F2**，可直接编辑文件夹名。按回车保存，Esc 取消。勾选论文后点 **移动到…**，正文和配对 SI 会一起移动。若目标同名或附件缺失，本批会停止。空分类也会显示。在资源管理器中调整文件后，运行 `update-index.cmd`。程序用文件内容的 SHA-256 识别条目，改名、换目录仍能对应原笔记。内容相同的副本只计一次，个别文件缺失、名称不规范或 SI 找不到正文时，更新窗口会列出文件名。修改 PDF 内容（包括在 PDF 本身写批注）会改变其内容标识。

<a id="ai-update-zh"></a>

### 用 AI 更新新文献

把新 PDF 放进 `Inbox`，用能读取本地文件、执行命令的桌面助手（如 Codex）打开**山海程序目录**，直接复制下面整段。生成模板、填写和运行命令都交给助手。

```text
我把新下载的 PDF 放进了山海文献库的 Inbox。
请从山海程序目录读取 settings.local.json，找到我的文献目录和已有分类，帮我把这批文献归档并更新索引。

1. 生成一个新的归档模板，只处理 Inbox 里的 PDF。
逐篇阅读题名页、摘要和方法。
把 SI 与对应正文配对，包括库中已有的正文。
用 SHA-256 核对完全相同的副本，区分 arXiv 预印本和期刊正式版。
2. 用 file-inbox 预览，列出“原文件名 → 学科/年份-期刊缩写-中文题名.pdf”。
SI 沿用正文文件名，加 -SI 或 -SI1、-SI2。
重复副本保留，归属不清的文件留在原处。
等我确认后再移动文件。
3. 我确认后，请执行归档。
用核查模板只补全本批条目：英文原题、中文题名、3–5 句中文摘要、作者、DOI 和主题标签。
软件标签只填作者实际用过的工具，如 VASP、MACE，并记录依据页码。
如果已获准联网，可用公开标识核实 arXiv 的正式发表记录，单独填写。
PDF 保留在本机。
4. 导入核查结果，更新 HTML 索引。
检查本批正文和 SI 的链接，选一篇测试“用本地阅读器打开”和“在资源管理器中定位”。
最后告诉我有几篇正文、几份 SI、几份重复文件，哪些文件或信息还需要我核实。
```

需要查看每一步的命令和元数据示例时，可参阅[中文 AI 提示词手册](docs/AI-prompts.zh-CN.md)。

### 怎样配置福昕或其他 PDF 软件

`open-library.cmd` 第二步选 **Yes**，在自己电脑上找到阅读器的 **.exe 文件**。例如福昕编辑器有的安装在 `C:\Program Files\Foxit Software\Foxit PDF Editor\FoxitPDFEditor.exe`，也可以使用福昕阅读器、Adobe Acrobat 或 SumatraPDF。可右击桌面快捷方式 → **属性 → 目标** 查看真实路径。选 **No** 会使用 Windows 默认的 PDF 应用。如果当前默认应用是浏览器，选择具体的阅读器 EXE 就可以直接用桌面软件打开。

也可以在程序目录打开 PowerShell，运行下面的命令。请替换示例路径。命令中的 `py -3` 在只有 `python` 命令的电脑上可改为 `python`。

```powershell
py -3 shanhai.py configure --library "D:\Papers" --reader "D:\Applications\Foxit PDF Editor\FoxitPDFEditor.exe"
py -3 shanhai.py configure --add-category "二维材料"
py -3 shanhai.py open
```

恢复系统默认阅读器用 `py -3 shanhai.py configure --system-reader`。切换文献目录或阅读器后，关闭原文献库服务窗口，再运行 `open-library.cmd`。选择器不可用时，也可以用上述命令完成首次配置。

### 用 AI 核对 PDF、归档和补全摘要

适合能在你授权的本地目录中读取 PDF 的助手。先用 2–3 篇试一次。**完整的可复制提示词、输入输出文件和运行位置见 [中文提示词手册](docs/AI-prompts.zh-CN.md)。**

1. 把原始文件放进 `Inbox`。在程序目录执行 `py -3 shanhai.py inbox-template intake.json`。模板列出实际源文件及 SHA-256。
2. 让 AI 阅读 PDF 首页、摘要和方法部分，为每行填目标分类与文件名。执行 `py -3 shanhai.py file-inbox intake.json` 预览，检查题名、SI 配对和重复项。确认后运行 `py -3 shanhai.py file-inbox intake.json --apply`。此命令归档已批准的文件，并自动更新索引。
3. 执行 `py -3 shanhai.py review-template review.json`，让 AI 按原文补全中英文题名、中文摘要、作者、页码或文章号、DOI、主题、软件及页码依据。在待导入的 JSON 中只保留本批条目，核对后执行 `py -3 shanhai.py import-review review.json`。刷新浏览器即可看到补充内容。
4. 模板工具要求输出文件名尚未存在；下一批可用 `intake-02.json`、`review-02.json`。默认跳过已填写核查依据的条目，需要复核全库时加 `--all`。导入按稳定 ID 匹配；省略字段或留空会保留已有值。

新文件可以先用文件名入库，再补充文献元数据。题录检索覆盖题名、摘要、标签、作者、来源、文件名及 DOI，启用本地全文检索后还可按页查正文及 SI；中文摘要和软件使用依据由人或 AI 按原文填写。期刊缩写和题名都包含连字符时，请在核查模板中明确两项字段。

### 检索、笔记和导出

- 主题与软件标签可以组合筛选，结果同时满足已选条件。点标签上的 × 移除。详情中可增删和修改两组标签。两侧面板可折叠，宽屏下拖动分隔线调宽，双击恢复。
- 点右上 **导出** 后逐篇勾选，也可选中本页或筛选结果。勾选可跨页、跨筛选保留；刷新页面会结束此次选择。
- 引用管理可选 **RIS**（EndNote、Zotero）、**ENW**（EndNote Tagged）和 **BibTeX**。在 EndNote 的文件导入界面，RIS 对应 **Reference Manager (RIS)**，ENW 对应 **EndNote Import**。请核对缺失的作者、卷期及页码。
- **Markdown** 汇总所选文献的题名、摘要、标签及个人笔记；**CSV** 适合做横向对照。**ZIP** 包含各自独立的原始 PDF，保留分类文件夹及归档文件名。默认只打包正文；勾选 **包含支持材料（SI）** 可一并导出附件。

### 备份与升级

PDF、核查元数据和索引保存在你选的文献目录。阅读状态、收藏、笔记及个人标签保存在浏览器中。请在 **导出 → 阅读记录与标签备份** 下载 JSON；更换浏览器、打开方式或端口时，在新页面导入。做好完整备份需要保存 **文献目录（含 `.shanhai`）及这个 JSON**。程序目录中的 `settings.local.json` 保存路径和端口。升级时解压新版到新目录，重新选择同一个文献目录和阅读器。

**常见问题。** 双击启动器提示 Python 缺失时，在新开的 PowerShell 中试 `py -3 --version` 或 `python --version`。索引为空时，检查 PDF 是否仍在 Inbox、是否在已配置的学科目录、是否按规则命名，然后查看更新窗口输出。端口占用时，可执行 `py -3 shanhai.py configure --port 18765` 后重新打开。生成的 `index.html` 含本库目录和本机服务令牌，应保留在本人电脑；向合作者分享时使用所选文献的导出功能。

[MIT License](LICENSE)
