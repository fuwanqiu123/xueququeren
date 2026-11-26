#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""单学区 PDF 导出网页工具。

启动后访问 http://127.0.0.1:5001 ，选择 GeoJSON 即可生成确认图 PDF。
该服务只绑定本机，不会上传用户文件到外网；底图瓦片由导出脚本从天地图获取。
"""

import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from flask import Flask, jsonify, request, send_file, send_from_directory
from werkzeug.utils import secure_filename


ROOT_DIR = Path(__file__).resolve().parent
SCRIPT_PATH = ROOT_DIR / 'python-tools' / '单学区文件转PDF.py'
PAGE_NAME = 'pdf_generator.html'
MAX_UPLOAD_SIZE = 20 * 1024 * 1024
ALLOWED_EXTENSIONS = {'.geojson', '.json'}

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = MAX_UPLOAD_SIZE


def is_valid_number(value, lower, upper, integer=True):
    try:
        number = int(value) if integer else float(value)
    except (ValueError, TypeError):
        return None
    return number if lower <= number <= upper else None


@app.get('/')
def home():
    return send_from_directory(ROOT_DIR, PAGE_NAME)


@app.get('/api/health')
def health():
    return jsonify({'status': 'ok', 'script_found': SCRIPT_PATH.is_file()})


@app.post('/api/generate-pdf')
def generate_pdf():
    uploaded_file = request.files.get('geojson')
    if not uploaded_file or not uploaded_file.filename:
        return jsonify({'error': '请先选择一个 GeoJSON 文件。'}), 400

    suffix = Path(uploaded_file.filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        return jsonify({'error': '仅支持 .geojson 或 .json 文件。'}), 400
    if not SCRIPT_PATH.is_file():
        return jsonify({'error': '未找到 PDF 导出脚本，请检查项目文件。'}), 500

    buffer_meters = is_valid_number(request.form.get('buffer_meters', 1200), 0, 10000)
    dpi = is_valid_number(request.form.get('dpi', 300), 150, 600)
    if buffer_meters is None or dpi not in {150, 300, 450, 600}:
        return jsonify({'error': '出图参数不合法。'}), 400

    base_map = request.form.get('base_map', 'vec')
    if base_map not in {'vec', 'img'}:
        return jsonify({'error': '底图类型不合法。'}), 400

    custom_keys = [key.strip() for key in request.form.get('tianditu_keys', '').replace('\r', '\n').split('\n') if key.strip()]
    annotation = request.form.get('annotation') == 'true'
    safe_stem = secure_filename(Path(uploaded_file.filename).stem) or 'school_district'
    display_name = request.form.get('output_name', '').strip() or Path(uploaded_file.filename).stem
    display_name = ''.join(char for char in display_name if char not in '\\/:*?\"<>|').strip() or safe_stem

    job_dir = Path(tempfile.mkdtemp(prefix='district_pdf_'))
    input_path = job_dir / f'{safe_stem}{suffix}'
    output_path = job_dir / f'{safe_stem}.pdf'
    cache_dir = job_dir / 'tile_cache'
    uploaded_file.save(input_path)

    command = [
        sys.executable, str(SCRIPT_PATH), str(input_path), str(output_path),
        '--buffer', str(buffer_meters), '--dpi', str(dpi),
        '--base-map', base_map, '--cache-dir', str(cache_dir),
    ]
    if not annotation:
        command.append('--no-annotation')
    for key in custom_keys:
        command.extend(['--key', key])

    try:
        result = subprocess.run(
            command,
            cwd=ROOT_DIR,
            capture_output=True,
            text=True,
            timeout=300,
            encoding='utf-8',
            errors='replace',
        )
        if result.returncode != 0 or not output_path.is_file():
            message = (result.stdout + '\n' + result.stderr).strip()
            # 不把可能包含 Key 的完整命令或请求参数返回到浏览器。
            return jsonify({'error': 'PDF 生成失败。请确认 GeoJSON 为有效面数据，并检查天地图 Key 和网络连接。', 'detail': message[-1500:]}), 500

        response = send_file(
            output_path,
            as_attachment=True,
            download_name=f'{display_name}_学区确认图.pdf',
            mimetype='application/pdf',
        )
        response.call_on_close(lambda: shutil.rmtree(job_dir, ignore_errors=True))
        return response
    except subprocess.TimeoutExpired:
        shutil.rmtree(job_dir, ignore_errors=True)
        return jsonify({'error': '生成超时，请缩小学区范围、降低 DPI，或稍后重试。'}), 504
    except Exception:
        shutil.rmtree(job_dir, ignore_errors=True)
        return jsonify({'error': '服务处理文件时出现异常。'}), 500


@app.errorhandler(413)
def file_too_large(_error):
    return jsonify({'error': '文件过大，单个 GeoJSON 请控制在 20 MB 以内。'}), 413


if __name__ == '__main__':
    print('学区 PDF 导出工具已启动：http://127.0.0.1:5001')
    app.run(host='127.0.0.1', port=5001, debug=False)
