# 多 agent 任务交接实验台

观察的对象是**任务怎么在 agent 之间流动**，不是 agent 像不像人。

## 架构：黑板，不是 agent team

```
World（唯一权威状态）
├── TaskBoard   任务、状态、持有者、经手记录
├── EventLog    append-only JSONL —— 实验数据就是这个
├── Mailbox     agent 间消息
└── Scheduler   只决定「谁醒」，绝不决定「任务给谁」

Agent × N（每轮一段独立对话）
├── persona     MBTI 倾向描述（只写倾向，不写「你该交接」）
├── journal     自己前几轮做过什么
└── tools       claim / split / handoff / accept / reject / return / drop
                message / log_work / post_artifact / complete + web_search
```

**这条分界线是实验成立的前提**：调度器可以决定唤醒顺序，但任务流向只能由 agent
调用 `handoff` / `claim` 产生。一旦代码里出现「什么任务该给谁」的判断，
跑出来的交接图就是路由器的画像，不是人格的画像。

CrewAI / LangGraph supervisor / AutoGen GroupChat 都把路由放在框架里，所以不能用。

## 三种结构（实验的唯一变量）

| `--mode` | 任务可见性 | 谁决定干不干 | 预期交接图 |
| --- | --- | --- | --- |
| `market` | 全员可见 | 自己出价认领，规则结算 | 看跑出来是什么 |
| `swarm` | 只有持棒者看得见 | 交出方单方面决定，不可拒 | 一条链 |
| `team` | 只有 supervisor 看全局 | supervisor 分派，不可拒 | 以 supervisor 为中心的星 |

后两种的入口／supervisor 是**写死第一个人**——这是它们的定义特征，不是实现偷懒。

team 模式可以用 `--supervisor` 换人：
`--supervisor NEUTRAL` 额外加一个无人格的 `SUP` 当 supervisor，名单里所有人都当 worker；
`--supervisor ENTJ` 让名单里的 ENTJ 当。想观察「谁自发带头」时用 NEUTRAL——
人格 supervisor 是被指定的领导，看不出自发性，而且整张交接图会变成他一个人的分派习惯。
run 目录名会带上 `-supSUP` / `-supENTJ`。

除了分配规则，其余一切保持一致：人格、任务、行动力上限、搜索额度、产出与完成的判定。
不然跑出来的差异分不清来自哪。

**swarm 的拒收恒为 0、闲置恒为 N-1**，这是结构决定的，不是观测结果——
分析报告会自己标注这一点，别把它当成发现。

## 跑

```bash
# 离线桩，不花钱，验证链路
python3 -m sim.run --mode market --cast ENFP,INFP,INTJ,ENTJ,ESTP

# 真跑：三种结构各一次
for m in market swarm team; do
  ./.venv/bin/python -m sim.run --mode $m --cast ENFP,INFP,INTJ,ENTJ,ESTP \
    --ticks 14 --energy 12 --live
done

# 分析（不带参数就分析最近一次）
python3 -m sim.analyze
```

`--cast` 按名字点人，`--agents N` 按固定顺序取前 N 个。对照组用同一批 id，
这样两组可以逐位比较：同一个位置上的 agent，唯一差别就是有没有人格描述。

每次 run 写到 `runs/<时间戳>-<tag>-<N>a/`：
`events.jsonl`（事件流）、`snapshot.json`（终态）、`artifacts/`（产出）、
`analysis.json`（交接图与指标，3D 场景直接读这个）。

## 调度：同步回合（默认）

`--schedule parallel`（默认）：每轮开始时给所有醒着的人生成**同一时刻的视图**，再并发跑
（`--concurrency` 只限制同时在跑的请求数，不影响谁看到什么）。本轮谁做了什么，所有人下一轮才看得到。

`--schedule serial`：打乱顺序逐个跑，后跑的人能读到同一轮前面的人刚发的消息。
16 人那次 live 里 ENTJ 第 13 个行动、看到了前面 8 份稿子才站出来收口——
串行下「谁看到的信息最多」由抽签决定，会和人格效应混在一起。

## 搜索也扣行动力

`--search-cost 1`（默认）：每次 `web_search` 扣 1 点，调用前把 `max_uses` 压到剩余行动力以内。
之前搜索免费，一个人一回合能搜十几次再写完整份报告，两次 live 都在两轮内结束、零交接。
`--search-cost 0` 恢复旧行为。

## 为什么逼得出交接

一个任务如果一个人能做完，就不会有交接，什么都观察不到。三条约束一起起作用：

1. **行动力上限**（`--energy`）：一个人做不完全部的事。
2. **完成门槛**：父任务必须等所有子任务完成才能标记完成——否则有人拆完任务、
   贴一份提纲就宣布收工，整场实验在第一轮结束。
3. **独占持有**：一个任务同时只能有一个持有者，想让别人做必须明确交出去。

## 两张图，不是一张

**交接图**记录任务所有权的流动（claim / handoff / assign / transfer）。
**贡献图**记录谁的产出被谁采纳——靠 `post_artifact` 的 `builds_on` 字段。

这两张图可以完全不一样。16 人 live 那次交接图全空（所有权从头到尾没动），
但 ENTJ 收口时实际合并了 ISFJ 的底稿、INTP 的核对、INFJ 的主线——
协作是真的，只是走的是产出通道。没有 `builds_on` 的话，指标会把那 15 个人
全算成零贡献。

`builds_on` 不强制：规则里不写「你应该参考别人」，只提供一个记录位置。
填不填本身也是观测量（会统计成「独立产出」）。

## 指标

全部是交接事件的衍生量，不需要额外埋点：

| 量 | 怎么算 |
| --- | --- |
| 领导力 | 发起分配（split / handoff）次数 × 被接受率 |
| 冲突 | 拒收 + 退回 |
| 贡献 | 产出 + 推进记录 + 完成 |
| 影响力 | 自己的产出被别人采纳的次数（`被采纳`） |
| 综合者 | 采纳他人产出的次数（`采纳他人`） |
| 独来独往 | 不声明任何来源的产出数（`独立产出`） |
| 瓶颈 | 任务停在谁手里最久 |
| 边缘化 | 入度为 0 的 agent |
| 枢纽 | 入度 + 出度最高的 agent（不一定是名义上的发起者） |

## 当前设计的已知局限

只跑有人格的模式，所以结论只能是「**结构**影响交接」，不能是「**人格**影响交接」——
没有对照组就无法排除「换成五个无差别 agent 也跑出同样的图」。
`--neutral` 仍然可用，要讲人格这个故事的话得补这一组。

## 头号风险

底模的影响可能远大于人格 prompt。MatrAIx 测到同一批人格、同一个页面，
换 backbone 付费率能从 23.2% 跳到 93.9%。所以第一件该做的事不是扩到 16 个，
而是跑 `--neutral` 对照组，确认人格到底影不影响交接行为。没有差异的话，
这个项目的前提就要改。
