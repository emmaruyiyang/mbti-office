<div align="center">

# MBTI Office

### 16 agents, one task, three ways of deciding who takes it

![runs](https://img.shields.io/badge/runs-108-blue)
![model](https://img.shields.io/badge/model-claude--sonnet--5.5-8A2BE2)
![python](https://img.shields.io/badge/python-3.14-green)
![judge](https://img.shields.io/badge/scoring-rule%20engine%2C%20no%20LLM%20judge-orange)

</div>

A multi-agent system's allocation rule is usually one line of code. In an organization
that same rule decides who speaks and who signs off. Benchmarks score the final answer,
so the structure that produced it is never measured. **This measures it.**

**The result:** structure changes *who takes part* far more than *whether the answer is
right*. Accuracy spans 19 points; participation concentration spans 4.5×. Of 81 wrong
verdicts, **zero were too lenient**.

CS2680 (Modern AI Systems) final project, research track · Ruyi Yang ·
[poster](poster.pdf)

---

## ⚡ See it work in two minutes

Offline stub — no API calls, no cost, verifies the plumbing:

```bash
python3 -m sim.run --mode market --agents 16
```

Every run behind every published number is committed here, so the statistics
reproduce without spending anything:

```bash
./.venv/bin/python -m sim.stats
```

## 🎯 What is being measured

One variable: the allocation rule. Personas, case, materials, energy budget, search
budget, completion test and scoring are identical across arms.

| `--mode` | Task visibility | Who decides whether to act | Handoff graph |
| --- | --- | --- | --- |
| `market` | everyone | each agent bids; a rule settles it | emergent |
| `team` | supervisor only | supervisor assigns, cannot be refused | star, with return edges |
| `swarm` | current holder only | holder hands over unilaterally | chain |

> **The constraint that makes this a measurement.** The scheduler decides *who wakes*,
> never *who gets the task*. Task flow can only come from an agent calling `handoff` or
> `claim`. The moment code judges which task should go to whom, the handoff graph is a
> portrait of the router — which is why CrewAI, a LangGraph supervisor and AutoGen's
> GroupChat could not be the substrate.

## 📊 Results

36 EntCollabBench approval cases × 3 structures = 108 runs. 79 role verdicts per arm.
95% intervals are a cluster bootstrap resampled by case.

| Structure | Accuracy | 95% CI | Gini | Never acted (of 16) | $/run |
| --- | --- | --- | --- | --- | --- |
| Market | 78.5% | 68.5–88.0% | 0.18 | 0.0 | 0.21 |
| Team (ENTJ supervises) | 73.4% | 63.5–82.9% | 0.37 | 3.8 | 0.12 |
| Team (neutral `SUP`, 17 agents) | 60.8% | 49.4–72.2% | 0.35 | 3.1 | 0.13 |
| Swarm | 59.5% | 46.9–71.1% | 0.81 | 12.9 | 0.05 |

Market beats swarm by 19.0 pp (permutation p = 0.0006); team beats swarm by 13.9 pp
(p = 0.034); **market and team are not separated** (5.1 pp, p = 0.48).

**The largest sensitivity is who supervises.** Swapping ENTJ for a persona-free `SUP`
costs 12.7 points (p = 0.049) and leaves the team indistinguishable from the swarm
(+1.3 pp, p = 1.0) — while participation barely moves. Within the team structure, the
supervisor's persona moves accuracy without moving participation.

```bash
./.venv/bin/python -m sim.stats              # the three main arms, + Q, McNemar, error direction, cost
./.venv/bin/python -m sim.supervisor_check   # the neutral-SUP control arm against the rest
```

`sim.stats` only looks at 16-agent runs, so the 17-agent control arm lives in its own
script; both share the same bootstrap and permutation functions. The two resample
independently, so intervals can differ in the last decimal.

## 📦 Installation

```bash
git clone https://github.com/emmaruyiyang/mbti-office.git
cd mbti-office
python3 -m venv .venv && ./.venv/bin/pip install -r requirements.txt
cp .env.example .env     # then fill in CS2680_API or ANTHROPIC_API_KEY
```

Python 3.14.8, `anthropic==2.6.0`. Standard library only for every statistic — no
numpy, no scipy.

### Benchmark data

The workload is the approval subset of [EntCollabBench](https://arxiv.org/abs/2605.08761),
not redistributed here:

```bash
huggingface-cli download Kirito-Lab/EntCollabBench --repo-type dataset --local-dir data/entcollab
```

Then unzip `local_data.zip` in place. Needed to re-run the sweep, and for the
error-direction analysis in `sim.stats`; accuracy alone reads from the committed
`checkpoints.json`.

## 🔬 Reproduce the sweep

108 live runs, about $14. Resumable — a completed (case, structure, supervisor) triple
is skipped, so Ctrl-C costs nothing.

```bash
set -a; . ./.env; set +a
./.venv/bin/python -m sim.sweep --dry-run          # what would run
./.venv/bin/python -m sim.sweep                    # the whole thing
./.venv/bin/python -m sim.sweep --modes team --supervisor NEUTRAL   # control arm
```

Reported configuration: `claude-sonnet-5.5` at effort `medium` via the CS2680 course
model API · 16 personas in fixed order, ENTJ first · `--ticks 8 --energy 10 --steps 6`
· `--schedule parallel --concurrency 8` · `--no-search` · seed 0 · macOS on Apple
silicon (the work is API-bound).

Then: `sim.stats` for the statistics, `sim.handoff && sim.handoff_page` for the
aggregate handoff graphs, `sim.analyze runs/<dir>` for one run,
`sim.persona_stats` for per-persona metrics. Every figure in the write-up comes from
one of these.

## 📁 What is in `runs/`

| File | Contents |
| --- | --- |
| `events.jsonl` | append-only event stream — the primary data |
| `config.json` | the exact configuration that produced the run |
| `checkpoints.json` | per-checkpoint scoring, including each role verdict |
| `usage.json` | calls, tokens, USD |
| `artifacts/` | what the agents actually wrote |
| `analysis.json` | derived handoff and contribution graphs, per-agent metrics |

Directory names record the arm: `-supENTJ-16a` is the reported team arm, `-supSUP-17a`
the neutral-supervisor control. `_superseded-supSUP-misaligned/` is an earlier
supervisor sweep, kept for the record and excluded from all analysis.

## ⚠️ Limitations

- **One run per cell.** The pairing across cases buys the power; there is no
  within-cell variance estimate.
- **Material order is a confound.** Policy documents go out in fixed cast order, so
  ENTJ / ESTJ / INTJ held material in all 108 runs. Every result about *who closed the
  case* is labelled uninterpretable rather than reported as a persona finding.
- **Two swarm properties are definitional, not observed.** Refusals are always 0 and
  idle agents always N−1, because one agent runs at a time.
- **Low power on personas.** Only the extraversion bid split survives a within-run
  label permutation (+0.59, p = 0.035), on 16 agents.
- **Single model, single scenario.**

## 📖 Learn more

- [`sim/README.md`](sim/README.md) — simulator internals: the blackboard architecture,
  the two graphs, why handoffs are forced, every metric's definition.
- [`DEPLOY.md`](DEPLOY.md) — publishing the replay as a static site, with the live mode
  behind a container backend. `/api/run` triggers paid model calls; it has a daily
  quota and a shared-secret gate and should not be exposed without both.
- [`site/`](site/) — the 3D office that replays a run step by step, live at
  **<https://emmaruyiyang.github.io/mbti-office/>**, and
  [`site/PLAYER.md`](site/PLAYER.md) for how an event maps to what you see on screen.
  `site/runs` is a symlink to `runs/`, so the viewer reads the logs in place.

  ![One swarm run replayed in the 3D office: ENTJ passes the baton to ESTJ while the other fourteen agents stay at their desks](media/swarm_9_flow.gif)

  The GIF above is the full 1280×800 frame. The original H.264 recording it was made
  from is [`media/swarm_9_flow.mp4`](media/swarm_9_flow.mp4) (623 KB) — GitHub strips
  `<video>` tags that point at repository files, so it cannot be played inline here.

  One swarm run (case `appr_single_9`, 15 steps, played back at 4×). The Flow panel
  at lower right draws the handoff graph as it happens: ENTJ posts the first artifact,
  passes the baton to ESTJ, and ESTJ closes. Two agents carry the run; the other
  fourteen never act.

## 📚 Citation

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
