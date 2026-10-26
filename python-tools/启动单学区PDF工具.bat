@echo off
chcp 65001 >nul
cd /d "%~dp0.."
set "PDF_PYTHON=python"
if exist ".venv-pdf\Scripts\python.exe" set "PDF_PYTHON=.venv-pdf\Scripts\python.exe"
"%PDF_PYTHON%" -c "import flask, geopandas, matplotlib, PIL, requests, numpy" >nul 2>&1
if errorlevel 1 (
  echo 首次使用请先安装 Python 3.10 或以上版本，并在项目目录执行：
  echo python -m venv .venv-pdf
  echo .venv-pdf\Scripts\python -m pip install -r python-tools\requirements-pdf.txt
  pause
  exit /b 1
)
"%PDF_PYTHON%" python-tools\pdf_web.py
pause
