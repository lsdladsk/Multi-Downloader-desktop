# 本项目不使用自动更新：安装结束时删除 electron-builder 自动复制的更新基准安装包副本
# ($LOCALAPPDATA\multi-downloader-desktop-updater\installer.exe, 约 147MB)
!macro customInstall
  ${if} $installMode == "all"
    SetShellVarContext current
  ${endIf}
  Delete "$LOCALAPPDATA\${APP_INSTALLER_STORE_FILE}"
  RMDir "$LOCALAPPDATA\multi-downloader-desktop-updater"
  ${if} $installMode == "all"
    SetShellVarContext all
  ${endIf}
!macroend
