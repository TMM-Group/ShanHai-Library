# Review local papers with an AI assistant

[中文](AI-prompts.zh-CN.md) · [Getting started](../README.md#english-guide) · [Copy the daily intake prompt](../README.md#ai-update-en)

For a new batch of PDFs, use the daily intake prompt linked above. For setup or an individual step, copy the relevant prompt and replace the bracketed values. Run commands from the extracted **application folder**. PDFs and Inbox belong in the **library folder**. Use a file-capable assistant authorized to read that folder. A chat-only assistant can work from supplied material; you carry out the file operations. For unpublished manuscripts and confidential peer review, choose a processing environment permitted for those materials.

## 1. First-time setup

```text
Help me set up ShanHai Library on Windows. The application folder is [app folder] and my library folder is [library folder].
Check for Python 3.10+, write access and any existing settings.local.json. Preserve my categories, PDFs, notes and reading data.
I use [Foxit or another reader]. Locate the executable actually installed on this machine, or let me select it using Setup Library.cmd.
After building the index, use one of my existing papers to test Open in reader and Show in folder. Tell me which two launchers
I will use for everyday updates and reading. If the library is empty, use a temporary test library for the demonstration.
```

## 2. Prepare and preview an inbox filing plan

Put raw downloads in Inbox and run:

```powershell
py -3 shanhai.py inbox-template intake-01.json
```

```text
The library folder is [library folder]. Read [app folder]/intake-01.json and work only on its listed sources.
Read each PDF's title page, abstract and methods. Identify main articles, supporting information, preprints and journal versions.
Choose an existing subject folder. Fill destination as Category/Year-Journal abbreviation-Chinese title.pdf.
Translate into the terminology of materials physics. Preserve chemical formulae, material systems, space groups and method names.
Use publication/preprint year rather than download date. Match SI using identifying evidence (title, authors, DOI or SI cover).
Use the same folder and full article basename plus -SI or -SI1, etc. Preserve source and sha256 exactly.
Leave uncertain destinations empty and explain why. Distinguish byte-identical copies from different versions of the same work.
Show original file, proposed destination and evidence page. Run the file-inbox preview. Wait for my confirmation before --apply.
Preserve duplicate files and keep private PDFs local.
```

Preview and then apply the approved changes. Blank destinations stay in place. A destination collision with different contents blocks the batch.

```powershell
py -3 shanhai.py file-inbox intake-01.json
py -3 shanhai.py file-inbox intake-01.json --apply
```

## 3. Enrich the searchable record and citation

```powershell
py -3 shanhai.py review-template review-01.json
```

```text
Read each row of [app folder]/review-01.json and open its file under [library folder]. Keep the existing schema and stable id.
Use the original English title for title_en and an accurate Chinese translation for title_zh. Preserve formulas and proper names.
Write a 3–5 sentence abstract_zh in Chinese covering the system, methods, main result and conclusion. Report only supported
numbers, units and conditions. Give authors in original order, one array entry per author. Verify year, journal, journal_abbr,
volume, issue, pages or article_number. Use bibliographic page ranges, never PDF page count. doi belongs to the indexed version.
Supply 2–6 searchable tags. Add software only if the study actually used it, for example VASP, MACE, GPUMD, Phonopy or RDKit.
A citation in related work is insufficient. Leave unsupported software empty.
For an arXiv copy, retain its arxiv_id and preprint year. If public lookup is authorized, query arXiv, the publisher or Crossref
using public identifiers. Confirm title and authors before filling publication_doi, publication_url and publication_status.
Keep the preprint's own citation separate from journal-version volume and pages. Mark unresolved matches as unverified.
In evidence, record actual PDF pages and short reasons for title, abstract and software decisions. Include source links and
lookup date for external verification. Leave uncertain data empty; do not alter id or file. Summarize gaps for my review.
```

After checking the fields:

```powershell
py -3 shanhai.py import-review review-01.json
```

An illustrative row with fictional metadata follows. Use the ID from your own template when importing.

```json
{"papers":[{"id":"0123456789abcdef0123","title_zh":"示例材料的晶格热输运","tags":["Lattice heat transport"],"software":["Phonopy"],"evidence":"Example: title on p. 1; computational methods on p. 3 explicitly state that Phonopy was used."}]}
```

Refresh the index and search by Chinese title. Combine a topic and software filter, export one RIS/ENW record and compare authors, DOI and journal against the paper. Export a paper with SI as a ZIP and check that the archive contains individual PDFs.
