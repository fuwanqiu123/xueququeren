import os
from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent
os.chdir(BASE_DIR)
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit
class Handler(SimpleHTTPRequestHandler):
 def translate_path(self, path):
  url_path = unquote(urlsplit(path).path)
  if url_path == '/config.js': return str(BASE_DIR.parent / 'config.js')
  if url_path.startswith('/project-data/'):
   parts = url_path[len('/project-data/'):].split('/')
   allowed = {'小学点', '中学点', '高中及中职点', '大学点', '小学学区', '中学学区'}
   root = (BASE_DIR.parent / 'data').resolve()
   if parts[0] in allowed and all(part not in ('', '.', '..') for part in parts):
    target = root.joinpath(*parts).resolve()
    if target.is_relative_to(root): return str(target)
   return str(BASE_DIR / '__missing_data__')
  return super().translate_path(path)
ThreadingHTTPServer(('127.0.0.1',5173),Handler).serve_forever()
