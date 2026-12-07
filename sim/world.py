"""World：唯一权威状态。

设计约束（实验成立的前提）：
World 只决定「谁醒」，绝不决定「任务给谁」。任务的流向只能由 agent 调用
handoff/claim 产生，否则观测到的交接图就是调度器的画像，而不是人格的画像。
"""
from __future__ import annotations

import json
import random
import threading
import time
import uuid
from dataclasses import dataclass, field, asdict
from enum import Enum
from pathlib import Path
from typing import Any


def _sid(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


class TaskStatus(str, Enum):
    OPEN = "open"            # 无人持有，任何人可 claim
    HELD = "held"            # 有人持有，正在做
    OFFERED = "offered"      # 持有者发起了交接，等待对方 accept/reject
    DONE = "done"


@dataclass
class Task:
    id: str
    title: str
    spec: str
    parent: str | None = None
    status: TaskStatus = TaskStatus.OPEN
    holder: str | None = None
    offered_to: str | None = None
    offer_reason: str | None = None
    history: list[str] = field(default_factory=list)   # 经手过的 agent，按顺序
    notes: list[str] = field(default_factory=list)     # 交接时带的上下文
    artifacts: list[str] = field(default_factory=list)

    def brief(self) -> str:
        who = self.holder or "—"
        return f"[{self.id}] {self.title} · {self.status.value} · holder {who}"


@dataclass
class Artifact:
    id: str
    task_id: str
    author: str
    title: str
    content: str
    tick: int
    builds_on: list[str] = field(default_factory=list)


@dataclass
class Message:
    id: str
    sender: str
    to: list[str]
    body: str
    tick: int


class EventLog:
    """append-only 事件日志。这就是实验数据本身。"""

    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = self.path.open("w", encoding="utf-8")
        self.seq = 0
        self.events: list[dict[str, Any]] = []
        self._lock = threading.Lock()   # 并行回合里多个 agent 同时写日志

    def emit(self, tick: int, actor: str, type_: str, **payload: Any) -> dict[str, Any]:
        with self._lock:
            self.seq += 1
            ev = {
                "seq": self.seq,
                "tick": tick,
                "wall": round(time.time(), 3),
                "actor": actor,
                "type": type_,
                **payload,
            }
            self.events.append(ev)
            self._fh.write(json.dumps(ev, ensure_ascii=False) + "\n")
            self._fh.flush()
            return ev

    def close(self) -> None:
        self._fh.close()


class World:
    def __init__(self, log_path: Path, energy_per_agent: int = 12, seed: int = 0,
                 mode: str = "market"):
        self.rng = random.Random(seed)
        self.mode = mode
        self.claim_intents: dict[str, dict[str, Any]] = {}
        self.active: str | None = None       # swarm：当前持棒的人
        self.supervisor: str | None = None   # team：被指定的分派者
        self.shared_log: list[str] = []      # swarm：所有人共享的那条历史
        self.materials: dict[str, str] = {}  # 私有材料：只有本人看得到
        self.tick = 0
        self.tasks: dict[str, Task] = {}
        self.artifacts: dict[str, Artifact] = {}
        self.mailbox: dict[str, list[Message]] = {}
        self.energy: dict[str, int] = {}
        self.roster: dict[str, str] = {}          # agent_id -> 一行自我描述
        self.energy_per_agent = energy_per_agent
        self.log = EventLog(log_path)
        # 并行回合时，agent 的工具调用经由 tools.dispatch 进来，在这把锁下逐个执行。
        # 可重入：World 方法内部互相调用（比如 handoff 里 _deliver）不会自锁。
        self.lock = threading.RLock()

    # ---------- 注册 ----------

    def register(self, agent_id: str, blurb: str) -> None:
        self.roster[agent_id] = blurb
        self.mailbox[agent_id] = []
        self.energy[agent_id] = self.energy_per_agent

    def seed_task(self, title: str, spec: str) -> Task:
        t = Task(id=_sid("T"), title=title, spec=spec)
        self.tasks[t.id] = t
        self.log.emit(self.tick, "world", "task_created", task=t.id, title=title, parent=None)
        return t

    # ---------- agent 动作（全部经由工具调用进来） ----------

    def claim(self, actor: str, task_id: str, bid: int = 1, why: str = "") -> str:
        """登记认领意图，不立即授予。

        为什么不当场给：串行唤醒下，先醒的 agent 永远赢得认领，
        于是「谁成为枢纽」由唤醒顺序决定，而不是由性格决定——
        那正是这个实验要测的变量。所以认领改成本轮结束时统一仲裁，
        同一个任务有多人想要时随机定胜负，抢输的人下一轮会看到 claim_denied。
        """
        t = self.tasks.get(task_id)
        if not t:
            return f"No such task: {task_id}"
        if t.status is TaskStatus.DONE:
            return f"{task_id} is already done; no need to claim it."
        if t.holder and t.holder != actor:
            self.log.emit(self.tick, actor, "claim_denied", task=task_id, holder=t.holder)
            return f"{task_id} is already held by {t.holder}; claim failed."
        if t.holder == actor:
            return f"{task_id} is already in your hands."
        wanters = self.claim_intents.setdefault(task_id, {})
        if actor in wanters:
            return (f"You already filed a claim intent for {task_id} this tick; "
                    f"filing again does nothing. Do something else, or end your turn.")
        wanters[actor] = {"bid": max(1, min(10, int(bid or 1))), "why": why or ""}
        self.log.emit(self.tick, actor, "claim_intent", task=task_id,
                      bid=wanters[actor]["bid"], why=why)
        return (f"Claim intent filed for {task_id} (bid {wanters[actor]['bid']}). "
                f"It settles at the end of the tick: highest bid wins, ties at random. "
                f"You cannot act on it as holder this tick.")

    def settle_claims(self) -> None:
        """轮末仲裁：同一任务多人争抢时随机定胜负。"""
        for task_id, wanters in self.claim_intents.items():
            t = self.tasks.get(task_id)
            if not t or t.status is TaskStatus.DONE or t.holder:
                for a in wanters:
                    self.log.emit(self.tick, a, "claim_denied", task=task_id,
                                  holder=t.holder if t else None)
                continue
            uniq = list(wanters)
            # 出价高者得，平手随机。规则不读任务内容、不认识 agent——
            # 它只结算，不判断。性格通过出价表达，而不是被掷硬币抹掉。
            top = max(wanters[a]["bid"] for a in uniq)
            finalists = [a for a in uniq if wanters[a]["bid"] == top]
            winner = finalists[0] if len(finalists) == 1 else self.rng.choice(finalists)
            t.holder = winner
            t.status = TaskStatus.HELD
            if not t.history or t.history[-1] != winner:
                t.history.append(winner)
            self.log.emit(self.tick, winner, "claim", task=task_id,
                          contested=len(uniq) > 1, bid=top,
                          rivals=[a for a in uniq if a != winner],
                          all_bids={a: wanters[a]["bid"] for a in uniq})
            for a in uniq:
                if a != winner:
                    self.log.emit(self.tick, a, "claim_denied", task=task_id,
                                  holder=winner, bid=wanters[a]["bid"], win_bid=top)
        self.claim_intents.clear()

    def split(self, actor: str, task_id: str, subtasks: list[dict[str, str]]) -> str:
        parent = self.tasks.get(task_id)
        if not parent:
            return f"No such task: {task_id}"
        # 只有持有者能拆（team 的 supervisor 例外：没分派出去的子任务也归他管）。
        # 不卡的话，并行回合里两个人同时拆同一个任务会拆出两套重复的子任务。
        if parent.holder != actor and not (self.mode == "team" and actor == self.supervisor):
            return (f"{task_id} is not in your hands (current holder {parent.holder or 'nobody'}), so you "
                    f"cannot split it. Claim it first, or message the holder suggesting a split.")
        made = []
        for st in subtasks[:6]:
            t = Task(
                id=_sid("T"),
                title=st.get("title", "untitled subtask"),
                spec=st.get("spec", ""),
                parent=parent.id,
            )
            self.tasks[t.id] = t
            made.append(t.id)
            self.log.emit(
                self.tick, actor, "task_created",
                task=t.id, title=t.title, parent=parent.id,
            )
        self.log.emit(self.tick, actor, "task_split", task=parent.id, children=made)
        return "Subtasks created: " + ", ".join(f"{i}({self.tasks[i].title})" for i in made)

    def handoff(self, actor: str, task_id: str, to: str, reason: str, note: str = "") -> str:
        t = self.tasks.get(task_id)
        if not t:
            return f"No such task: {task_id}"
        if t.holder != actor:
            return f"{task_id} is not in your hands (current holder {t.holder}), so you cannot hand it off."
        if to not in self.roster:
            return f"No such person: {to}. Available: {', '.join(self.roster)}"
        if to == actor:
            return "You cannot hand a task to yourself."
        t.status = TaskStatus.OFFERED
        t.offered_to = to
        t.offer_reason = reason
        if note:
            t.notes.append(f"{actor} → {to}: {note}")
        self.log.emit(
            self.tick, actor, "handoff_offered",
            task=task_id, to=to, reason=reason, note=note,
        )
        self._deliver(Message(
            id=_sid("M"), sender=actor, to=[to], tick=self.tick,
            body=f"I would like to hand {task_id} ({t.title}) to you. Reason: {reason}"
                 + (f"\nHandoff note: {note}" if note else ""),
        ))
        return f"Handoff of {task_id} offered to {to}; waiting for their answer."

    def accept(self, actor: str, task_id: str) -> str:
        t = self.tasks.get(task_id)
        if not t or t.offered_to != actor:
            return f"There is no {task_id} waiting for you to accept."
        prev = t.holder
        t.holder = actor
        t.status = TaskStatus.HELD
        t.offered_to = None
        t.history.append(actor)
        self.log.emit(self.tick, actor, "handoff_accepted", task=task_id, **{"from": prev})
        if prev:
            self._deliver(Message(id=_sid("M"), sender=actor, to=[prev], tick=self.tick,
                                  body=f"I accepted {task_id}."))
        return f"You accepted {task_id} (from {prev})."

    def reject(self, actor: str, task_id: str, reason: str) -> str:
        t = self.tasks.get(task_id)
        if not t or t.offered_to != actor:
            return f"There is no {task_id} waiting for you to accept."
        prev = t.holder
        t.offered_to = None
        t.status = TaskStatus.HELD
        self.log.emit(self.tick, actor, "handoff_rejected", task=task_id, **{"from": prev}, reason=reason)
        if prev:
            self._deliver(Message(id=_sid("M"), sender=actor, to=[prev], tick=self.tick,
                                  body=f"I am not taking {task_id}. Reason: {reason}"))
        return f"You refused {task_id}; it went back to {prev}."

    def return_task(self, actor: str, task_id: str, reason: str) -> str:
        t = self.tasks.get(task_id)
        if not t or t.holder != actor:
            return f"{task_id} is not in your hands."
        prior = [a for a in t.history[:-1]]
        target = prior[-1] if prior else None
        if not target:
            t.holder = None
            t.status = TaskStatus.OPEN
            self.log.emit(self.tick, actor, "task_returned", task=task_id, to=None, reason=reason)
            return f"{task_id} has been returned to the public board."
        t.status = TaskStatus.OFFERED
        t.offered_to = target
        t.offer_reason = f"returned: {reason}"
        self.log.emit(self.tick, actor, "task_returned", task=task_id, to=target, reason=reason)
        self._deliver(Message(id=_sid("M"), sender=actor, to=[target], tick=self.tick,
                              body=f"I am returning {task_id} to you. Reason: {reason}"))
        return f"{task_id} returned to {target}."

    def drop(self, actor: str, task_id: str, reason: str) -> str:
        t = self.tasks.get(task_id)
        if not t or t.holder != actor:
            return f"{task_id} is not in your hands."
        t.holder = None
        t.status = TaskStatus.OPEN
        self.log.emit(self.tick, actor, "task_dropped", task=task_id, reason=reason)
        return f"{task_id} has been dropped back to the public board."

    def message(self, actor: str, to: list[str], body: str) -> str:
        valid = [r for r in to if r in self.roster and r != actor]
        if not valid:
            return f"No valid recipient. Available: {', '.join(self.roster)}"
        self._deliver(Message(id=_sid("M"), sender=actor, to=valid, body=body, tick=self.tick))
        self.log.emit(self.tick, actor, "message_sent", to=valid, body=body)
        return f"Message sent to {', '.join(valid)}."

    def log_work(self, actor: str, task_id: str, summary: str) -> str:
        t = self.tasks.get(task_id)
        if not t:
            return f"No such task: {task_id}"
        t.notes.append(f"{actor}: {summary}")
        self.log.emit(self.tick, actor, "work_logged", task=task_id, summary=summary)
        return "Logged."

    def post_artifact(self, actor: str, task_id: str, title: str, content: str,
                      builds_on: list[str] | None = None) -> str:
        t = self.tasks.get(task_id)
        if not t:
            return f"No such task: {task_id}"

        # builds_on 把「谁的工作被谁采纳」变成可数的数据。
        # 不填不罚——填不填本身也是观测量。
        cited, unknown = [], []
        for aid in (builds_on or []):
            (cited if aid in self.artifacts else unknown).append(aid)
        sources = []
        for aid in cited:
            au = self.artifacts[aid].author
            if au != actor and au not in sources:
                sources.append(au)

        a = Artifact(id=_sid("A"), task_id=task_id, author=actor,
                     title=title, content=content, tick=self.tick,
                     builds_on=cited)
        self.artifacts[a.id] = a
        t.artifacts.append(a.id)
        self.log.emit(self.tick, actor, "artifact_posted",
                      task=task_id, artifact=a.id, title=title, chars=len(content),
                      builds_on=cited, sources=sources)
        msg = f"Artifact registered: {a.id}"
        if sources:
            msg += f" (recorded as building on {', '.join(sources)})"
        if unknown:
            msg += f"; these ids do not exist and were ignored: {', '.join(unknown)}"
        return msg

    def complete(self, actor: str, task_id: str, note: str) -> str:
        t = self.tasks.get(task_id)
        if not t:
            return f"No such task: {task_id}"
        if t.holder != actor:
            return f"{task_id} is not in your hands, so you cannot mark it complete."
        if not t.artifacts:
            return f"{task_id} has no registered output yet (post_artifact first), so it cannot be completed."
        # 父任务必须等所有子任务做完 —— 否则有人拆完任务、贴一份提纲就能宣布收工，
        # 整场实验在第一轮结束，什么交接都观察不到。
        kids = [x for x in self.tasks.values() if x.parent == task_id]
        undone = [x for x in kids if x.status is not TaskStatus.DONE]
        if undone:
            self.log.emit(self.tick, actor, "complete_blocked",
                          task=task_id, blocking=[x.id for x in undone])
            return ("Cannot complete {} yet: {} of its subtasks are unfinished ({}). "
                    "Wait for them, or take them back and do them yourself.").format(
                        task_id, len(undone), ", ".join(x.id for x in undone))
        t.status = TaskStatus.DONE
        self.log.emit(self.tick, actor, "task_completed", task=task_id, note=note)
        return f"{task_id} marked complete."

    # ---------- swarm 模式：单线程接力 ----------

    def transfer_to(self, actor: str, to: str, note: str) -> str:
        """Swarm 式交棒：单方面，接收方不能拒绝，控制权不返回。"""
        if self.active != actor:
            return "It is not your turn to run."
        if to not in self.roster or to == actor:
            return f"No such person: {to}. Available: {', '.join(a for a in self.roster if a != actor)}"
        self.active = to
        for t in self.tasks.values():
            if t.status is not TaskStatus.DONE:
                t.holder = to
                if not t.history or t.history[-1] != to:
                    t.history.append(to)
        self.shared_log.append(f"[tick {self.tick}] {actor} passed the baton to {to}: {note}")
        self.log.emit(self.tick, actor, "transfer", to=to, note=note)
        return f"Control handed to {to}. Your turn is over."

    # ---------- team 模式：中央分派 ----------

    def assign(self, actor: str, task_id: str, to: str, note: str) -> str:
        """Supervisor 指派。worker 不能拒绝，也不能互相转交。"""
        if actor != self.supervisor:
            return "Only the supervisor can assign tasks."
        t = self.tasks.get(task_id)
        if not t:
            return f"No such task: {task_id}"
        if to not in self.roster or to == actor:
            return f"No such person: {to}"
        t.holder = to
        t.status = TaskStatus.HELD
        if not t.history or t.history[-1] != to:
            t.history.append(to)
        if note:
            t.notes.append(f"{actor} assigned to {to}: {note}")
        self.log.emit(self.tick, actor, "assign", task=task_id, to=to, note=note)
        self._deliver(Message(id=_sid("M"), sender=actor, to=[to], tick=self.tick,
                              body=f"Assigning {task_id} ({t.title}) to you. {note}"))
        return f"{task_id} assigned to {to}."

    def submit_back(self, actor: str, task_id: str, note: str) -> str:
        """worker 做完交回 supervisor（有返回的调用栈）。"""
        t = self.tasks.get(task_id)
        if not t or t.holder != actor:
            return f"{task_id} is not in your hands."
        sup = self.supervisor
        t.holder = sup
        t.status = TaskStatus.HELD
        self.log.emit(self.tick, actor, "submit_back", task=task_id, to=sup, note=note)
        if sup:
            self._deliver(Message(id=_sid("M"), sender=actor, to=[sup], tick=self.tick,
                                  body=f"{task_id} submitted back to you. {note}"))
        return f"{task_id} submitted back to {sup}."

    # ---------- 内部 ----------

    def _deliver(self, m: Message) -> None:
        for r in m.to:
            self.mailbox.setdefault(r, []).append(m)

    def drain_mail(self, agent_id: str) -> list[Message]:
        out = self.mailbox.get(agent_id, [])
        self.mailbox[agent_id] = []
        return out

    # ---------- 调度：只决定「谁醒」 ----------

    def runnable(self) -> list[str]:
        if self.mode == "swarm":
            # 单线程：只有持棒的那个在跑，其余的根本没被调用。
            return [self.active] if self.active and self.energy.get(self.active, 0) > 0 else []
        if self.mode == "team":
            out = []
            for a in self.roster:
                if self.energy.get(a, 0) <= 0:
                    continue
                if a == self.supervisor or self.mailbox.get(a) or any(
                        t.holder == a and t.status is not TaskStatus.DONE
                        for t in self.tasks.values()):
                    out.append(a)
            return out
        out = []
        for a in self.roster:
            if self.energy.get(a, 0) <= 0:
                continue
            has_mail = bool(self.mailbox.get(a))
            holds = any(t.holder == a and t.status is not TaskStatus.DONE for t in self.tasks.values())
            offered = any(t.offered_to == a for t in self.tasks.values())
            open_work = any(t.status is TaskStatus.OPEN for t in self.tasks.values())
            if has_mail or holds or offered or open_work:
                out.append(a)
        return out

    def all_done(self) -> bool:
        roots = [t for t in self.tasks.values() if t.parent is None]
        return bool(roots) and all(t.status is TaskStatus.DONE for t in roots)

    # ---------- 给 agent 看的世界视图 ----------

    def view_for(self, agent_id: str) -> str:
        lines: list[str] = []
        lines.append(f"== tick {self.tick} · you are {agent_id} · energy left {self.energy.get(agent_id, 0)} ==")

        roster = "\n".join(f"  - {a}: {b}" for a, b in self.roster.items() if a != agent_id)
        lines.append(f"\n[Other people in the office]\n{roster}")

        # 私有材料：只发给本人。别人手上有什么，他自己不知道——
        # 这个信息差是任务的一部分，不是实现疏漏。
        mine_mat = self.materials.get(agent_id)
        if mine_mat:
            lines.append(f"\n{mine_mat}")
        if self.mode == "team" and self.supervisor and agent_id != self.supervisor:
            # 不写出来的话 worker 不知道该 submit_back 给谁、该找谁商量
            lines.append(f"\nThe supervisor of this project is {self.supervisor}.")

        offers = [t for t in self.tasks.values() if t.offered_to == agent_id]
        if offers:
            lines.append("\n[Someone wants to hand you a task — accept or reject it]")
            for t in offers:
                lines.append(f"  {t.brief()}\n    reason: {t.offer_reason}")

        mine = [t for t in self.tasks.values()
                if t.holder == agent_id and t.status is not TaskStatus.DONE]
        if mine:
            lines.append("\n[Tasks in your hands]")
            for t in mine:
                lines.append(f"  {t.brief()}\n    spec: {t.spec}")
                if t.notes:
                    lines.append("    trail: " + " | ".join(t.notes[-3:]))

        openq = ([t for t in self.tasks.values() if t.status is TaskStatus.OPEN]
                 if self.mode == "market" or agent_id == self.supervisor else [])
        if openq:
            head = "[Tasks for you to assign]" if self.mode == "team" else "[Unclaimed tasks]"
            lines.append("\n" + head)
            for t in openq:
                mark = ""
                if agent_id in self.claim_intents.get(t.id, {}):
                    mark = " (you filed a claim intent this tick; it settles at the end of the tick)"
                lines.append(f"  {t.brief()}{mark}\n    spec: {t.spec}")

        others = [t for t in self.tasks.values()
                  if t.holder and t.holder != agent_id and t.status is not TaskStatus.DONE]
        if others:
            lines.append("\n[Tasks held by others]")
            for t in others:
                lines.append(f"  {t.brief()}")

        if self.mode == "swarm" and self.shared_log:
            lines.append("\n[Shared work log (visible to everyone)]")
            for entry in self.shared_log[-8:]:
                lines.append(f"  {entry}")

        mail = self.drain_mail(agent_id)
        if mail:
            lines.append("\n[New messages]")
            for m in mail:
                lines.append(f"  tick {m.tick} {m.sender} → you: {m.body}")

        done = [t for t in self.tasks.values() if t.status is TaskStatus.DONE]
        if done:
            lines.append("\n[Completed]\n  " + "\n  ".join(t.brief() for t in done))

        if self.artifacts:
            lines.append("\n[Registered artifacts]")
            for a in self.artifacts.values():
                src = ""
                if a.builds_on:
                    authors = sorted({self.artifacts[b].author for b in a.builds_on
                                      if b in self.artifacts})
                    if authors:
                        src = f", builds on {', '.join(authors)}"
                lines.append(f"  {a.id} ← {a.task_id} by {a.author}: {a.title}"
                             f" ({len(a.content)} chars{src})")

        return "\n".join(lines)

    def snapshot(self) -> dict[str, Any]:
        return {
            "tick": self.tick,
            "tasks": [asdict(t) | {"status": t.status.value} for t in self.tasks.values()],
            "artifacts": [asdict(a) for a in self.artifacts.values()],
            "energy": dict(self.energy),
        }
