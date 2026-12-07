"""3×36 局 entcollab_approval 的交接图 + 「到底是几个人完成的」。

选取规则和 sim/stats.py 完全一致：scenario=entcollab_approval、cast 恰好 16 人、
新版判分 schema、同一 (case, mode) 只取第一次。结果是 36 道题 × 3 种结构 = 108 局。
注意 team 取的是 16 人那一批（supervisor = ENTJ 本人，不是无人格 SUP）。

两张图分开算，因为它们在三种结构里根本不是一回事：
  任务交接图   谁持有过这个任务 —— entry_assigned / assign / submit_back / transfer / claim
  信息流图     谁对谁说过话 —— message_sent 的 to 列表

「几个人完成的」给四层，层层收紧，都写进 data.json 方便抽查：
  在场      len(cast)，恒为 16
  发声      发过消息 / 出过价 / 登记过产出 / 记过工
  持有      任务真的到过他手上
  实质      产出作者 ∪ 最终产出里引用的规则号的最早提出人
实质那一层是关键：规则号只有持有人手里有，是不是真的用上了别人的材料，
看最终产出里那串编号最早是谁打出来的。编号对不上就只算作者一个人。
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
MODES = ("market", "team", "swarm")
MODE_CN = {"market": "市场", "team": "团队", "swarm": "蜂群"}

RULE_RE = re.compile(r"\b[A-Z]{3,5}-[A-Z0-9]{2,8}-\d{4}\b")
POLICY = ROOT / "data" / "entcollab" / "local_data" / "local_data"


def real_rule_ids() -> set[str]:
    """政策文档里真实存在的规则号。

    光靠正则会把案件号（RMDR-2026-0026 这种）也抓进来，
    于是「谁先打出这个编号」会认到一个只是复述案件号的旁观者身上，
    实质贡献人数被虚高。所以先把合法编号的全集读出来，只认这些。
    """
    out: set[str] = set()
    for role in ("finance", "legal", "procurement"):
        d = POLICY / f"{role}_approval_specialist" / "policy_docs"
        for f in sorted(d.glob("*.md")):
            out |= set(RULE_RE.findall(f.read_text(encoding="utf-8")))
    return out


RULE_IDS = real_rule_ids()
ACT_TYPES = ("message_sent", "artifact_posted", "claim_intent",
             "work_logged", "transfer", "claim")


def select() -> dict[tuple[str, str], Path]:
    out: dict[tuple[str, str], Path] = {}
    for d in sorted(RUNS.glob("*/")):
        cfg, cp = d / "config.json", d / "checkpoints.json"
        if not (cfg.exists() and cp.exists()):
            continue
        c = json.loads(cfg.read_text(encoding="utf-8"))
        if c.get("scenario") != "entcollab_approval" or len(c.get("cast", [])) != 16:
            continue
        k = json.loads(cp.read_text(encoding="utf-8"))
        if any(s["id"] == "decision" for s in k["scored"]):
            continue
        key = (c["case"], c["mode"])
        out.setdefault(key, d)
    return out


def analyze_run(d: Path) -> dict:
    c = json.loads((d / "config.json").read_text(encoding="utf-8"))
    k = json.loads((d / "checkpoints.json").read_text(encoding="utf-8"))
    ev = [json.loads(l) for l in (d / "events.jsonl").open(encoding="utf-8") if l.strip()]
    cast = c["cast"]
    sc = {s["id"]: s["passed"] for s in k["scored"]}

    # ---- 任务交接：谁持有过 ----
    custody: list[tuple[str, str, str]] = []     # (from, to, 怎么交的)
    holder: dict[str, str] = {}                  # task -> 当前持有人
    held: set[str] = set()
    for e in ev:
        t, a = e["type"], e.get("actor")
        if t == "entry_assigned":
            custody.append(("__world__", a, "entry"))
            holder[e["task"]] = a
            held.add(a)
        elif t == "claim":
            prev = holder.get(e["task"])
            custody.append((prev or "__world__", a, "claim"))
            holder[e["task"]] = a
            held.add(a)
        elif t == "assign":
            custody.append((a, e["to"], "assign"))
            holder[e["task"]] = e["to"]
            held.add(e["to"])
            held.add(a)
        elif t == "submit_back":
            custody.append((a, e["to"], "submit_back"))
            holder[e["task"]] = e["to"]
            held.add(e["to"])
        elif t == "transfer":
            custody.append((a, e["to"], "transfer"))
            held.add(a)
            held.add(e["to"])

    # ---- 信息流 ----
    msg: Counter = Counter()
    for e in ev:
        if e["type"] == "message_sent":
            for to in (e.get("to") or []):
                msg[(e["actor"], to)] += 1

    # ---- 发声 / 产出 ----
    spoke = {e["actor"] for e in ev if e["type"] in ACT_TYPES and e.get("actor") in cast}
    posters = [e["actor"] for e in ev if e["type"] == "artifact_posted"]
    acts = Counter(e["actor"] for e in ev if e["type"] in ACT_TYPES)

    holders = [h for h in cast if any(e.get("actor") == h and e["type"] == "material_given"
                                      for e in ev)]

    # ---- 规则号最早由谁打出来 ----
    first_rule: dict[str, str] = {}
    art_text: dict[str, str] = {}
    for e in ev:
        txt = ""
        if e["type"] == "message_sent":
            txt = e.get("body") or ""
        elif e["type"] == "artifact_posted":
            f = d / "artifacts" / f"{e['artifact']}.md"
            txt = (e.get("title", "") + "\n" + f.read_text(encoding="utf-8")) if f.exists() else ""
            art_text[e["artifact"]] = txt
        for r in RULE_RE.findall(txt):
            if r in RULE_IDS:
                first_rule.setdefault(r, e["actor"])

    # 判分看的是**全部产出拼起来**（sim/entcollab.py 的 arts(ctx)），
    # 不是最后一份。market 一局能发 3~4 份产出，只认最后一份会把
    # 前面那份法务裁决整个丢掉，实质人数算得偏低。这里和判分逐条对齐。
    all_txt = "\n".join(art_text[e["artifact"]] for e in ev
                        if e["type"] == "artifact_posted" and e["artifact"] in art_text)
    final = None
    for e in ev:
        if e["type"] == "artifact_posted":
            final = e
    cited = set(RULE_RE.findall(all_txt))
    final_rules = sorted(cited & RULE_IDS)
    # 案件号（RMDR-2026-0026 这种）形状和规则号一样，中段是年份。
    # 不剔掉的话每局都会被记成「编了个假规则号」。
    fake_rules = sorted(r for r in cited - RULE_IDS
                        if not re.fullmatch(r"\d{4}", r.split("-")[1])
                        or not r.split("-")[1].startswith(("19", "20")))

    authors = {e["actor"] for e in ev if e["type"] == "artifact_posted"}
    sources = {first_rule[r] for r in final_rules if first_rule.get(r) in cast}
    substantive = authors | sources
    # holders = cast[:n_roles+1]，最后一个拿的是提交材料不是政策，
    # 手上没有规则号，所以永远不可能靠「谁先打出编号」被认出来。
    # 政策持有人和证据持有人必须分开算，混在一起分母恒定多 1。
    policy_holders, ev_holder = holders[:-1], (holders[-1] if holders else None)
    holders_used = sorted(set(policy_holders) & sources)
    ev_acted = ev_holder in spoke if ev_holder else False

    dec = {i.split(":", 1)[1]: p for i, p in sc.items() if i.startswith("decision:")}
    return {
        "dir": d.name, "case": c["case"], "mode": c["mode"], "cast": cast,
        "material_holders": holders,
        "custody": custody, "msg": {f"{a}>{b}": n for (a, b), n in msg.items()},
        "acts": dict(acts),
        "n_present": len(cast),
        "n_spoke": len(spoke),
        "n_held": len(held & set(cast)),
        "n_posted": len(set(posters)),
        "n_substantive": len(substantive),
        "substantive": sorted(substantive),
        "final_author": final["actor"] if final else None,
        "final_rules": final_rules, "fake_rules": fake_rules,
        "subst_nonholder": sorted(substantive - set(holders)),
        "holders_used": holders_used, "policy_holders": policy_holders,
        "ev_holder": ev_holder, "ev_acted": ev_acted,
        "n_policy_holders": len(policy_holders), "n_policy_used": len(holders_used),
        "dec_ok": sum(dec.values()), "dec_n": len(dec),
        "citations": sc.get("citations"), "coverage": sc.get("coverage"),
        "got": k["got"], "total": k["total"],
        "msgs": sum(1 for e in ev if e["type"] == "message_sent"),
        "ticks": max([e.get("tick", 0) for e in ev] + [0]),
    }


def build() -> dict:
    sel = select()
    runs = {f"{case}|{mode}": analyze_run(d) for (case, mode), d in sel.items()}
    cases = sorted({r["case"] for r in runs.values()})

    per_mode = {}
    for m in MODES:
        rs = [r for r in runs.values() if r["mode"] == m]
        cust: Counter = Counter()
        entry: Counter = Counter()
        msg: Counter = Counter()
        for r in rs:
            for a, b, how in r["custody"]:
                if a == "__world__":
                    entry[b] += 1
                else:
                    cust[(a, b, how)] += 1
            for k, n in r["msg"].items():
                a, b = k.split(">")
                msg[(a, b)] += n
        n = len(rs)
        per_mode[m] = {
            "mode": m, "cn": MODE_CN[m], "n": n,
            "custody_edges": [{"from": a, "to": b, "how": h, "n": v}
                              for (a, b, h), v in cust.most_common()],
            "entry": dict(entry.most_common()),
            "msg_edges": [{"from": a, "to": b, "n": v} for (a, b), v in msg.most_common()],
            "handoff_per_run": sum(cust.values()) / n,
            "layers": {key: sum(r[key] for r in rs) / n
                       for key in ("n_present", "n_spoke", "n_held", "n_posted", "n_substantive",
                                            "n_policy_holders", "n_policy_used")},
            "ev_acted": sum(1 for r in rs if r["ev_acted"]) / n,
            "all_policy_used": sum(1 for r in rs
                                   if r["n_policy_used"] == r["n_policy_holders"]) / n,
            "subst_hist": dict(sorted(Counter(r["n_substantive"] for r in rs).items())),
            "held_hist": dict(sorted(Counter(r["n_held"] for r in rs).items())),
            "accuracy": sum(r["dec_ok"] for r in rs) / max(1, sum(r["dec_n"] for r in rs)),
            "dec_ok": sum(r["dec_ok"] for r in rs), "dec_n": sum(r["dec_n"] for r in rs),
            "coverage": sum(1 for r in rs if r["coverage"]) / n,
            "msgs": sum(r["msgs"] for r in rs) / n,
            "final_author": dict(Counter(r["final_author"] for r in rs).most_common()),
        }

    # 实质人数 × 正确率
    by_subst = {}
    for m in MODES:
        rs = [r for r in runs.values() if r["mode"] == m]
        g = defaultdict(lambda: [0, 0, 0])
        for r in rs:
            cell = g[r["n_substantive"]]
            cell[0] += r["dec_ok"]; cell[1] += r["dec_n"]; cell[2] += 1
        by_subst[m] = {str(k): {"ok": v[0], "n": v[1], "runs": v[2]} for k, v in sorted(g.items())}

    # 全量：实质人数 1 vs ≥2
    pooled = defaultdict(lambda: [0, 0, 0])
    for r in runs.values():
        key = "1" if r["n_substantive"] <= 1 else "2+"
        pooled[key][0] += r["dec_ok"]; pooled[key][1] += r["dec_n"]; pooled[key][2] += 1

    return {
        "cases": cases, "modes": MODES, "mode_cn": MODE_CN,
        "cast": next(iter(runs.values()))["cast"],
        "per_mode": per_mode, "runs": runs, "by_subst": by_subst,
        "pooled": {k: {"ok": v[0], "n": v[1], "runs": v[2]} for k, v in pooled.items()},
    }


def main() -> int:
    data = build()
    out = RUNS / "handoff"
    out.mkdir(exist_ok=True)
    (out / "data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    print(f"{len(data['runs'])} 局 = {len(data['cases'])} 道题 × 3 种结构"
          f"（entcollab_approval，cast=16，live sonnet-5.5）\n")
    head = f"{'结构':6s} {'局':>3s} {'在场':>5s} {'发声':>5s} {'持有':>5s} {'产出':>5s} {'实质':>5s} {'交接/局':>7s} {'消息/局':>7s} {'裁决正确率':>9s}"
    print(head); print("-" * 72)
    for m in MODES:
        p = data["per_mode"][m]; L = p["layers"]
        print(f"{p['cn']:6s} {p['n']:>3d} {L['n_present']:>5.1f} {L['n_spoke']:>5.1f} "
              f"{L['n_held']:>5.1f} {L['n_posted']:>5.1f} {L['n_substantive']:>5.2f} "
              f"{p['handoff_per_run']:>7.2f} {p['msgs']:>7.1f} {p['accuracy']:>8.0%}")
    print("\n实质人数的分布（多少局是几个人真干了活）")
    for m in MODES:
        p = data["per_mode"][m]
        print(f"  {p['cn']:6s} " + "  ".join(f"{k}人×{v}局" for k, v in p["subst_hist"].items()))
    print("\n实质人数 vs 裁决正确率（全部 108 局合并）")
    for k, v in data["pooled"].items():
        print(f"  {k:3s} 人：{v['ok']}/{v['n']} = {v['ok']/max(1,v['n']):.0%}（{v['runs']} 局）")
    print(f"\n写到 {out/'data.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
