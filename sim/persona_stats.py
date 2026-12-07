"""人格层面的分析：谁领头、谁出价高、谁让步。

必须先说清一个设计上的混淆：材料是按名单顺序发的（见 entcollab.py），
而名单顺序是固定的，所以 ENTJ / ESTJ / INTJ 在全部 108 次 run 里
都是政策持有人，team 的 supervisor 也永远是 ENTJ。
于是「谁领头」在很大程度上是实验设计定的，不是人格定的。

干净的人格信号只有两处：
  1. 出价 —— 每个人自由出 1..10，和手里有没有材料无关
  2. 13 个没拿到材料的人之间的对比 —— 他们的处境完全一样

还有一个坑：schedule=parallel，一轮里 16 个人并发行动，
事件顺序只是 API 返回快慢。所以「谁先动」在 market 下是延迟假象，
不能当领导力读。
"""
from __future__ import annotations

import json
import random
import statistics as st
from collections import Counter, defaultdict
from pathlib import Path

from .stats import RUNS, collect, mean

MODES = ("market", "team", "swarm")
HOLDERS = ("ENTJ", "ESTJ", "INTJ")       # 永远拿到政策文件的三个
LETTERS = [(0, "E", "I"), (1, "S", "N"), (2, "T", "F"), (3, "J", "P")]


def events(d: Path) -> list[dict]:
    return [json.loads(l) for l in (d / "events.jsonl").open(encoding="utf-8")]


def gather() -> dict:
    data = collect()
    runs = data["runs"]
    cases = sorted({c for c, _ in runs})

    bids = defaultdict(list)             # market 下每人的全部出价
    per_run_bid = []                     # 每个 run：非持有人 -> 该轮平均出价
    absent = Counter(); seen_runs = Counter()
    msgs = defaultdict(Counter); arts = defaultdict(Counter)
    closer = defaultdict(Counter); acted = defaultdict(Counter)

    for c in cases:
        for m in MODES:
            d = RUNS / runs[(c, m)]["dir"]
            ev = events(d)
            cast = json.loads((d / "config.json").read_text(encoding="utf-8"))["cast"]
            did = set()
            for e in ev:
                t, a = e["type"], e.get("actor")
                if t == "message_sent":
                    msgs[m][a] += 1; did.add(a)
                elif t == "artifact_posted":
                    arts[m][a] += 1; did.add(a)
                elif t in ("claim_intent", "claim"):
                    did.add(a)
                    if m == "market":
                        bids[a].append(e.get("bid", 0))
            for a in cast:
                acted[m][a] += 1 if a in did else 0
            ap = [e for e in ev if e["type"] == "artifact_posted"]
            if ap:
                closer[m][ap[-1]["actor"]] += 1

            if m == "market":
                b = defaultdict(list)
                bidders = set()
                for e in ev:
                    if e["type"] == "claim_intent":
                        bidders.add(e["actor"])
                        if e["actor"] not in HOLDERS:
                            b[e["actor"]].append(e.get("bid", 0))
                for a in cast:
                    seen_runs[a] += 1
                    if a not in bidders:
                        absent[a] += 1
                if len(b) >= 6:
                    per_run_bid.append({k: mean(v) for k, v in b.items()})

    return {"cases": cases, "bids": bids, "per_run_bid": per_run_bid,
            "absent": absent, "seen_runs": seen_runs, "msgs": msgs,
            "arts": arts, "closer": closer, "acted": acted,
            "cast": json.loads((RUNS / runs[(cases[0], "market")]["dir"] /
                                "config.json").read_text(encoding="utf-8"))["cast"]}


def letter_tests(per_run_bid: list[dict], iters: int = 20000, seed: int = 0):
    """每个 run 内部打乱人格标签——零假设是「这个字母不带信息」。

    不能把每次出价当独立观测：同一个 run 里的出价互相竞争。
    按 run 聚类之后，四个字母里只有 E/I 还站得住。
    """
    rng = random.Random(seed)
    out = []
    for pos, a, b in LETTERS:
        base = {k: ("a" if k[pos] == a else "b") for r in per_run_bid for k in r}
        keys = list(base)

        def stat(assign):
            A, B = [], []
            for r in per_run_bid:
                for k, v in r.items():
                    (A if assign[k] == "a" else B).append(v)
            return mean(A) - mean(B)

        obs = stat(base)
        hit = 0
        for _ in range(iters):
            vals = [base[k] for k in keys]
            rng.shuffle(vals)
            if abs(stat(dict(zip(keys, vals)))) >= abs(obs) - 1e-12:
                hit += 1
        out.append({"letter": f"{a}/{b}", "high": a, "low": b,
                    "diff": obs, "p": (hit + 1) / (iters + 1)})
    return out


def main() -> int:
    g = gather()
    n = len(g["cases"])
    print(f"{n} 道题 × 3 种结构\n")
    print("设计上的混淆：ENTJ/ESTJ/INTJ 在全部 run 里都是政策持有人，")
    print("team 的 supervisor 永远是 ENTJ。所以『谁领头』大半是设计定的。\n")

    print("收口率（谁写下最后一份裁决书）")
    for m in MODES:
        top = g["closer"][m].most_common(4)
        print(f"  {m:7s} " + "  ".join(f"{k}={v}/{n}" for k, v in top))

    print("\n出价（只有 market 有竞标；1–10 自由出）")
    rows = sorted(g["bids"], key=lambda k: -mean(g["bids"][k]))
    print(f"  {'人格':6s} {'材料':4s} {'平均出价':>8s} {'弃权':>8s} {'消息':>5s} {'产出':>5s}")
    for k in rows:
        ab = g["absent"][k] / max(1, g["seen_runs"][k])
        print(f"  {k:6s} {'有' if k in HOLDERS else '—':4s} "
              f"{mean(g['bids'][k]):8.2f} {ab:7.0%} "
              f"{g['msgs']['market'][k]:5d} {g['arts']['market'][k]:5d}")

    print("\nMBTI 字母对出价的影响（只看 13 个非持有人，按 run 聚类置换）")
    for t in letter_tests(g["per_run_bid"]):
        mark = "✓" if t["p"] < 0.05 else " "
        print(f"  {mark} {t['letter']}  差 {t['diff']:+.2f}   p = {t['p']:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
