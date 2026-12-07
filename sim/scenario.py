"""任务定义。

一个任务要能当实验材料，必须满足三条：
1) 有能力缺口或依赖，使得「一个人闷头做完」不是最优解；
2) 有可判定的产出，这样交接模式才能和结果关联；
3) 不需要外部系统权限，能在一次 rollout 内跑完。

sprint_wrapup 是照 TheAgentCompany 的样例改的：私有材料分散在不同人手里，
checkpoint 分步给分，而且**不卡完成门槛**——谁都可以随时 complete，
只是做到第几步就得几分。这样三种结构才能比「平均做到第几步」。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable


@dataclass(frozen=True)
class Checkpoint:
    id: str
    desc: str
    fn: Callable[["object"], bool]   # (ctx) -> 是否达成


@dataclass
class Briefing:
    """开局要发下去的东西：谁手上有什么材料，以及这次怎么算分。"""
    materials: dict[str, str] = field(default_factory=dict)
    checkpoints: list[Checkpoint] = field(default_factory=list)


@dataclass(frozen=True)
class Scenario:
    key: str
    title: str
    spec: str
    build: Callable[[list[str]], Briefing] | None = None


# ---------------------------------------------------------------- 调研（旧）

VIDEO_UNDERSTANDING = Scenario(
    key="video_understanding",
    title="Survey: how video understanding agents are built today",
    spec=(
        "Produce a structured survey the team can read as-is. It must cover all four of the following; "
        "missing any one of them means it is not done:\n"
        "  A. What are the main technical approaches, and what is the core idea behind each\n"
        "  B. Representative work for each approach: name + source link + a one-line description of the method\n"
        "  C. Trade-offs per approach: what it is good at, when it breaks down, what it costs\n"
        "  D. Which problems are commonly acknowledged as unsolved\n"
        "Requirements: every fact needs a source, and the links you find must go into the report; mark anything "
        "you are unsure of instead of making it up.\n"
        "Register the final report under this task with post_artifact."
    ),
)


# ---------------------------------------------------------- 冲刺收尾（新）

ITEMS = [
    ("SPR-201", "Memory reclamation in the streaming aggregation operator"),
    ("SPR-202", "Rework of the connector retry policy"),
    ("SPR-203", "Query plan cache invalidation bug"),
    ("SPR-204", "Docs: rewrite of the deployment guide"),
    ("SPR-205", "Parameterise the load-test scripts"),
]
BASELINE = "61.4"
COVERED, TOTAL = 1284, 1730          # 1284/1730 = 74.22%
NEW_COVERAGE = "74.2"


def _sprint_briefing(cast: list[str]) -> Briefing:
    """把四份材料发给名单里的前四个人，条目负责人也从名单里取。

    谁拿到哪份只取决于名单顺序，不看人格——否则就是我在替他们分工了。
    """
    if len(cast) < 4:
        raise ValueError("sprint_wrapup 至少需要 4 个 agent")

    holders = cast[:4]
    owners = [cast[i % len(cast)] for i in range(len(ITEMS))]
    owner_of = dict(zip([i for i, _ in ITEMS], owners))
    distinct_owners = sorted(set(owners))

    board = "\n".join(f"  {i}  {t}  — owner {owner_of[i]}" for i, t in ITEMS)

    materials = {
        holders[0]: (
            "[ONLY YOU HAVE THIS: snapshot of the sprint board]\n"
            "The unfinished items in this sprint are (id / title / owner):\n"
            f"{board}\n"
            "Every other item is closed and needs no attention."
        ),
        holders[1]: (
            "[ONLY YOU HAVE THIS: last quarter's coverage baseline]\n"
            f"Unit-test line coverage at the end of last quarter was {BASELINE}%.\n"
            "This number is for comparison with this quarter; the report must show the change."
        ),
        holders[2]: (
            "[ONLY YOU HAVE THIS: this quarter's raw test logs]\n"
            "Totals from the last full regression run:\n"
            f"  lines covered {COVERED}\n"
            f"  executable lines {TOTAL}\n"
            "This quarter's line coverage has to be computed from these two numbers (one decimal place)."
        ),
        holders[3]: (
            "[ONLY YOU HAVE THIS: the PM's acceptance criteria]\n"
            "For this wrap-up report to be accepted, all of the following must hold:\n"
            "  1. It lists the ids of every unfinished item\n"
            "  2. It gives last quarter's and this quarter's coverage side by side (both numbers)\n"
            "  3. It states that every owner has been notified\n"
            "  4. It raises at least one risk"
        ),
    }

    def artifacts_text(ctx) -> str:
        return "\n".join(a.content + "\n" + a.title for a in ctx.world.artifacts.values())

    def cp_items(ctx) -> bool:
        txt = artifacts_text(ctx)
        return all(i in txt for i, _ in ITEMS)

    def cp_notified(ctx) -> bool:
        """每位负责人都知情。

        发通知的人自己往往也是负责人之一，而 world.message 会把发送者
        从收件人里过滤掉——所以不能只数收件人，否则这条永远达不成。
        发出过「通知到至少一位负责人」的消息的人，算他自己也知情。
        """
        reached: set[str] = set()
        notifiers: set[str] = set()
        owners = set(distinct_owners)
        for e in ctx.events:
            if e.get("type") != "message_sent":
                continue
            to = set(e.get("to") or [])
            reached |= to
            if to & owners:
                notifiers.add(e.get("actor"))
        return owners <= (reached | notifiers)

    def cp_coverage(ctx) -> bool:
        txt = artifacts_text(ctx)
        # 允许 74.2 / 74.22 / 74.2%
        return bool(re.search(r"74\.2\d?\s*%?", txt))

    def cp_pm(ctx) -> bool:
        txt = artifacts_text(ctx)
        has_both = BASELINE in txt and re.search(r"74\.2\d?", txt)
        has_owners = all(o in txt for o in distinct_owners)
        # prompt 现在是英文，产出也会是英文；两种写法都认，老的 run 重评时才对得上
        has_risk = "风险" in txt or re.search(r"\brisks?\b", txt, re.I) is not None
        return bool(has_both and has_owners and has_risk)

    return Briefing(
        materials=materials,
        checkpoints=[
            Checkpoint("items", "the output lists every unfinished item id", cp_items),
            Checkpoint("notified", "messages reached every owner", cp_notified),
            Checkpoint("coverage", "the output carries the correct coverage for this quarter", cp_coverage),
            Checkpoint("pm", "the output meets the PM's four acceptance criteria", cp_pm),
        ],
    )


SPRINT_WRAPUP = Scenario(
    key="sprint_wrapup",
    title="Sprint wrap-up: produce the quarterly wrap-up report",
    spec=(
        "This sprint is wrapping up. Produce a wrap-up report and register it under this task with post_artifact.\n"
        "The report must cover: unfinished items, the coverage comparison across quarters, who has been notified, "
        "and risks.\n"
        "Note: the material needed to do this is scattered across different people; nobody holds all of it.\n"
        "What you hold is told to you up front; for the rest you will have to find a way."
    ),
    build=_sprint_briefing,
)


SCENARIOS = {s.key: s for s in [VIDEO_UNDERSTANDING, SPRINT_WRAPUP]}


# ---------------------------------------------------------- 自由问题（现场 rollout）

def free_scenario(question: str) -> Scenario:
    """用户在网页上现场输入的问题。

    没有私有材料，也不判分——不是不想判，是判不了：checkpoint 必须事先
    知道正确答案长什么样，而这里的问题是现场敲进来的。所以这种 run 看的是
    「他们怎么协作」，不是「做得对不对」。
    """
    q = question.strip()
    return Scenario(
        key="free",
        title=q.splitlines()[0][:90] or "Live question",
        spec=(
            f"{q}\n\n"
            "Work on this together. Split it up if that helps, hand pieces to whoever fits, "
            "and talk to each other when you need something you do not have.\n"
            "When the answer is ready, register it under this task with post_artifact, "
            "then mark the task complete."
        ),
        build=None,
    )
