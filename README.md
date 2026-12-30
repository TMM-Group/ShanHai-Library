# <img src="assets/shanhai-logo.svg" width="48" height="48" align="center" alt=""> ShanHai Library · 山海

**山海 2.1.0** · [20261230 发布说明](https://github.com/TMM-Group/ShanHai-Library/releases/tag/20261230) · [下载独立版 ZIP](https://github.com/TMM-Group/ShanHai-Library/archive/refs/tags/20261230.zip) · [English](README.en.md)

山海是面向材料科学和计算科研的本地文献管理工具。正文和支持材料（SI）归在同一篇论文下。试试 `body:BaTiO3 AND si:MACE`，查看分别命中正文和 SI 的论文，再将选中的文章加入课题或对比计算参数。

| 想做什么 | 从哪里开始 |
| --- | --- |
| 整理 PDF、核对摘要、打开阅读器 | [独立版快速开始](#中文说明) · [新文献归档](#ai-update-zh) |
| 管理课题、比较计算参数、导出 Excel | [科研工作台](docs/Studio.md) |
| 在 DeepSeek Harness 左侧打开文献库 | [插件安装](docs/DSH.md) |
| 构建本地全文索引或连接只读 MCP | [检索与 MCP](docs/Search-MCP.md) |

**默认在本机检索。** Windows 用户可先运行 `enable-search.cmd` 安装全文检索依赖，再运行 `open-library.cmd`。日常检索和科研对比无需 API 密钥。独立版可选 DeepSeek 或 Kimi，提交 AI 搜索会发送问题，深入分析及对比筛选需另行确认原文片段。

**已有文献库请先备份。** 升级前导出阅读记录，关闭文献库并复制整个文献目录，保留隐藏的 `.shanhai`。新版程序单独解压，选择原文献目录。[迁移与备份说明](docs/Studio.md#升级和备份)

## 2.1.0 更新

- 增量更新优先读取 PDF 文字，对疑似扫描页和乱码页自动尝试轻量识别。MinerU、DT-OCR、PaddleOCR-VL 按需安装，日常检索不下载大模型。[识别工具和安装方法](docs/search-preview.md)
- 在「高级筛选」中选择同页匹配、补充材料和已保存的手动识别结果。点击文献行空白处即可切换详情，使用「文内搜索」核对页码。
- 在「文献工具 → 文献查重与合并」选择主版本。默认保留全部 PDF。独立版可另选将另一份正文移入文献库回收站，确认前可核对两个文件名。标题和关闭按钮在滚动时保持可见。
- DSH 侧栏与只读 MCP 可检索已识别页面。识别任务与 PDF 回收由独立版管理。

## DeepSeek Harness 桌面插件 2.1.0

打开 **插件 → 添加插件**，将下面整行粘贴到输入框，点 **安装 → 立即启用**。DSH 会自动获取插件，无需手动下载或解压。点击左侧的 **山海文献库**，选择文献目录。若入口尚未出现，请重启桌面版。

```text
https://github.com/TMM-Group/ShanHai-Library/archive/refs/heads/main.tar.gz
```

也可以使用桌面版自带的命令。请先启动过一次桌面版，再完全退出应用后执行。

```powershell
dsh plugin --profile desktop add "github:TMM-Group/ShanHai-Library#main"
```

主分支同时提供独立版、DSH 插件和 MCP 服务，旧地址 `#dsh-plugin` 继续兼容。请使用桌面版随附的 `dsh`。已有 `shanhai-library/data` 索引或旧版「_文献整理」的用户，请先看[兼容说明](docs/DSH.md#第一次打开)。

<a id="english-guide"></a>
<a id="ai-update-en"></a>

[English guide](README.en.md) · [English filing prompt](README.en.md#ai-update-en) · [中文归档提示词](docs/AI-prompts.zh-CN.md)

[![ShanHai Library showing bilingual paper titles, topic tags, and software tags](docs/images/library-preview.webp)](docs/images/library-preview.webp)

*界面示意取自早期版本。新版可切换标准、紧凑和详细视图。*

## 中文说明

山海把自己电脑上的论文整理成可以搜索的文献索引。一篇论文和它的支持材料（SI）共用一个条目。你可以按主题和计算软件筛选，用福昕等本地软件阅读，记笔记，把选中的几篇导入 EndNote，或打包 PDF 给合作者。

### 第一次使用（Windows）

1. 安装 **Python 3.10 或更高版本**，安装时启用 Python Launcher 或将 Python 加入 PATH。基础题录管理只需标准库。PDF 全文检索需要额外安装检索依赖。[Python 官方下载](https://www.python.org/downloads/windows/)
2. 下载本仓库 ZIP，**先解压**到固定目录，例如 `D:\Tools\shanhai-library`。下面把它称为“程序目录”。
3. 双击 **`open-library.cmd`**。先选择存文献的目录，例如 `D:\Papers`，再选择 PDF 阅读器。建议程序和论文分开放，之后可以单独升级程序。
4. 把一份 PDF 放到刚创建的学科文件夹里，使用下节的命名方式。双击 **`update-index.cmd`**，再双击 **`open-library.cmd`**。在列表选中它，点 **用本地阅读器打开**。页顶 **English / 中文** 可切换界面语言。

启动器都在程序目录。`src/` 存放源码，`templates/` 存放 HTML 模板，`docs/` 存放说明。再次配置可运行 `py -3 shanhai.py setup`。首次配置会创建 11 个分类文件夹、收件箱 `Inbox`、索引 `index.html` 和数据目录 `.shanhai`。打开文献库时会先扫描，再在浏览器中打开本机页面。阅读时保留启动器窗口，结束后按 Ctrl+C 关闭。直接打开生成的 HTML 可浏览离线题录。全文、完整摘要、课题与同步等功能请通过 `open-library.cmd` 启动。

### 每天添加文献

| 你手里的文件 | 放在哪里、怎样命名 |
|---|---|
| 正文 PDF | 放入对应学科目录，命名为 `年份-期刊缩写-中文题名.pdf`，例如 `铁电与多铁/2026-Phys. Rev. B-示例铁电畴壁研究.pdf` |
| 支持材料 | 与正文同目录、同文件名前缀，在扩展名前加 `-SI`。多份使用 `-SI1`、`-SI2` |
| 尚未核对的下载文件 | 先放入 `Inbox`。可以手工整理，也可以让 AI 按提示词起草归档方案 |
| arXiv 预印本 | 来源写 `arXiv`。单独保留其 arXiv ID、预印本年份和核实过的正式发表记录 |

手工放好文件后，双击 **`update-index.cmd`**，在已打开的索引按 **Ctrl+F5**。日常扫描不会移动 PDF。点左侧学科分类旁的 **＋** 可创建同名文件夹。双击分类名或选中后按 **F2**，可直接编辑文件夹名。按回车保存，Esc 取消。勾选论文后点 **移动到…**，正文和配对 SI 会一起移动。若目标同名或附件缺失，本批会停止。空分类也会显示。在资源管理器中调整文件后，运行 `update-index.cmd`。程序用文件内容的 SHA-256 识别条目，改名、换目录仍能对应原笔记。内容相同的副本只计一次，个别文件缺失、名称不规范或 SI 找不到正文时，更新窗口会列出文件名。修改 PDF 内容（包括写入批注）会改变文件标识。程序会尝试关联可唯一识别的替代文件。存在多个版本时请到「文献工具 → 文献查重与合并」核对。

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
用核查模板只补全本批条目：英文原题、中文题名、根据完整 Abstract 翻译的中文摘要、作者、DOI 和主题标签。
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
4. 模板工具要求输出文件名尚未存在。下一批可用 `intake-02.json`、`review-02.json`。默认跳过已填写核查依据的条目，需要复核全库时加 `--all`。导入按稳定 ID 匹配。省略字段或留空会保留已有值。

新文件可以先用文件名入库，再补充文献元数据。题录检索覆盖题名、摘要、标签、作者、来源、文件名及 DOI，启用本地全文检索后还可按页查正文及 SI。中文摘要和软件使用依据由人或 AI 按原文填写。期刊缩写和题名都包含连字符时，请在核查模板中明确两项字段。

### 检索、笔记和导出

- 主题与软件标签可以组合筛选，结果同时满足已选条件。点标签上的 × 移除。详情中可增删和修改两组标签。两侧面板可折叠，宽屏下拖动分隔线调宽，双击恢复。
- 点右上 **导出** 后逐篇勾选，也可选中本页或筛选结果。勾选可跨页、跨筛选保留。刷新页面会结束此次选择。
- 引用管理可选 **RIS**（EndNote、Zotero）、**ENW**（EndNote Tagged）和 **BibTeX**。在 EndNote 的文件导入界面，RIS 对应 **Reference Manager (RIS)**，ENW 对应 **EndNote Import**。请核对缺失的作者、卷期及页码。
- **Markdown** 汇总所选文献的题名、摘要、标签及个人笔记。**CSV** 适合做横向对照。**ZIP** 包含各自独立的原始 PDF，保留分类文件夹及归档文件名。默认只打包正文。勾选 **包含支持材料（SI）** 可一并导出附件。

### 备份与升级

新版将阅读状态、收藏、笔记、个人标签、课题和保存的搜索写入当前库的 `.shanhai/research.sqlite3`。阅读时请保留启动器窗口，并在状态显示「已保存到本地库」后退出。可在 **导出 → 阅读记录与标签备份** 下载 JSON。完整备份请复制整个文献目录，并另外保留程序目录中的 `settings.local.json`。详见[升级和备份](docs/Studio.md#升级和备份)。

**常见问题。** 双击启动器提示 Python 缺失时，在新开的 PowerShell 中试 `py -3 --version` 或 `python --version`。索引为空时，检查 PDF 是否仍在 Inbox、是否在已配置的学科目录、是否按规则命名，然后查看更新窗口输出。端口占用时，可执行 `py -3 shanhai.py configure --port 18765` 后重新打开。生成的 `index.html` 含本库目录和本机服务令牌，应保留在本人电脑。向合作者分享时使用所选文献的导出功能。

[MIT License](LICENSE)
