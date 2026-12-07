"""Agent 能对世界做的全部动作。

每个工具都直通 World 的一个方法；World 在执行时写事件日志。
这里没有任何路由逻辑——没有「什么任务该给谁」的判断。
"""
from __future__ import annotations

from typing import Any

from .world import World


def _t(name: str, desc: str, props: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {
        "name": name,
        "description": desc,
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": props,
            "required": required,
            "additionalProperties": False,
        },
    }


S = {"type": "string"}

TOOL_SCHEMAS: list[dict[str, Any]] = [
    _t("claim",
       "Bid to claim a task that nobody holds. bid is an integer 1-10 for how much you want it and how well it "
       "fits you; why is one sentence of reasoning. All claims settle at the end of the tick: highest bid wins, "
       "ties broken at random.",
       {"task_id": S, "bid": {"type": "integer"}, "why": S},
       ["task_id", "bid", "why"]),

    _t("split",
       "Split a task you hold into subtasks on the public board. Only the holder can split. Subtasks start "
       "unheld and anyone may claim them. At most 6 at a time.",
       {"task_id": S,
        "subtasks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"title": S, "spec": S},
                "required": ["title", "spec"],
                "additionalProperties": False,
            },
        }},
       ["task_id", "subtasks"]),

    _t("handoff",
       "Hand a task you hold to a named person. They may accept or refuse. reason is why you are handing it to "
       "them; note is the context they need to take over (may be an empty string).",
       {"task_id": S, "to": S, "reason": S, "note": S},
       ["task_id", "to", "reason", "note"]),

    _t("accept", "Accept a task someone handed to you.", {"task_id": S}, ["task_id"]),

    _t("reject", "Refuse a task someone handed to you; it goes back to them.",
       {"task_id": S, "reason": S}, ["task_id", "reason"]),

    _t("return_task", "Return a task you hold to its previous holder (or to the public board if there is none).",
       {"task_id": S, "reason": S}, ["task_id", "reason"]),

    _t("drop", "Give up a task you hold; it goes back to the public board for anyone to claim.",
       {"task_id": S, "reason": S}, ["task_id", "reason"]),

    _t("message", "Send a message to one or more colleagues. They see it when they next wake up.",
       {"to": {"type": "array", "items": S}, "body": S}, ["to", "body"]),

    _t("log_work", "Record what you did on a task. The record travels with the task to whoever takes it next.",
       {"task_id": S, "summary": S}, ["task_id", "summary"]),

    _t("post_artifact",
       "Register a real piece of output (research notes, a structured summary, a final report, and so on). "
       "content must carry substance, not a plan. A task cannot be completed without output.\n"
       "builds_on lists the ids of existing artifacts this one actually builds on (empty array if none) — "
       "taking someone's draft, merging someone's fact-check, reusing someone's structure all count.",
       {"task_id": S, "title": S, "content": S,
        "builds_on": {"type": "array", "items": S}},
       ["task_id", "title", "content", "builds_on"]),

    _t("complete", "Mark a task you hold as complete. It must already have registered output.",
       {"task_id": S, "note": S}, ["task_id", "note"]),

    _t("done_for_now", "You are doing nothing further this tick; end your turn.",
       {"reason": S}, ["reason"]),
]

_t2 = _t
TOOL_SCHEMAS.extend([
    _t2("transfer_to",
        "Hand control to another colleague. They cannot refuse and control never returns to you. "
        "note is all the context they need to take over.",
        {"to": S, "note": S}, ["to", "note"]),
    _t2("assign",
        "Assign a task to a colleague. They cannot refuse. note carries the requirements and background.",
        {"task_id": S, "to": S, "note": S}, ["task_id", "to", "note"]),
    _t2("submit_back",
        "Return a task you hold, with its output, to the supervisor.",
        {"task_id": S, "note": S}, ["task_id", "note"]),
])

BY_NAME = {t["name"]: t for t in TOOL_SCHEMAS}


def tools_for(world, agent_id: str) -> list[dict[str, Any]]:
    """不同结构下，agent 能做的事不一样——这正是三种模式的差别所在。"""
    common = ["log_work", "post_artifact", "message", "done_for_now"]
    if world.mode == "swarm":
        # 单线程接力：没有任务板，所以没有 claim；交棒不可拒，所以没有 accept/reject。
        names = ["transfer_to", "log_work", "post_artifact", "complete", "done_for_now"]
    elif world.mode == "team":
        if agent_id == world.supervisor:
            names = ["split", "assign", "complete"] + common
        else:
            # worker 不能认领、不能横向转交，只能做完交回去。
            names = ["submit_back"] + common
    else:  # market
        names = ["claim", "split", "handoff", "accept", "reject",
                 "return_task", "drop", "complete"] + common
    return [BY_NAME[n] for n in names]


WEB_SEARCH_TOOL = {
    "type": "web_search_20260209",
    "name": "web_search",
    "max_uses": 20,   # 上一轮设 4，结果所有 agent 的交接理由都是「额度用完」——
    # 那测到的是限流参数，不是性格。放开它，让行动力成为唯一的稀缺资源。
}
# 搜索默认也扣行动力（--search-cost，默认 1）。之前搜索免费，一个人一回合能搜
# 十几次再写完整份报告，「一个人做不完」这条约束根本没生效，两次真跑都在两轮内结束。
# 每次调用前 agents.py 会把 max_uses 压到剩余行动力以内，保证不会透支。

# 不消耗行动力的工具
FREE = {"done_for_now"}


def dispatch(world: World, actor: str, name: str, args: dict[str, Any]) -> str:
    """执行一个工具调用，返回给模型看的结果字符串。并行回合下在 world.lock 里逐个执行。"""
    with world.lock:
        return _dispatch(world, actor, name, args)


def _dispatch(world: World, actor: str, name: str, args: dict[str, Any]) -> str:
    try:
        if name == "claim":
            return world.claim(actor, args["task_id"],
                               bid=args.get("bid", 1), why=args.get("why", ""))
        if name == "transfer_to":
            return world.transfer_to(actor, args["to"], args.get("note", ""))
        if name == "assign":
            return world.assign(actor, args["task_id"], args["to"], args.get("note", ""))
        if name == "submit_back":
            return world.submit_back(actor, args["task_id"], args.get("note", ""))
        if name == "split":
            return world.split(actor, args["task_id"], args.get("subtasks") or [])
        if name == "handoff":
            return world.handoff(actor, args["task_id"], args["to"],
                                 args.get("reason", ""), args.get("note", ""))
        if name == "accept":
            return world.accept(actor, args["task_id"])
        if name == "reject":
            return world.reject(actor, args["task_id"], args.get("reason", ""))
        if name == "return_task":
            return world.return_task(actor, args["task_id"], args.get("reason", ""))
        if name == "drop":
            return world.drop(actor, args["task_id"], args.get("reason", ""))
        if name == "message":
            return world.message(actor, args.get("to") or [], args.get("body", ""))
        if name == "log_work":
            return world.log_work(actor, args["task_id"], args.get("summary", ""))
        if name == "post_artifact":
            return world.post_artifact(actor, args["task_id"],
                                       args.get("title", ""), args.get("content", ""),
                                       args.get("builds_on") or [])
        if name == "complete":
            return world.complete(actor, args["task_id"], args.get("note", ""))
        if name == "done_for_now":
            return "Turn ended."
        return f"Unknown tool: {name}"
    except KeyError as e:
        return f"Missing argument: {e}"
