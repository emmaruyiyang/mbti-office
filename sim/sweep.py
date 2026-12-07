"""把 EntCollab approval 的全部跨角色题，过一遍三种结构。

能断点续跑：已经跑过的 (题号, 结构) 组合直接跳过，所以中途 Ctrl-C
或者网关抽风都不用从头来。

用法：
    set -a; . ./.env; set +a
    .venv/bin/python -m sim.sweep                 # 全量
    .venv/bin/python -m sim.sweep --limit 3       # 先试 3 道
    .venv/bin/python -m sim.sweep --dry-run       # 只看要跑哪些
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
MODES = ("market", "team", "swarm")


def done_pairs() -> set[tuple[str, str, str]]:
    """已经跑过的 (case, mode, supervisor)。只认真的产出了 checkpoints 的。

    supervisor 进 key 是因为同一道题、同一个 team 结构，换个 supervisor
    就是另一组实验（无人格 SUP vs 名单第一个人格），不能互相顶替。
    market / swarm 没有 supervisor，这一位恒为空串，去重行为不变。
    """
    out = set()
    for d in RUNS.glob("*/"):
        cfg = d / "config.json"
        if not cfg.exists():
            continue
        try:
            c = json.loads(cfg.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if c.get("scenario") != "entcollab_approval":
            continue
        if not (d / "checkpoints.json").exists():
            continue       # 半截的 run 不算数，下次重跑
        mode = c.get("mode")
        sup = (c.get("supervisor") or "") if mode == "team" else ""
        out.add((c.get("case"), mode, sup))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="EntCollab approval 全量扫")
    ap.add_argument("--agents", type=int, default=16)
    ap.add_argument("--model", default="claude-sonnet-5-5")
    ap.add_argument("--provider", default="cs2680")
    ap.add_argument("--ticks", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 道题")
    ap.add_argument("--modes", default=",".join(MODES))
    ap.add_argument("--supervisor", default="",
                    help="仅对 team 生效，原样转给 sim.run。"
                         "NEUTRAL=额外加一个无人格 SUP；留空=名单第一个人格兼任")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    from .entcollab import list_cases
    cases = [c[0] for c in list_cases()]
    if args.limit:
        cases = cases[: args.limit]
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]

    skip = done_pairs()
    sup_of = lambda m: args.supervisor if m == "team" else ""
    todo = [(c, m) for c in cases for m in modes
            if (c, m, sup_of(m)) not in skip]
    print(f"题目 {len(cases)} 道 × 结构 {len(modes)} 种 = {len(cases) * len(modes)} 次；"
          f"已完成 {len(cases) * len(modes) - len(todo)} 次，这次要跑 {len(todo)} 次。",
          flush=True)
    if args.dry_run:
        for c, m in todo:
            print(f"  {c} {m}")
        return 0

    t0 = time.time()
    ok = fail = 0
    for i, (case, mode) in enumerate(todo, 1):
        cmd = [sys.executable, "-m", "sim.run",
               "--scenario", "entcollab_approval", "--case", case,
               "--mode", mode, "--agents", str(args.agents),
               "--ticks", str(args.ticks), "--live", "--no-search",
               "--provider", args.provider, "--model", args.model]
        if sup_of(mode):
            cmd += ["--supervisor", sup_of(mode)]
        el = time.time() - t0
        eta = el / max(1, i - 1) * (len(todo) - i + 1) if i > 1 else 0
        print(f"\n[{i}/{len(todo)}] {case} · {mode} "
              f"（已用 {el/60:.0f} 分，预计还剩 {eta/60:.0f} 分）", flush=True)
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        tail = [l for l in r.stdout.splitlines()
                if l.startswith(("用量", "checkpoint ", "  ✓", "  ✗"))]
        print("\n".join(tail), flush=True)
        if r.returncode != 0:
            fail += 1
            print(f"  !! 退出码 {r.returncode}\n{r.stderr[-600:]}", flush=True)
            # 认证/额度这类错不会自己好，连着挂两次就收手，别空刷。
            if fail >= 2 and ok == 0:
                print("\n开头就连挂两次，停下来等人看。", file=sys.stderr)
                return 1
        else:
            ok += 1

    print(f"\n跑完 {ok} 次，失败 {fail} 次，共 {(time.time()-t0)/60:.0f} 分钟。", flush=True)
    print("汇总：.venv/bin/python -m sim.sweep_report", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
