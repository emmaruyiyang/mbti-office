"""汇总 EntCollab approval 全量扫的结果，按结构对照。

    .venv/bin/python -m sim.sweep_report
    .venv/bin/python -m sim.sweep_report --csv runs/entcollab_sweep.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics as st
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
MODES = ("market", "team", "swarm")


def collect(agents: int = 0) -> list[dict]:
    rows = []
    for d in sorted(RUNS.glob("*/")):
        cfg, cp = d / "config.json", d / "checkpoints.json"
        if not (cfg.exists() and cp.exists()):
            continue
        c = json.loads(cfg.read_text(encoding="utf-8"))
        if c.get("scenario") != "entcollab_approval":
            continue
        k = json.loads(cp.read_text(encoding="utf-8"))
        uf = d / "usage.json"
        u = json.loads(uf.read_text(encoding="utf-8")) if uf.exists() else {}
        ev = d / "events.jsonl"
        evs = [json.loads(l) for l in ev.open(encoding="utf-8")] if ev.exists() else []

        scored = {s["id"]: s["passed"] for s in k["scored"]}
        # 早期的 run 用的是单条 "decision"（全角色对了才算一分），
        # 和现在每角色一条的算法不通约，混在一起会把正确率算歪，直接跳过。
        if "decision" in scored:
            continue
        dec = {i: p for i, p in scored.items() if i.startswith("decision:")}
        if agents and len(c.get("cast", [])) != agents:
            continue
        rows.append({
            "dir": d.name,
            "case": c.get("case"),
            "mode": c.get("mode"),
            "agents": len(c.get("cast", [])),
            "got": k["got"], "total": k["total"],
            # 裁决单独拎出来：引用对了但档位判错，和两样都错，不是一回事
            "dec_ok": sum(dec.values()), "dec_n": len(dec),
            "citations": scored.get("citations"),
            "coverage": scored.get("coverage"),
            "calls": u.get("calls", 0), "usd": u.get("usd", 0.0),
            "ticks": max([e.get("tick", 0) for e in evs] + [0]),
            "msgs": sum(1 for e in evs if e.get("type") == "message_sent"),
            "handoffs": sum(1 for e in evs if e.get("type") == "handoff_accepted"),
            "actors": len({e.get("actor") for e in evs
                           if e.get("type") in ("message_sent", "artifact_posted")}),
        })
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="")
    ap.add_argument("--agents", type=int, default=16,
                    help="只统计这个人数的 run（0=全要）。人数不同的 run 不可比。")
    args = ap.parse_args(argv)

    rows = collect(args.agents)
    if not rows:
        print("还没有 entcollab 的 run。")
        return 1

    by = defaultdict(list)
    for r in rows:
        by[r["mode"]].append(r)

    print(f"共 {len(rows)} 次 rollout，覆盖 {len({r['case'] for r in rows})} 道题"
          + (f"（只算 {args.agents} 人的）" if args.agents else "") + "\n")
    head = (f"{'结构':6s} {'次数':>4s} {'裁决正确率':>10s} {'引用全对':>8s} "
            f"{'材料持有人都参与':>16s} {'中位轮数':>8s} {'中位消息':>8s} "
            f"{'中位调用':>8s} {'总花费':>8s}")
    print(head)
    print("-" * len(head))
    for m in MODES:
        rs = by.get(m)
        if not rs:
            continue
        dn = sum(r["dec_n"] for r in rs)
        print(f"{m:6s} {len(rs):>4d} "
              f"{sum(r['dec_ok'] for r in rs) / max(1, dn):>9.0%} "
              f"{sum(1 for r in rs if r['citations']) / len(rs):>7.0%} "
              f"{sum(1 for r in rs if r['coverage']) / len(rs):>15.0%} "
              f"{st.median(r['ticks'] for r in rs):>8.0f} "
              f"{st.median(r['msgs'] for r in rs):>8.0f} "
              f"{st.median(r['calls'] for r in rs):>8.0f} "
              f"{sum(r['usd'] for r in rs):>7.2f}$")

    print(f"\n总花费 ${sum(r['usd'] for r in rows):.2f}")

    # 三种结构都跑过的题里，谁做对了别人做错的
    done = defaultdict(dict)
    for r in rows:
        done[r["case"]][r["mode"]] = r
    full = {c: v for c, v in done.items() if len(v) == len(MODES)}
    if full:
        print(f"\n三种结构都跑过的题：{len(full)} 道")
        split = [(c, {m: f"{v[m]['dec_ok']}/{v[m]['dec_n']}" for m in MODES})
                 for c, v in sorted(full.items())
                 if len({v[m]["dec_ok"] for m in MODES}) > 1]
        print(f"其中结构之间裁决结果有分歧的：{len(split)} 道")
        for c, d in split[:20]:
            print(f"  {c:18s} " + "  ".join(f"{m}={d[m]}" for m in MODES))

    if args.csv:
        p = ROOT / args.csv if not args.csv.startswith("/") else Path(args.csv)
        with p.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print(f"\n明细写到 {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
