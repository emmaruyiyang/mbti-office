# Persona Space · 多 agent 任务交接实验

观察的对象是**任务怎么在 agent 之间流动**，不是 agent 像不像人。

```
sim/        模拟器：World + 16 人格 + 三种结构 + 分析脚本
runs/       每次 rollout 的事件日志、产出、指标、用量
serve.py    开发用静态服务器（禁缓存，可指定站点根目录）
source/     参照图与导出的 GLB
```

3D 场景用的是 **office-3d**（`/Users/ruyiyang/Documents/New project/office-3d/`），
回放层 `player.js` 已经放进那个项目，`index.html` 挂了一行 script，
`runs` 做了软链指回这里。

```
api.py      只有 API 的后端，给公网部署用（CORS + 日额度 + 口令）
Dockerfile  后端镜像
fly.toml    Fly.io 部署配置
DEPLOY.md   发到 GitHub Pages + 配后端，照着做
```

公开发布见 `DEPLOY.md`：Replay 是纯静态，Pages 就够；Live 要起子进程和长连接，
必须另配一个容器后端——而且 `/api/run` 背后是真花钱的模型调用，别裸着放出去。

## 命令

两个项目目录：模拟器在 `personspace/`，3D 场景和回放层在 `New project/office-3d/`。

### 起可视化看板

```bash
cd /Users/ruyiyang/Documents/project/_side_project/personspace && python3 serve.py 4178 "/Users/ruyiyang/Documents/New project/office-3d"
```

然后开 http://localhost:4178/index.html 。左下角是控制台：`Replay`（选历史 rollout，16 个人全在场）和 `Live`（现场配一局，只有勾中的人在场）一个开关切换，下面是播放/单步/重置和时间轴；投影方式在右上角那排视角按钮里；右下角是每一步的详情。

第二个参数必须给——不给的话服的是 `personspace/` 根目录，那里没有 `index.html`。

### 跑 rollout

离线桩，不调 API、零成本，用来验证链路：

```bash
python3 -m sim.run --mode market --agents 16
```

真跑——加 `--live`，凭证放在 `.env` 的 `ANTHROPIC_API_KEY`：

```bash
./.venv/bin/python -m sim.run --mode market --agents 16 --ticks 8 --energy 6 --steps 5 --live
```

team 要加无人格 supervisor，否则交接图会变成某个人格的画像：

```bash
./.venv/bin/python -m sim.run --mode team --agents 16 --supervisor NEUTRAL --ticks 8 --energy 6 --steps 5 --live
```

swarm 是单线程，每轮只有一个 agent 在跑，所以轮数要给够：

```bash
./.venv/bin/python -m sim.run --mode swarm --agents 16 --ticks 24 --energy 6 --steps 5 --live
```

### 分析

```bash
./.venv/bin/python -m sim.analyze runs/<目录名>
```

不带参数就分析最近一次。输出交接图、贡献图和每人指标，同时写 `analysis.json`。

全量扫（entcollab_approval，36 题 × 3 结构 = 108 局）的交接图和「几个人完成的」：

```bash
./.venv/bin/python -m sim.handoff && ./.venv/bin/python -m sim.handoff_page
```

前一条写 `runs/handoff/data.json` 并在终端打表，后一条把数据嵌进
`runs/handoff/index.html`，双击就能开，不用起服务。模板是
`runs/handoff/_template.html`。

### 常用参数

| 参数 | 作用 |
| --- | --- |
| `--mode` | market / swarm / team |
| `--agents N` | 按固定顺序取前 N 个人格（最多 16） |
| `--cast ENFP,INTJ,...` | 直接点名，给了就忽略 `--agents` |
| `--supervisor NEUTRAL` | 仅 team。额外加一个无人格 SUP；写人格名则让那个人当；不写就是名单第一个 |
| `--energy N` | 每个 agent 的行动力上限 |
| `--steps N` | 单轮内最多连续动作数 |
| `--neutral` | 对照组：去掉全部人格 |
| `--no-search` | 关掉 web_search |
| `--seed N` | 桩模式的随机种子 |
| `--scenario` | `video_understanding`（旧）或 `sprint_wrapup`（推荐） |

跑完会自动刷新 `runs/index.json`，看板的下拉框靠它发现新 rollout。

场景生成器现在产出的标题、案情和 checkpoint 描述都是英文，但 2026-12-04
之前的那批 run 把当时的中文原样存进了 `config.json` / `checkpoints.json`，
看板的 Step detail 读的就是这些存盘字段。`python3 -m sim.relabel_en` 把这些
**脚手架文案**逐条改写成生成器当前的英文模板（36 个 case 的标题和案情与现跑
结果逐字一致），原文存进 `runs/_zh-backup.json`，可逆。agent 自己写的中文
一律不动——消息正文、竞价理由、产出标题、完成备注是模型在中文题面下真实说出
的话，翻译它等于篡改记录，所以老 run 单步看事件时仍会出现中文。

## 任务

`sprint_wrapup` 是照 TheAgentCompany 的样例改的，推荐用它。

**私有材料分散在四个人手里**，没有人拿到全部：冲刺看板快照、上季度覆盖率基线、
本季度原始测试日志、PM 的验收标准。覆盖率必须同时拿到基线和原始日志才算得出来。

**四个 checkpoint，不卡完成门槛**——谁都可以随时 `complete`，做到第几步就得几分：

| checkpoint | 判定 |
| --- | --- |
| items | 产出里列全了全部未完成条目编号 |
| notified | 消息收件人覆盖了全部负责人 |
| coverage | 产出里出现正确的本季度覆盖率 |
| pm | 产出满足 PM 的四项验收标准 |

验证过的判分梯度：什么都没做 0/4、**一个人闷头做封顶 1/4**、协作做对 4/4。
单人上限是 1/4 这件事是结构决定的——他拿不到别人手上的材料。

旧的 `video_understanding` 留着，但它一个人一轮就能做完，三种结构在它上面没有区分度。

## 三种结构

| `--mode` | 任务可见性 | 谁决定干不干 | 交接图形状 |
| --- | --- | --- | --- |
| `market` | 全员可见 | 自己出价，规则结算 | 跑出来才知道 |
| `swarm` | 只有持棒者 | 交出方单方面，不可拒 | 链 |
| `team` | 只有 supervisor | supervisor 分派，不可拒 | 星，带回程边 |

除分配规则外一切保持一致：人格、任务、行动力上限、搜索额度、完成判定。

详见 `sim/README.md`；回放层的事件→画面映射见 `office-3d/PLAYER.md`。
