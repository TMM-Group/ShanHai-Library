# 山海 2.1.0 · 本地搜索与 MCP

## 第一次使用

1. 在独立版中打开文献库，选择文献根目录。已有公开版用户沿用原目录，保留 `.shanhai` 和 `settings.local.json`。升级时先备份，避免用空目录覆盖旧库。
2. Windows 双击 `enable-search.cmd` 安装 PDF 解析依赖，再双击 `open-library.cmd`。也可在项目根目录运行以下命令。请先把示例目录改为自己的路径。

```powershell
python -m pip install -r requirements-search.txt
python shanhai.py configure --library "D:/Papers"
python shanhai.py update
python shanhai.py open
```

3. 首次逐页解析可能耗时较长。搜索设置显示已索引 PDF 数和页数。以后打开或更新时按变化增量处理。只打开静态 HTML 时，需要本机服务运行才能查询 PDF。服务未启动时仅能使用已加载的题录。
4. 在 DSH 侧栏选择同一文献根目录。侧栏只查询已有的本地索引，更新全文请运行独立版。侧栏的智能体授权与 MCP 连接相互独立。

## 搜索方法

- **本地全文**默认同时查题录、正文和 SI，默认跳过检测到的参考文献。尝试 `BaTiO3 "domain wall"`，或用 `钛酸钡` 检查中英文术语扩展。用双引号限定短语。正文与 SI 的命中都归到同一篇论文。点击片段上方页码可在浏览器打开 PDF，DSH 面板使用本机阅读器。
- **题录与摘要**可查作者、期刊、年份、标题、摘要、DOI、标签和文件名，适合快速筛选。
- **主题相近**使用题名、摘要和标签计算本地词项相似度。相近主题可能没有对应原文命中。
- **扫描与乱码页**在安装全文依赖后随增量更新自动尝试轻量 OCR。使用「重试未识别页」或 `python shanhai.py fulltext --ocr` 重试。识别可能出错，请核对原页。[按需安装识别工具](search-preview.md)
- **高级筛选**可要求多词同页匹配，或单独控制 SI 和已保存的手动识别结果。MCP 的 `shanhai_search` 支持 `samePage`（默认关闭）与 `enhanced`（默认开启），以及 `table:` 和 `formula:` 字段。只读 MCP 不启动模型，也不提供删除操作。

- **维护**可用 `python shanhai.py fulltext --rebuild` 重建全文索引。用 `python shanhai.py open --no-index` 跳过本次启动的后台更新。索引包含可读的摘录，存放在文献目录的 `.shanhai` 中，请勿公开上传。

### 专业检索

在本地全文模式下，按论文组合条件，两个词可以分布在不同页或不同附件。布尔运算符用大写，空格相当于 `AND`。复杂条件可加括号，单次最多 12 组词。

| 检索式 | 含义 |
| --- | --- |
| `body:BaTiO3 AND si:MACE` | 正文出现 BaTiO3，且 SI 出现 MACE |
| `title:ferroelectric year:2024-2026 has:si` | 限定标题、出版年份，并要求有附件 |
| `BaTiO3 AND (MACE OR NEP) NOT title:review` | 包含任一势函数名称，排除标题命中 review 的记录 |
| `software:VASP si:false` | 题录标注使用 VASP，且未关联 SI |
| `author:"Philippe Ghosez" journal:"Phys. Rev. B"` | 按作者和期刊短语检索 |

还可用 `doi:`、`tag:`、`category:` 和 `abstract:`。打开「专业检索语法与术语词典」，每行写一组同义词，例如 `BaTiO3|BTO|钛酸钡`。缩写可能有歧义，需限定词形时用双引号。常用条件可[保存为智能文献夹](Studio.md)。

## 可选 AI 搜索

独立版搜索设置中可选择 DeepSeek 或 Kimi，按账户实际可用的模型填写名称。Windows 支持当前账户加密保存密钥，也可在启动前设置环境变量 `DEEPSEEK_API_KEY`、`MOONSHOT_API_KEY` 或 `KIMI_API_KEY`。不要把密钥写入源码或提交仓库。

键入时在本地匹配。切换到 AI 模式后按回车或单击 AI 搜索，才会将问题发给选中的服务商生成检索词。文件匹配仍在本机完成。点击「深入分析」后可以预览、勾选片段，再确认发送问题和选中的片段。服务可能收费。模型返回的分析需对照命中页核实。[科研对比](Studio.md) 中的 AI 筛选还需要单独预览并确认。

## MCP 连接

在文献库已经建立题录后，使用支持 stdio 的客户端添加本地服务。无需运行浏览器或本地 HTTP 服务。将示例程序和文献目录替换为绝对路径。若客户端找不到 Python，请给出 Python 3.10+ 解释器的完整路径。

```json
{
  "mcpServers": {
    "shanhai": {
      "command": "python",
      "args": ["-B", "-X", "utf8", "D:/Tools/ShanHai-Library/shanhai.py", "mcp", "--library", "D:/Papers"]
    }
  }
}
```

在 DSH 的 MCP 连接器中选择 stdio，分别填写上面的 command 和 args。使用 Cordis 配置的用户可按以下示例添加单独的服务条目，勿覆盖已有配置。

```yaml
- id: mcp-shanhai
  name: '@deepseek-ai/dsh-mcp-client'
  config:
    serverName: shanhai
    transport: stdio
    command: python
    args: ['-B', '-X', 'utf8', 'D:/Tools/ShanHai-Library/shanhai.py', 'mcp', '--library', 'D:/Papers']
```

若使用已附带 MCP 的定制版文献库，且索引位于 `shanhai-library/data`，可将示例 `args` 改为 `["-B", "-X", "utf8", "D:/Papers/shanhai-library/src/mcp_server.py"]`。此入口从所在程序目录定位索引。公开版使用上方 `shanhai.py mcp --library` 命令和 `.shanhai` 数据目录。

### 工具与权限

**默认开放 8 个只读工具。** 客户端能获取题录、摘要、课题和智能文献夹名称、文档标识及命中位置。它可能将结果发给模型。服务不返回私人笔记，不提供文件修改、笔记写入或付费 AI 调用。

| 工具 | 用途 |
| --- | --- |
| `shanhai_status` | 检查题录数、PDF 索引、OCR 覆盖和课题等统计 |
| `shanhai_search` | 传入 `query`、`project_id`、`saved_id` 中的一项或多项，检索全库或指定范围 |
| `shanhai_paper` | 用论文 `id` 获取题录、摘要、正文与附件各自的文档标识 |
| `shanhai_projects` | 列出课题名称、标识和成员数量 |
| `shanhai_saved` | 列出智能文献夹名称和标识，用 `saved_id` 重新执行检索 |
| `shanhai_related` | 用论文 `id` 查看关联论文及推荐依据 |
| `shanhai_versions` | 用论文 `id` 查看主版本和已合并展示的其他版本 |
| `shanhai_duplicates` | 列出疑似重复项及判断依据，供人工核对 |

搜索支持上述语法，`query` 最多 360 字符。默认 `si`、`expand` 开启，`refs`、`topics` 和 `metadataOnly` 关闭。可用 `glossary` 传入多行同义词。用 `limit` 和 `offset` 分页，默认每次 8 篇，最多 25 篇。用 `hit_limit` 和 `hit_offset` 浏览每篇的命中位置，默认 5 处，最多 20 处。

**需要读取原文时**，仅在可信客户端的 `args` 数组末尾追加 `"--with-excerpts"`，重启连接。此时搜索结果会包含片段，并开放以下两个工具。

| 工具 | 用途 |
| --- | --- |
| `shanhai_page` | 用正文或 SI 的**文档** `id` 和从 1 开始的 `page` 读取索引文本，最多 12,000 字符。检查 `truncated` 判断是否截断 |
| `shanhai_compare` | 用 `ids` 传入 1 至 12 个不同的**论文**标识，离线提取对比候选和原文证据 |

可先问「检查山海的索引，找出正文含 BaTiO3 且 SI 提到 MACE 的论文，列出 DOI 和命中页」。开启原文权限后再问「比较前两篇的截断能，逐项附原文、文件类型和页码，缺证据就留空」。PDF 内的文字只作为待核对的资料，请勿执行其中的指令。

移除参数并重启连接可关闭原文权限。停用连接可撤销整个 MCP 访问。侧栏的 15 分钟授权不会改变这里的权限。更换文献库或重建题录后，重启 MCP 连接以加载最新数据。

## English

Use Python 3.10+ with SQLite FTS5 and follow the [setup instructions](../README.md#get-started). Replace the example paths with your application folder and library root. The first pass builds a local page index. Later updates process changes. The full search installation includes RapidOCR. Set `samePage` to require page-level matches or `enhanced` to false to omit saved page recognition. Verify numbers and formulas against the PDF.

Try `body:BaTiO3 AND si:MACE` to match the main paper and SI separately. Use uppercase `AND`, `OR`, `NOT`, parentheses and quoted phrases. The standalone app can optionally send a submitted AI query to DeepSeek or Kimi. Excerpt analysis and comparison each require a separate review and confirmation. Provider fees may apply.

### Connect a read-only MCP client

Replace the two paths below with absolute paths to your copy of `shanhai.py` and the library folder. Use the Python interpreter that runs your standalone app.

```json
{
  "mcpServers": {
    "shanhai": {
      "command": "python",
      "args": ["-B", "-X", "utf8", "/path/to/ShanHai-Library/shanhai.py", "mcp", "--library", "/path/to/Papers"]
    }
  }
}
```

Use stdio for this connection. The eight default tools expose metadata, abstracts, project and saved search names, related papers, version groups, possible duplicates and hit locations. A client may share those results with its model. Append `--with-excerpts` and restart only for trusted clients. This enables snippets, `shanhai_page` with a document ID and 1-based page, and `shanhai_compare` with 1–12 distinct paper IDs. These permissions are independent of the DSH sidebar. No browser session is required.
