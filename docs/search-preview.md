# 轻量检索、页面识别与版本回收

## 日常检索

安装全文依赖后，运行 `update-index.cmd` 或 `python shanhai.py update`。公开版使用 PDFium 提取正文与补充材料的文字，仅对疑似扫描、大图拼接或乱码明显的页面尝试本机 OCR。索引写入文献目录的 `.shanhai`，原 PDF 保持不变。文件大小和修改时间未变、索引正常的 PDF 会跳过。重新尝试待识别页可用「搜索设置 → 重试未识别页」。

- 运行 `enable-search.cmd` 或 `python -m pip install -r requirements-search.txt` 安装全文依赖，包括 RapidOCR。只需要提取可选文字时可单独安装 `pypdfium2`。普通文字页不加载 OCR 模型。
- `SHANHAI_OCR` 默认是 `auto`。如已安装本机 Tesseract 并配置了可执行文件的 PATH，设置 `SHANHAI_TESSDATA` 指向含 `eng.traineddata` 或 `chi_sim.traineddata` 的目录。RapidOCR 无结果时会尝试本机 Tesseract。也可选 `rapidocr`、`tesseract` 或 `off`。更改环境变量后重新启动。
- 「高级筛选」可以控制 SI、同页匹配和是否检索已保存的手动识别结果。勾选只改变检索范围。若要求正文与 SI 分别命中，如 `body:BaTiO3 AND si:MACE`，请关闭同页匹配。
- 使用 `table:520` 或 `formula:BaTiO3` 搜索识别引擎标记的表格、公式片段。普通 PDF 文字和 RapidOCR 结果可用一般全文检索。识别可能遗漏公式、上下标、表头或单位，点击「文内搜索」中的页码核对原文。

## 手动识别

独立版「文献工具 → 识别 PDF 页面」可对指定论文、已勾选论文或待识别页运行手动识别。页码支持 `1,3-5`，留空处理整份 PDF。建议先用「测试样例」验证本机运行环境，再试一页。重复任务会跳过该引擎已完成的相同文件和页面。「重做已完成页」可重新处理。

索引在 `.shanhai/page-enhancements.sqlite3`。已完成的页面可以继续检索，停用大模型也不会清掉原有结果。专用模型只在手动运行时加载。关闭对话框后任务继续运行，点击停止可结束后续处理。DSH 和只读 MCP 可以使用已有索引，不能启动识别或删除 PDF。

## 可选离线引擎

普通全文检索无需以下组件。Windows x64 离线推理安装脚本使用 Python 3.13 和 [uv](https://docs.astral.sh/uv/getting-started/installation/)。可先执行 `python -m pip install uv`。在程序目录打开终端，按需选择一条。首次安装需联网下载依赖和权重，请预留数 GB 磁盘空间。

```powershell
python install_optional.py mineru
python install_optional.py dtocr
python install_optional.py paddle
```

- 添加 `--plan` 查看步骤，添加 `--check` 检查本地组件。这两种模式均不下载模型。
- 组件默认安装到程序目录 `data/engines/`。可用 `SHANHAI_MINERU_HOME` 指定专用、可信的环境目录。安装和运行须使用同一路径。不要将其设置为文献根目录。
- DT-OCR 和 PaddleOCR-VL 共用 MinerU 的 PP-DocLayoutV4 版面检测与独立的视觉推理环境，各自权重单独安装。脚本固定权重修订，只下载指定数据文件，本机推理禁用远程模型代码。分块结果可能与官方完整服务不同。重新打开识别窗口即可检查安装状态。
- 停止任务并退出程序后，可单独移除 `dtocr` 或 `paddle` 权重。二者均停用时才移除 `vision`。三套都停用时才移除 `mineru` 和 `mineru-models`。保留其他数据文件。

也可在「运行方式与本机服务」选择已有的本机 HTTP 服务。应用只向指定的回环端口发送单页图像。请自行确认服务端也在本机处理，未转发给外部平台。

| 引擎 | 可选本机服务 | 适用场景 |
| --- | --- | --- |
| [MinerU](https://github.com/opendatalab/MinerU) | `127.0.0.1:8003/v1/file_parse` | 多栏排版、表格和公式 |
| [DT-OCR](https://huggingface.co/inclusionAI/DT-OCR-1.0) | `127.0.0.1:8080/parse` | 学术文本与数学公式 |
| [PaddleOCR-VL](https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.8) | `127.0.0.1:8081/layout-parsing` | 多语言、复杂表格 |

## 合并和恢复

「文献工具 → 文献查重与合并」按 DOI、arXiv 编号和题名提示候选。先点击题名预览，核对作者与出版信息。选择主版本后再操作。列表可独立滚动，标题和关闭按钮固定在窗口顶部。

- 「合并 · 保留全部 PDF」保留每个文件，主列表显示一条文献。
- 「合并 · 删除另一份 PDF」会列出两份正文的路径，确认后才将非主版本正文从原目录移到 `.shanhai/pdf-recycle/`。取消不会改变文件或分组。补充材料、各版本笔记和题录都保留。已移走的 PDF 暂停全文命中，回收站仍占磁盘空间。
- 在「文件」或查重窗口点击「恢复 PDF」可保持合并状态并恢复文件。「拆分并恢复 PDF」会一并取消合并。同名文件不会被覆盖。不要直接清空或移动回收站。
- 文件操作仅限独立版。定制版可能使用程序目录下的 `data` 保存私有数据。迁移前请关闭程序并备份整个文献库和配置，勿将论文、索引、个人记录或密钥放入公开仓库。

## English

Run `python -m pip install -r requirements-search.txt` and then `python shanhai.py update`. The portable app uses PDFium with selective local RapidOCR for scans and garbled text. It skips unchanged indexed files. Open **Filters** to include supplementary files, require terms on the same page or search saved recognition results. Check the source page before citing numbers or formulas.

Optional offline engines for Windows x64 require Python 3.13, uv and several GB of disk space. From the program folder, run `python install_optional.py mineru`, `python install_optional.py dtocr` or `python install_optional.py paddle`. Append `--plan` to preview or `--check` to inspect installed files. Reopen Tools → Recognize PDF pages and run the synthetic sample. For other platforms, use a compatible local service listed above. Confirm that it does not forward page images to third parties.

The duplicate manager keeps the main version, supplements and notes. Keeping all PDFs is the default. In the standalone app, confirm the two filenames to move a secondary PDF to `.shanhai/pdf-recycle/`. It still occupies disk space and can be restored from Files or the duplicate manager. Back up the whole library, including its hidden data folder.
