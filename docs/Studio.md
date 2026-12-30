# 山海 2.1.0 · 科研工作台

以「比较几篇钛酸钡论文的计算条件」为例，可以先找证据，再建立课题，最后导出逐项带出处的对比表。全程可用本机索引，无需配置大模型。首次安装解析依赖可能需要联网。

## 一、从检索结果回到原文

1. 用独立版 `open-library.cmd` 启动本机服务。在「搜索设置」检查 PDF 和页数覆盖情况。未完成索引时仍可查题录，正文和 SI 的结果可能不全。DSH 侧栏可直接使用同一目录中的索引。[建立或修复索引](Search-MCP.md#第一次使用)
2. 在「本地全文」输入 `body:BaTiO3 AND si:MACE`。若结果过少，试试 `BaTiO3 AND (MACE OR NEP)`。展开「高级筛选」限定年份、期刊、附件、摘要来源或标签。常用缩写可加入「搜索设置 → 专业检索语法与术语词典」。最近检索保留最多 10 条，独立版存于当前浏览器，可点「清空记录」。
3. 在详情的「文内搜索」页查看正文或 SI 片段，点页码回到 PDF。将鼠标悬停在「中文摘要」上可查看已记录的摘要来源，「文件」列出正文和补充材料，「笔记」记录判断，「相似文献」显示材料、作者、主题及本地可识别的引用等线索。引用识别依赖参考文献中的 DOI 及索引覆盖，可能漏项。
4. 需要保持当前详情时点击详情右上角的图钉。列表可切换标准、紧凑、详细三种视图。可选浅色、深色或跟随系统。

| 快捷键 | 操作 |
| --- | --- |
| `Ctrl+K` | 聚焦全库搜索框 |
| `Ctrl+F` | 在已选论文及 SI 内查找，输入后按回车 |
| `↑` / `↓` | 在文献列表切换论文 |
| 空格 | 在列表中预览当前正文，DSH 使用本机阅读器 |
| `F2` | 重命名选中的学科分类 |

## 二、区分文件位置和研究用途

| 想做什么 | 操作 | 对原文件的影响 |
| --- | --- | --- |
| 整理硬盘目录 | 右击分类新建子分类，双击或按 F2 重命名。拖入论文或选「移动到…」 | 改动真实目录，正文和配套 SI 一同移动 |
| 将几篇论文同时用于多个研究方向 | 跨页勾选后点「添加到课题」，可创建「钛酸钡势函数」 | 记录关联，移出课题也保留 PDF 和笔记 |
| 持续追踪同一检索式 | 点「智能文献夹」旁的 ＋ 保存当前搜索。更新文献库后再打开它 | 按保存的条件重新筛选本地库，不会定时联网下载新论文 |

「文献工具 → 文献查重与合并」按 DOI、arXiv 编号或接近的题名列出候选。相似题名可能来自不同论文，请先核对作者、出版信息与正文。选定主版本后，默认「合并 · 保留全部 PDF」。标题和关闭按钮在窗口顶部，滚动到底部后也可随时关闭。

独立版还可选「合并 · 删除另一份 PDF」。确认后另一份正文移入文献库回收站，主版本、全部补充材料和笔记保留。回收的文件仍占磁盘空间，可在「文件」或合并窗口恢复。[回收与备份说明](search-preview.md)

原文件被替换后，山海会尝试通过 DOI、arXiv 编号或原路径识别唯一的替代记录，延续已有阅读记录。标识冲突或候选不唯一时不自动匹配。替换文件前请备份，完成后核对笔记。

## 三、比较计算参数

1. 勾选 1 至 12 篇，点「对比」。本地规则在已索引正文和 SI 中查找材料体系、计算软件、交换关联泛函、平面波截断能、k 点网格、超胞、机器学习势、温度、时间步长、带隙和极化等信息。
2. 点单元格的来源标记，查看原句和其他候选，再点页码核对 PDF。留意同一论文中不同计算阶段、材料相与单位。例如，先确认 `500 eV` 对应平面波截断能，且适用于正在比较的结构。
3. 点「调整项目」隐藏不需要的行，或增加「应变条件」等手填行。可编辑单元格，手填内容会标记来源。**关闭窗口前请导出**，本次编辑只在当前对比窗口内保留。
4. 「导出 Excel」生成 `.xlsx`，内含对比表和证据表。「Markdown」生成 `.md`，包含对比和引文依据。两种文件均通过下载保存，位置取决于浏览器或宿主设置。分享前请核对其中的论文片段。

**空白表示未找到候选。** 每个 PDF 最多检查前 120 个有索引文本的有效页。OCR、跨页表格、公式和提取顺序可能影响结果。即便有候选也请核对原文，尤其要区分作者本次计算与引用他人的结果。没有原文证据时不要让模型补数。

### 可选 AI 与数据范围

独立版可在「搜索设置」选 DeepSeek 或 Kimi。服务商可能收费，操作前请检查模型和发送内容。

| 操作 | 何时向模型服务商发送什么 |
| --- | --- |
| 普通搜索、打开课题、本地对比和下载 | 在本机处理，不调用模型 |
| AI 智能搜索 | 提交问题后发送问题，用于生成检索词，论文匹配在本机完成 |
| 深入分析 | 预览并确认后发送问题和勾选的原文片段 |
| 对比窗口的「AI 筛选」 | 勾选后点「确认发送」，每次最多 72 条，仅发选中项目的参数名、候选值、片段与编号。模型只能从候选中选择，不覆盖已核选或手填的内容 |

DSH 侧栏提供离线对比。其[智能体授权](DSH.md#ai-助手)与[只读 MCP 权限](Search-MCP.md#工具与权限)彼此独立，客户端可能把工具结果交给模型。

## 升级和备份

以下步骤适用于公开版。使用 `shanhai-library/data` 的定制版请连同程序和数据一起备份，按[侧栏兼容说明](DSH.md#第一次打开)连接原库。

1. **升级前**，先在旧版「导出 → 阅读记录与标签备份 → 导出备份」保存 JSON。若曾使用多个浏览器或插件，分别导出。关闭文献库及正在使用它的程序，把整个文献根目录连同隐藏的 `.shanhai` 复制到另一处，另存原程序目录中的 `settings.local.json`。
2. **升级时**，将新版程序解压到新位置，按[快速开始](../README.zh-CN.md#中文说明)选择原文献根目录。DSH 也选这个目录，避免在两端同时移动文件。只有「_文献整理」数据的旧库，请保留原件，先用 PDF 副本试建新库。
3. **升级后**，检查有笔记、收藏和 SI 的几篇论文。新版会读取可用的旧浏览器记录，初建本地记录库时也会读取 `.shanhai/dsh-preferences.json`。换浏览器或访问地址后若找不到旧记录，可从「阅读记录与标签备份」手动导入对应 JSON。
4. 编辑后留意「已保存到本地库」。看到「未同步 · 点击重试」时先重试，确认保存后再退出。若显示「离线题录」，先启动本机服务，避免只依赖静态 HTML。

共享记录位于 `.shanhai/research.sqlite3`。编辑时会在 `.shanhai/research-backups` 保留最近 8 个本地状态快照。阅读记录导出的 JSON 只用于迁移阅读记录和标签，不能恢复 PDF、课题、版本或术语词典。自动快照与阅读记录导入文件格式也不同。恢复整个库时，关闭应用，将完整备份先复制到新目录，确认内容后再切换文献目录。

请勿将个人库中的 `index.html`、`.shanhai`、阅读备份、模型密钥或本机配置上传到公开仓库。它们可能含题录、索引原文、笔记或本机访问凭据。

## English

Start the local service and build the index using [Search and MCP](Search-MCP.md#english). Search for `body:BaTiO3 AND si:MACE`, then open **Find in PDF** to inspect each source page. Projects collect papers without moving files. Smart folders rerun saved filters. Categories change real folders. Merging keeps all files and notes by default. Only the standalone app offers a confirmed move of a secondary PDF to library trash.

Select up to 12 papers across pages and choose **Compare**. Check the quotes and page numbers for each parameter. Extraction covers up to 120 indexed text pages per PDF. Blank cells are inconclusive. Add manual rows if needed and **download Excel or Markdown before closing**. The standalone AI review sends only explicitly selected field names, values, quotes and numbers after confirmation. It can select existing candidates only.

Before upgrading, export reading data from each old client, close the app, and copy the entire library including `.shanhai` to a separate location. Save `settings.local.json` separately. Unpack the new app into its own folder and reconnect to the library. The desktop plugin and standalone app share `.shanhai/research.sqlite3` for the same library. Reading JSON and local snapshots do not replace a complete backup. Keep personal data, search indexes and credentials private.
