# <img src="assets/shanhai-logo.svg" width="40" height="40" align="middle" alt=""> ShanHai Library user guide

**ShanHai Library 2.1.0** · [Release 20261230](https://github.com/TMM-Group/ShanHai-Library/releases/tag/20261230) · [Download ZIP](https://github.com/TMM-Group/ShanHai-Library/archive/refs/tags/20261230.zip) · [Project home](README.md) · [简体中文](README.zh-CN.md)

Manage materials science papers and supporting information (SI) on your own computer. Run `enable-search.cmd` once on Windows for local PDF indexing. Launch `open-library.cmd` and try `body:BaTiO3 AND si:MACE` to find a material in the paper and a method in its supplement.

- Switch between Compact, Standard and Detailed views. Use **Ctrl+K** for library search, **Ctrl+F** to find text in the current paper and **Space** to preview a PDF when the list has focus.
- Assign papers to multiple projects without moving files, save local searches as smart folders and review possible duplicate versions before grouping them.
- Select 1–12 papers across pages. **Compare** shows local parameter candidates, source pages and quotes. Edit the table and export it to Excel or Markdown before closing it.
- Local search and comparison need no API key. DeepSeek and Kimi are optional. Submitting an AI search sends the query. Analysis and AI-assisted selection require a separate excerpt review.

[Research workspace](docs/Studio.md#english) · [Search and MCP](docs/Search-MCP.md#english) · [Filing prompts](docs/AI-prompts.en.md)

## Changes in 2.1.0

- Incremental updates extract PDF text first, then try lightweight OCR on scans and badly encoded pages. MinerU, DT-OCR and PaddleOCR-VL are [optional installations](docs/search-preview.md#english).
- Search within a single page, include supplements, and choose whether to search saved recognition results. Select a row anywhere outside its controls to update the details.
- The duplicate review window keeps its close button visible. Merging keeps all PDFs by default. In the standalone app, confirm both filenames before moving a secondary PDF to library trash. Restore it from the Files tab or the duplicate manager.
- The DSH panel and read-only MCP server can search saved results. Only the standalone app can run recognition and move files to trash.

<a id="dsh-setup"></a>

## DeepSeek Harness desktop plugin 2.1.0

Open **Plugins → Add plugin**, paste the entire URL below and choose **Install → Enable now**. DSH fetches the plugin for you. Restart Desktop if the sidebar entry is missing. Select **ShanHai Library** (山海文献库) in the sidebar and choose an empty folder or an existing public ShanHai library.

```text
https://github.com/TMM-Group/ShanHai-Library/archive/refs/heads/main.tar.gz
```

For command-line installation, open Desktop at least once, quit it completely, then use the CLI installed by Desktop. The main branch contains the standalone app, desktop plugin and MCP server. The previous `#dsh-plugin` link remains available.

```powershell
dsh plugin --profile desktop add "github:TMM-Group/ShanHai-Library#main"
```

The optional AI tool shares metadata and paths with sessions on the same host for 15 minutes after you enable access. Inspect and confirm proposals before applying them. [Plugin guide in Chinese](docs/DSH.md)

## Standalone app

[中文说明](README.zh-CN.md#中文说明) · [AI update prompt](#ai-update-en) · [English AI prompts](docs/AI-prompts.en.md) · [Release ZIP](https://github.com/TMM-Group/ShanHai-Library/archive/refs/tags/20261230.zip)

Build a searchable library from the PDFs on your own computer. A paper and its supporting information (SI) share one record. Filter by topic or simulation software, open the actual PDF in your desktop reader, take notes, and export references or selected files for a collaborator.

[![ShanHai Library showing bilingual paper titles, topic tags, and software tags](docs/images/library-preview.webp)](docs/images/library-preview.webp)

*ShanHai Library 2.1.0 with fictional sample records. [See search results](README.md#search-papers-and-si) or [compare calculation parameters](README.md#compare-calculations).*

## First run on Windows

1. Install **Python 3.10 or newer** with the Python launcher or add Python to PATH. Basic cataloguing uses the standard library. PDF indexing requires the optional search dependencies. [Python for Windows](https://www.python.org/downloads/windows/)
2. Download the repository ZIP and **extract it** to a permanent application folder, for example `D:\Tools\shanhai-library`.
3. For full text and OCR, run **`enable-search.cmd`** once. Double-click **`open-library.cmd`**. Choose a folder for your papers, for example `D:\Papers`, then choose your PDF reader. Keeping the application and library folders separate makes upgrades easier.
4. Place one PDF in a category folder and name it as shown below. Run **`update-index.cmd`**, then press **Ctrl+F5** in the library. Choose **Open PDF** for your local reader or **Preview PDF** to read inside the library. Use **English / 中文** at the top to switch languages.

The launchers are in the application folder. Source files are in `src/`, the HTML template in `templates/` and guides in `docs/`. To run setup again use `py -3 shanhai.py setup`. Setup creates eleven research categories, an `Inbox`, a generated `index.html`, and a private `.shanhai` data folder. Open Library scans for changes and starts a loopback service. Keep its console open while reading. Press Ctrl+C there to stop it. Opening the generated HTML directly lets you browse cached records. For full text, complete abstracts, local records and exports, use `open-library.cmd`.

## Add papers and update the index

| File | Where to put it and how to name it |
|---|---|
| Main paper | Use a category folder and `Year-Journal abbreviation-Chinese title.pdf`, e.g. `铁电与多铁/2026-Phys. Rev. B-示例铁电畴壁研究.pdf`. An English working title is also accepted. |
| Supporting information | Use the same folder and full basename as the main paper, followed by `-SI.pdf`. For multiple files use `-SI1.pdf`, `-SI2.pdf`, etc. |
| Unreviewed download | Drop it in `Inbox`. File it manually or ask a local AI assistant to prepare a filing plan. |
| arXiv preprint | Use `arXiv` as its source. Keep the preprint identifier and year separate from a verified journal publication. |

After filing, double-click **`update-index.cmd`** and press **Ctrl+F5** in the open index. A regular update scans in place. Use **＋** beside Categories to create a folder. Double-click the category or press **F2** to rename the folder. Press Enter to save or Esc to cancel. Tick one or more papers and click **Move to…** to move the main PDFs and all linked SI. A filename collision or missing attachment stops the batch. Empty categories are shown. After changes in Explorer, run `update-index.cmd`. SHA-256 content identity keeps the same record when you rename or move files. Identical copies count once. The update console reports missing documents, invalid filenames and unmatched SI. Editing PDF bytes changes the file ID. ShanHai tries to link a uniquely identifiable replacement. Use **Tools → Find duplicates** to review ambiguous matches.

<a id="ai-update-en"></a>

## Ask AI to file new PDFs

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
records: original English title, Chinese title, a Chinese translation of the complete abstract,
authors, DOI and topic tags. Add software tags such as VASP or MACE only when the
authors used them. Record the supporting PDF pages. If public lookup is authorized,
verify any journal publication of an arXiv paper and record it separately. Keep the PDFs
local.
4. Import the reviewed records and update the HTML index. Check the links for this batch
and test Open PDF and Show in folder on one paper. Report the numbers of main
papers, SI files, duplicates and unresolved files, and list anything you could not
verify.
```

For the individual commands and sample metadata, see the [English AI prompt guide](docs/AI-prompts.en.md).

## Configure Foxit or another reader

In the second setup dialog, choose **Yes** to select the reader's **executable on your machine**. One possible installation is `C:\Program Files\Foxit Software\Foxit PDF Editor\FoxitPDFEditor.exe`. Foxit Reader, Adobe Acrobat and SumatraPDF also accept a PDF path. To find the actual executable, right-click the reader's Windows shortcut and inspect **Properties → Target**. Choose **No** to use the system PDF association. If that association opens a browser, select the desktop reader's executable explicitly.

Alternatively, open PowerShell in the application folder. Replace the example paths below. If your installation provides `python` instead of `py -3`, substitute that command.

```powershell
py -3 shanhai.py configure --library "D:\Papers" --reader "D:\Applications\Foxit PDF Editor\FoxitPDFEditor.exe"
py -3 shanhai.py configure --add-category "Quantum materials"
py -3 shanhai.py open
```

Use `py -3 shanhai.py configure --system-reader` to restore the OS default. After switching readers or libraries, close the previous server console and reopen the library. The command-line setup also works when Tk's folder picker is unavailable. On macOS and Linux, use [the command-line setup](README.md#get-started). The system default reader opens PDFs. On Linux, **Show in folder** opens the containing folder.

## AI-assisted intake and metadata review

Use an assistant with authorized access to your local PDFs. Start with two or three papers. [Copy-ready prompts and example JSON](docs/AI-prompts.en.md)

1. Put downloads in `Inbox`. From the application folder run `py -3 shanhai.py inbox-template intake.json`. It records each source path and SHA-256.
2. Ask the assistant to read the paper and fill in a category and destination filename. Preview with `py -3 shanhai.py file-inbox intake.json`. Check titles, SI matches and duplicates. Apply the reviewed plan with `py -3 shanhai.py file-inbox intake.json --apply`. Applying also updates the index.
3. Run `py -3 shanhai.py review-template review.json`. Ask the assistant to fill English and Chinese titles, Chinese abstract, author list, bibliographic page range or article number, DOI, topics, software and page-level evidence. Keep only this batch’s records in the import file. Inspect the result and run `py -3 shanhai.py import-review review.json`. Refresh the browser.
4. Each template needs a fresh output filename. Use `intake-02.json` or `review-02.json` for later batches. By default, review templates omit papers with completed evidence. Use `--all` to revisit them. Import matches stable IDs. Omitted or empty fields preserve existing values.

You can file a new paper using its filename alone and enrich it later. Search matches indexed titles, abstracts, tags, authors, sources, filenames and DOI text. A human or AI reviewer supplies the Chinese abstract and verifies software use from the paper. If both the journal abbreviation and title contain hyphens, set both fields explicitly in the review template.

## Reading and exporting

- Combine topic and software tags to find records that match every selected tag. Remove one with ×. Add, rename or delete either kind of tag in the detail pane. Both side panels collapse. On wide screens drag a divider to resize it or double-click to reset it.
- Click **Export**, then select papers individually, the current page, or all filtered results. Selections survive paging and filtering. A page reload starts a fresh selection.
- Export **RIS** for EndNote or Zotero, **ENW** for EndNote Tagged or **BibTeX** for LaTeX. In EndNote's file import dialog choose **Reference Manager (RIS)** for RIS or **EndNote Import** for ENW. Check missing authors, volume/issue and page information before citing.
- **Markdown** includes abstracts, tags and your personal notes. **CSV** is a comparison table. **ZIP** contains independent, original PDF files under their category/archive names. Main papers are included by default. Select **Include supporting information (SI)** to include attachments.

## Backup, upgrade and troubleshoot

**Before upgrading**, export your reading records from your previous browser or DSH profile. Close the library and back up the entire library folder, including `.shanhai`. Keep `settings.local.json` separately. Extract the new release to a different application directory, select the same library root and verify that your notes have transferred. [Upgrade and recovery notes](docs/Studio.md#english)

The standalone app and DSH share `.shanhai/research.sqlite3` for notes, favorites, reading progress, projects and saved searches. A browser copy and the reading JSON export cover only part of your research data. Wait for **Saved locally** before closing.

If Python is missing, open a new PowerShell and check `py -3 --version` or `python --version`. For an empty index, check whether files are still in Inbox, whether their category is configured and whether names match the convention. Read the update console for specific filenames. To resolve a port conflict, run `py -3 shanhai.py configure --port 18765` and open the library again. The generated `index.html` contains your catalogue and a local service token. Keep it private and share selected exports with collaborators.

[MIT License](LICENSE)
