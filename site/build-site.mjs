/* 组装可以直接发到 GitHub Pages 的 dist/。
 *
 * 和开发时的目录有三处不一样，都是 Pages 的限制逼出来的：
 *   1. player.js 要拷进去。开发时它和 index.html 在同一个目录里，顺手就有了。
 *   2. runs/ 在开发机上是一条指向 personspace 的软链。git 会把软链当软链存，
 *      Pages 不跟着走，于是浏览器会拿到一个几十字节的文本文件。所以要把内容
 *      实拷一份，而且只拷回放真正要读的两样：index.json 和每局的 events.jsonl。
 *   3. window.PERSONSPACE 要按部署位置改写（子路径前缀、API 地址、口令）。
 *      手改 index.html 迟早会忘记改回来，所以交给这儿，用环境变量驱动。
 *
 * 用法：
 *   npm run build                                    # 本地预览，全空
 *   BASE_PATH=/personspace npm run build             # Pages 的子路径
 *   BASE_PATH=/personspace API_URL=https://xxx.fly.dev npm run build
 */
import {cp, mkdir, readdir, readFile, writeFile, stat} from 'node:fs/promises';
import {existsSync} from 'node:fs';
import {resolve, join} from 'node:path';

const destination = resolve('dist');
/* 回放数据在仓库根的 runs/。site/runs 是指过去的软链，开发时 serve.py 把
 * site/ 当站点根，页面请求的 /runs/... 全靠它。但软链不是到处都成立——
 * Windows 上 clone 可能根本不生成它，CI 的 checkout 也不保证——所以这里
 * 先试软链，不通就直接退回 ../runs。 */
const RUNS_SRC = existsSync(resolve('runs', 'index.json'))
  ? resolve('runs')
  : resolve('..', 'runs');
const BASE = (process.env.BASE_PATH || '').replace(/\/$/, '');
const API = (process.env.API_URL || '').replace(/\/$/, '');
const TOKEN = process.env.API_TOKEN || '';

await mkdir(destination, {recursive: true});
for (const path of ['index.html', 'player.js', 'vendor', 'models',
                    'persona-space-office.glb', 'persona-space-16-animals.glb']) {
  await cp(path, resolve(destination, path), {recursive: true});
}

// ---- 回放数据
await mkdir(resolve(destination, 'runs'), {recursive: true});
await cp(join(RUNS_SRC, 'index.json'), resolve(destination, 'runs/index.json'));
const index = JSON.parse(await readFile(join(RUNS_SRC, 'index.json'), 'utf8'));
let copied = 0, missing = [];
for (const r of index) {
  const src = join(RUNS_SRC, r.dir, 'events.jsonl');
  try {
    await stat(src);
  } catch {
    missing.push(r.dir);                     // index 里有、盘上没有：跳过，别让构建挂掉
    continue;
  }
  await mkdir(resolve(destination, 'runs', r.dir), {recursive: true});
  await cp(src, resolve(destination, 'runs', r.dir, 'events.jsonl'));
  copied++;
}

// ---- 按部署位置改写配置
let html = await readFile(resolve(destination, 'index.html'), 'utf8');
const line = `window.PERSONSPACE = { base: ${JSON.stringify(BASE)}, `
           + `api: ${JSON.stringify(API)}, token: ${JSON.stringify(TOKEN)} };`;
const before = html;
html = html.replace(/window\.PERSONSPACE = \{[^}]*\};/, line);
if (html === before) throw new Error('index.html 里没找到 window.PERSONSPACE，改写失败');
if (!html.includes('./vendor/three.module.js')) throw new Error('Missing local engine');
if (html.includes('getPlatformExtensions')) throw new Error('Outdated projecting platforms');
await writeFile(resolve(destination, 'index.html'), html);

await writeFile(resolve(destination, 'robots.txt'), 'User-agent: *\nAllow: /\n');
// Pages 默认会跑 Jekyll，下划线开头的目录会被整个丢掉（runs/ 里就有 _superseded-…）。
await writeFile(resolve(destination, '.nojekyll'), '');

console.log(`dist/ 就绪 · base=${BASE || '(根)'} api=${API || '(同源)'} · ${copied} 局回放`
          + (missing.length ? ` · 跳过 ${missing.length} 局（盘上没有 events.jsonl）` : ''));
