@echo off
chcp 936 >nul
cd /d %~dp0
rem 给 Windows 任务计划程序用：每天到点跑一次
python main.py --once >> daily.log 2>&1
