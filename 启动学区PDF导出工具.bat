@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在启动学区确认图 PDF 导出工具...
python pdf_web_server.py
pause
