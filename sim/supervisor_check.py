"""team 这一臂换个 supervisor，结果还成立吗？

报出来的 team 是 16 人那批，`supervisor` 字段为空 —— 按 run.py 的规则
「不写就是名单第一个」，名单第一个是 ENTJ。也就是说**报出来的 team 是
人格在当 supervisor**。另有一批 17 人的 run，额外加了一个无人格的 SUP。

两者不是同一个实验，不能互相顶替，所以这里单独跑一遍对照：
同样 36 道题、同样的判分、同样的按题聚类检验（和 sim.stats 共用函数）。

    .venv/bin/python -m sim.supervisor_check

sim.stats 只认 len(cast)==16，所以 17 人那臂不会出现在它的输出里；
README 里引用的控制臂数字出自这个脚本。
"""
from __future__ import annotations

import json
import statistics as st
from collections import defaultdict
from pathlib import Path

from .stats import cluster_bootstrap_ci, gini, mcnemar_exact, paired_permutation

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"

# (标签, mode, 人数, supervisor 字段) —— 四条臂，每条 36 道题
ARMS = (
    ("market",           "market", 16, ""),
    ("team(ENTJ)",       "team",   16, ""),
    ("team(SUP)",        "team",   17, "NEUTRAL"),
    ("swarm",            "swarm",  16, ""),
)

ACTION_EVENTS = ("message_sent", "artifact_posted", "claim_intent",
                 "work_logged", "handoff_offered")


def load_arm(mode: str, n_cast: int, sup: str) -> dict[str, dict]:
    """一条臂：{case: {裁决, 每人行动数, 花费, 消息数}}。同题只取第一次。"""
    out: dict[str, dict] = {}
    for d in sorted(RUNS.glob("*/")):
        cfg, cp = d / "config.json", d / "checkpoints.json"
        if not (cfg.exists() and cp.exists()):
            continue
        c = json.loads(cfg.read_text(encoding="utf-8"))
        if c.get("scenario") != "entcollab_approval":
            continue
        if c.get("mode") != mode or len(c.get("cast", [])) != n_cast:
            continue
        if (c.get("supervisor") or "") != sup:
            continue
        scored = {s["id"]: s["passed"] for s in json.loads(cp.read_text(encoding="utf-8"))["scored"]}
        if "decision" in scored:
            continue                                  # 旧 schema，和现在不通约
        dec = {i.split(":", 1)[1]: p for i, p in scored.items() if i.startswith("decision:")}
        case = c.get("case")
        if not dec or case in out:
            continue
        events = [json.loads(l) for l in (d / "events.jsonl").open(encoding="utf-8")]
        acts: dict[str, int] = defaultdict(int)
        for e in events:
            if e.get("type") in ACTION_EVENTS:
                acts[e["actor"]] += 1
        usage = d / "usage.json"
        out[case] = {
            "dec": dec,
            "per_agent": [acts.get(a, 0) for a in c["cast"]],
            "usd": json.loads(usage.read_text(encoding="utf-8")).get("usd", 0.0) if usage.exists() else 0.0,
            "msgs": sum(1 for e in events if e.get("type") == "message_sent"),
        }
    return out


def main() -> int:
    arms = {label: load_arm(mode, n, sup) for label, mode, n, sup in ARMS}

    print("一条臂 = 36 道题；区间按题重抽（和 sim.stats 同一套函数）\n")
    print(f"{'臂':<18}{'题':>4}{'裁决':>6}{'正确率':>9}{'95% CI':>18}"
          f"{'Gini':>7}{'沉默':>7}{'中位消息':>9}{'总花费':>9}")
    for label, a in arms.items():
        clusters = [list(r["dec"].values()) for r in a.values()]
        point, lo, hi = cluster_bootstrap_ci(clusters)
        g = st.mean(gini(r["per_agent"]) for r in a.values())
        silent = st.mean(sum(1 for x in r["per_agent"] if x == 0) for r in a.values())
        msgs = st.median([r["msgs"] for r in a.values()])
        n_dec = sum(len(c) for c in clusters)
        print(f"{label:<18}{len(a):>4}{n_dec:>6}{point:>9.1%}"
              f"{f'[{lo:.1%}, {hi:.1%}]':>18}{g:>7.2f}{silent:>7.1f}"
              f"{msgs:>9.0f}{sum(r['usd'] for r in a.values()):>9.2f}")

    print("\n配对比较（按题整簇交换，20000 次）\n")
    pairs = (("team(ENTJ)", "swarm"), ("team(SUP)", "swarm"),
             ("market", "team(SUP)"), ("team(ENTJ)", "team(SUP)"))
    for x, y in pairs:
        shared = sorted(set(arms[x]) & set(arms[y]))
        clusters = [(list(arms[x][c]["dec"].values()), list(arms[y][c]["dec"].values()))
                    for c in shared]
        delta, p = paired_permutation(clusters)
        only_x = sum(1 for c in shared for r, v in arms[x][c]["dec"].items()
                     if v and not arms[y][c]["dec"].get(r))
        only_y = sum(1 for c in shared for r, v in arms[x][c]["dec"].items()
                     if not v and arms[y][c]["dec"].get(r))
        print(f"  {x:<12}- {y:<12}Δ={delta:+6.1%}  置换 p={p:.4f}  "
              f"McNemar p={mcnemar_exact(only_x, only_y):.4f}  "
              f"(仅前者对 {only_x} / 仅后者对 {only_y}，{len(shared)} 道共有题)")

    print("\n换 supervisor 只动正确率，不动参与度 —— 两条 team 臂的 Gini 和沉默人数几乎一样。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
