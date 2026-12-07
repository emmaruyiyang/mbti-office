"""跑一次 rollout。

用法：
  python3 -m sim.run --agents 6                 # 离线桩，不花钱，验证链路
  python3 -m sim.run --agents 6 --live          # 真跑，调用 Claude API
  python3 -m sim.run --agents 6 --live --neutral  # 对照组：同样的人，去掉人格
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from .agents import Agent
from .personas import by_keys, neutral_supervisor, pick, to_neutral
from .scenario import SCENARIOS, free_scenario
from .stub import StubClient
from .world import TaskStatus, World

ROOT = Path(__file__).resolve().parent.parent


# 供应商：官方 Anthropic，或课程的 CS2680 网关。
# 网关是 Anthropic 兼容的（/v1/messages + x-api-key），所以 agents.py 里
# 那套手写 agentic loop、strict 工具、prompt caching 全都不用动，只换 client。
PROVIDERS = {
    "anthropic": {
        "env": "ANTHROPIC_API_KEY",
        "base_url": None,
        "label": "官方 Anthropic",
        "hint": "ANTHROPIC_API_KEY=sk-ant-xxxxxxxx",
    },
    "cs2680": {
        "env": "CS2680_API",
        "base_url": "https://api.cs2680.com",   # SDK 自己会接 /v1/messages
        "label": "CS2680 课程网关",
        "hint": "CS2680_API=hyi-xxxxxxxx",
    },
}


def _provider_model(provider: str, model: str) -> str:
    """课程网关的模型 id 用点不用横杠：claude-sonnet-5-5 -> claude-sonnet-5.5。
    这样 --model 还能照官方那套写，换 provider 不用换命令。"""
    if provider != "cs2680":
        return model
    return re.sub(r"-(\d+)-(\d+)$", r"-\1.\2", model)


def _price_key(model: str) -> str:
    """把点号形式折回横杠形式，好查同一张价表。"""
    return re.sub(r"-(\d+)\.(\d+)$", r"-\1-\2", model)


def _looks_like_placeholder(key: str) -> bool:
    """认出没替换过的示例值。只看形状，不打印内容。"""
    tail = key.removeprefix("sk-ant-")
    return (
        len(key) < 40
        or "..." in key
        or "xxxx" in tail.lower()
        or set(tail.lower()) <= set("x-_")
    )


def load_dotenv() -> None:
    """从项目根的 .env 读取凭证。

    放在文件里而不是 shell 里，是因为每个终端/进程的环境是各自独立的，
    而且写在命令行里会留在 shell history 和对话记录里。
    """
    f = ROOT / ".env"
    if not f.exists():
        return
    for line in f.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))


def _fatal(e: Exception) -> bool:
    """这个异常是否不可能靠重试解决。"""
    try:
        import anthropic
    except ImportError:
        return False
    return isinstance(e, (
        anthropic.AuthenticationError,
        anthropic.PermissionDeniedError,
        anthropic.NotFoundError,
        anthropic.BadRequestError,
    ))


def _material_label(text: str) -> str:
    """从材料首行里把名字抓出来，写进事件里。

    每份私有材料的第一行都是
    「[ONLY YOU HAVE THIS: Legal approval policy (legal_approval_specialist)]」。
    事件里原来只记了字数——回放时只知道「他手里有 54777 个字」，
    看不出那是法务政策还是案卷，交接图上也就标不出谁拿着什么。
    存原文，不在这儿截断：怎么缩是显示端的事。
    """
    first = text.lstrip().split("\n", 1)[0].strip()
    m = re.fullmatch(r"\[ONLY YOU HAVE THIS:\s*(.+?)\]", first)
    return m.group(1).strip() if m else ""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="多 agent 任务交接 rollout")
    ap.add_argument("--agents", type=int, default=6, help="agent 数量（最多 16），按固定顺序取")
    ap.add_argument("--cast", default="",
                    help="直接点名，逗号分隔，例如 ENFP,INFP,INTJ,ENTJ,ESTP；给了就忽略 --agents")
    ap.add_argument("--ticks", type=int, default=12, help="最多跑多少轮")
    ap.add_argument("--energy", type=int, default=10, help="每个 agent 的行动力上限")
    ap.add_argument("--steps", type=int, default=6, help="单轮内最多连续动作数")
    ap.add_argument("--mode", default="market", choices=["market", "swarm", "team"],
                    help="结构：market=全员可见自选 / swarm=单线程接力 / team=中央分派")
    ap.add_argument("--scenario", default="video_understanding",
                    choices=list(SCENARIOS) + ["entcollab_approval"])
    ap.add_argument("--question", default="",
                    help="自由文本问题；给了就忽略 --scenario，现场拼一个没有材料、不判分的场景")
    ap.add_argument("--run-dir", default="",
                    help="指定 runs/ 下的目录名（网页端现场跑用：要先知道目录才能跟着读事件）")
    ap.add_argument("--case", default=None,
                    help="entcollab_approval 用：题号（如 approval_task_003）；留空取第一道。"
                         "列全部：python3 -m sim.entcollab")
    ap.add_argument("--provider", default="anthropic", choices=list(PROVIDERS),
                    help="anthropic=官方；cs2680=课程网关（额度走课程预算）")
    ap.add_argument("--model", default="claude-opus-5-5")
    ap.add_argument("--effort", default="medium",
                    choices=["low", "medium", "high", "xhigh", "max"])
    ap.add_argument("--neutral", action="store_true", help="对照组：去掉人格")
    ap.add_argument("--no-search", action="store_true", help="关掉 web_search")
    ap.add_argument("--search-cost", type=int, default=1,
                    help="每次 web_search 消耗几点行动力；0=不消耗（旧行为）")
    ap.add_argument("--schedule", default="parallel", choices=["parallel", "serial"],
                    help="parallel=同步回合，同一轮所有人看同一份快照；"
                         "serial=打乱顺序逐个跑（旧行为）")
    ap.add_argument("--concurrency", type=int, default=8,
                    help="并行回合时同时在跑的 agent 上限（只影响耗时，不影响谁看到什么）")
    ap.add_argument("--live", action="store_true", help="真的调用 API（会花钱）")
    ap.add_argument("--seed", type=int, default=0, help="桩模式的随机种子")
    ap.add_argument("--tag", default="", help="给这次 run 起个名字")
    ap.add_argument("--supervisor", default="",
                    help="仅 team 模式。NEUTRAL=额外加一个无人格的 supervisor（SUP），"
                         "名单里所有人都当 worker；写人格名（如 ENTJ）=让名单里这个人当；"
                         "不写=名单第一个人")
    args = ap.parse_args(argv)

    try:
        cast = by_keys(args.cast.split(",")) if args.cast else pick(args.agents)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    if args.neutral:
        cast = to_neutral(cast)

    # 发私有材料时用的顺序：supervisor 的插队/提前不能改变「角色→人格」的对应。
    # 材料是按 cast[:need] 发的，把 SUP 插到队首会让整张映射表右移一位
    # （证据持有人从 INTJ 变成 ESTJ），那样换 supervisor 就不只换了 supervisor。
    material_order = [p.key for p in cast]

    sup = args.supervisor.strip().upper()
    if sup and args.mode != "team":
        print("--supervisor 只对 --mode team 有意义。", file=sys.stderr)
        return 2
    if sup == "NEUTRAL":
        cast = [neutral_supervisor()] + cast
    elif sup:
        hit = [p for p in cast if p.key == sup]
        if not hit:
            print(f"{sup} 不在名单里：{', '.join(p.key for p in cast)}", file=sys.stderr)
            return 2
        cast = hit + [p for p in cast if p.key != sup]
    args.agents = len(cast)

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    tag = args.tag or ("neutral" if args.neutral else "persona")
    if args.mode == "team":
        tag += f"-sup{cast[0].key}"
    base = f"{stamp}-{args.mode}-{tag}-{len(cast)}a"
    if args.run_dir:
        # 网页端现场跑：目录名由调用方定，它要靠这个名字去 tail 事件流
        run_dir = ROOT / "runs" / args.run_dir
        run_dir.mkdir(parents=True, exist_ok=True)
    else:
        run_dir = ROOT / "runs" / base
        k = 2
        while run_dir.exists():    # 同一秒里起两次同配置的 run，不能互相覆盖
            run_dir = ROOT / "runs" / f"{base}-{k}"
            k += 1
        run_dir.mkdir(parents=True)

    if args.question.strip():
        scen = free_scenario(args.question)
        args.scenario = "free"
    elif args.scenario == "entcollab_approval":
        from .entcollab import scenario_for
        scen = scenario_for(args.case)
        print(f"题目：{scen.title}")
    else:
        scen = SCENARIOS[args.scenario]
    world = World(log_path=run_dir / "events.jsonl", energy_per_agent=args.energy,
                  seed=args.seed, mode=args.mode)

    if args.live:
        try:
            import anthropic
        except ImportError:
            print("没装 anthropic。先跑：pip install anthropic", file=sys.stderr)
            return 2

        load_dotenv()
        prov = PROVIDERS[args.provider]
        key = os.environ.get(prov["env"], "")
        if not key or _looks_like_placeholder(key):
            print(
                f"没有可用的 {prov['env']}。\n"
                f"在 {ROOT / '.env'} 里写一行（把右边换成真实密钥）：\n"
                f"  {prov['hint']}\n"
                "然后重跑这条命令。",
                file=sys.stderr,
            )
            return 2
        # 模型 id 按 provider 改写（网关用点号），后面记账和写 config 都用这个
        args.model = _provider_model(args.provider, args.model)
        kw = {"api_key": key}
        if prov["base_url"]:
            kw["base_url"] = prov["base_url"]
        client = anthropic.Anthropic(**kw)
        # 预检：一次不耗 token 的调用，确认凭证可用。
        # 没有这一步，认证失败会被下面的逐 agent 异常捕获吞掉，
        # 然后在每一轮对每个 agent 重试一遍——上一次就这样空刷了 70 次 401。
        try:
            # 真发一次 1 token 的调用：models.list 只验身份，验不出余额，
            # 上一次就是这么放行的，结果三组全 launch 出去撞 400。
            client.messages.create(
                model=args.model, max_tokens=1,
                messages=[{"role": "user", "content": "ping"}],
            )
        except anthropic.AuthenticationError:
            if args.provider == "cs2680":
                print("凭证无效（401）。课程后台作废过一批 key，"
                      "去 https://api.cs2680.com/dashboard 点 Regenerate，"
                      "把新 key 写回 .env 的 CS2680_API。", file=sys.stderr)
            else:
                print("凭证无效（401）。去 console 确认这把 key 还在用，"
                      "或换一把写进 .env。", file=sys.stderr)
            return 2
        except anthropic.BadRequestError as e:
            msg = str(e)
            if "credit balance" in msg:
                print("API 余额不足。注意 Claude Code 订阅和 API 余额是两套账，"
                      "要在 Console 的 Plans & Billing 里买 API credits；"
                      "也确认充值的组织/workspace 和这把 key 是同一个。", file=sys.stderr)
            else:
                print(f"请求被拒：{msg[:200]}", file=sys.stderr)
            return 2
        except anthropic.APIConnectionError as e:
            print(f"连不上 API：{e}", file=sys.stderr)
            return 2
        print(f"[live] {prov['label']} model={args.model} effort={args.effort} "
              f"agents={args.agents} ticks={args.ticks} —— 这会消耗 API 额度")
    else:
        client = StubClient(world, seed=args.seed)
        print("[dry-run] 用离线桩，不调用 API。加 --live 才会真跑。")

    agents = [
        Agent(p, world, client, model=args.model, effort=args.effort,
              max_steps=args.steps, allow_search=not args.no_search,
              search_cost=args.search_cost)
        for p in cast
    ]

    # swarm 的入口和 team 的 supervisor 都是写死的第一个人——
    # 这正是这两种结构的定义特征，不是实现偷懒。
    if args.mode == "swarm":
        world.active = cast[0].key
    elif args.mode == "team":
        world.supervisor = cast[0].key

    # 发私有材料、准备 checkpoint
    briefing = scen.build(material_order) if scen.build else None
    if briefing:
        world.materials = briefing.materials
        for who, text in briefing.materials.items():
            world.log.emit(0, who, "material_given",
                           chars=len(text), label=_material_label(text))
        print(f"私有材料已发给：{', '.join(briefing.materials)}")

    root = world.seed_task(scen.title, scen.spec)
    if args.mode in ("swarm", "team"):
        root.holder = cast[0].key
        root.status = TaskStatus.HELD
        root.history.append(cast[0].key)
        world.log.emit(0, cast[0].key, "entry_assigned", task=root.id, mode=args.mode)
    print(f"任务：{scen.title}")
    extra = ""
    if args.mode == "swarm":
        extra = f"（入口 {cast[0].key}）"
    elif args.mode == "team":
        extra = f"（supervisor {cast[0].key}）"
    print(f"模式：{args.mode}{extra}")
    print(f"在场：{', '.join(a.p.key for a in agents)}")
    print(f"日志：{run_dir / 'events.jsonl'}\n")

    # Claude Opus 5.5 价格（$/百万 token）：输入 4、输出 20、缓存读取 0.20
    # 每百万 token 的价格，按模型取——换了模型不换价表的话成本会算错
    PRICING = {
        "claude-opus-5-5":   {"in": 4.0, "out": 20.0, "cache": 0.20},
        "claude-sonnet-5-5": {"in": 2.0, "out": 10.0, "cache": 0.20},
        "claude-haiku-5-5":  {"in": 0.10, "out": 0.50, "cache": 0.20},
    }
    PRICE = PRICING.get(_price_key(args.model), PRICING["claude-opus-5-5"])
    if _price_key(args.model) not in PRICING and args.live:
        print(f"（{args.model} 不在价表里，成本按 opus 价估算）")
    spend = {"calls": 0, "in": 0, "out": 0, "cache": 0}

    for tick in range(1, args.ticks + 1):
        world.tick = tick
        world.log.emit(tick, "world", "tick_start")
        runnable = world.runnable()
        if not runnable:
            print(f"第 {tick} 轮：没人可以行动，提前结束。")
            break

        print(f"--- 第 {tick} 轮（{len(runnable)} 人可行动）---")
        fatal = None
        order = [a for a in agents if a.p.key in runnable]
        world.rng.shuffle(order)

        def record(a: Agent, r) -> None:
            spend["calls"] += r.calls
            spend["in"] += r.tok_in
            spend["out"] += r.tok_out
            spend["cache"] += r.tok_cache_read
            if r.actions or r.searches:
                print(f"  {a.p.key}: {r.actions} 个动作"
                      + (f"，{r.searches} 次搜索" if r.searches else ""))

        def failed(a: Agent, e: Exception) -> bool:
            world.log.emit(tick, a.p.key, "agent_error", error=f"{type(e).__name__}: {e}")
            print(f"  {a.p.key}: 出错 {type(e).__name__}: {e}")
            if _fatal(e):
                # 认证/权限/模型名这类错误不会自己好转，重试只是空刷请求。
                print("\n这个错误重试也不会好，整场 rollout 中止。", file=sys.stderr)
                return True
            return False

        if args.schedule == "parallel":
            # 同步回合：先给所有人生成同一时刻的视图（这一步会取走信箱），再并发跑。
            # 本轮里谁做了什么，所有人都到下一轮才看得到——
            # 这样「谁看到的信息最多」不再由抽签顺序决定。
            with world.lock:
                prompts = {a.p.key: a.user_prompt() for a in order}
            with ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
                futs = {pool.submit(a.take_turn, prompts[a.p.key]): a for a in order}
                for f in as_completed(futs):
                    a = futs[f]
                    try:
                        record(a, f.result())
                    except Exception as e:
                        if failed(a, e):
                            fatal = e
        else:
            # 串行：按打乱后的顺序逐个跑，后跑的人能读到同一轮前面的人刚发的消息。
            for a in order:
                try:
                    record(a, a.take_turn())
                except Exception as e:
                    if failed(a, e):
                        fatal = e
                        break
        if args.live:
            usd = (spend["in"] * PRICE["in"] + spend["out"] * PRICE["out"]
                   + spend["cache"] * PRICE["cache"]) / 1e6
            print(f"  [累计] {spend['calls']} 次调用，约 ${usd:.2f}")

        if world.mode == "market":
            world.settle_claims()   # 轮末统一仲裁认领
        if fatal is not None:
            break
        if world.all_done():
            print(f"\n根任务已完成（第 {tick} 轮）。")
            break

    world.log.emit(world.tick, "world", "rollout_end")
    world.log.close()

    (run_dir / "snapshot.json").write_text(
        json.dumps(world.snapshot(), ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "config.json").write_text(
        json.dumps(vars(args) | {"cast": [p.key for p in cast],
                                 "task_title": scen.title, "task_spec": scen.spec},
                   ensure_ascii=False, indent=2), encoding="utf-8")

    arts = run_dir / "artifacts"
    arts.mkdir(exist_ok=True)
    for a in world.artifacts.values():
        (arts / f"{a.id}.md").write_text(
            f"# {a.title}\n\n任务 {a.task_id} · 作者 {a.author} · 第 {a.tick} 轮\n\n{a.content}\n",
            encoding="utf-8")


    if args.live:
        usd = (spend["in"] * PRICE["in"] + spend["out"] * PRICE["out"]
               + spend["cache"] * PRICE["cache"]) / 1e6
        print(f"\n用量：{spend['calls']} 次调用 · 输入 {spend['in']:,} · "
              f"输出 {spend['out']:,} · 缓存读 {spend['cache']:,} · 约 ${usd:.2f}")
        (run_dir / "usage.json").write_text(
            json.dumps(spend | {"usd": round(usd, 4)}, ensure_ascii=False, indent=2),
            encoding="utf-8")

    # checkpoint 评分：不卡完成门槛，做到第几步就得几分
    if briefing and briefing.checkpoints:
        class _Ctx:
            pass
        ctx = _Ctx()
        ctx.world = world
        ctx.events = world.log.events
        scored = []
        for cp in briefing.checkpoints:
            try:
                ok = bool(cp.fn(ctx))
            except Exception as e:
                ok = False
                print(f"  checkpoint {cp.id} 评估出错：{type(e).__name__}: {e}")
            scored.append({"id": cp.id, "desc": cp.desc, "passed": ok})
        got = sum(1 for c in scored if c["passed"])
        print(f"\ncheckpoint {got}/{len(scored)}")
        for c in scored:
            print(f"  {'✓' if c['passed'] else '✗'} {c['desc']}")
        (run_dir / "checkpoints.json").write_text(
            json.dumps({"scored": scored, "got": got, "total": len(scored)},
                       ensure_ascii=False, indent=2), encoding="utf-8")

    # 索引必须排在 usage.json / checkpoints.json 后面：它要读这两个文件。
    # 排在前面的话，本次 run 的花费和得分永远进不了 index.json，
    # 要等下一次 run 重建索引时才补上——前端看到的就一直慢一拍。
    # 刷新 runs/index.json，前端靠它发现有哪些 rollout 可回放
    runs_root = ROOT / "runs"
    index = []
    for d in sorted(runs_root.iterdir()):
        cfg = d / "config.json"
        ev = d / "events.jsonl"
        if not (cfg.exists() and ev.exists()):
            continue
        c = json.loads(cfg.read_text(encoding="utf-8"))
        # 任务信息也带上——不然前端下拉框里只有「market · 16人」，
        # 看不出这次要完成的是什么。
        sk = c.get("scenario", "")
        sc = SCENARIOS.get(sk)
        cpf = d / "checkpoints.json"
        cps = json.loads(cpf.read_text(encoding="utf-8")) if cpf.exists() else None
        usf = d / "usage.json"
        usd = json.loads(usf.read_text(encoding="utf-8")).get("usd") if usf.exists() else None
        index.append({
            "dir": d.name,
            "mode": c.get("mode", "?"),
            "cast": c.get("cast", []),
            "live": bool(c.get("live")),
            "events": sum(1 for _ in ev.open(encoding="utf-8")),
            "model": c.get("model", ""),
            "scenario": sk,
            # sweep 里上百次 rollout 共用同一个标题，前端靠 case 才分得开
            "case": c.get("case", ""),
            "task_title": c.get("task_title") or (sc.title if sc else sk),
            "task_spec": c.get("task_spec") or (sc.spec if sc else ""),
            "checkpoints": cps,
            "usd": usd,
        })
    (runs_root / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n完成。产出 {len(world.artifacts)} 份，事件 {world.log.seq} 条。")
    print(f"分析：python3 -m sim.analyze {run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
