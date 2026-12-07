"""离线桩：不调用任何 API，用来验证 World / 调度 / 日志 / 分析这条链路是否通。

它不模拟人格，只是把各种动作都走一遍，好让 analyze.py 有东西可分析。
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any

from .world import TaskStatus, World


@dataclass
class _Block:
    type: str
    id: str = ""
    name: str = ""
    input: dict[str, Any] | None = None
    text: str = ""


@dataclass
class _Resp:
    content: list[_Block]
    stop_reason: str
    stop_details: Any = None


class StubClient:
    """最小的 client.messages.create 替身。"""

    def __init__(self, world: World, seed: int = 0):
        self.world = world
        self.rng = random.Random(seed)
        self._n = 0
        self.messages = self

    def create(self, **kw) -> _Resp:  # noqa: D102
        system = kw["system"]
        actor = _actor_of(system)
        # 并行回合下多个线程共用这一个桩：rng 和计数器都得在锁里动
        with self.world.lock:
            call = self._decide(actor)
            if call is None:
                return _Resp([_Block("text", text="Nothing to do this tick.")], "end_turn")
            self._n += 1
            n = self._n
        name, args = call
        return _Resp(
            [_Block("tool_use", id=f"stub_{n}", name=name, input=args)],
            "tool_use",
        )

    def _decide(self, actor: str):
        w = self.world
        others = [a for a in w.roster if a != actor]

        if w.mode == "swarm":
            mine = [t for t in w.tasks.values() if t.status is TaskStatus.HELD]
            if not mine:
                return "done_for_now", {"reason": "no task"}
            t = mine[0]
            if not t.artifacts:
                return "post_artifact", {"task_id": t.id, "title": f"{t.title} fragment",
                                         "content": "(stub output)", "builds_on": []}
            if self.rng.random() < 0.5 and others:
                return "transfer_to", {"to": self.rng.choice(others), "note": "your turn (stub)"}
            return "complete", {"task_id": t.id, "note": "stub: done"}

        if w.mode == "team":
            if actor == w.supervisor:
                root = [t for t in w.tasks.values() if t.parent is None][0]
                kids = [x for x in w.tasks.values() if x.parent == root.id]
                if not kids:
                    return "split", {"task_id": root.id, "subtasks": [
                        {"title": f"subtask {i}", "spec": "stub"} for i in range(1, 4)]}
                unassigned = [x for x in kids if not x.holder or x.holder == actor]
                if unassigned and others:
                    return "assign", {"task_id": unassigned[0].id,
                                      "to": self.rng.choice(others), "note": "stub assignment"}
                if all(x.status is TaskStatus.DONE for x in kids):
                    if not root.artifacts:
                        return "post_artifact", {"task_id": root.id, "title": "summary",
                                                 "content": "(stub)", "builds_on": []}
                    return "complete", {"task_id": root.id, "note": "stub: done"}
                return "done_for_now", {"reason": "waiting for workers to submit back"}
            mine = [t for t in w.tasks.values()
                    if t.holder == actor and t.status is TaskStatus.HELD]
            if not mine:
                return "done_for_now", {"reason": "nothing assigned to me"}
            t = mine[0]
            if not t.artifacts:
                prior = [x for x in w.artifacts.values() if x.author != actor][:2]
                return "post_artifact", {"task_id": t.id, "title": t.title,
                                         "content": "(stub output)",
                                         "builds_on": [x.id for x in prior]}
            return "submit_back", {"task_id": t.id, "note": "stub: finished"}

        offered = [t for t in w.tasks.values() if t.offered_to == actor]
        if offered:
            t = offered[0]
            if self.rng.random() < 0.25:
                return "reject", {"task_id": t.id, "reason": "plate is full (stub)"}
            return "accept", {"task_id": t.id}

        mine = [t for t in w.tasks.values()
                if t.holder == actor and t.status is TaskStatus.HELD]
        if mine:
            t = mine[0]
            kids = [x for x in w.tasks.values() if x.parent == t.id]
            if t.parent is None and not kids:
                return "split", {
                    "task_id": t.id,
                    "subtasks": [
                        {"title": "survey of approaches", "spec": "part A"},
                        {"title": "representative work and sources", "spec": "part B"},
                        {"title": "trade-off analysis", "spec": "part C"},
                        {"title": "open problems", "spec": "part D"},
                    ],
                }
            if not t.artifacts:
                if others and self.rng.random() < 0.35:
                    return "handoff", {
                        "task_id": t.id, "to": self.rng.choice(others),
                        "reason": "this piece suits you better (stub)", "note": "partly researched already",
                    }
                prior = [x for x in w.artifacts.values() if x.author != actor][:2]
                return "post_artifact", {
                    "task_id": t.id, "title": f"{t.title} summary",
                    "content": f"(stub output) content for {t.title}.",
                    "builds_on": [x.id for x in prior],
                }
            return "complete", {"task_id": t.id, "note": "stub: done"}

        # 非持有者也贡献：真 agent 在 16 人 live 里就是这么干的——
        # 自己没拿到任务，照样查资料、登记产出、引用别人的底稿。
        held = [t for t in w.tasks.values() if t.status is TaskStatus.HELD]
        if held and self.rng.random() < 0.7:
            t = self.rng.choice(held)
            prior = [x for x in w.artifacts.values() if x.author != actor]
            self.rng.shuffle(prior)
            return "post_artifact", {
                "task_id": t.id, "title": f"addendum from {actor}",
                "content": "（桩产出）",
                "builds_on": [x.id for x in prior[:2]],
            }

        openq = [t for t in w.tasks.values() if t.status is TaskStatus.OPEN]
        if openq:
            return "claim", {"task_id": self.rng.choice(openq).id,
                             "bid": self.rng.randint(1, 10), "why": "stub bid"}

        return "done_for_now", {"reason": "nothing to do"}


def _actor_of(system) -> str:
    text = system[0]["text"] if isinstance(system, list) else str(system)
    return text.split("You are ", 1)[1].split(",", 1)[0].strip()
