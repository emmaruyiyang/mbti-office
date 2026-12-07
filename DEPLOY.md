# 公开部署

站点拆成两半，因为它们对宿主的要求不一样：

| | 放哪儿 | 为什么 |
| --- | --- | --- |
| **Replay**（3D 场景 + 173 局回放） | GitHub Pages | 纯静态文件，Pages 原样托管就行 |
| **Live**（现场跑一局） | Fly.io 之类的容器 | 要起子进程、要 API key、要几分钟的长连接，Pages 一样都做不到 |

只想发 Replay 的话，做第一节就够了，Live 那个开关留着也不会报错——
`api` 为空时它打的是同源，失败了面板上会显示 "Could not reach the server"。

---

## 一、Replay 发到 GitHub Pages

```bash
cd "/Users/ruyiyang/Documents/New project/office-3d" && BASE_PATH=/<仓库名> npm run build
```

`dist/` 就是要发的东西（约 34M）。三件事是这个脚本替你做的，手工发的话会踩：

1. **`player.js` 拷进去了。** 开发时它和 `index.html` 同目录，`build-site.mjs` 原来不管它。
2. **`runs/` 实拷了一份。** 开发机上那是一条指向 `personspace/runs` 的软链，
   git 存的是软链本身，Pages 不跟着走，浏览器会拿到一个几十字节的文本文件。
   只拷回放真正要读的两样：`index.json` 和每局的 `events.jsonl`。
3. **写了 `.nojekyll`。** 不写的话 Pages 会跑 Jekyll，把 `_` 开头的目录整个丢掉
   （`runs/_superseded-supSUP-misaligned/` 正好是）。

`BASE_PATH` 必须给对。Pages 挂在 `用户名.github.io/<仓库名>/` 下时，
页面里的 `/runs/index.json` 会打到 `用户名.github.io/runs/` 上去，404。
用自定义域名挂在根目录才能留空。

### 体积

`persona-space-office.glb` 一个就 19M，首屏要等它。Pages 仓库上限 1G，放得下，
但手机上会很难受。要治就压 GLB（Draco / meshopt 一般能到三分之一）。

**不要用 Git LFS。** Pages 不解 LFS 指针，会把那个几百字节的指针文件直接丢给
浏览器，模型变成打不开，而且错误信息毫无提示性。

---

## 二、Live 的后端

### 它到底要做什么

页面上点 Run 之后发生的事：

```
浏览器 ──POST /api/run──→ 后端 ──起子进程──→ python -m sim.run --live
                                                      │ 读 ANTHROPIC_API_KEY，调模型
                                                      ↓ 逐行 flush
浏览器 ←─SSE /api/stream─ 后端 ←──tail────── runs/<名>/events.jsonl
```

所以后端必须能**起子进程**、能**保持几分钟的长连接**。
Vercel / Cloudflare Workers 这类 serverless 两样都不行——函数超时在秒级，
而且根本没有进程模型。要的是一个真容器：Fly.io、Render、Railway 都可以。

### 部署（以 Fly.io 为例）

```bash
cd /Users/ruyiyang/Documents/project/side_project/personspace && fly launch --no-deploy --name personspace-api
```

改 `fly.toml` 里的 `ALLOW_ORIGIN`，换成你 Pages 的域名。然后：

```bash
fly secrets set ANTHROPIC_API_KEY=sk-ant-xxxx ACCESS_TOKEN=$(openssl rand -hex 12)
```

```bash
fly deploy
```

```bash
curl https://personspace-api.fly.dev/healthz
```

### 再 build 一次前端，把后端接上

```bash
cd "/Users/ruyiyang/Documents/New project/office-3d" && BASE_PATH=/<仓库名> API_URL=https://personspace-api.fly.dev API_TOKEN=<上一步那串> npm run build
```

---

## 三、钱和滥用

**这是整件事里唯一真正危险的地方。** `/api/run` 背后是按 token 计费的模型调用，
裸露在公网等于请全网喝酒。`api.py` 里有四道闸，默认值都偏保守：

| 闸 | 在哪儿 | 默认 |
| --- | --- | --- |
| 每 IP 日额度 | `DAILY_LIVE_PER_IP` | 2 局 |
| 全局日额度 | `DAILY_LIVE_TOTAL` | 20 局 |
| 同时只许一局真跑 | `serve.py` 的 `_live_running()` | 写死 |
| 轮数 / 人数上限 | `serve.py` 的 `MAX_TICKS` / `MAX_AGENTS` | 12 / 16 |

**`ACCESS_TOKEN` 不是安全边界。** EventSource 发不了自定义头，所以口令只能走
query string，而且它会被 build 进前端源码——看一眼 view-source 就有。
它挡的是顺手点的人，真正的闸是上面那两条日额度。要真挡住，得换成登录态。

额度是内存里的计数，机器重启就清零。`fly.toml` 里 `min_machines_running = 0`
意味着没人用时机器会停——也就是说**停一次等于重置额度**。
如果这一点让你不放心，把它调成 1（每月几美元），或者把计数写到磁盘上。

key 永远只在后端的环境变量里，不进前端，也不进 git（`.env` 已经在 `.gitignore` 里）。

### 跑之前先算一笔

一局真跑 = 人数 × 轮数 次模型调用。16 人 × 12 轮封顶是 192 次，
按当前这批 sweep 的实际用量大概是几毛到一块多美元一局。
`DAILY_LIVE_TOTAL=20` 的意思就是**每天最多烧 20 块左右**。按你能接受的数字改它。

---

## 四、本地怎么验

两个服务器分开起，就是线上那个跨域的样子：

```bash
cd /Users/ruyiyang/Documents/project/side_project/personspace && ALLOW_ORIGIN=http://localhost:4178 ACCESS_TOKEN=testtok .venv/bin/python -m api 8099
```

```bash
cd /Users/ruyiyang/Documents/project/side_project/personspace && python3 serve.py 4178 "/Users/ruyiyang/Documents/New project/office-3d"
```

把 `office-3d/index.html` 里的 `window.PERSONSPACE` 临时改成
`{ base: '', api: 'http://localhost:8099', token: 'testtok' }`，
开 http://localhost:4178/index.html ，Live 面板选 **Dry**（走桩，不花钱）跑一局。
验完记得把那行改回全空。
