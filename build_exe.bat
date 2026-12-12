@echo off
chcp 65001 >nul
cd /d %~dp0
rem 在 Windows 上自己重新编译时用（需要先装 Python 3.11+）
rem onedir 模式：exe 和依赖都在 dist\WeChatPublisher 文件夹里，
rem 不要只拷单个 exe（旧 onefile 覆盖更新会报 Failed to load Python DLL）
python -m pip install --upgrade pyinstaller pillow
python -m PyInstaller --noconfirm --onedir --windowed --name WeChatPublisher --paths engine --hidden-import gui --hidden-import publisher main.py
echo.
echo 编译完成：dist\WeChatPublisher\ 文件夹（WeChatPublisher.exe 在里面）
echo 把 accounts.json、一键配置.bat、README.md 拷进该文件夹，整个文件夹一起用；
echo 或组装到 stage\WeChatPublisher 后用 NSIS 编译 installer.nsi 做安装包。
pause
