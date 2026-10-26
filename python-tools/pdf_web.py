#!/usr/bin/env python3
"""单学区 PDF 本地操作界面。与项目中地址匹配服务相互独立。"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import uuid
import webbrowser

from flask import Flask, jsonify, request, send_file
from werkzeug.exceptions import HTTPException

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
app = Flask(__name__, static_folder=None)
app.config['MAX_CONTENT_LENGTH'] = 20 * 1024 * 1024
app.config['JOB_ROOT'] = ROOT / 'output' / 'pdf-web'
jobs = {}
lock = threading.Lock()


@app.errorhandler(HTTPException)
def http_error(error):
    message = '文件超过 20 MB，请缩小文件后重试。' if error.code == 413 else error.description
    return jsonify(error=message), error.code


@app.before_request
def local_requests_only():
    # 本地交付工具：阻止第三方网页跨站提交任务。
    if request.host.split(':')[0] not in {'127.0.0.1', 'localhost'}:
        return jsonify(error='请通过本机地址打开工具。'), 403
    if request.method == 'POST':
        origin = request.headers.get('Origin')
        if origin and origin != request.host_url.rstrip('/'):
            return jsonify(error='请在工具页面中提交任务。'), 403


@app.get('/')
def home():
    return send_file(HERE / 'pdf_web.html')


def parse_options(form):
    keys = [k for k in re.split(r'[\s,，;；]+', form.get('keys', '').strip()) if k]
    if not keys or len(keys) > 10 or any(not re.fullmatch(r'[a-zA-Z0-9_-]{8,128}', k) for k in keys):
        raise ValueError('请填写有效的天地图服务端 Key；多个 Key 用换行或逗号分隔，最多 10 个。')
    try:
        buffer_meters = int(form.get('buffer', '1200'))
        dpi = int(form.get('dpi', '300'))
    except ValueError:
        raise ValueError('外扩距离和清晰度必须为整数。')
    if not 50 <= buffer_meters <= 10000 or dpi not in {150, 300, 600}:
        raise ValueError('外扩距离应为 50–10000 米，清晰度请选择 150、300 或 600 DPI。')
    base = form.get('base_map', 'vec')
    if base not in {'vec', 'img'}:
        raise ValueError('底图类型不正确。')
    return dict(tianditu_keys=keys, buffer_meters=buffer_meters, dpi=dpi,
                base_map_type=base, show_annotation=form.get('annotation', 'true') == 'true',
                font='Microsoft YaHei' if sys.platform == 'win32' else 'Arial Unicode MS',
                tile_cache_dir=str(ROOT / 'tdt_cache_c'))


def run_job(job_id, folder, options):
    config_path = folder / 'config.json'
    try:
        # 临时配置仅当前进程使用，完成后删除，Key 不进入日志或状态接口。
        config_path.touch(mode=0o600)
        config_path.write_text(json.dumps(options), encoding='utf-8')
        env = dict(os.environ, PYTHONUNBUFFERED='1', PYTHONIOENCODING='utf-8', MPLBACKEND='Agg')
        command = [sys.executable, str(HERE / '单学区文件转PDF.py'),
                   str(folder / 'input.geojson'), str(folder / 'result.pdf'), '--config', str(config_path)]
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              encoding='utf-8', errors='replace', env=env, cwd=ROOT) as process:
            for line in process.stdout:
                line = line.strip()
                if not line:
                    continue
                for key in options['tianditu_keys']:
                    line = line.replace(key, '***')
                with lock:
                    job = jobs[job_id]
                    progress = re.search(r'\[PROGRESS\] (\d+)/(\d+)', line)
                    if progress:
                        done, total = map(int, progress.groups())
                        job['progress'] = min(95, 5 + int(done / total * 90))
                        job['message'] = f'正在准备底图：{done} / {total}' if done < total else '底图已就绪，正在绘制 PDF…'
                    elif '[ERROR]' in line:
                        job['error'] = line.split('[ERROR]', 1)[1].strip()
                    if progress or not any(word in line for word in ('findfont:', 'Glyph ', 'UserWarning:')):
                        job['logs'] = (job['logs'] + [line])[-80:]
            code = process.wait()
        if code != 0 or not (folder / 'result.pdf').is_file():
            raise RuntimeError(jobs[job_id].get('error') or '生成失败，请查看运行详情并检查文件、网络和 Python 依赖。')
        with lock:
            jobs[job_id].update(status='completed', progress=100, message='PDF 已生成，可以下载。')
    except Exception as error:
        with lock:
            jobs[job_id].update(status='failed', error=str(error), message='生成失败')
    finally:
        config_path.unlink(missing_ok=True)


@app.post('/api/jobs')
def create_job():
    upload = request.files.get('file')
    if not upload or not upload.filename or Path(upload.filename).suffix.lower() not in {'.geojson', '.json'}:
        return jsonify(error='请选择 .geojson 或 .json 格式的学区文件。'), 400
    try:
        options = parse_options(request.form)
        raw = upload.read()
        data = json.loads(raw)
        if not isinstance(data, dict) or data.get('type') not in {'FeatureCollection', 'Feature', 'Polygon', 'MultiPolygon'}:
            raise ValueError('请上传标准 GeoJSON 学区文件。')
        features = data.get('features', []) if data['type'] == 'FeatureCollection' else [data]
        if not isinstance(features, list) or not features:
            raise ValueError('文件不包含学区数据。')
        if not any(isinstance(f, dict) and isinstance(f.get('geometry', f), dict)
                   and f.get('geometry', f).get('type') in {'Polygon', 'MultiPolygon'} for f in features):
            raise ValueError('文件中没有 Polygon / MultiPolygon 学区边界。')
    except (ValueError, UnicodeError) as error:
        return jsonify(error=str(error) if not isinstance(error, json.JSONDecodeError) else '文件不是有效的 JSON，请检查内容。'), 400
    with lock:
        if any(job['status'] == 'running' for job in jobs.values()):
            return jsonify(error='已有任务正在生成，请等待完成后再试。'), 409
        job_id = uuid.uuid4().hex
        folder = Path(app.config['JOB_ROOT']) / job_id
        folder.mkdir(parents=True)
        (folder / 'input.geojson').write_bytes(raw)
        filename = re.split(r'[/\\]', upload.filename)[-1]
        stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', Path(filename).stem).strip('. ')[:100] or '学区确认图'
        options['school_name'] = stem
        jobs[job_id] = dict(status='running', progress=2, message='正在读取学区文件…',
                            filename=stem + '.pdf', error=None, logs=[])
    threading.Thread(target=run_job, args=(job_id, folder, options), daemon=True).start()
    return jsonify(job_id=job_id), 202


@app.get('/api/jobs/<job_id>')
def job_status(job_id):
    with lock:
        if job_id not in jobs:
            return jsonify(error='任务不存在，可能服务已重启，请重新生成。'), 404
        result = dict(jobs[job_id])
    if result['status'] == 'completed':
        result['download_url'] = f'/api/jobs/{job_id}/download'
    return jsonify(result)


@app.get('/api/jobs/<job_id>/download')
def download(job_id):
    with lock:
        job = jobs.get(job_id)
        if not job or job['status'] != 'completed':
            return jsonify(error='PDF 尚未生成或任务不存在。'), 404
        filename = job['filename']
    return send_file(Path(app.config['JOB_ROOT']) / job_id / 'result.pdf',
                     as_attachment=True, download_name=filename, mimetype='application/pdf')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='单学区 PDF 本地工具')
    parser.add_argument('--port', type=int, default=5051)
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args()
    url = f'http://127.0.0.1:{args.port}'
    print(f'学区 PDF 工具：{url}\n关闭此窗口可停止服务。')
    if not args.no_browser:
        threading.Timer(1, webbrowser.open, args=(url,)).start()
    app.run(host='127.0.0.1', port=args.port, debug=False, threaded=True, use_reloader=False)
