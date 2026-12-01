#!/usr/bin/env python3
"""Build one deployable directory containing all three applications."""
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
MAP = ROOT / '湘潭一张图'
OUT = ROOT / 'output' / '学区工具统一部署'


def main():
    subprocess.run(['npm', 'run', 'build', '--', '--base=./'], cwd=MAP, check=True, shell=sys.platform == 'win32')
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    for name in ['index.html', 'app.js', 'config.js', 'pdf_generator.html', 'pdf_web_server.py', 'requirements.txt']:
        shutil.copy2(ROOT / name, OUT / name)
    for name in ['data', 'vendor']:
        shutil.copytree(ROOT / name, OUT / name)
    (OUT / 'python-tools').mkdir()
    for name in ['单学区文件转PDF.py', 'requirements-pdf.txt']:
        shutil.copy2(ROOT / 'python-tools' / name, OUT / 'python-tools' / name)
    target = OUT / '湘潭一张图'
    shutil.copytree(MAP / 'dist', target)
    # The deployed pages read the same editable configuration and school data.
    html = (target / 'index.html').read_text(encoding='utf-8')
    html = html.replace('src="./config.js"', 'src="../config.js"')
    (target / 'index.html').write_text(html, encoding='utf-8')
    (target / 'config.js').unlink()
    shutil.rmtree(target / 'project-data')
    # Keep the existing application path without duplicating school data: provide
    # a relative URL to the common data directory in the generated JS bundle.
    replaced = 0
    for js in (target / 'assets').glob('*.js'):
        content = js.read_text(encoding='utf-8')
        replaced += content.count('project-data/')
        content = content.replace('project-data/', '../data/')
        js.write_text(content, encoding='utf-8')
    if replaced != 1:
        raise RuntimeError('未能定位一张图的数据路径，请检查构建产物')
    shutil.copy2(ROOT / '部署说明.md', OUT / '部署说明.md')
    print(f'统一部署目录：{OUT}')


if __name__ == '__main__':
    main()
