"""Agent：人格 + 一次有界的行动回合。

每次被唤醒是一段独立对话：system（人格与规则，稳定可缓存）+ user（当前世界视图）。
不跨轮保留完整对话历史——连续性由 World 的状态和任务上的经手记录承载。
这样每轮成本可控，而且「agent 知道什么」是显式的、可审计的。
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Protocol

from .personas import Persona
from .tools import FREE, WEB_SEARCH_TOOL, dispatch, tools_for
from .world import World

SYSTEM_TEMPLATE = """You are {key}, an employee at a company, working in one shared office with your colleagues.

How you work:
{disposition}

House rules of this office:
{rules}
- Your energy is limited (each action costs 1 point; when it runs out you wait for the next tick). You cannot do all of this alone.
- To mark a task complete you must first register real output with post_artifact. An empty plan is not output.
- You may use web_search{search_rule}. Anything you find must end up in post_artifact or log_work, or nobody else can see it.

You may take several actions this tick. When you are done, call done_for_now instead of spinning.
Think and write in English."""

# 三种结构的差别全部在这里。其余一切（人格、任务、工具实现、行动力、搜索额度）保持一致，
# 否则跑出来的差异分不清来自哪。
RULES = {
    "market": """- Tasks sit on a public task board. Anyone may bid to claim a task that nobody holds.
- A claim only files an intent; all claims are settled at the end of the tick: highest bid wins, ties broken at random.
  Bid honestly for how much you want it and how well it fits you — there is no need to grab work you do not want.
- A task has exactly one holder at a time. To get someone else to do it, you must hand it off to them explicitly; they may accept or refuse.
- Nobody is your manager and nobody has been named owner. Who does what, and how the work is divided, is entirely up to you.
- Anyone may post_artifact against any task without holding it first.""",

    "swarm": """- Only one person works at a time, and right now that is you. Nobody else is running or can receive messages.
- The task is on no public board; it is in your hands. Nobody can take it from you and nobody can pick it up.
- When you can go no further, or think someone else should take over, use transfer_to to pass it to the next person.
  They cannot refuse, and control never comes back to you — handing it over ends your tick.
- You all share one work log, so whoever takes over can see everything that happened before.""",

    "team_supervisor": """- You are the supervisor of this project. Only you can split tasks and assign them.
- Nobody else may claim a task or pass one sideways. Whoever you assign to cannot refuse.
- When they finish they use submit_back to return the task and its output to you.
- Only you can mark a task complete.""",

    "team_worker": """- You cannot claim a task yourself, and you cannot pass one to a colleague.
- The supervisor assigns tasks to you, and you cannot refuse.
- When you finish, use submit_back to return the task and its output to the supervisor. Only they can mark it complete.""",
}


def rules_for(world, agent_id: str) -> str:
    if world.mode == "team":
        return RULES["team_supervisor" if agent_id == world.supervisor else "team_worker"]
    return RULES[world.mode]


USER_TEMPLATE = """{view}

{journal}

It is your turn now. Act on your own judgement."""


class LLM(Protocol):
    def act(self, system: str, user: str, tools: list[dict[str, Any]]) -> Any: ...


@dataclass
class TurnResult:
    actions: int
    searches: int
    text: str
    stop: str
    calls: int = 0
    tok_in: int = 0
    tok_out: int = 0
    tok_cache_read: int = 0


class Agent:
    def __init__(self, persona: Persona, world: World, client, model: str,
                 effort: str = "medium", max_steps: int = 6,
                 allow_search: bool = True, max_tokens: int = 16000,
                 search_cost: int = 1):
        self.p = persona
        self.world = world
        self.client = client
        self.model = model
        self.effort = effort
        self.max_steps = max_steps
        self.allow_search = allow_search
        self.max_tokens = max_tokens
        self.search_cost = search_cost
        self.journal: list[str] = []
        world.register(persona.key, persona.blurb)

    # ---------- prompt ----------

    def system_prompt(self) -> list[dict[str, Any]]:
        search_rule = (f" (each search costs {self.search_cost} energy)"
                       if self.search_cost > 0 else " (searching costs no energy)")
        text = SYSTEM_TEMPLATE.format(
            key=self.p.key, disposition=self.p.disposition,
            rules=rules_for(self.world, self.p.key), search_rule=search_rule)
        # 人格与规则在整场模拟中不变 -> 缓存住，省掉每轮的重复输入成本
        return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]

    def user_prompt(self) -> str:
        if self.journal:
            journal = "[What you yourself did in recent ticks]\n" + "\n".join(f"  - {j}" for j in self.journal[-6:])
        else:
            journal = "[What you yourself did in recent ticks]\n  (nothing yet)"
        return USER_TEMPLATE.format(view=self.world.view_for(self.p.key), journal=journal)

    def tools(self) -> list[dict[str, Any]]:
        t: list[dict[str, Any]] = list(tools_for(self.world, self.p.key))
        if not self.allow_search:
            return t
        if self.search_cost <= 0:
            t.append(WEB_SEARCH_TOOL)
            return t
        # 搜索在服务端执行，没法逐次拦截，只能事前限额：本次调用最多搜到剩余行动力为止
        left = self.world.energy.get(self.p.key, 0) // self.search_cost
        if left > 0:
            t.append(WEB_SEARCH_TOOL | {"max_uses": min(WEB_SEARCH_TOOL["max_uses"], left)})
        return t

    def _spend(self, n: int) -> None:
        with self.world.lock:
            self.world.energy[self.p.key] = max(0, self.world.energy[self.p.key] - n)

    # ---------- 一个回合 ----------

    def take_turn(self, user_prompt: str | None = None) -> TurnResult:
        """user_prompt 由调用方预先生成时（并行回合），视图就是本轮开始时的快照；
        不给就现场生成（串行回合，会看到同一轮里前面的人刚做的事）。"""
        prompt = user_prompt if user_prompt is not None else self.user_prompt()
        messages: list[dict[str, Any]] = [{"role": "user", "content": prompt}]
        # 工具列表整个回合只算一次。tools_for() 本来就只看 mode 和 supervisor，
        # 回合内不变；会变的是 web_search 的 max_uses——它按剩余行动力算，
        # 每做一个动作就少一点。而 thinking block 的签名绑定了创建它时的 tools，
        # 列表一变，下一次请求就是 400「block is bound to a different conversation」。
        # 配额本来就是事前限额，按回合开始时的行动力定更贴合它的本意。
        tools = self.tools()
        actions = searches = 0
        llm_calls = tok_in = tok_out = tok_cache = 0
        last_text = ""
        stop = "end_turn"

        for _ in range(self.max_steps):
            if self.world.energy.get(self.p.key, 0) <= 0:
                self.world.log.emit(self.world.tick, self.p.key, "agent_exhausted")
                stop = "no_energy"
                break

            resp = self.client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=self.system_prompt(),
                messages=messages,
                tools=tools,
                output_config={"effort": self.effort},
            )
            stop = resp.stop_reason
            # 记账：跑 16 个 agent 之前，得能看见钱花在哪
            llm_calls += 1
            u = getattr(resp, "usage", None)
            if u:
                tok_in += getattr(u, "input_tokens", 0) or 0
                tok_out += getattr(u, "output_tokens", 0) or 0
                tok_cache += getattr(u, "cache_read_input_tokens", 0) or 0

            if stop == "refusal":
                detail = getattr(resp, "stop_details", None)
                self.world.log.emit(self.world.tick, self.p.key, "llm_refusal",
                                    category=getattr(detail, "category", None))
                break

            n_search = 0
            for b in resp.content:
                if b.type == "text":
                    last_text = b.text
                elif b.type == "server_tool_use":
                    n_search += 1
            searches += n_search
            if n_search and self.search_cost > 0:
                self._spend(n_search * self.search_cost)
                self.journal.append(f"tick {self.world.tick} web_search x{n_search}"
                                    f" ({n_search * self.search_cost} energy)")

            if stop == "pause_turn":
                messages.append({"role": "assistant", "content": resp.content})
                continue

            calls = [b for b in resp.content if b.type == "tool_use"]
            if not calls:
                break

            messages.append({"role": "assistant", "content": resp.content})
            results = []
            ended = False
            for c in calls:
                args = c.input if isinstance(c.input, dict) else json.loads(c.input)
                out = dispatch(self.world, self.p.key, c.name, args)
                if c.name not in FREE:
                    actions += 1
                    self._spend(1)
                    self.journal.append(f"tick {self.world.tick} {c.name}({_short(args)}) -> {out}")
                if c.name == "done_for_now":
                    ended = True
                results.append({"type": "tool_result", "tool_use_id": c.id, "content": out})

            messages.append({"role": "user", "content": results})
            if ended:
                stop = "done_for_now"
                break

        return self._finish(actions, searches, last_text, stop,
                            llm_calls, tok_in, tok_out, tok_cache)

    def _finish(self, actions, searches, text, stop, llm_calls, tok_in, tok_out, tok_cache):
        if llm_calls:
            self.world.log.emit(self.world.tick, self.p.key, "llm_usage",
                                calls=llm_calls, tok_in=tok_in, tok_out=tok_out,
                                tok_cache_read=tok_cache, searches=searches)
        return TurnResult(actions=actions, searches=searches, text=text, stop=stop,
                          calls=llm_calls, tok_in=tok_in, tok_out=tok_out,
                          tok_cache_read=tok_cache)


def _short(args: dict[str, Any], n: int = 90) -> str:
    s = json.dumps(args, ensure_ascii=False)
    return s if len(s) <= n else s[: n - 1] + "…"
