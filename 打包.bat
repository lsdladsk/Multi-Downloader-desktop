@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ============================================================
echo   MultiDownloader 一键打包
echo   用法：双击 = 全量打包（后端+外壳）
echo         打包.bat shell = 只重打外壳（仅改了界面/JS 时用）
echo ============================================================

set "PY=D:\miniconda3\envs\multi_platform_video_downloader\python.exe"
set "UPX=D:\UPX打包瘦身工具\upx-5.1.0-win64\upx.exe"
set "ELECTRON_BUILDER_BINARIES_MIRROR=https://npmmirror.com/mirrors/electron-builder-binaries/"

if not exist "%PY%" (
  echo [错误] 找不到 conda Python：%PY%
  pause
  exit /b 1
)
if not exist "node_modules\.bin\electron-builder.cmd" (
  echo [错误] 找不到 node_modules，请确认本目录依赖完整
  pause
  exit /b 1
)

rem 版本号直接读 package.json，改版本只改那一处
for /f "delims=" %%v in ('node -p "require('./package.json').version"') do set "VERSION=%%v"
echo 当前版本：%VERSION%
echo.

if /i "%~1"=="shell" goto SHELL_ONLY

echo [1/2] 编译 Python 后端（Nuitka standalone，约 15 分钟）...
"%PY%" -m nuitka ^
  --assume-yes-for-downloads ^
  --mingw64 ^
  --disable-cache=ccache ^
  --standalone ^
  --windows-console-mode=disable ^
  --include-package=backend ^
  --include-raw-dir=TogetherPackage=. ^
  --enable-plugin=upx ^
  --upx-binary="%UPX%" ^
  --file-version=%VERSION% ^
  --product-version=%VERSION% ^
  --product-name="MultiDownloader" ^
  --file-description="MultiDownloader" ^
  --output-filename=MultiDownloaderBackend.exe ^
  --output-dir=dist ^
  backend/server_stdio.py
if errorlevel 1 goto FAIL

:SHELL_ONLY
echo.
echo [2/2] 打包 Electron 安装包（NSIS x64，约 3 分钟）...
call ".\node_modules\.bin\electron-builder.cmd" --win --x64 --publish never
if errorlevel 1 goto FAIL

echo.
echo ============================================================
echo  打包完成：release\MultiDownloader-%VERSION%-win-x64.exe
echo ============================================================
pause
exit /b 0

:FAIL
echo.
echo [失败] 打包中断，请查看上方报错信息。
pause
exit /b 1
