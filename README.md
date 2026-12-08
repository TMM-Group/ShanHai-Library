# 山海 · ShanHai Library

[English guide](README.en.md) · [中文 AI 提示词](docs/AI-prompts.zh-CN.md) · [English AI prompts](docs/AI-prompts.en.md) · [下载学生版 ZIP](https://github.com/TMM-Group/ShanHai-Library/archive/refs/heads/main.zip)

山海把自己电脑上的论文整理成可以搜索的文献索引。一篇论文和它的支持材料（SI）共用一个条目。你可以按主题和计算软件筛选，用福昕等本地软件阅读，记笔记，把选中的几篇导入 EndNote，或打包 PDF 给合作者。

## 第一次使用（Windows）

1. 安装 **Python 3.10 或更高版本**，安装时启用 Python Launcher 或将 Python 加入 PATH。程序只用标准库，无需 pip、API Key 或 GitHub 账户。[Python 官方下载](https://www.python.org/downloads/windows/)
2. 下载本仓库 ZIP，**先解压**到固定目录，例如 `D:\Tools\ShanHai-Library`。下面把它称为“程序目录”。
3. 双击 **`Setup Library.cmd`**。先选择存文献的目录，例如 `D:\Papers`，再选择 PDF 阅读器。建议程序和论文分开放，之后可以单独升级程序。
4. 把一份 PDF 放到刚创建的学科文件夹里，使用下节的命名方式。双击 **`Update Library.cmd`**，再双击 **`Open Library.cmd`**。在列表选中它，点 **用本地阅读器打开**。页顶 **English / 中文** 可切换界面语言。

三个启动器都在程序目录。首次配置会创建 11 个分类文件夹、收件箱 `Inbox`、索引 `index.html` 和数据目录 `.shanhai`。打开文献库时会先扫描，再在浏览器中打开本机页面。阅读时保留启动器窗口，结束后按 Ctrl+C 关闭。直接双击生成的 HTML 也可以离线检索；打开本机软件、定位文件和导出 PDF 压缩包时，请使用 `Open Library.cmd`。

## 每天添加文献

| 你手里的文件 | 放在哪里、怎样命名 |
|---|---|
| 正文 PDF | 放入对应学科目录，命名为 `年份-期刊缩写-中文题名.pdf`，例如 `铁电与多铁/2026-Phys. Rev. B-示例铁电畴壁研究.pdf` |
| 支持材料 | 与正文同目录、同文件名前缀，在扩展名前加 `-SI`。多份使用 `-SI1`、`-SI2` |
| 尚未核对的下载文件 | 先放入 `Inbox`。可以手工整理，也可以让 AI 按提示词起草归档方案 |
| arXiv 预印本 | 来源写 `arXiv`。单独保留其 arXiv ID、预印本年份和核实过的正式发表记录 |

手工放好文件后，双击 **`Update Library.cmd`**，在已打开的索引按 **Ctrl+F5**。日常扫描不会移动 PDF。需要调整学科时，在详情点 **在资源管理器中定位**，把正文和 SI 一起移到目标分类，再更新。程序用文件内容的 SHA-256 识别条目，改名、换目录仍能对应原笔记。内容相同的副本只计一次，个别文件缺失、名称不规范或 SI 找不到正文时，更新窗口会列出文件名。修改 PDF 内容（包括在 PDF 本身写批注）会改变其内容标识。

## 怎样配置福昕或其他 PDF 软件

`Setup Library.cmd` 第二步选 **Yes**，在自己电脑上找到阅读器的 **.exe 文件**。例如福昕编辑器有的安装在 `C:\Program Files\Foxit Software\Foxit PDF Editor\FoxitPDFEditor.exe`，也可以使用福昕阅读器、Adobe Acrobat 或 SumatraPDF。可右击桌面快捷方式 → **属性 → 目标** 查看真实路径。选 **No** 会使用 Windows 默认的 PDF 应用。如果当前默认应用是浏览器，选择具体的阅读器 EXE 就可以直接用桌面软件打开。

也可以在程序目录打开 PowerShell，运行下面的命令。请替换示例路径。命令中的 `py -3` 在只有 `python` 命令的电脑上可改为 `python`。

```powershell
py -3 shanhai.py configure --library "D:\Papers" --reader "D:\Applications\Foxit PDF Editor\FoxitPDFEditor.exe"
py -3 shanhai.py configure --add-category "二维材料"
py -3 shanhai.py open
```

恢复系统默认阅读器用 `py -3 shanhai.py configure --system-reader`。切换文献目录或阅读器后，关闭原文献库服务窗口，再运行 `Open Library.cmd`。选择器不可用时，也可以用上述命令完成首次配置。

## 用 AI 核对 PDF、归档和补全摘要

适合能在你授权的本地目录中读取 PDF 的助手。先用 2–3 篇试一次。**完整的可复制提示词、输入输出文件和运行位置见 [中文提示词手册](docs/AI-prompts.zh-CN.md)。**

1. 把原始文件放进 `Inbox`。在程序目录执行 `py -3 shanhai.py inbox-template intake.json`。模板列出实际源文件及 SHA-256。
2. 让 AI 阅读 PDF 首页、摘要和方法部分，为每行填目标分类与文件名。执行 `py -3 shanhai.py file-inbox intake.json` 预览，检查题名、SI 配对和重复项。确认后运行 `py -3 shanhai.py file-inbox intake.json --apply`。此命令归档已批准的文件，并自动更新索引。
3. 执行 `py -3 shanhai.py review-template review.json`，让 AI 按原文补全中英文题名、中文摘要、作者、页码或文章号、DOI、主题、软件及页码依据。核对后执行 `py -3 shanhai.py import-review review.json`。刷新浏览器即可看到补充内容。
4. 模板工具要求输出文件名尚未存在；下一批可用 `intake-02.json`、`review-02.json`。默认跳过已填写核查依据的条目，需要复核全库时加 `--all`。导入按稳定 ID 匹配；省略字段或留空会保留已有值。

新文件可以先用文件名入库，再补充文献元数据。程序使用全文字匹配检索已建索引的题名、摘要、标签、作者、来源、文件名及 DOI；中文摘要和软件使用依据由人或 AI 按原文填写。期刊缩写和题名都包含连字符时，请在核查模板中明确两项字段。

## 检索、笔记和导出

- 主题与软件标签可以组合筛选，结果同时满足已选条件。点标签上的 × 移除。详情中可增删和修改两组标签。两侧面板可折叠，宽屏下拖动分隔线调宽，双击恢复。
- 点右上 **导出** 后逐篇勾选，也可选中本页或筛选结果。勾选可跨页、跨筛选保留；刷新页面会结束此次选择。
- 引用管理可选 **RIS**（EndNote、Zotero）、**ENW**（EndNote Tagged）和 **BibTeX**。在 EndNote 的文件导入界面，RIS 对应 **Reference Manager (RIS)**，ENW 对应 **EndNote Import**。请核对缺失的作者、卷期及页码。
- **Markdown** 汇总所选文献的题名、摘要、标签及个人笔记；**CSV** 适合做横向对照。**ZIP** 包含各自独立的原始 PDF，保留分类文件夹及归档文件名。默认只打包正文；勾选 **包含支持材料（SI）** 可一并导出附件。

## 备份与升级

PDF、核查元数据和索引保存在你选的文献目录。阅读状态、收藏、笔记及个人标签保存在浏览器中。请在 **导出 → 阅读记录与标签备份** 下载 JSON；更换浏览器、打开方式或端口时，在新页面导入。做好完整备份需要保存 **文献目录（含 `.shanhai`）及这个 JSON**。程序目录中的 `settings.local.json` 保存路径和端口。升级时解压新版到新目录，重新选择同一个文献目录和阅读器。

**常见问题。** 双击启动器提示 Python 缺失时，在新开的 PowerShell 中试 `py -3 --version` 或 `python --version`。索引为空时，检查 PDF 是否仍在 Inbox、是否在已配置的学科目录、是否按规则命名，然后查看更新窗口输出。端口占用时，可执行 `py -3 shanhai.py configure --port 18765` 后重新打开。生成的 `index.html` 含本库目录和本机服务令牌，应保留在本人电脑；向合作者分享时使用所选文献的导出功能。

[MIT License](LICENSE)
