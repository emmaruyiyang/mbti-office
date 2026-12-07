"""从事件日志里算交接图和几个指标。

这些量全部是交接事件的衍生物，不需要额外埋点：
  领导力 = 发起分配（split / handoff）的次数 × 被接受率
  冲突   = 拒收 + 退回
  贡献   = 产出 + 推进记录 + 完成
  瓶颈   = 任务停在谁手里最久
  边缘化 = 没有任何人把任务交给他
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def load(run_dir: Path) -> list[dict[str, Any]]:
    path = run_dir / "events.jsonl"
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


# ---------- 带头信号：从消息正文里读 ----------
#
# 交接图只记 split / handoff / claim。可带头往往发生在消息里：
# 有人群发「安排：1) 2) 3)」，别人回「支持你收口」，最后由他关单。
# 这些在交接图里全是 0。下面用关键词在句子级别把它们抠出来。
#
# 这是启发式，不是理解。每一条命中都带原句写进 evidence，方便人工抽查；
# 改关键词时先在已有 run 上对一遍 evidence，别只看总数。

_SENT_SPLIT = re.compile(r"[。！？!?；;\n]")
_LEAD_ACT = r"(认领|收口|收尾|合稿|拍板|定稿|关单|负责|接手|持有|claim)"
# 自荐：「我」后面不隔逗号、十几个字以内出现收尾类动作。
# 出价理由（claim_intent.why）本身就是第一人称，不要求「我」。
_SELF_CUE = re.compile(r"(我|愿意)[^，,：:]{0,12}" + _LEAD_ACT)
_SELF_CUE_WHY = re.compile(_LEAD_ACT)
_SELF_NEG = re.compile(r"不(认领|抢|去抢|出价|会跟你抢|跟你抢|追加)|不再|只会|让出"
                       r"|谁愿意|你们|由 ?[A-Z]{4}|愿意接的话")
# 推举：建议 X 来认领 / 请 X 收尾 / 谁愿意来收尾。被推举的人取动作词之前出现的名字。
_NOMINATE_CUE = re.compile(r"(建议|请|希望|谁愿意|最好)")
_NOMINATE_ACT = re.compile(_LEAD_ACT)
# 认可：支持你 / 同意你 / 按你说的 / X 可以直接关单
_ENDORSE_CUE = re.compile(r"(支持你|同意你|没意见|按你说的|听你的|可以直接关单|你来收|由你来)")
# 派活：对别人下具体指令。被派的人只认「请 X」里的 X，
# 不认句子里顺带提到的名字（「INTJ 的稿子」不等于派活给 INTJ）。
_DIRECT_CUE = re.compile(r"(安排|请大家|大家先?别|别再|不要再|下一轮各|只回一条|请 ?[A-Z]{4})")
_DIRECT_TARGET = re.compile(r"请 ?([A-Z]{4}(?: ?[和、或/] ?[A-Z]{4})*)")


def _keys_in(text: str, agents: list[str], exclude: str) -> list[str]:
    return [a for a in agents if a != exclude and a in text]


def leadership(ev: list[dict[str, Any]], agents: list[str]) -> dict[str, Any]:
    n_others = max(1, len(agents) - 1)
    sent = Counter()
    broadcast = Counter()                 # 收件人覆盖过半
    reach: dict[str, set[str]] = defaultdict(set)
    self_nom = Counter()
    directive = Counter()
    nominated: dict[str, set[str]] = defaultdict(set)   # 被谁推举
    endorsed: dict[str, set[str]] = defaultdict(set)    # 被谁认可
    mentioned = Counter()                 # 在别人消息正文里被点名
    assigned: dict[str, list[tuple[int, str]]] = defaultdict(list)  # 派活：(seq, 被派的人)
    evidence: list[dict[str, Any]] = []

    # 每轮的行动次序：同一轮里先醒的人看不到后醒的人发的消息，
    # 所以「谁被认可」和「谁最后发言」纠缠在一起，必须一起报。
    order: dict[str, list[tuple[int, int, int]]] = defaultdict(list)  # agent -> [(tick, 名次, 本轮人数)]
    by_tick: dict[int, list[str]] = defaultdict(list)
    for e in ev:
        a = e["actor"]
        if a == "world" or e["type"] in ("llm_usage", "claim_denied", "claim"):
            continue      # claim / claim_denied 是轮末结算写的，不代表行动次序
        if a not in by_tick[e["tick"]]:
            by_tick[e["tick"]].append(a)
    for tick, seq in by_tick.items():
        for i, a in enumerate(seq):
            order[a].append((tick, i + 1, len(seq)))

    def note(kind: str, actor: str, target: str | None, tick: int, s: str) -> None:
        evidence.append({"kind": kind, "actor": actor, "target": target,
                         "tick": tick, "text": s.strip()[:120]})

    for e in ev:
        a, t = e["actor"], e["type"]
        if t == "message_sent":
            body, to = e.get("body", ""), e.get("to", [])
        elif t == "claim_intent":
            body, to = e.get("why", ""), []   # 出价理由也是一种公开表态
        else:
            continue
        if t == "message_sent":
            sent[a] += 1
            reach[a].update(to)
            if len(to) >= n_others / 2 and len(to) > 1:
                broadcast[a] += 1
        for k in _keys_in(body, agents, a):
            mentioned[k] += 1

        for s_ in _SENT_SPLIT.split(body):
            if not s_.strip():
                continue
            named = _keys_in(s_, agents, a)
            single = to[0] if len(to) == 1 else None

            cue = _SELF_CUE_WHY if t == "claim_intent" else _SELF_CUE
            # 出价理由里点了别人的名（「希望 INTJ 接手」）是在推举，不是自荐
            if (cue.search(s_) and not _SELF_NEG.search(s_)
                    and not (t == "claim_intent" and named)):
                self_nom[a] += 1
                note("自荐", a, None, e["tick"], s_)

            c, act = _NOMINATE_CUE.search(s_), _NOMINATE_ACT.search(s_)
            if c and act and c.start() < act.start():
                prefix = s_[:act.start()]
                if single and "你" in prefix:
                    targets = [single]
                else:
                    targets = _keys_in(prefix, agents, a)
                for x in targets:
                    nominated[x].add(a)
                    note("推举", a, x, e["tick"], s_)

            if _ENDORSE_CUE.search(s_):
                # 单发给一个人时，认可的就是收件人（「以 ISFJ 为底稿我没意见」是在认可
                # 收件人的安排，不是认可 ISFJ）；群发时才看正文里点了谁。
                targets = [single] if single else named
                for x in targets:
                    endorsed[x].add(a)
                    note("认可", a, x, e["tick"], s_)

            if t == "message_sent" and _DIRECT_CUE.search(s_):
                directive[a] += 1
                told = [x for m in _DIRECT_TARGET.finditer(s_)
                        for x in re.findall(r"[A-Z]{4}", m.group(1)) if x in agents and x != a]
                note("派活", a, ",".join(told) or None, e["tick"], s_)
                for x in told:
                    assigned[a].append((e["seq"], x))

    # 派活之后，被点名的人有没有回应：之后给他发过消息，或者在消息里提到他
    responded: dict[str, set[str]] = defaultdict(set)
    for leader, items in assigned.items():
        for seq, x in items:
            for e in ev:
                if e["seq"] <= seq or e["actor"] != x or e["type"] != "message_sent":
                    continue
                if leader in e.get("to", []) or leader in e.get("body", ""):
                    responded[leader].add(x)
                    break

    root = next((e["task"] for e in ev
                 if e["type"] == "task_created" and e.get("parent") is None), None)
    root_holder = next((e["actor"] for e in ev if e["type"] == "claim" and e["task"] == root), None)
    root_bids = next((e.get("all_bids") for e in ev
                      if e["type"] == "claim" and e["task"] == root), None)
    root_closer = next((e["actor"] for e in ev
                        if e["type"] == "task_completed" and e["task"] == root), None)

    rows = []
    for a in agents:
        told = {x for _, x in assigned[a]}
        first = order[a][0] if order[a] else None
        rows.append({
            "agent": a,
            "发消息": sent[a],
            "群发": broadcast[a],
            "覆盖人数": len(reach[a]),
            "自荐": self_nom[a],
            "派活句": directive[a],
            "点名派给": sorted(told),
            "派活被回应": sorted(responded[a]),
            "被推举": sorted(nominated[a]),
            "被认可": sorted(endorsed[a]),
            "被点名": mentioned[a],
            "根任务出价": (root_bids or {}).get(a),
            "首轮次序": f"{first[1]}/{first[2]}" if first else None,
        })

    def score(r: dict[str, Any]) -> tuple[int, int, int]:
        return (len(r["被认可"]), r["派活句"], len(r["被推举"]))

    top = max(rows, key=score, default=None)
    leader = top["agent"] if top and len(top["被认可"]) >= 2 else None
    nominee = max(rows, key=lambda r: len(r["被推举"]), default=None)
    nominee = nominee["agent"] if nominee and nominee["被推举"] else None

    return {
        "per_agent": rows,
        "emergent_leader": leader,
        "most_nominated": nominee,
        "root_holder": root_holder,
        "root_closer": root_closer,
        "evidence": evidence,
    }


def analyze(run_dir: Path) -> dict[str, Any]:
    ev = load(run_dir)
    cps = {}
    cpf = run_dir / "checkpoints.json"
    if cpf.exists():
        cps = json.loads(cpf.read_text(encoding="utf-8"))

    cfg = {}
    cfgf = run_dir / "config.json"
    if cfgf.exists():
        cfg = json.loads(cfgf.read_text(encoding="utf-8"))
    # 名单以 config 为准：从没被叫醒的人不会出现在任何事件里，
    # 只看事件的话「边缘化」恰恰会把最边缘的人漏掉。
    agents = sorted({e["actor"] for e in ev if e["actor"] != "world"} | set(cfg.get("cast", [])))

    offered = Counter()      # 发起交接
    accepted = Counter()     # 接下别人的
    rejected = Counter()     # 拒收
    returned = Counter()
    claims = Counter()
    splits = Counter()
    subtasks = Counter()
    works = Counter()
    artifacts = Counter()
    completes = Counter()
    messages = Counter()

    edges: Counter[tuple[str, str]] = Counter()          # 成功的交接 from→to
    attempted: Counter[tuple[str, str]] = Counter()      # 发起过的交接
    refused: Counter[tuple[str, str]] = Counter()

    pending: dict[str, tuple[str, str]] = {}             # task -> (from, to)
    trajectory: dict[str, list[str]] = defaultdict(list)
    held_since: dict[str, int] = {}
    hold_time: Counter[str] = Counter()

    for e in ev:
        a, t = e["actor"], e["type"]
        if t == "handoff_offered":
            offered[a] += 1
            attempted[(a, e["to"])] += 1
            pending[e["task"]] = (a, e["to"])
        elif t == "handoff_accepted":
            accepted[a] += 1
            src = e.get("from") or (pending.get(e["task"], (None, None))[0])
            if src:
                edges[(src, a)] += 1
            trajectory[e["task"]].append(a)
        elif t == "handoff_rejected":
            rejected[a] += 1
            src = e.get("from")
            if src:
                refused[(src, a)] += 1
        elif t == "transfer":
            # swarm：单方面交棒，必然成功，没有拒绝这回事
            offered[a] += 1
            attempted[(a, e["to"])] += 1
            edges[(a, e["to"])] += 1
            accepted[e["to"]] += 1
            trajectory.setdefault("swarm_chain", []).append(e["to"])
        elif t == "assign":
            # team：中央分派，worker 不能拒
            offered[a] += 1
            attempted[(a, e["to"])] += 1
            edges[(a, e["to"])] += 1
            accepted[e["to"]] += 1
            trajectory[e["task"]].append(e["to"])
        elif t == "submit_back":
            # team：有调用栈，活会交回去
            returned[a] += 1
            if e.get("to"):
                edges[(a, e["to"])] += 1
                trajectory[e["task"]].append(e["to"])
        elif t == "entry_assigned":
            trajectory[e["task"]].append(a)
            held_since[e["task"]] = e["tick"]
        elif t == "task_returned":
            returned[a] += 1
            if e.get("to"):
                edges[(a, e["to"])] += 1
        elif t == "claim":
            claims[a] += 1
            trajectory[e["task"]].append(a)
            held_since[e["task"]] = e["tick"]
        elif t == "task_split":
            splits[a] += 1
            subtasks[a] += len(e.get("children", []))
        elif t == "work_logged":
            works[a] += 1
        elif t == "artifact_posted":
            artifacts[a] += 1
        elif t == "task_completed":
            completes[a] += 1
            if e["task"] in held_since:
                hold_time[e["task"]] = e["tick"] - held_since[e["task"]]
        elif t == "message_sent":
            messages[a] += 1

    # 贡献图：谁的产出被谁采纳。和交接图是两张独立的图——
    # 上次 16 人 live 交接图全空，但贡献确实在流动，只是没被记下来。
    credit: Counter[tuple[str, str]] = Counter()   # 来源作者 → 采纳者
    cited_by = Counter()      # 被别人采纳了几次
    cites = Counter()         # 采纳了别人几次
    no_source = Counter()     # 独立产出（没声明来源）
    for e in ev:
        if e["type"] != "artifact_posted":
            continue
        srcs = e.get("sources") or []
        if not srcs:
            no_source[e["actor"]] += 1
        for s_ in srcs:
            credit[(s_, e["actor"])] += 1
            cited_by[s_] += 1
            cites[e["actor"]] += 1

    bids: dict[str, list[int]] = defaultdict(list)
    lost_bids: dict[str, list[int]] = defaultdict(list)
    for e in ev:
        if e["type"] == "claim_intent" and e.get("bid") is not None:
            bids[e["actor"]].append(e["bid"])
        if e["type"] == "claim_denied" and e.get("bid") is not None:
            lost_bids[e["actor"]].append(e["bid"])

    inbound = Counter()
    outbound = Counter()
    for (s, d), n in edges.items():
        outbound[s] += n
        inbound[d] += n

    rows = []
    for a in agents:
        att = sum(n for (s, _), n in attempted.items() if s == a)
        ok = sum(n for (s, _), n in edges.items() if s == a)
        rows.append({
            "agent": a,
            "发起交接": offered[a],
            "被接受": ok,
            "接受率": round(ok / att, 2) if att else None,
            "接下任务": accepted[a],
            "拒收": rejected[a],
            "退回": returned[a],
            "认领": claims[a],
            "拆解": splits[a],
            "拆出子任务": subtasks[a],
            "产出": artifacts[a],
            "推进记录": works[a],
            "完成": completes[a],
            "发消息": messages[a],
            "入度": inbound[a],
            "出度": outbound[a],
            "平均出价": round(sum(bids[a]) / len(bids[a]), 1) if bids[a] else None,
            "被采纳": cited_by[a],
            "采纳他人": cites[a],
            "独立产出": no_source[a],
        })

    isolated = [a for a in agents if inbound[a] == 0 and outbound[a] == 0]
    never_received = [a for a in agents if inbound[a] == 0]
    # 全是 0 的时候 max() 会随便挑一个字母序最靠前的，报出来是假信息
    hub = max(agents, key=lambda a: inbound[a] + outbound[a], default=None)
    if hub is not None and inbound[hub] + outbound[hub] == 0:
        hub = None

    return {
        "run": run_dir.name,
        "mode": cfg.get("mode", "?"),
        "checkpoints": cps,
        "agents": agents,
        "events": len(ev),
        "ticks": max((e["tick"] for e in ev), default=0),
        "per_agent": rows,
        "edges": [{"from": s, "to": d, "n": n} for (s, d), n in edges.most_common()],
        "refused_edges": [{"from": s, "to": d, "n": n} for (s, d), n in refused.most_common()],
        "trajectories": {k: v for k, v in trajectory.items()},
        "hub": hub,
        "never_received": never_received,
        "isolated": isolated,
        "credit_edges": [{"from": a, "to": b, "n": n} for (a, b), n in credit.most_common()],
        "credit_total": sum(credit.values()),
        "handoff_total": sum(edges.values()),
        "reject_total": sum(rejected.values()),
        "leadership": leadership(ev, agents),
    }


def report(s: dict[str, Any]) -> str:
    out = [f"== {s['run']} ==  模式 {s['mode']}",
           f"{len(s['agents'])} 个 agent，{s['ticks']} 轮，{s['events']} 条事件",
           f"成功交接 {s['handoff_total']} 次，拒收 {s['reject_total']} 次"]

    if s["handoff_total"] == 0:
        out.append("\n⚠ 一次交接都没有发生。要么任务太容易一个人做完，"
                   "要么行动力上限没卡住，要么 agent 没理解可以交接。这是最需要先排除的失败模式。")
    if s["mode"] == "swarm" and s["reject_total"] == 0:
        out.append("（swarm 模式下拒收恒为 0 —— 这是结构决定的，不是观测结果。）")

    cols = ["agent", "发起交接", "被接受", "接下任务", "拒收", "认领", "平均出价",
            "产出", "被采纳", "采纳他人", "完成"]
    out.append("\n[每个 agent]")
    out.append("  " + " | ".join(c.ljust(6) for c in cols))
    for r in s["per_agent"]:
        out.append("  " + " | ".join(str(r.get(c, "")).ljust(6) for c in cols))

    if s["edges"]:
        out.append("\n[交接图（成功）]")
        for e in s["edges"]:
            out.append(f"  {e['from']} → {e['to']}  ×{e['n']}")
    if s["refused_edges"]:
        out.append("\n[被拒绝的交接]")
        for e in s["refused_edges"]:
            out.append(f"  {e['from']} ↛ {e['to']}  ×{e['n']}")

    cp = s.get("checkpoints") or {}
    if cp.get("scored"):
        out.append(f"\n[checkpoint {cp['got']}/{cp['total']}]")
        for c in cp["scored"]:
            out.append(f"  {'✓' if c['passed'] else '✗'} {c['desc']}")

    if s["credit_edges"]:
        out.append(f"\n[贡献图：谁的产出被谁采纳 · 共 {s['credit_total']} 次]")
        for e in s["credit_edges"]:
            out.append(f"  {e['from']} → {e['to']}  ×{e['n']}")
    else:
        out.append("\n[贡献图] 空 —— 没有人声明 builds_on。"
                   "可能是真的各做各的，也可能是 agent 漏填了。")

    out.append("\n枢纽：" + (s["hub"] or "无（没有任何交接边）"))
    if s["never_received"]:
        out.append(f"从没被交付过任务：{', '.join(s['never_received'])}")
    if s["isolated"]:
        out.append(f"完全孤立（没进也没出）：{', '.join(s['isolated'])}")

    if s["trajectories"]:
        out.append("\n[任务经手路径]")
        for t, path in s["trajectories"].items():
            out.append(f"  {t}: " + " → ".join(path))

    out.extend(report_leadership(s["leadership"]))
    return "\n".join(out)


def report_leadership(L: dict[str, Any]) -> list[str]:
    out = ["\n[带头信号 · 来自消息正文的关键词，逐条证据见 analysis.json → leadership.evidence]"]
    rows = [r for r in L["per_agent"]
            if r["发消息"] or r["被认可"] or r["被推举"] or r["自荐"]]
    rows.sort(key=lambda r: (-len(r["被认可"]), -r["派活句"], -len(r["被推举"])))
    cols = ["agent", "首轮次序", "根任务出价", "发消息", "群发", "自荐", "派活句",
            "被推举", "被认可", "被点名"]
    out.append("  " + " | ".join(c.ljust(6) for c in cols))
    for r in rows:
        cells = []
        for c in cols:
            v = r.get(c)
            if isinstance(v, list):
                v = len(v)
            cells.append(("" if v is None else str(v)).ljust(6))
        out.append("  " + " | ".join(cells))

    lead = L["emergent_leader"]
    if not lead:
        out.append("\n没有人被 2 个以上同事认可，看不出自发的带头者。")
        return out
    r = next(x for x in L["per_agent"] if x["agent"] == lead)
    out.append(f"\n自发带头者：{lead}")
    out.append(f"  被 {len(r['被认可'])} 人认可：{', '.join(r['被认可'])}")
    if r["点名派给"]:
        out.append(f"  点名派活给 {', '.join(r['点名派给'])}，"
                   f"其中回应了的：{', '.join(r['派活被回应']) or '无'}")
    out.append(f"  根任务：{L['root_holder'] or '—'} 认领，{L['root_closer'] or '—'} 关单")
    nom = L["most_nominated"]
    if nom and nom != lead:
        n = next(x for x in L["per_agent"] if x["agent"] == nom)
        out.append(f"  注意：被同事推举最多的是 {nom}（{', '.join(n['被推举'])}），"
                   f"不是 {lead}。带头者是自己站出来的，不是被推出来的。")
    if r["首轮次序"]:
        pos, total = map(int, r["首轮次序"].split("/"))
        if pos > total * 0.7:
            out.append(f"  混淆项：{lead} 第一轮是第 {pos}/{total} 个行动的。"
                       f"后发言的人能看到前面所有人的表态，带头可能部分来自次序，"
                       f"需要多跑几次或用 --neutral 对照排除。")
    return out


def main(argv: list[str] | None = None) -> int:
    argv = argv or sys.argv[1:]
    if not argv:
        root = Path(__file__).resolve().parent.parent / "runs"
        runs = sorted(d for d in root.iterdir()
                      if d.is_dir() and (d / "events.jsonl").exists())
        if not runs:
            print("runs/ 下没有任何 rollout。", file=sys.stderr)
            return 1
        run_dir = runs[-1]
    else:
        run_dir = Path(argv[0])

    s = analyze(run_dir)
    print(report(s))
    (run_dir / "analysis.json").write_text(
        json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已写入 {run_dir / 'analysis.json'}（3D 场景直接读这个）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
