# A test bench for multi-agent task handoff

What is being observed is **how a task moves between agents**, not how human-like an
agent sounds.

## Architecture: a blackboard, not an agent team

```
World (sole authoritative state)
├── TaskBoard   tasks, status, holder, custody record
├── EventLog    append-only JSONL — this is the experimental data
├── Mailbox     agent-to-agent messages
└── Scheduler   decides only who wakes, never who gets the task

Agent × N (one independent conversation per tick)
├── persona     MBTI disposition only — never "you should hand this off"
├── journal     what this agent did in earlier ticks
└── tools       claim / split / handoff / accept / reject / return / drop
                message / log_work / post_artifact / complete + web_search
```

**That dividing line is the precondition for the experiment.** The scheduler may decide
the wake order, but task flow can only come from an agent calling `handoff` / `claim`.
The moment the code contains a judgment about which task should go to whom, the handoff
graph it produces is a portrait of the router, not of the personas.

CrewAI, a LangGraph supervisor and AutoGen's GroupChat all put routing inside the
framework, so none of them could be used.

## Three structures (the only variable)

| `--mode` | Task visibility | Who decides whether to act | Expected handoff graph |
| --- | --- | --- | --- |
| `market` | everyone | each agent bids, a rule settles it | whatever comes out |
| `swarm` | only the baton holder | the giver decides unilaterally, cannot be refused | a chain |
| `team` | only the supervisor sees everything | the supervisor assigns, cannot be refused | a star around the supervisor |

For the latter two, the entry point / supervisor is **hard-coded to the first name in
the cast**. That is their defining feature, not a shortcut in the implementation.

`team` can hand the chair to someone else with `--supervisor`:
`--supervisor NEUTRAL` adds a persona-free `SUP` as supervisor and leaves everyone on
the list a worker; `--supervisor ENTJ` gives the chair to the ENTJ on the list. Use
NEUTRAL when the question is *who steps up on their own* — a persona supervisor is an
appointed leader, so spontaneity cannot be read off it, and the whole handoff graph
turns into that one persona's assignment habits. Run directories are tagged `-supSUP`
/ `-supENTJ` accordingly.

Apart from the allocation rule everything is held constant: personas, task, energy cap,
search budget, and the tests for output and completion. Otherwise a difference in the
results cannot be traced to a cause.

**In `swarm`, refusals are always 0 and idle agents always N−1.** That is fixed by the
structure, not an observation — the analysis report labels it itself, so it is not
mistaken for a finding.

## Running

```bash
# offline stub, costs nothing, verifies the plumbing
python3 -m sim.run --mode market --cast ENFP,INFP,INTJ,ENTJ,ESTP

# live: one run per structure
for m in market swarm team; do
  ./.venv/bin/python -m sim.run --mode $m --cast ENFP,INFP,INTJ,ENTJ,ESTP \
    --ticks 14 --energy 12 --live
done

# analysis (no argument analyses the most recent run)
python3 -m sim.analyze
```

`--cast` names agents directly; `--agents N` takes the first N in fixed order. A control
group reuses the same ids, so the two groups can be compared position by position: the
agent in a given slot differs only by whether it has a persona description.

Each run writes to `runs/<timestamp>-<tag>-<N>a/`: `events.jsonl` (the event stream),
`snapshot.json` (terminal state), `artifacts/` (what was produced), and `analysis.json`
(handoff graph and metrics — the 3D scene reads this directly).

## Scheduling: synchronous rounds (default)

`--schedule parallel` (default): at the start of each tick every awake agent is given a
**view of the same moment**, then they run concurrently (`--concurrency` only caps how
many requests are in flight; it does not change who sees what). What anyone did this
tick becomes visible to the others only on the next one.

`--schedule serial`: agents run one at a time in shuffled order, so a later agent can
read messages another just sent in the same tick. In the 16-agent live run, ENTJ acted
13th and had seen eight drafts before stepping in to close — under serial scheduling,
"who saw the most information" is decided by the shuffle, and that gets mixed up with
the persona effect.

## Search costs energy too

`--search-cost 1` (default): each `web_search` costs 1 point, and `max_uses` is clamped
to the remaining energy before the call. When search was free, one agent could search a
dozen times in a single turn and write the whole report; both live runs finished within
two ticks with zero handoffs. `--search-cost 0` restores the old behaviour.

## Why handoffs are forced to happen

If one agent can finish a task alone, there is no handoff and nothing to observe. Three
constraints work together:

1. **Energy cap** (`--energy`): one agent cannot do all of it.
2. **Completion gate**: a parent task cannot be marked complete until its subtasks are —
   otherwise someone splits the task, posts an outline, declares victory, and the whole
   experiment ends in the first tick.
3. **Exclusive custody**: a task has one holder at a time, so getting someone else to do
   it means explicitly handing it over.

## Two graphs, not one

The **handoff graph** records the movement of task ownership (claim / handoff / assign /
transfer). The **contribution graph** records whose output was taken up by whom, via the
`builds_on` field on `post_artifact`.

The two can look nothing alike. In the 16-agent live run the handoff graph was empty —
ownership never moved — yet when ENTJ closed, it had merged ISFJ's draft, INTP's
cross-check and INFJ's through-line. The collaboration was real; it just travelled
through the output channel. Without `builds_on`, the metrics would score those fifteen
agents as contributing nothing.

`builds_on` is not mandatory: the rules never say "you should build on others", they
only provide somewhere to record it. Whether an agent fills it in is itself an
observable (counted as an independent output).

## Metrics

All derived from handoff events; nothing extra is instrumented.

| Quantity | How it is computed |
| --- | --- |
| Leadership | times it initiated an allocation (split / handoff) × acceptance rate |
| Conflict | refusals + returns |
| Contribution | outputs + progress records + completions |
| Influence | times its own output was taken up by others (`被采纳`) |
| Synthesizer | times it took up others' output (`采纳他人`) |
| Lone worker | outputs declaring no source (`独立产出`) |
| Bottleneck | who the task sat with longest |
| Sidelined | agents with in-degree 0 |
| Hub | highest in-degree + out-degree (not necessarily the nominal initiator) |

The parenthesised names are the literal keys in `analysis.json`.

## Known limitations of the current design

Only persona-enabled modes have been run, so the conclusion can only be that
**structure** affects handoff, never that **persona** does — without a control group
there is no ruling out that five undifferentiated agents would produce the same graph.
`--neutral` still works and that arm has not been run; telling the persona story
requires it.

Since these notes were written, the 36-case × 3-structure sweep has run at 16 agents,
and a supervisor control arm exists (`--supervisor NEUTRAL`, 17 agents). The persona
control does not.

## The biggest risk

The base model's influence may be far larger than the persona prompt's. MatrAIx
measured the same personas on the same page moving conversion from 23.2% to 93.9% on a
change of backbone. So the first thing worth doing is not scaling to 16 agents but
running the `--neutral` control, to establish whether persona affects handoff behaviour
at all. If it does not, this project's premise has to change.
