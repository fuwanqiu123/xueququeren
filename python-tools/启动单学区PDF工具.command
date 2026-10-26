#!/bin/bash
cd "$(dirname "$0")/.." || exit 1
PYTHON="${PDF_PYTHON:-python3}"
if [ -x ".venv-pdf/bin/python" ]; then PYTHON=".venv-pdf/bin/python"; fi
if ! "$PYTHON" -c 'import flask, geopandas, matplotlib, PIL, requests, numpy' 2>/dev/null; then
  echo "首次使用请安装 Python 3.10 或以上版本，并在项目目录执行："
  echo "python3 -m venv .venv-pdf"
  echo ".venv-pdf/bin/python -m pip install -r python-tools/requirements-pdf.txt"
  read -r -p "按回车键退出…"
  exit 1
fi
"$PYTHON" python-tools/pdf_web.py
read -r -p "服务已停止，按回车键关闭…"
