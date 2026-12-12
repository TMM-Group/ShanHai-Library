# 山海文献库 · DeepSeek Harness 桌面插件

**v0.1.0**　从 DSH 左侧「插件」下方打开「山海文献库」，文献列表与详情会显示在主面板。可以继续使用原来的山海独立版。

## 在线安装（推荐）

在 DSH 桌面版打开「插件 → 添加插件」，粘贴下面一行，点「安装 → 立即启用」。DSH 自动获取插件，无需手动下载。点击左侧「山海文献库」。若入口未出现，重启桌面版。如果之前取消过固定，请在「更多」中重新固定。

```text
https://github.com/TMM-Group/ShanHai-Library/archive/refs/heads/dsh-plugin.tar.gz
```

使用命令行时，先启动一次桌面版、完全退出，再使用桌面版提供的 dsh 命令。普通 npm 版 dsh 无法管理 desktop 配置。

```powershell
dsh plugin --profile desktop add "github:TMM-Group/ShanHai-Library#dsh-plugin"
```

命令中的 `#dsh-plugin` 指定插件分支。也可在「添加插件」中粘贴 `github:TMM-Group/ShanHai-Library#dsh-plugin`。DSH 0.2.2-rc.5 对 Git 地址默认做 5 秒连接检查。遇到「连接 GitHub 超时」或电脑未安装 Git，请用本页开头的在线安装地址。两种方式都需要网络可以访问 GitHub。

Windows 常见安装路径下也可以直接调用内置命令。

```powershell
& "$env:LOCALAPPDATA\Programs\DeepSeek Harness\resources\runtime\cli\bin\dsh.cmd" plugin --profile desktop add "github:TMM-Group/ShanHai-Library#dsh-plugin"
```

独立 Web 版用户可执行 `dsh plugin --profile web add "github:TMM-Group/ShanHai-Library#dsh-plugin"`。文献目录必须在运行 DSH 宿主的机器上。

## 在「发现」中搜索

在「插件 → 已安装」的实验性插件中启用「自定义插件索引」。打开「发现 → 添加索引源」，填入下面的地址，选择山海索引后搜索「山海文献库」或 `shanhai`，核对仓库和版本再安装。此索引由本项目维护，独立于社区 dsh-market 的收录流程。

```text
https://raw.githubusercontent.com/TMM-Group/ShanHai-Library/dsh-plugin/index.json
```

## Windows 本地安装（可选）

1. 安装 DeepSeek Harness 桌面版，至少启动一次，然后完全退出，包括系统托盘中的进程。
2. 解压整个安装包，双击 **install-windows.cmd**。按提示继续。脚本复制插件文件到当前用户的 %LOCALAPPDATA%\ShanHai-Library\dsh-shanhai-library-0.1.0，使用桌面版内置的 dsh.cmd 安装并启用插件。无需管理员权限。
3. 重开桌面版，在「插件」和「自动化任务」之间找到 **山海文献库**。第一次选择文献目录，再点「连接并打开」。

### 手动安装与其他系统

自定义安装路径、没有 Windows 命令行入口或使用其他系统时，可先把解压后的 **plugin** 文件夹放到固定位置。打开 DSH 的「插件」页面，添加插件时输入这个文件夹的绝对路径，例如 D:\Tools\ShanHai\plugin。确认安装和启用，重启桌面版。目录里应直接包含 package.json 和 cordis.patch.yml。如果安装的是完整源码，选含这两个文件的项目根目录即可。手动安装会引用这个目录，请保留它。

如果入口隐藏，先在「插件」中检查是否已启用，再到左侧「更多」中重新固定。普通 npm 版 dsh 无法管理 desktop 配置。自定义路径也可以从 PowerShell 调用已安装的桌面版命令。以下示例假设当前目录就是解压目录，请按实际情况修改程序路径。

~~~powershell
$cli = "$env:LOCALAPPDATA\Programs\DeepSeek Harness\resources\runtime\cli\bin\dsh.cmd"
& $cli plugin --profile desktop add (Resolve-Path .\plugin).Path
~~~

插件优先使用 DSH 随附的 Python，其次尝试系统的 Python 3.10 或更新版本。无需 pip、独立模型密钥或单独的网页服务。智能体功能需要 DSH 中可用的模型和工作区。插件本身不负责安装 Python 或修改环境变量。

## 第一次打开

- **现有公开版**　选包含 .shanhai 和各分类文件夹的文献根目录。索引更新会写入 .shanhai 和 index.html。文献、归档题录、分类目录和支持材料与独立版共用。避免两端同时批量整理。若另一端改过文件，请先更新索引。
- **旧版库**　只有「_文献整理」的旧版数据或已有其他程序的 index.html 时，插件会停止写入。此版本没有旧版私有索引的转换器。不要直接删除旧索引，先用新目录和 PDF 副本试用。
- **新建库**　选择一个已存在的空目录。系统会创建 Inbox、11 个分类和索引。把示例正文「2026-PRB-示例题名.pdf」与附件「2026-PRB-示例题名-SI.pdf」放进同一个分类，然后点「更新索引」。未分类的文件放入 Inbox，在「待核对」中查看。根目录的零散 PDF 也会列入待归档清单。
- **阅读器**　默认随系统打开。Windows 用户可在「设置」中点「选择福昕等阅读器」，指定本机可信的 FoxitPDFEditor.exe 等程序。设置保存在 DSH 用户目录的 shanhai-library.json。macOS/Linux 优先使用系统默认阅读器。
- **批量操作**　勾选论文后点「移动到…」，正文与 SI 会一并移动。请先在副本上熟悉操作。导出 RIS、ENW、BibTeX、CSV、Markdown 和 ZIP 时，文件保存在文献根目录下的「_导出」。同名文件会加随机后缀。
- **笔记与自定义标签**　插件把阅读状态、笔记、收藏和手工标签存入 .shanhai/dsh-preferences.json。独立版的浏览器记录与插件各自保存。通过「导出 → 阅读记录与标签备份」导出 JSON 后在另一端导入。

## AI 助手

1. 先在 DSH 中选择可信工作区，配置可用模型。回到文献库，可先勾选一篇或多篇论文。
2. 打开「AI 助手」，按需开启 15 分钟访问。**同一 DSH 宿主下的会话**在这段时间可通过 shanhai_library 工具检索题录、获取文件路径、列出待归档 PDF 并提交草案。工具不返回私人笔记。模型服务可能收到查询结果及经其他 DSH 工具读取的内容。涉及保密资料时请勿开启。可随时关闭，关闭不会撤回已发出的信息。
3. 选择「整理 Inbox」「检索文献」「分析」或「补齐题录」。插件只准备对话草稿，由你检查后发送。全文读取依赖 DSH 文件工具、工作区权限和 PDF 可读性，扫描件可能需要 OCR。生成的标题、摘要和页码需人工核对。
4. 有修改时让智能体用 propose 提交草案，然后回到「山海文献库 → AI 助手 → 读取草案 → 预览变更」。检查每个源文件、目标、DOI 和题录，点「确认应用以上变更」后才会处理。草案仅保存在当前宿主内存中，新草案会替代旧草案。重复副本留在原处，冲突会停止。建议小批量处理。
5. 也可粘贴符合原版 files / papers 格式的 JSON。新正文的 id 是其 SHA-256 前 20 位，附件不另建题录。原有论文可只填 papers。

## 升级与卸载

通过 GitHub 安装的版本可在有更新时卸载并使用以上地址重装。本地安装不会从 npm 自动拉取更新。新版本可从「插件」中卸载旧版、退出桌面版后再安装。移除插件不会删除文献目录和阅读笔记。确认已卸载后，可自行清理安装目录及 DSH 用户目录中的 shanhai-library.json。请保留文献库的 .shanhai 文件夹。

## 验证范围

基于 TMM-Group/ShanHai-Library 公开版 ef39508。用 DSH 0.2.2-rc.5、0.3.0-rc.1 的 Web 宿主和 Chromium 检查过入口及主面板，使用隔离配置测试桌面插件的添加与移除。未在 Windows Electron、福昕或真实在线模型会话中实测。新版本的 DSH 可能调整插件接口。

开发者可执行以下检查，无需连接云端模型。

~~~text
node --test tests/dsh.test.mjs
python -m unittest discover -s tests
~~~

[山海独立版](https://github.com/TMM-Group/ShanHai-Library) · [DSH 官方桌面文档](https://github.com/deepseek-ai/deepseek-harness/blob/master/apps/desktop/README.zh.md#bundled-command-runtime)
