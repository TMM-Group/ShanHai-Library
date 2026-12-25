# 山海文献库 · 本地搜索和 MCP

## 第一次使用

1. 在独立版中打开文献库，选择文献根目录。已有公开版用户沿用原目录，保留 `.shanhai` 和 `settings.local.json`。升级时先备份，避免用空目录覆盖旧库。
2. Windows 双击 `enable-search.cmd` 安装 PDF 解析依赖，再双击 `open-library.cmd`。也可在项目根目录运行以下命令。请先把示例目录改为自己的路径。

```powershell
python -m pip install -r requirements-search.txt
python shanhai.py configure --library "D:/Papers"
python shanhai.py update
python shanhai.py open
```

3. 首次逐页解析可能耗时较长。搜索设置显示已索引 PDF 数和页数。以后打开或更新时按变化增量处理。只打开静态 HTML 时，需要本机服务运行才能查询 PDF。服务未启动时仍可查询题录。
4. 在 DSH 侧栏选择同一文献根目录。侧栏只查询已有的本地索引，更新全文请运行独立版。侧栏的智能体授权与 MCP 连接相互独立。

## 搜索方法

- **本地全文**默认同时查题录、正文和 SI，默认跳过检测到的参考文献。尝试 `BaTiO3 "domain wall"`，或用 `钛酸钡` 检查中英文术语扩展。用双引号限定短语。正文与 SI 的命中都归到同一篇论文。点击片段上方页码可在浏览器打开 PDF，DSH 面板使用本机阅读器。
- **题录与摘要**可查作者、期刊、年份、标题、摘要、DOI、标签和文件名，适合快速筛选。
- **主题相近**使用题名、摘要和标签计算本地词项相似度。相近主题可能没有对应原文命中。
- **扫描页**可选安装 `python -m pip install rapidocr-onnxruntime` 后运行 `python shanhai.py fulltext --ocr`。OCR、公式、表格和参考文献分段可能有误，引用前请核对原页。
- **维护**可用 `python shanhai.py fulltext --rebuild` 重建全文索引。用 `python shanhai.py open --no-index` 跳过本次启动的后台更新。索引包含可读的摘录，存放在文献目录的 `.shanhai` 中，请勿公开上传。

## 可选 AI 搜索

独立版搜索设置中可选择 DeepSeek 或 Kimi，按账户实际可用的模型填写名称。Windows 支持当前账户加密保存密钥，也可在启动前设置环境变量 `DEEPSEEK_API_KEY`、`MOONSHOT_API_KEY` 或 `KIMI_API_KEY`。不要把密钥写入源码或提交仓库。

键入时在本地匹配。切换到 AI 模式后按回车或单击 AI 搜索，才会将问题发给选中的服务商生成检索词。文件匹配仍在本机完成。点击「深入分析」后可以预览、勾选片段，再确认发送问题和选中的片段。服务可能收费。模型返回的分析需对照命中页核实。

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

| 工具 | 用途 |
| --- | --- |
| `shanhai_status` | 查看论文、PDF、页数、OCR 和错误统计 |
| `shanhai_search` | 用 query 检索文献，返回题录、文档标识和命中页。可选 si、refs、topics、expand、limit、offset |
| `shanhai_paper` | 用论文 id 读取题录、摘要和正文与附件的文档标识 |
| `shanhai_page` | 使用文档 id 和从 1 开始的 page 读取索引文本，最多 12000 个字符，仅显式开启后可用 |

默认只读，工具不提供删除、移动、写笔记或调用付费 AI 的能力。客户端可能把返回的题录和摘要交给模型。若允许模型读取原文，在参数末尾添加 `--with-excerpts` 并重启连接，搜索结果也会包含片段。仅对可信客户端开启。要撤销访问，请停用该 MCP 连接。可先询问「检查山海文献库的索引状态」，再尝试「查找包含钛酸钡的论文，列出 DOI 和命中页」。

## English

Use Python 3.10+ with SQLite FTS5. Run the setup commands above in the project root. Replace the sample paths with your application and library directories. The first pass builds a local page index. Later updates process changed files. Search includes SI by default and filters detected references. Use quotes for phrases. The optional OCR pass requires rapidocr-onnxruntime.

DeepSeek and Kimi are optional. Submitting an AI search sends the query for expansion. Further analysis sends only the question and excerpts you confirm. Provider fees may apply.

For read-only MCP, use the stdio example above. The client can see metadata, abstracts and hit locations. Append `--with-excerpts` only if you trust the client to receive text snippets and indexed pages. The DSH sidebar and MCP server share the catalogue but have separate access controls. No browser session is required for MCP.
