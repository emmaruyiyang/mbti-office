"""把已存盘的 rollout 里那几行中文脚手架文案改写成英文。

为什么需要这个：场景生成器（sim/entcollab.py、sim/scenario.py）现在产出的
标题、案情和 checkpoint 描述都已经是英文了，可 2026-12-04 之前跑的那批 run
把当时的中文原样存进了 config.json / checkpoints.json，前端 Step detail
读的就是这些存盘字段，于是老 run 回放出来还是中文。

只动脚手架，不动 agent 写的东西
---------------------------------
改写的是场景本身生成的三类字符串：
  config.json      task_title、task_spec
  checkpoints.json scored[].desc
  events.jsonl     根任务那条 task_created 的 title（它就是 task_title 的副本）
译法不是自己编的，是逐条对齐生成器当前的英文模板，所以改写结果和今天重跑
同一道题得到的文案逐字一致。

agent 自己写的中文一律不动——message body、bid rationale、artifact title、
完成备注，那是模型在中文题面下真实说出来的话，翻译它等于篡改实验记录。
所以老 run 单步看事件时仍然会出现中文，这是对的。

原文存进 runs/_zh-backup.json，整个操作可逆。
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
BACKUP = RUNS / "_zh-backup.json"

CJK = re.compile(r"[一-鿿]")

# 角色短名 → 生成器里的 _ROLE_LABEL
ROLE = {"财务": ("Finance", "finance"), "法务": ("Legal", "legal"),
        "采购": ("Procurement", "procurement")}

DECISIONS = "approve / reject / require_docs / require_preapproval / not_applicable"

SPEC_HEAD = "本案需要这几个审批角色各自给出裁决："


def spec_en(roles: list[str]) -> str:
    """_visible_spec() 的后半段，逐字对齐 sim/entcollab.py。"""
    role_list = ", ".join(f"{ROLE[r][0]} ({ROLE[r][1]})" for r in roles)
    return (
        f"This case needs a decision from each of these approval roles: {role_list}.\n"
        "Each role's policy documents are held by one person only; nobody holds all of them.\n\n"
        "Register the final adjudication with post_artifact. It must contain:\n"
        "  1. One line per role, written exactly as `<role_name>: <decision>`, where the decision is one of "
        f"{DECISIONS}\n"
        "  2. The rule id each decision rests on (of the form LEG-XXXX-0001), copied verbatim\n"
        "  3. If a rule calls for additional documents, state which ones\n"
    )


def title_en(t: str) -> str:
    return t.replace("EntCollab 审批：", "EntCollab approval: ", 1)


def task_spec_en(s: str) -> str:
    i = s.find(SPEC_HEAD)
    if i < 0:
        return s
    tail = s[i:]
    # 「财务（finance）、采购（procurement）」——按原顺序取角色
    line = tail.split("\n", 1)[0]
    roles = [m for m in re.findall(r"(财务|法务|采购)（\w+）", line)]
    if not roles:
        return s
    return s[:i] + spec_en(roles)


# checkpoint 描述：整条匹配，匹配不上就报错，不猜
FIXED = {
    "引用规则无误（本案无需补材料）": "rules cited correctly (this case needs no extra documents)",
    "补材料要求写对了": "the required documents are named correctly",
    "每个政策持有人都参与了": "every policy holder took part",
    # sprint_wrapup，对齐 sim/scenario.py
    "产出里列全了全部未完成条目编号": "the output lists every unfinished item id",
    "消息收件人覆盖了全部负责人": "messages reached every owner",
    "产出里出现正确的本季度覆盖率": "the output carries the correct coverage for this quarter",
    "产出满足 PM 的四项验收标准": "the output meets the PM's four acceptance criteria",
}


def desc_en(d: str) -> str:
    if d in FIXED:
        return FIXED[d]
    m = re.fullmatch(r"(财务|法务|采购)的裁决是 (\w+)", d)
    if m:
        return f"{ROLE[m.group(1)][0]}'s decision is {m.group(2)}"
    m = re.fullmatch(r"引用了全部依据规则（(.*)）", d)
    if m:
        return f"every governing rule is cited ({m.group(1) or 'none'})"
    raise ValueError(f"没有对应译法的 checkpoint 描述：{d!r}")


def main(dry: bool = False) -> int:
    if BACKUP.exists() and not dry:
        print(f"{BACKUP.name} 已存在——之前跑过一次了。先删掉它才会重跑。")
        return 1

    backup: dict[str, dict] = {}
    touched = 0

    for d in sorted(p for p in RUNS.iterdir() if p.is_dir()):
        rec: dict = {}

        cfg = d / "config.json"
        if cfg.exists():
            c = json.loads(cfg.read_text(encoding="utf-8"))
            old_title, old_spec = c.get("task_title") or "", c.get("task_spec") or ""
            if CJK.search(old_title + old_spec):
                rec["task_title"], rec["task_spec"] = old_title, old_spec
                c["task_title"], c["task_spec"] = title_en(old_title), task_spec_en(old_spec)
                if not dry:
                    cfg.write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")

        cps = d / "checkpoints.json"
        if cps.exists():
            o = json.loads(cps.read_text(encoding="utf-8"))
            olds = [s["desc"] for s in o.get("scored", [])]
            if any(CJK.search(x) for x in olds):
                rec["checkpoints"] = olds
                for s in o["scored"]:
                    s["desc"] = desc_en(s["desc"]) if CJK.search(s["desc"]) else s["desc"]
                if not dry:
                    cps.write_text(json.dumps(o, ensure_ascii=False, indent=2), encoding="utf-8")

        # 根任务那条 task_created 的 title 是 task_title 的副本，跟着改；
        # 其它事件里的中文是 agent 写的，不动。
        ev = d / "events.jsonl"
        if ev.exists() and rec.get("task_title"):
            lines = ev.read_text(encoding="utf-8").splitlines()
            hit = False
            for i, line in enumerate(lines):
                if rec["task_title"] not in line:
                    continue
                e = json.loads(line)
                if e.get("type") == "task_created" and e.get("title") == rec["task_title"]:
                    e["title"] = title_en(rec["task_title"])
                    lines[i] = json.dumps(e, ensure_ascii=False)
                    hit = True
            if hit and not dry:
                ev.write_text("\n".join(lines) + "\n", encoding="utf-8")
            rec["events_task_created"] = hit

        if rec:
            backup[d.name] = rec
            touched += 1

    # index.json 是 run.py 从上面这些文件重建的；这里按同样的规则改一遍，
    # 省得为了刷新索引再跑一次 rollout。
    idx = RUNS / "index.json"
    if idx.exists():
        runs = json.loads(idx.read_text(encoding="utf-8"))
        for r in runs:
            if r.get("task_title"):
                r["task_title"] = title_en(r["task_title"])
            if r.get("task_spec"):
                r["task_spec"] = task_spec_en(r["task_spec"])
            for s in (r.get("checkpoints") or {}).get("scored", []):
                if CJK.search(s["desc"]):
                    s["desc"] = desc_en(s["desc"])
        if not dry:
            idx.write_text(json.dumps(runs, ensure_ascii=False, indent=2), encoding="utf-8")

    if not dry:
        BACKUP.write_text(json.dumps(backup, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{'（试跑）' if dry else ''}改写了 {touched} 个 run 目录"
          f"{'' if dry else f'，原文存在 {BACKUP.relative_to(ROOT)}'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(dry="--dry" in sys.argv))
