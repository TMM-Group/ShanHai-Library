# 用 AI 核对本地论文

[English](AI-prompts.en.md) · [中文使用说明](../README.zh-CN.md#中文说明) · [复制日常入库提示词](../README.zh-CN.md#ai-update-zh)

日常添加一批 PDF 时，可直接复制上方的日常入库提示词。从首次配置到分步骤操作，下面三段可分别使用。将方括号替换为你自己的目录与文件名。命令从解压后的**程序目录**运行，论文和 Inbox 在**文献目录**。助手需要能读取获授权的本地文件；仅能聊天的工具可以帮你填写已提供的材料，文件操作由你完成。涉及未发表稿件、私密审稿材料时，请按资料使用权限选择本地处理方式。

## 1. 第一次配置

```text
请帮我在 Windows 配置 ShanHai Library。程序目录是 [程序目录]，准备存放文献的目录是 [文献目录]。
先检查 Python 3.10+、本地目录写入和现有 settings.local.json。保留已有分类、PDF、笔记和阅读记录。
我希望用 [福昕/其他阅读器]。请检查我的电脑上实际存在的 EXE 路径，或让我通过 open-library.cmd 选择。
不要照抄别人的安装路径。创建/更新索引后，挑一篇我已有的论文，验证“打开 PDF”和“在资源管理器中定位”。
告诉我今后双击哪两个启动器来更新和打开。索引为空时用临时测试目录验证，不要向正式库写入演示论文。
```

## 2. 新下载 PDF → 归档预览

先把原始文件放进 Inbox，然后运行：

```powershell
py -3 shanhai.py inbox-template intake-01.json
```

```text
文献目录是 [文献目录]。请读取 [程序目录]/intake-01.json，只处理它列出的源文件。
逐篇看 PDF 的题名页、摘要和方法；识别正文、Supporting Information、预印本与正式期刊版本。
为每个文件选择一个已有学科目录，填入 destination，形式为 学科/年份-期刊缩写-中文题名.pdf。
术语按材料物理与计算材料学习惯翻译，保留化学式、空间群、材料体系和方法名。年份取发表/预印本记录，
不要用下载日期。SI 依据题名、作者、DOI 或支持材料页核对归属，使用同目录、同正文前缀加 -SI 或 -SI1 等。
保持每行 source 和 sha256 原样。不确定的 destination 留空，并单独列出原因。相同内容副本与不同版本分别报告。
先给我“原文件 → 目标文件 → 理由/证据页”的清单，运行 file-inbox 预览，等我确认再执行 --apply。
请勿删除重复文件或把私人 PDF 发到外部服务。
```

预览和确认后执行的命令如下。没有填写目标的行会保留在原处。目标同名而内容不同会阻止这次归档。

```powershell
py -3 shanhai.py file-inbox intake-01.json
py -3 shanhai.py file-inbox intake-01.json --apply
```

## 3. 从原文补全检索、摘要和引用信息

```powershell
py -3 shanhai.py review-template review-01.json
```

```text
请逐行处理 [程序目录]/review-01.json，按 file 在 [文献目录] 找到实际 PDF。使用模板已有字段和稳定 id。
title_en 用原文英文题名，title_zh 给准确中文译名；保留化学式、上下标含义和专有名词。
abstract_zh 写 3–5 句，说明研究对象、方法、最主要结果和结论；仅摘录原文支持的数值、单位与适用条件。
authors 按原文顺序一人一个元素。核对 year、journal、journal_abbr、volume、issue、pages 或 article_number；
pages 填期刊页码范围，禁止使用 PDF 总页数代替。doi 是所收录版本的 DOI。
tags 给 2–6 个可检索主题。software 仅填作者在本工作确实使用的软件/模型，例如 VASP、MACE、GPUMD、
Phonopy 或 RDKit。只在引言或参考文献出现不足以认定使用。没有使用依据就留空。
arXiv 原稿保留 arxiv_id 和该版本年份。若允许联网，只用公开标识核对 arXiv、出版社或 Crossref，
比较题名和作者后，把正式版 DOI、链接和状态分别放入 publication_doi、publication_url、publication_status；
不要把预印本题名和期刊正式版的卷页拼成一条引用。无法确认就标记待核实。
evidence 记题名/摘要/软件对应的实际页码及简短依据，公开核查另记来源链接和核查日期。
不确定就留空。仅改模板中现有字段，不改 id、file；先报告缺项和有疑问的条目，供我检查。
```

复核后运行：

```powershell
py -3 shanhai.py import-review review-01.json
```

示意行（内容为虚构，实际 id 必须来自你生成的模板）：

```json
{"papers":[{"id":"0123456789abcdef0123","title_zh":"示例材料的晶格热输运","tags":["晶格热输运"],"software":["Phonopy"],"evidence":"示例：第 1 页给出题名；第 3 页计算方法明确列出 Phonopy。"}]}
```

导入后刷新页面。用中文题名检索、组合主题与软件标签，任选一篇导出 RIS/ENW，检查作者、DOI 和期刊是否对应原文。再任选一篇带 SI 的论文导出 ZIP，确认正文与 SI 各自作为独立 PDF。
