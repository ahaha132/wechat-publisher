@echo off
chcp 936 >nul
cd /d %~dp0
rem 在 Windows 上自己重新编译 exe 时用（需要先装 Python 3.11+）
python -m pip install --upgrade pyinstaller pillow
python -m PyInstaller --noconfirm --onefile --windowed --name WeChatPublisher --paths engine --hidden-import gui --hidden-import publisher main.py
echo.
echo 编译完成：dist\WeChatPublisher.exe
echo 把 accounts.json 和 exe 放在同一目录再运行。
pause
