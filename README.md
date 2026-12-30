# <img src="assets/shanhai-logo.svg" width="40" height="40" align="middle" alt=""> ShanHai Library · 山海文献库

<a id="中文说明"></a>

**English** · [简体中文](README.zh-CN.md) &nbsp; · &nbsp; **[Download 2.1.0](https://github.com/TMM-Group/ShanHai-Library/archive/refs/tags/20261230.zip)** · [Release notes](https://github.com/TMM-Group/ShanHai-Library/releases/tag/20261230) · [User guide](README.en.md)

ShanHai Library is a local reference manager for materials science and computational research. Search a paper and its supporting information (SI) together, compare calculation parameters across papers, and open the page behind each value. **Local search and comparison work without an API key.**

[![ShanHai Library 2.1.0 with projects, saved searches, bilingual titles and the selected paper’s abstract](docs/images/library-preview.webp)](docs/images/library-preview.webp)

*ShanHai Library 2.1.0. All screenshots use a fictional library of 16 papers and 9 supplements. Click an image to enlarge it.*

[Get started](#get-started) · [Search papers and SI](#search-papers-and-si) · [Compare calculations](#compare-calculations) · [DSH and MCP](#dsh-and-mcp)

<a id="english-guide"></a>

## Get started

You need **Python 3.10 or later**. [Download the ZIP](https://github.com/TMM-Group/ShanHai-Library/archive/refs/tags/20261230.zip) and extract it to a folder separate from your papers. If you already use ShanHai, [back up your library](README.en.md#backup-upgrade-and-troubleshoot) before upgrading.

### Windows

1. Run `enable-search.cmd` once to install local PDF search and OCR. You can skip this step for a metadata-only library.
2. Run `open-library.cmd`. Choose a library folder and a PDF reader. Keep the console open while you work. Select **English** in the top bar to switch languages.
3. Put a PDF in a category folder. Use `Year-Journal-Title.pdf` and add `-SI` before the extension for its supplement. Keep both files in the same folder.

   ```text
   2026-Model Lab-Domain wall motion in strained films.pdf
   2026-Model Lab-Domain wall motion in strained films-SI.pdf
   ```

4. Run `update-index.cmd` and refresh the library with **Ctrl+F5**. Select the paper and open **Files** to check the pairing. **Open PDF** launches your reader. **Preview PDF** stays in the library.

<details>
<summary><strong>macOS and Linux setup</strong></summary>

Run these commands in the extracted application folder. Replace `$HOME/Papers` with your library folder.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-search.txt
python shanhai.py configure --library "$HOME/Papers"
python shanhai.py open
```

After adding files to a category, use `python shanhai.py update` to refresh the index. Run the commands in the same virtual environment.

</details>

Filenames give you a basic record. You can [add bilingual titles, abstracts and tags](README.en.md#ai-assisted-intake-and-metadata-review) later.

The first scan can take time. With full-text search installed, ShanHai reads the PDF text layer first and tries RapidOCR on scans and garbled pages. Later updates skip unchanged indexed files. For difficult tables and formulas, [install MinerU, DT-OCR or PaddleOCR-VL separately](docs/search-preview.md#english) and use **Tools → Recognize PDF pages**.

## Search papers and SI

Which papers discuss BaTiO₃ in the article and mention MACE in a supplement? Choose **Full text**, keep supplementary files enabled and leave **Same page** off in **Filters**. Enter this query.

```text
body:BaTiO3 AND si:MACE
```

[![Five matching papers. Find in PDF highlights MACE in the supplement and BaTiO3 in the main paper.](docs/images/search.webp)](docs/images/search.webp)

Click the page count on a result to see both passages in **Find in PDF**. Select a page number to check the original. Use **Same page** when the terms need to occur together on one page.

| Research question | Query |
| --- | --- |
| Which papers mention BaTiO₃ and the phrase “domain wall”? | `BaTiO3 "domain wall"` |
| Which BaTiO₃ papers mention MACE or NEP and omit “review” from the title? | `BaTiO3 AND (MACE OR NEP) NOT title:review` |
| Which records have a VASP software tag and no linked SI? | `software:VASP si:false` |

Save a query with **＋** next to **Smart folders** to rerun it after adding papers. Use **Projects** to group papers without moving their PDFs. [Search syntax and terminology](docs/Search-MCP.md#english)

## Compare calculations

Select up to **12 papers** and choose **Compare**. The table proposes values for the functional, energy cutoff, k-point mesh, supercell, machine learning potential and other parameters. Click a page reference below a value to inspect the exact passage.

[![Comparison of three oxide calculations with the sentence supporting a 520 eV energy cutoff highlighted beside the table](docs/images/comparison-evidence.webp)](docs/images/comparison-evidence.webp)

The example shows a **520 eV** cutoff from page 1 of the first paper and **MACE** from its SI. Verify each candidate before citing it. Comparison checks up to 120 indexed text pages per file, so a blank cell can mean the value was missed. Export edits to **Excel** or **Markdown** before closing the table.

## Organize and share

- **Review duplicates** in **Tools → Find duplicates**. Merging keeps every PDF by default. In the standalone app, you can confirm the filenames and move the secondary paper to library trash. All SI and notes stay available. Restore the PDF from **Files**.
- **Export references** to RIS, ENW or BibTeX. Choose Markdown for a reading digest, CSV for a spreadsheet or ZIP for selected PDFs. Check personal notes before sharing a digest.
- **Back up** the entire library, including the hidden `.shanhai` folder. Save `settings.local.json` separately. Keep the generated `index.html` private because it includes your catalogue and a local access token.

## DSH and MCP

**DeepSeek Harness Desktop** can open the same library in its sidebar. In **Plugins → Add plugin**, paste the following URL, install and enable the plugin, then select your library folder.

```text
https://github.com/TMM-Group/ShanHai-Library/archive/refs/heads/main.tar.gz
```

**Read-only MCP** lets a local client search the index without a running browser. Use absolute paths for the script and library in your [client configuration](docs/Search-MCP.md#connect-a-read-only-mcp-client).

```sh
python shanhai.py mcp --library "/path/to/Papers"
```

The eight default tools expose metadata, abstracts and hit locations. Add `--with-excerpts` only for trusted clients that need source text and comparisons. A client may share results with its model. Use the standalone app to update the full-text index, run OCR or restore PDFs.

**Optional AI features** send a submitted search query to DeepSeek or Kimi. Excerpt analysis and AI review of comparison values each require a separate confirmation.

<a id="ai-update-en"></a>
<a id="ai-update-zh"></a>

[User guide](README.en.md) · [Research workspace](docs/Studio.md#english) · [DSH setup](README.en.md#dsh-setup) · [PDF filing prompt in English](README.en.md#ai-update-en) / [中文归档提示词](README.zh-CN.md#ai-update-zh) · [MIT license](LICENSE)
