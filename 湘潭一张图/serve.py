import os
from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent
os.chdir(BASE_DIR)
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
class Handler(SimpleHTTPRequestHandler):
 def do_GET(self):
  if self.path.split('?')[0] == '/src/main.js':
   key=''
   if os.path.exists('.env.local'):
    for line in open('.env.local',encoding='utf-8-sig'):
     if line.startswith('VITE_TIANDITU_KEY='): key=line.strip().split('=',1)[1]
   import json
   data=('window.LOCAL_TDT_KEY='+json.dumps(key)+';\n'+open(BASE_DIR / 'src' / 'main.js', encoding='utf-8-sig').read()).encode()
   self.send_response(200);self.send_header('Content-Type','application/javascript');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
  else: super().do_GET()
ThreadingHTTPServer(('127.0.0.1',5173),Handler).serve_forever()
