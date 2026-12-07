"""用当前的判分逻辑，把已经跑完的 entcollab run 重新打一遍分。

判分只看 artifacts 和 events，都在磁盘上，所以改了判分规则不用重跑 LLM。
会就地覆盖 checkpoints.json。

    .venv/bin/python -m sim.rescore            # 看看会变成什么，不写
    .venv/bin/python -m sim.rescore --write    # 真的写回去
"""
from __future__ import annotations

import argparse
import json
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"


def rescore_dir(d: Path) -> tuple[dict, dict] | None:
    cfg = d / "config.json"
    if not cfg.exists():
        return None
    c = json.loads(cfg.read_text(encoding="utf-8"))
    if c.get("scenario") != "entcollab_approval" or not c.get("case"):
        return None

    from .entcollab import scenario_for
    b = scenario_for(c["case"]).build(c["cast"])

    ev = d / "events.jsonl"
    events = [json.loads(l) for l in ev.open(encoding="utf-8")] if ev.exists() else []

    # 必须按 artifact_posted 的事件序重建，不能按文件名排序：
    # artifact id 是随机的（A_3b21… 排在 A_dc75… 前面，实际却是后发的），
    # 而判分规则是「认最后一次表态」，顺序错了分就错。
    # 标题也从事件里取——线上判分看的是 title + content。
    adir = d / "artifacts"
    arts = {}
    for e in events:
        if e.get("type") != "artifact_posted":
            continue
        aid = e.get("artifact")
        f = adir / f"{aid}.md"
        if aid and f.exists():
            arts[aid] = types.SimpleNamespace(
                title=e.get("title", aid), content=f.read_text(encoding="utf-8"))
    ctx = types.SimpleNamespace(world=types.SimpleNamespace(artifacts=arts), events=events)

    scored = []
    for cp in b.checkpoints:
        try:
            ok = bool(cp.fn(ctx))
        except Exception as e:                      # noqa: BLE001
            ok = False
            print(f"  {d.name} / {cp.id} 评估出错：{type(e).__name__}: {e}")
        scored.append({"id": cp.id, "desc": cp.desc, "passed": ok})

    new = {"scored": scored, "got": sum(s["passed"] for s in scored), "total": len(scored)}
    cpf = d / "checkpoints.json"
    old = json.loads(cpf.read_text(encoding="utf-8")) if cpf.exists() else {}
    return old, new


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="写回 checkpoints.json")
    args = ap.parse_args(argv)

    changed = n = 0
    for d in sorted(RUNS.glob("*/")):
        r = rescore_dir(d)
        if not r:
            continue
        old, new = r
        n += 1
        if old.get("got") != new["got"] or len(old.get("scored", [])) != new["total"]:
            changed += 1
            print(f"{d.name}: {old.get('got','?')}/{old.get('total','?')} "
                  f"-> {new['got']}/{new['total']}")
        if args.write:
            (d / "checkpoints.json").write_text(
                json.dumps(new, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n{n} 个 run，分数有变的 {changed} 个。" + ("已写回。" if args.write else "没写（加 --write）。"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
