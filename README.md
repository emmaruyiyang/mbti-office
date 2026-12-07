# MBTI Office — 16 Agents, Who Takes the Task?

A measurement of how **task allocation structure** shapes multi-agent collaboration,
holding everything else fixed.

16 MBTI-persona agents, one shared world, three allocation rules, 36 enterprise
approval cases: **108 runs** on `claude-sonnet-5.5`.

**Headline.** Structure changes *who takes part* far more than it changes *whether
the answer is right*. Accuracy spans 19 points (78.5% / 73.4% / 59.5%); participation
concentration spans 4.5× (Gini 0.18 → 0.37 → 0.81). In the swarm a median of 12.9 of
16 agents never act at all. Of 81 wrong verdicts, **zero were too lenient**.

CS2680 (Modern AI Systems) final project, research track. Ruyi Yang.

---

## What is being measured

| `--mode` | Task visibility | Who decides whether to act | Handoff graph |
| --- | --- | --- | --- |
| `market` | everyone | each agent bids; a rule settles it | emergent |
| `team` | supervisor only | supervisor assigns, cannot be refused | star, with return edges |
| `swarm` | current holder only | holder hands over unilaterally | chain |

Everything except the allocation rule is held constant: personas, case, materials,
energy budget, search budget, completion test, scoring.

**The design constraint that makes this a measurement rather than a self-portrait:**
the scheduler decides *who wakes*, never *who gets the task*. Task flow can only arise
from an agent calling `handoff` or `claim`. The moment code contains a judgment about
which task should go to whom, the handoff graph is a portrait of the router. This is
why CrewAI, a LangGraph supervisor and AutoGen's GroupChat could not be used as the
substrate — all three put routing inside the framework.

## Architecture

```
World (sole authoritative state)
├── TaskBoard   tasks, status, holder, custody record
├── EventLog    append-only JSONL — this is the experimental data
├── Mailbox     agent-to-agent messages
└── Scheduler   decides who wakes, never who gets the task

Agent × N (one fresh conversation per tick)
├── persona     MBTI disposition only; never "you should hand off"
├── journal     what this agent did in earlier ticks
└── tools       claim / split / handoff / accept / reject / return / drop
                message / log_work / post_artifact / complete (+ web_search)
```

Two graphs are recorded and they routinely disagree. The **custody graph** tracks
ownership moves. The **contribution graph** tracks whose output was built on, via the
`builds_on` field on each artifact. In the 16-agent market runs the custody graph is
empty while the closing agent demonstrably merged three other agents' drafts — without
`builds_on` the metrics would score those fifteen agents as contributing nothing.

## Install

```bash
git clone https://github.com/emmaruyiyang/mbti-office.git
cd mbti-office
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
```

Python 3.14.8, `anthropic==2.6.0`. Standard library only for all statistics — no numpy,
no scipy.

### Credentials

```bash
cp .env.example .env    # then fill in your key
```

`ANTHROPIC_API_KEY` for the Anthropic API, or `CS2680_API` for the course model API.
`.env` is gitignored; never commit it.

### Benchmark data

The workload is the approval subset of **EntCollabBench**, which is not redistributed
here. Download it into `data/entcollab/`:

```bash
huggingface-cli download Kirito-Lab/EntCollabBench --repo-type dataset --local-dir data/entcollab
```

Then unzip `local_data.zip` in place. `sim/entcollab.py` expects
`data/entcollab/approval_tasks_80.json` and `data/entcollab/local_data/local_data/`.

## Reproduce the main result

Offline stub first — no API calls, no cost, verifies the plumbing:

```bash
python3 -m sim.run --mode market --agents 16
```

List the cases the sweep will cover:

```bash
python3 -m sim.entcollab
```

The full sweep — 108 live runs, about $14 of model spend at the configuration below.
It resumes: an already-completed (case, structure, supervisor) triple is skipped, so
Ctrl-C and a flaky gateway both cost you nothing.

```bash
set -a; . ./.env; set +a
./.venv/bin/python -m sim.sweep --dry-run    # what would run
./.venv/bin/python -m sim.sweep --limit 3    # try three cases first
./.venv/bin/python -m sim.sweep              # the whole thing
```

To reproduce the neutral-supervisor control arm as well:

```bash
./.venv/bin/python -m sim.sweep --modes team --supervisor NEUTRAL
```

Then the statistics reported in the write-up:

```bash
./.venv/bin/python -m sim.stats
```

This prints role-verdict accuracy with 95% cluster-bootstrap intervals, Cochran's Q,
pairwise paired-permutation and McNemar tests, error direction, participation
concentration and cost. It reads `runs/` directly, and the runs behind every published
number are committed to this repository — so once the benchmark data is in place,
`sim.stats` reproduces the whole table with no API calls and no cost. (The data is
needed because the error-direction analysis compares each verdict against the
benchmark's ground truth; accuracy itself comes from the committed
`checkpoints.json`.)

Aggregate handoff graphs and the standalone comparison page:

```bash
./.venv/bin/python -m sim.handoff && ./.venv/bin/python -m sim.handoff_page
```

Per-run analysis (handoff graph, contribution graph, per-agent metrics):

```bash
./.venv/bin/python -m sim.analyze runs/<run-dir>
```

## Reported configuration

Every number in the write-up comes from this configuration:

| | |
| --- | --- |
| Model | `claude-sonnet-5.5`, effort `medium`, via the CS2680 course model API |
| Workload | EntCollabBench approval subset, the 36 cases naming ≥2 approval roles |
| Cast | 16 personas in fixed order, ENTJ first |
| Budget | `--ticks 8 --energy 10 --steps 6`, `--schedule parallel`, `--concurrency 8` |
| Search | off (`--no-search`) |
| Seed | 0 |
| Scoring | deterministic rule engine, no LLM judge |
| Unit | role verdict: 79 across the 36 cases |
| Host | macOS on Apple silicon; the work is API-bound, not local-compute-bound |

**The team arm reported in the write-up is supervised by ENTJ** (the first name in
cast order), i.e. by a persona. A second full team arm with a persona-free `SUP`
added as a 17th agent is also committed here (`*-supSUP-17a`); it scores 60.8%
against the ENTJ arm's 73.4%, which is the single largest sensitivity in the study.

## Raw measurements

`runs/<timestamp>-<mode>-<tag>-<N>a/` holds, per run:

| File | Contents |
| --- | --- |
| `events.jsonl` | append-only event stream — the primary data |
| `config.json` | the exact configuration that produced the run |
| `checkpoints.json` | per-checkpoint scoring, including each role verdict |
| `snapshot.json` | terminal world state |
| `usage.json` | calls, tokens, USD |
| `artifacts/` | what the agents actually wrote |
| `analysis.json` | derived handoff/contribution graphs and per-agent metrics |

Directory names record the arm: `-supENTJ-16a` is the reported team arm,
`-supSUP-17a` the neutral-supervisor control. `runs/_superseded-supSUP-misaligned/`
holds an earlier supervisor sweep kept for the record and excluded from all analysis.
`runs/handoff/` holds the aggregated cross-structure data and the generated page.

## Figures

Every figure in the write-up is generated by a script in this repository:

| Figure | Script |
| --- | --- |
| Accuracy with 95% CI; error direction; participation; cost | `sim/stats.py` |
| Per-structure sweep table and CSV | `sim/sweep_report.py` |
| Aggregate handoff graphs, who-closes | `sim/handoff.py`, `sim/handoff_page.py` |
| Per-run handoff and contribution graph | `sim/analyze.py` |
| Per-persona bidding and action metrics | `sim/persona_stats.py` |

## Known limitations

- **One run per cell.** 36 cases × 3 structures, each run once. The pairing across
  cases is what buys power; there is no within-cell variance estimate.
- **Material order is a confound.** Policy documents go to agents in fixed cast order
  rather than rotated, so ENTJ / ESTJ / INTJ held material in all 108 runs. Every
  result about *who closed the case* is therefore uninterpretable and is labelled as
  such rather than reported as a persona finding.
- **Two swarm properties are definitional, not observed.** Refusals are always 0 and
  idle agents always N−1, because only one agent runs at a time.
- **Low power on persona effects.** Only the extraversion bid split survives a
  within-run label permutation (+0.59, p = 0.035) on 16 agents.
- **Single model, single scenario.**

## Related

- The 3D replay viewer is a separate project (`office-3d`); it reads `analysis.json`
  from this repository's `runs/`. `DEPLOY.md` covers publishing the replay as a static
  site with the live mode behind a container backend.
- `api.py` + `Dockerfile` + `fly.toml` are that backend. `/api/run` triggers real,
  paid model calls — it has a daily quota and a shared-secret gate, and should not be
  exposed without both.

## Citation

The workload is from EntCollabBench:

```bibtex
@misc{yu2026allinoneagentbenchmarkingrolespecialized,
  title={Beyond the All-in-One Agent: Benchmarking Role-Specialized Multi-Agent Collaboration in Enterprise Workflows},
  author={Tao Yu and Hao Wang and Changyu Li and Shenghua Chai and Minghui Zhang and Zhongtian Luo and Yuxuan Zhou and Haopeng Jin and Zhaolu Kang and Jiabing Yang and YiFan Zhang and Xinming Wang and Hongzhu Yi and Zheqi He and Jing-Shu Zheng and Xi Yang and Yan Huang and Liang Wang},
  year={2026},
  eprint={2605.08761},
  archivePrefix={arXiv},
  primaryClass={cs.MA},
  url={https://arxiv.org/abs/2605.08761}
}
```

A Chinese-language version of the developer notes is in [README.zh-CN.md](README.zh-CN.md),
and `sim/README.md` documents the simulator's internals in more depth.
