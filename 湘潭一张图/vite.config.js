import { defineConfig } from 'vite';
import { createReadStream, existsSync, statSync, cpSync, mkdirSync } from 'node:fs';
import { dirname, join, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const project = dirname(fileURLToPath(import.meta.url));
const dataDir = resolve(project, '../data');
const folders = ['小学点', '中学点', '高中及中职点', '大学点', '小学学区', '中学学区'];
export default defineConfig({
  build: { target: 'esnext' },
  plugins: [{
    name: 'school-data',
    transformIndexHtml(html, ctx) {
      return ctx.bundle ? html.replace(/<script type="importmap">[\s\S]*?<\/script>/, '') : html;
    },
    configureServer(server) {
      server.middlewares.use('/config.js', (req, res) => { res.setHeader('Content-Type', 'application/javascript; charset=utf-8'); createReadStream(join(project, '../config.js')).pipe(res); });
      server.middlewares.use('/project-data', (req, res, next) => {
        let path;
        try { path = decodeURIComponent((req.url || '').split('?')[0]); } catch { res.statusCode = 400; return res.end(); }
        const parts = path.split('/').filter(Boolean);
        if (!folders.includes(parts[0]) || parts.some(p => p === '.' || p === '..')) { res.statusCode = 404; return res.end(); }
        const file = resolve(dataDir, ...parts);
        if (!file.startsWith(dataDir + sep) || !existsSync(file) || !statSync(file).isFile()) { res.statusCode = 404; return res.end(); }
        res.setHeader('Content-Type', 'application/json; charset=utf-8');
        createReadStream(file).pipe(res);
      });
    },
    closeBundle() {
      const out = join(project, 'dist', 'project-data');
      mkdirSync(out, { recursive: true });
      cpSync(join(project, '../config.js'), join(project, 'dist', 'config.js'));
      cpSync(join(project, 'web.config'), join(project, 'dist', 'web.config'));
      for (const stem of ['school-gate-wide', 'school-gate', 'school-aerial']) {
        for (const ext of ['png', 'jpg', 'jpeg']) {
          const image = join(project, 'assets', `${stem}.${ext}`);
          if (existsSync(image)) cpSync(image, join(project, 'dist', 'assets', `${stem}.${ext}`));
        }
      }
      for (const folder of folders) cpSync(join(dataDir, folder), join(out, folder), { recursive: true });
    }
  }]
});
