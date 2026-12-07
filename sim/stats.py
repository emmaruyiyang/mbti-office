"""对 EntCollab approval 全量扫做统计分析。

设计是**配对**的：同样 36 道题、同样 16 个人格、同样的材料分配，
只换结构。所以能用配对检验，比独立样本的检验灵敏得多。

分析单位有两层，分开报，因为它们回答的问题不一样：
  - 角色裁决（case × role，共 ~79 个）：细，但同一道题里的几个角色不独立
  - 整题（case，共 36 道）：独立性好，但每题只有一个 0/1，信息少

同一道题里的角色共享案情和材料，所以角色层的检验必须按题聚类，
否则会把 79 当成 79 个独立观测，p 值假小。这里用**按题重抽的
cluster bootstrap**给区间，用**配对置换检验**给 p 值，两个都尊重聚类。

纯标准库实现。卡方在 df=2 时的尾概率正好是 exp(-Q/2)，不需要数值库。
"""
from __future__ import annotations

import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
MODES = ("market", "team", "swarm")

# 裁决的严格程度，用来判断答错时是「过严」还是「过松」
SEVERITY = {"approve": 0, "require_docs": 1, "require_preapproval": 2, "reject": 3}


# ---------------------------------------------------------------- 基础统计

def mean(xs: list[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def gini(xs: list[float]) -> float:
    """0 = 人人出力一样，1 = 全压在一个人身上。"""
    xs = sorted(x for x in xs)
    n, s = len(xs), sum(xs)
    if n == 0 or s == 0:
        return 0.0
    cum = sum((i + 1) * x for i, x in enumerate(xs))
    return (2 * cum) / (n * s) - (n + 1) / n


def entropy_norm(xs: list[float]) -> float:
    """行动量分布的归一化熵，1 = 完全均摊。"""
    s = sum(xs)
    if s <= 0:
        return 0.0
    ps = [x / s for x in xs if x > 0]
    if len(ps) <= 1:
        return 0.0
    h = -sum(p * math.log(p) for p in ps)
    return h / math.log(len(xs))


def chi2_sf_df2(q: float) -> float:
    """df=2 的卡方尾概率，闭式解。"""
    return math.exp(-q / 2) if q > 0 else 1.0


def mcnemar_exact(b: int, c: int) -> float:
    """配对二分的精确检验（双尾符号检验）。b、c 是两种不一致的格子。"""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n)
    return min(1.0, 2 * tail)


def cochran_q(rows: list[list[int]]) -> tuple[float, float]:
    """k 个配对条件下的二分结果是否有差异。rows[i] = 第 i 个观测在 k 个条件下的 0/1。"""
    k = len(rows[0])
    n = len(rows)
    col = [sum(r[j] for r in rows) for j in range(k)]
    row = [sum(r) for r in rows]
    tot = sum(row)
    denom = k * tot - sum(x * x for x in row)
    if denom == 0:
        return 0.0, 1.0
    q = (k - 1) * (k * sum(c * c for c in col) - tot * tot) / denom
    return q, chi2_sf_df2(q) if k == 3 else float("nan")


def cluster_bootstrap_ci(clusters: list[list[int]], iters: int = 20000,
                         seed: int = 0) -> tuple[float, float, float]:
    """按簇重抽的自助区间。clusters[i] 是第 i 道题里的若干 0/1。"""
    rng = random.Random(seed)
    n = len(clusters)
    point = mean([x for c in clusters for x in c])
    draws = []
    for _ in range(iters):
        pick = [clusters[rng.randrange(n)] for _ in range(n)]
        flat = [x for c in pick for x in c]
        if flat:
            draws.append(mean(flat))
    draws.sort()
    lo = draws[int(0.025 * len(draws))]
    hi = draws[int(0.975 * len(draws)) - 1]
    return point, lo, hi


def paired_permutation(clusters: list[tuple[list[int], list[int]]],
                       iters: int = 20000, seed: int = 0) -> tuple[float, float]:
    """配对置换检验：按题整簇交换两种结构的标签。

    整簇交换而不是逐条交换，这样题内的相关性被保留下来，
    零假设才真的是「结构无效」而不是「所有观测互换都一样」。
    """
    rng = random.Random(seed)
    obs = mean([x for a, _ in clusters for x in a]) - mean([x for _, b in clusters for x in b])
    hit = 0
    for _ in range(iters):
        A, B = [], []
        for a, b in clusters:
            if rng.random() < 0.5:
                a, b = b, a
            A += a
            B += b
        if abs(mean(A) - mean(B)) >= abs(obs) - 1e-12:
            hit += 1
    return obs, (hit + 1) / (iters + 1)


# ---------------------------------------------------------------- 取数

def collect() -> dict:
    from .entcollab import load_tasks, _short

    truth = {}
    for t in load_tasks():
        truth[t["task_id"]] = {
            _short(k): v["decision"]
            for k, v in t["sub_task_list"][0]["ground_truth_approval_results"].items()
        }

    runs = {}
    for d in sorted(RUNS.glob("*/")):
        cfg, cp = d / "config.json", d / "checkpoints.json"
        if not (cfg.exists() and cp.exists()):
            continue
        c = json.loads(cfg.read_text(encoding="utf-8"))
        if c.get("scenario") != "entcollab_approval" or len(c.get("cast", [])) != 16:
            continue
        k = json.loads(cp.read_text(encoding="utf-8"))
        if any(s["id"] == "decision" for s in k["scored"]):
            continue                                   # 旧 schema
        case, mode = c.get("case"), c.get("mode")
        if (case, mode) in runs:                        # 同一组合只取第一次
            continue
        sc = {s["id"]: s["passed"] for s in k["scored"]}
        ev = [json.loads(l) for l in (d / "events.jsonl").open(encoding="utf-8")]
        uf = d / "usage.json"
        u = json.loads(uf.read_text(encoding="utf-8")) if uf.exists() else {}

        acts = Counter(e["actor"] for e in ev
                       if e.get("type") in ("message_sent", "artifact_posted",
                                            "claim_intent", "work_logged", "handoff_offered"))
        per_agent = [acts.get(a, 0) for a in c["cast"]]

        runs[(case, mode)] = {
            "dir": d.name, "case": case, "mode": mode,
            "roles": {i.split(":", 1)[1]: p for i, p in sc.items() if i.startswith("decision:")},
            "citations": sc.get("citations"), "coverage": sc.get("coverage"),
            "usd": u.get("usd", 0.0), "calls": u.get("calls", 0),
            "msgs": sum(1 for e in ev if e.get("type") == "message_sent"),
            "ticks": max([e.get("tick", 0) for e in ev] + [0]),
            "per_agent": per_agent,
            "silent": sum(1 for x in per_agent if x == 0),
            "gini": gini(per_agent), "entropy": entropy_norm(per_agent),
        }
    return {"truth": truth, "runs": runs}


def predicted_decisions(run_dir: Path, roles: list[str]) -> dict[str, str | None]:
    """把 agent 实际给出的裁决解析出来，用的是和判分同一套规则。

    顺序必须按 artifact_posted 的事件序（artifact id 是随机的，
    文件名排序不是时间序），否则「认最后一次表态」会认错人。
    """
    import re
    from .entcollab import DECISIONS

    events = [json.loads(l) for l in (run_dir / "events.jsonl").open(encoding="utf-8")]
    parts = []
    for e in events:
        if e.get("type") != "artifact_posted":
            continue
        f = run_dir / "artifacts" / f"{e.get('artifact')}.md"
        if f.exists():
            parts.append(e.get("title", "") + "\n" + f.read_text(encoding="utf-8"))
    txt = "\n".join(parts)

    out = {}
    for role in roles:
        hits = re.findall(rf"{role}[\w_]*\s*[:：]\s*`?([a-z_]+)", txt, re.I)
        hits = [h.lower() for h in hits if h.lower() in DECISIONS]
        out[role] = hits[-1] if hits else None
    return out


# ---------------------------------------------------------------- 报告

def paired_clusters(runs: dict, m1: str, m2: str) -> list[tuple[list[int], list[int]]]:
    """按题聚类的配对数据：每道题给出两种结构下各自的角色裁决 0/1。"""
    out = []
    for case in sorted({c for c, _ in runs}):
        a, b = runs.get((case, m1)), runs.get((case, m2))
        if not (a and b):
            continue
        roles = sorted(set(a["roles"]) & set(b["roles"]))
        out.append(([int(a["roles"][r]) for r in roles],
                    [int(b["roles"][r]) for r in roles]))
    return out


def main() -> int:
    d = collect()
    runs, truth = d["runs"], d["truth"]
    cases = sorted({c for c, _ in runs})
    print(f"配对设计：{len(cases)} 道题 × {len(MODES)} 种结构，每格 1 次 run\n")

    # A 正确率 + 按题聚类的自助区间
    print("【A】角色裁决正确率（95% 置信区间按题重抽，尊重题内相关）")
    clus = {m: [[int(runs[(c, m)]["roles"][r]) for r in sorted(runs[(c, m)]["roles"])]
                for c in cases if (c, m) in runs] for m in MODES}
    for m in MODES:
        n = sum(len(c) for c in clus[m])
        p, lo, hi = cluster_bootstrap_ci(clus[m])
        print(f"  {m:7s} {p:6.1%}  [{lo:.1%}, {hi:.1%}]   n={n} 条角色裁决")

    # B 三组整体是否有差异
    rows = []
    for c in cases:
        for r in sorted(runs[(c, MODES[0])]["roles"]):
            if all((c, m) in runs and r in runs[(c, m)]["roles"] for m in MODES):
                rows.append([int(runs[(c, m)]["roles"][r]) for m in MODES])
    q, p = cochran_q(rows)
    print(f"\n【B】三种结构整体是否有差异（Cochran's Q，{len(rows)} 条配对）")
    print(f"  Q = {q:.2f}, p = {p:.4f}"
          + ("  ——同一题的几个角色不独立，这个 p 偏小，看 C 的置换检验为准"))

    # C 两两比较
    print("\n【C】两两配对比较（置换检验按题整簇交换；McNemar 为精确双尾）")
    for i, m1 in enumerate(MODES):
        for m2 in MODES[i + 1:]:
            cl = paired_clusters(runs, m1, m2)
            diff, pperm = paired_permutation(cl)
            flat = [(x, y) for a, b in cl for x, y in zip(a, b)]
            b_ = sum(1 for x, y in flat if x == 1 and y == 0)
            c_ = sum(1 for x, y in flat if x == 0 and y == 1)
            pmc = mcnemar_exact(b_, c_)
            # 差值的自助区间
            rng = random.Random(7)
            draws = []
            for _ in range(20000):
                pick = [cl[rng.randrange(len(cl))] for _ in range(len(cl))]
                A = [x for a, _ in pick for x in a]
                B = [x for _, b in pick for x in b]
                draws.append(mean(A) - mean(B))
            draws.sort()
            lo, hi = draws[500], draws[-501]
            print(f"  {m1:7s} - {m2:7s}  Δ={diff:+6.1%}  [{lo:+.1%}, {hi:+.1%}]  "
                  f"置换 p={pperm:.4f}  McNemar p={pmc:.4f}  (仅 {m1} 对 {b_} / 仅 {m2} 对 {c_})")

    # D 答错时错在哪个方向
    print("\n【D】答错时的方向（严格程度：approve < require_docs < require_preapproval < reject）")
    for m in MODES:
        over = under = other = nores = ok = 0
        for c in cases:
            r = runs[(c, m)]
            pred = predicted_decisions(RUNS / r["dir"], list(r["roles"]))
            for role in r["roles"]:
                want, got = truth[c][role], pred[role]
                if got is None:
                    nores += 1
                elif got == want:
                    ok += 1
                elif want in SEVERITY and got in SEVERITY:
                    if SEVERITY[got] > SEVERITY[want]:
                        over += 1
                    else:
                        under += 1
                else:
                    other += 1
        wrong = over + under + other + nores
        print(f"  {m:7s} 错 {wrong:3d} 条：过严 {over:3d} ({over/max(1,wrong):.0%})  "
              f"过松 {under:3d} ({under/max(1,wrong):.0%})  其他 {other}  没给裁决 {nores}")

    # E 参与度
    print("\n【E】参与集中度（16 人在场；Gini 0=均摊 1=独揽）")
    for m in MODES:
        rs = [runs[(c, m)] for c in cases]
        print(f"  {m:7s} Gini {mean([r['gini'] for r in rs]):.2f}   "
              f"归一化熵 {mean([r['entropy'] for r in rs]):.2f}   "
              f"全程沉默 {mean([r['silent'] for r in rs]):4.1f} 人   "
              f"中位消息 {sorted(r['msgs'] for r in rs)[len(rs)//2]:3d}")

    # F 代价
    print("\n【F】代价")
    for m in MODES:
        rs = [runs[(c, m)] for c in cases]
        corr = sum(sum(r["roles"].values()) for r in rs)
        tot = sum(r["usd"] for r in rs)
        print(f"  {m:7s} 共 ${tot:5.2f}   每条正确裁决 ${tot/max(1,corr):.3f}   "
              f"中位调用 {sorted(r['calls'] for r in rs)[len(rs)//2]:3d}")

    # G 题目难度
    print("\n【G】题目难度：三种结构都做对 / 都做错的题")
    allok = sum(1 for c in cases if all(all(runs[(c, m)]["roles"].values()) for m in MODES))
    allbad = sum(1 for c in cases
                 if all(not any(runs[(c, m)]["roles"].values()) for m in MODES))
    print(f"  三种都全对 {allok} 道；三种都全错 {allbad} 道；"
          f"其余 {len(cases)-allok-allbad} 道结构之间有分歧")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
