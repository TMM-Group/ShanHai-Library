@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
title ShanHai Library - DeepSeek Harness
set "SRC=%~dp0plugin"
if not exist "%SRC%\package.json" set "SRC=%~dp0."
if not exist "%SRC%\dsh\host.js" goto missing
if not defined LOCALAPPDATA goto missing
set "DST=%LOCALAPPDATA%\ShanHai-Library\dsh-shanhai-library-2.1.0"
set "DSHCLI="
for %%D in ("%LOCALAPPDATA%\Programs\DeepSeek Harness" "%LOCALAPPDATA%\Programs\DeepSeekHarness" "%LOCALAPPDATA%\Programs\deepseek-harness" "%ProgramFiles%\DeepSeek Harness" "%LOCALAPPDATA%\DeepSeek Harness" "%ProgramFiles%\DeepSeekHarness") do (
  if not defined DSHCLI if exist "%%~D\resources\runtime\cli\bin\dsh.cmd" set "DSHCLI=%%~D\resources\runtime\cli\bin\dsh.cmd"
)
if not defined DSHCLI goto manual
echo 请先打开过一次 DeepSeek Harness 桌面版，并在安装前完全退出桌面版。
echo 将安装山海文献库到 "%DST%"
echo 本安装程序不会扫描、移动或删除你的 PDF。
pause
if not exist "%DST%" mkdir "%DST%"
if not exist "%DST%" goto failed
for %%D in (assets dsh src templates locale docs) do (
  if not exist "%DST%\%%D" mkdir "%DST%\%%D"
  if not exist "%DST%\%%D" goto failed
)
for %%F in (package.json cordis.patch.yml LICENSE assets\shanhai-logo.svg dsh\host.js dsh\client.js dsh\frame.js dsh\worker.py src\__init__.py src\library.py src\grouping.py src\intake.py src\library.css src\library.js src\search.js src\local_search.py src\search_paths.py src\topic_vectors.py src\fulltext_index.py src\search_service.py src\search_ai.py src\mcp_server.py shanhai.py requirements-search.txt docs\Search-MCP.md templates\library.html locale\zh.json locale\en.json docs\DSH.md src\workspace.py src\subfolders.py src\query_language.py src\research_store.py src\comparison.py src\comparison.js src\comparison.css src\studio.js src\studio.css docs\Studio.md src\parsing.css src\parsing.js src\page_engines.py src\page_index.py src\pdf_recycle.py src\mineru_worker.py install_optional.py docs\search-preview.md) do (
  if not exist "%SRC%\%%F" goto missing
)
for %%F in (package.json cordis.patch.yml LICENSE assets\shanhai-logo.svg dsh\host.js dsh\client.js dsh\frame.js dsh\worker.py src\__init__.py src\library.py src\grouping.py src\intake.py src\library.css src\library.js src\search.js src\local_search.py src\search_paths.py src\topic_vectors.py src\fulltext_index.py src\search_service.py src\search_ai.py src\mcp_server.py shanhai.py requirements-search.txt docs\Search-MCP.md templates\library.html locale\zh.json locale\en.json docs\DSH.md src\workspace.py src\subfolders.py src\query_language.py src\research_store.py src\comparison.py src\comparison.js src\comparison.css src\studio.js src\studio.css docs\Studio.md src\parsing.css src\parsing.js src\page_engines.py src\page_index.py src\pdf_recycle.py src\mineru_worker.py install_optional.py docs\search-preview.md) do (
  copy /b /y "%SRC%\%%F" "%DST%\%%F" >nul
  if errorlevel 1 goto failed
)
call "%DSHCLI%" plugin --profile desktop add "%DST%"
if errorlevel 1 goto failed
echo.
echo 安装命令已完成。重新打开 DeepSeek Harness，点击左侧的「山海文献库」。
echo 如果该入口曾被隐藏，请在「更多」中重新固定。
pause
exit /b 0
:missing
echo 找不到完整安装文件。请把整个 ZIP 解压到新的目录后再运行。
pause
exit /b 1
:failed
echo 自动安装未完成。请检查上方信息，确认桌面版已初始化且已完全退出。
:manual
echo 可改用手动安装。将解压目录放在固定位置，打开桌面版的「插件」并添加以下本地文件夹。
echo "%SRC%"
echo 确认启用后重启桌面版。用本地路径安装时请保留该文件夹。
pause
exit /b 1
