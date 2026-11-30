import { readdirSync, readFileSync, mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join, relative, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { zipSync } from 'fflate';

const projectDir = dirname(dirname(fileURLToPath(import.meta.url)));
const distDir = join(projectDir, 'dist');
const outputDir = join(projectDir, '..', 'output');
const target = join(outputDir, '新版教育一张图_部署包.zip');
const entries = {};
function addFiles(dir) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    if (entry.name === '.DS_Store') continue;
    const path = join(dir, entry.name);
    if (entry.isDirectory()) addFiles(path);
    else if (entry.isFile()) entries['新版教育一张图/' + relative(distDir, path).split(sep).join('/')] = readFileSync(path);
  }
}
addFiles(distDir);
mkdirSync(outputDir, { recursive: true });
writeFileSync(target, zipSync(entries, { level: 6 }));
console.log(`部署包已生成：${target}`);
