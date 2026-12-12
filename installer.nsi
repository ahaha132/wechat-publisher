; WeChatPublisher 安装包（onedir 版，用户目录安装，不需要管理员权限）
; 编译：makensis /DVERSION=0.4.6 installer.nsi
; 先把 PyInstaller --onedir 的 dist\WeChatPublisher 内容组装到 stage\WeChatPublisher\
; （含 accounts.json、一键配置.bat、README.md），再编译本脚本。
; 配置/密钥/历史在 %APPDATA%\WeChatPublisher，安装/卸载都不动它。
Unicode True
SetCompressor /SOLID lzma
Name "WeChatPublisher"
!ifndef VERSION
  !define VERSION "0.4.6"
!endif
OutFile "WeChatPublisher-v${VERSION}-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\WeChatPublisher"
InstallDirRegKey HKCU "Software\WeChatPublisher" "InstallDir"
RequestExecutionLevel user
Icon "app_icon.ico"
UninstallIcon "app_icon.ico"
Page directory
Page instfiles
UninstPage uninstConfirm
UninstPage instfiles

Section "Install"
  SetShellVarContext current
  SetOutPath "$INSTDIR"
  ; 先保护已有账号/配置：已存在就不覆盖（新装才写入模板）
  SetOverwrite off
  !if /FileExists "stage\WeChatPublisher\accounts.json"
    File "stage\WeChatPublisher\accounts.json"
  !endif
  !if /FileExists "stage\WeChatPublisher\config.json"
    File "stage\WeChatPublisher\config.json"
  !endif
  ; 清掉旧版 _internal，避免残留旧 DLL 和新版 exe 混用
  RMDir /r "$INSTDIR\_internal"
  ; 其余文件（exe + _internal + 一键配置.bat + README.md）正常覆盖；
  ; /x 排除上面已保护的两个文件，防止这一遍又把它们覆盖掉
  SetOverwrite on
  File /r /x accounts.json /x config.json "stage\WeChatPublisher\*.*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$DESKTOP\WeChatPublisher.lnk" "$INSTDIR\WeChatPublisher.exe"
  CreateDirectory "$SMPROGRAMS\WeChatPublisher"
  CreateShortcut "$SMPROGRAMS\WeChatPublisher\WeChatPublisher.lnk" "$INSTDIR\WeChatPublisher.exe"
  CreateShortcut "$SMPROGRAMS\WeChatPublisher\Uninstall.lnk" "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\WeChatPublisher" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\WeChatPublisher" "DisplayName" "WeChatPublisher"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\WeChatPublisher" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\WeChatPublisher" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\WeChatPublisher" "DisplayIcon" "$INSTDIR\WeChatPublisher.exe"
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\WeChatPublisher" "NoModify" 1
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\WeChatPublisher" "NoRepair" 1
SectionEnd

Section "Uninstall"
  SetShellVarContext current
  ; 只删安装目录里的程序文件；%APPDATA%\WeChatPublisher 的
  ; 配置/密钥/历史保留，重装后还在
  RMDir /r "$INSTDIR\_internal"
  Delete "$INSTDIR\*.*"
  RMDir "$INSTDIR"
  Delete "$DESKTOP\WeChatPublisher.lnk"
  RMDir /r "$SMPROGRAMS\WeChatPublisher"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\WeChatPublisher"
  DeleteRegKey HKCU "Software\WeChatPublisher"
SectionEnd
