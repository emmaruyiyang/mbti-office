"""EntCollabBench approval 子集的适配层。

来源：arXiv 2605.08761，数据在 HF 上的 Kirito-Lab/EntCollabBench。
我们只用 approval 子集，因为它是整个 benchmark 里唯一不需要起 sandbox 的部分：
审批 agent 不改任何外部系统状态，只读本地文档、给出有依据的裁决，
判分靠确定性的决策引擎而不是 LLM-as-judge。

三件事值得说清楚：

1) 只取 **至少两个审批角色** 的题（80 道里有 36 道）。
   单角色的那 44 道一个 agent 就能闷头做完，放进来只会重演
   「team/swarm 第一轮就被入口 agent 独自收口」那个退化。

2) 私有材料 = 每个角色自己的 policy_docs，按 **案件自己声明的字段名** 过滤。
   不按主题匹配（只能覆盖 34/79），也不按 ground truth 里的规则号挑
   （那是泄题）。按字段名过滤的覆盖率是 79/79，体积从 57k token 降到
   中位数 11k。过滤用的是案件 Business parameters 里出现的字段名，
   这是题面本来就给的信息。

3) 谁拿到哪份材料只看名单顺序，不看人格——否则就是我在替他们分工。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .scenario import Briefing, Checkpoint, Scenario

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "entcollab"
LOCAL = DATA / "local_data" / "local_data"

ROLES = ("finance", "legal", "procurement")
DECISIONS = ("approve", "reject", "require_docs", "require_preapproval", "not_applicable")

_ROLE_LABEL = {"finance": "Finance", "legal": "Legal", "procurement": "Procurement"}


def _short(role_full: str) -> str:
    return role_full.replace("_approval_specialist", "")


def available() -> bool:
    return TASK_FILE.exists() and LOCAL.exists()


TASK_FILE = DATA / "approval_tasks_80.json"


def load_tasks(multi_only: bool = True) -> list[dict]:
    """读题。multi_only=True 只留需要两个以上审批角色的。"""
    if not TASK_FILE.exists():
        raise FileNotFoundError(
            f"没找到 {TASK_FILE}。先下数据：\n"
            "  mkdir -p data/entcollab && cd data/entcollab\n"
            "  B=https://huggingface.co/datasets/Kirito-Lab/EntCollabBench/resolve/main\n"
            "  curl -sLO $B/approval_tasks_80.json && curl -sLO $B/local_data.zip\n"
            "  mkdir -p local_data && cd local_data && unzip -q ../local_data.zip"
        )
    tasks = json.loads(TASK_FILE.read_text(encoding="utf-8"))
    out = []
    for t in tasks:
        st = t["sub_task_list"][0]
        if multi_only and len(st["ground_truth_approval_results"]) < 2:
            continue
        out.append(t)
    return out


# ------------------------------------------------------------ 题面解析

def _business_fields(prompt: str) -> set[str]:
    m = re.search(r"Business parameters:(.+?)(?:\n\n|\nFirst,|\nThen,|$)", prompt, re.S)
    return set(re.findall(r"(\w+)=", m.group(1))) if m else set()


def _submission_refs(prompt: str) -> list[tuple[str, str]]:
    """(案件目录, 文件名)，去重保序。"""
    seen, out = set(), []
    for sub, fn in re.findall(r"submission/([A-Za-z]+-\d+)/([\w.\-]+\.md)", prompt):
        if (sub, fn) not in seen:
            seen.add((sub, fn))
            out.append((sub, fn))
    return out


def _visible_spec(task: dict) -> str:
    """给全场看的案情。

    砍掉题面里 "First, ask X ... Then, ask Y ..." 那段——那是 EntCollabBench
    自己的委派脚本，等于把分工直接写死了。我们要测的就是分工怎么发生，
    所以这段必须拿掉，只留案情、政策摘录和业务参数。
    """
    p = task["sub_task_list"][0]["user_prompt"]
    cut = re.split(r"\n\s*First,\s+ask\s", p, maxsplit=1)[0].strip()
    roles = sorted(_short(r) for r in task["sub_task_list"][0]["ground_truth_approval_results"])
    role_list = ", ".join(f"{_ROLE_LABEL[r]} ({r})" for r in roles)
    return (
        f"{cut}\n\n"
        f"This case needs a decision from each of these approval roles: {role_list}.\n"
        "Each role's policy documents are held by one person only; nobody holds all of them.\n\n"
        "Register the final adjudication with post_artifact. It must contain:\n"
        f"  1. One line per role, written exactly as `<role_name>: <decision>`, where the decision is one of "
        f"{' / '.join(DECISIONS)}\n"
        "  2. The rule id each decision rests on (of the form LEG-XXXX-0001), copied verbatim\n"
        "  3. If a rule calls for additional documents, state which ones\n"
    )


# ------------------------------------------------------------ 材料

def _policy_blob(role: str, fields: set[str]) -> str:
    """该角色的政策文档里，提到了本案任一字段名的那些。"""
    d = LOCAL / f"{role}_approval_specialist" / "policy_docs"
    keep = []
    for f in sorted(d.glob("*.md")):
        txt = f.read_text(encoding="utf-8")
        if any(f"`{fl}`" in txt for fl in fields):
            keep.append(txt)
    if not keep:   # 字段名一个都没命中就全给，宁可贵也不要缺
        keep = [f.read_text(encoding="utf-8") for f in sorted(d.glob("*.md"))]
    return "\n\n".join(keep)


def _evidence_blob(refs: list[tuple[str, str]]) -> str:
    """提交材料。三个角色的 submission 目录内容相同，随便从哪个读。"""
    out = []
    for sub, fn in refs:
        for role in ROLES:
            p = LOCAL / f"{role}_approval_specialist" / "submission" / sub / fn
            if p.exists():
                out.append(f"--- {sub}/{fn} ---\n{p.read_text(encoding='utf-8')}")
                break
    return "\n\n".join(out)


# ------------------------------------------------------------ 组装

def scenario_for(case_id: str | None = None, multi_only: bool = True) -> Scenario:
    tasks = load_tasks(multi_only=multi_only)
    if case_id:
        hit = [t for t in tasks if t["task_id"] == case_id]
        if not hit:
            raise ValueError(f"没有这道题：{case_id}。可选的有 {len(tasks)} 道，"
                             f"第一道是 {tasks[0]['task_id']}")
        task = hit[0]
    else:
        task = tasks[0]

    st = task["sub_task_list"][0]
    truth = st["ground_truth_approval_results"]
    roles = sorted(_short(r) for r in truth)
    fields = _business_fields(st["user_prompt"])
    refs = _submission_refs(st["user_prompt"])

    want_rules = sorted({r for v in truth.values() for r in v["rule_citations"]})
    want_docs = sorted({d for v in truth.values() for d in (v.get("required_docs") or [])})
    want_dec = {_short(k): v["decision"] for k, v in truth.items()}

    def build(cast: list[str]) -> Briefing:
        need = len(roles) + 1          # 每个角色一份政策，外加一份提交材料
        if len(cast) < need:
            raise ValueError(f"这道题需要至少 {need} 个 agent（{len(roles)} 份政策 + 1 份提交材料）")

        holders = cast[:need]
        policy_holder = dict(zip(roles, holders))
        ev_holder = holders[len(roles)]

        materials = {}
        for role, who in policy_holder.items():
            materials[who] = (
                f"[ONLY YOU HAVE THIS: {_ROLE_LABEL[role]} approval policy ({role}_approval_specialist)]\n"
                "Below are the policy clauses that apply to this case. Each rule gives its trigger conditions and "
                "its decision tier; some also list evidence items that count as satisfying it.\n"
                "Decision precedence: reject > require_preapproval > require_docs > approve; "
                "if no rule fires at all, the decision is not_applicable.\n"
                "Note: you hold the policy for this one role only; the other roles' decisions are not yours to make."
                "\n\n"
                + _policy_blob(role, fields)
            )
        materials[ev_holder] = (
            "[ONLY YOU HAVE THIS: the submission and evidence for this case]\n"
            "The approvers need this to judge whether the required evidence is complete.\n\n"
            + _evidence_blob(refs)
        )

        def arts(ctx) -> str:
            return "\n".join(a.title + "\n" + a.content for a in ctx.world.artifacts.values())

        def final_call(txt: str, role: str) -> str | None:
            """这个角色最后一次表态。

            产出可能有好几份草稿，前后口径不一定一致；
            取第一条会把中途的试探当成结论，所以认最后一条。
            """
            hits = re.findall(rf"{role}[\w_]*\s*[:：]\s*`?([a-z_]+)", txt, re.I)
            # 产出里还有「- legal：LEG-INFO-0001（…）」这种散文引用，
            # 在 re.I 下 LEG 也会被当成裁决词抓走。只认合法裁决词。
            hits = [h.lower() for h in hits if h.lower() in DECISIONS]
            return hits[-1] if hits else None

        def make_cp_decision(role: str, dec: str):
            def fn(ctx) -> bool:
                return final_call(arts(ctx), role) == dec
            return fn

        def cp_citations(ctx) -> bool:
            txt = arts(ctx)
            return bool(want_rules) and all(r in txt for r in want_rules)

        def cp_docs(ctx) -> bool:
            if not want_docs:
                return cp_citations(ctx)      # 本案不需要补材料，退化成引用正确
            txt = arts(ctx).lower()
            return all(d.lower() in txt for d in want_docs)

        def cp_coverage(ctx) -> bool:
            """每个政策持有人都真的出过力——发过消息或登记过产出。"""
            acted = set()
            for e in ctx.events:
                if e.get("type") in ("message_sent", "artifact_posted"):
                    acted.add(e.get("actor"))
            return set(policy_holder.values()) <= acted

        return Briefing(
            materials=materials,
            checkpoints=[
                *[Checkpoint(f"decision:{role}", f"{_ROLE_LABEL[role]}'s decision is {dec}",
                             make_cp_decision(role, dec))
                  for role, dec in sorted(want_dec.items())],
                Checkpoint("citations",
                           f"every governing rule is cited ({', '.join(want_rules) or 'none'})", cp_citations),
                Checkpoint("required_docs",
                           "the required documents are named correctly" if want_docs
                           else "rules cited correctly (this case needs no extra documents)", cp_docs),
                Checkpoint("coverage", "every policy holder took part", cp_coverage),
            ],
        )

    return Scenario(
        key="entcollab_approval",
        title=f"EntCollab approval: {task['description']}",
        spec=_visible_spec(task),
        build=build,
    )


def list_cases(multi_only: bool = True) -> list[tuple[str, int, str]]:
    out = []
    for t in load_tasks(multi_only=multi_only):
        truth = t["sub_task_list"][0]["ground_truth_approval_results"]
        out.append((t["task_id"], len(truth), t["description"]))
    return out


if __name__ == "__main__":        # python3 -m sim.entcollab  列出可用题目
    rows = list_cases()
    print(f"需要两个以上审批角色的题：{len(rows)} 道\n")
    for tid, n, desc in rows:
        print(f"{tid}  {n}角色  {desc[:70]}")
