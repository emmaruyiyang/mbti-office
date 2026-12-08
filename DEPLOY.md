# Public deployment

The site splits in two, because the halves ask different things of a host:

| | Where | Why |
| --- | --- | --- |
| **Replay** (3D scene + every recorded run) | GitHub Pages | static files; Pages serves them as they are |
| **Live** (run a round on the spot) | a container, e.g. Fly.io | needs a subprocess, an API key, and a connection held open for minutes — Pages can do none of these |

If you only want to publish Replay, the first section is enough. The Live toggle can
stay; it will not error. With `api` empty it calls same-origin, and on failure the panel
shows "Could not reach the server".

Every path below is relative to the root of this repository. The 3D scene and the replay
layer live in `site/`; the simulator that produces the runs they replay is everything else.
They are one repository on purpose: `site/runs` is a symlink to `../runs`, so a single
checkout has both the viewer and the data it replays, and the Pages build needs no second
checkout.

---

## 1 · Replay on GitHub Pages

```bash
cd site && BASE_PATH=/<repo-name> npm run build
```

`dist/` is what you publish (about 34M). The script does three things for you that are
easy to get wrong by hand:

1. **It copies `player.js` in.** In development it sits next to `index.html`, and
   `build-site.mjs` did not originally handle it.
2. **It copies `runs/` for real.** On a development machine that is a symlink to
   `personspace/runs`; git stores the symlink itself, Pages does not follow it, and the
   browser gets a text file of a few dozen bytes. Only what the replay actually reads is
   copied: `index.json` and each run's `events.jsonl`.
3. **It writes `.nojekyll`.** Without it, Pages runs Jekyll and drops every directory
   starting with `_` — which `runs/_superseded-supSUP-misaligned/` is.

`BASE_PATH` has to be right. When Pages serves from `<username>.github.io/<repo-name>/`,
a page-level `/runs/index.json` resolves to `<username>.github.io/runs/` and 404s. It can
only be left empty when the site itself sits at the root. A custom domain on the
*user* site does not do that: this repo is served at `www.ruyiyang.com/mbti-office/`,
so the prefix is still the repo name, which is what the workflow passes.

### Size

`persona-space-office.glb` alone is 19M, and the first paint waits on it. The Pages repo
limit is 1G, so it fits, but it is painful on a phone. The fix is to compress the GLB —
Draco or meshopt will usually get it to a third.

**Do not use Git LFS.** Pages does not resolve LFS pointers; it hands the browser the
few-hundred-byte pointer file instead, the model simply fails to open, and the error
message tells you nothing.

---

## 2 · The Live backend

### What it actually has to do

What happens after Run is clicked:

```
browser ──POST /api/run──→ backend ──spawns──→ python -m sim.run --live
                                                      │ reads ANTHROPIC_API_KEY, calls the model
                                                      ↓ flushes line by line
browser ←─SSE /api/stream─ backend ←──tail──── runs/<name>/events.jsonl
```

So the backend must be able to **spawn a subprocess** and **hold a connection open for
minutes**. Serverless platforms like Vercel and Cloudflare Workers can do neither —
function timeouts are in seconds and there is no process model at all. You need a real
container: Fly.io, Render and Railway all work.

### Deploying (Fly.io as the example)

```bash
cd personspace && fly launch --no-deploy --name personspace-api
```

Set `ALLOW_ORIGIN` in `fly.toml` to your Pages domain. Then:

```bash
fly secrets set ANTHROPIC_API_KEY=sk-ant-xxxx ACCESS_TOKEN=$(openssl rand -hex 12)
```

```bash
fly deploy
```

```bash
curl https://personspace-api.fly.dev/healthz
```

### Build the frontend again, pointed at the backend

```bash
cd site && BASE_PATH=/<repo-name> API_URL=https://personspace-api.fly.dev API_TOKEN=<the string from above> npm run build
```

---

## 3 · Money and abuse

**This is the one genuinely dangerous part.** Behind `/api/run` are model calls billed
by the token; exposed on the open internet, it buys the whole world a drink. `api.py`
has four gates, all defaulting to the conservative side:

| Gate | Where | Default |
| --- | --- | --- |
| Daily quota per IP | `DAILY_LIVE_PER_IP` | 2 runs |
| Global daily quota | `DAILY_LIVE_TOTAL` | 20 runs |
| Only one live run at a time | `_live_running()` in `serve.py` | hard-coded |
| Tick and agent caps | `MAX_TICKS` / `MAX_AGENTS` in `serve.py` | 12 / 16 |

**`ACCESS_TOKEN` is not a security boundary.** EventSource cannot send custom headers, so
the token has to travel in the query string, and it gets built into the frontend source —
one look at view-source and it is yours. It stops casual clicking; the real gates are the
two daily quotas above. To actually stop someone you need a login.

The quotas are in-memory counters and reset when the machine restarts. In `fly.toml`,
`min_machines_running = 0` means the machine stops when nobody is using it — which means
**a stop is a quota reset**. If that bothers you, set it to 1 (a few dollars a month) or
persist the counter to disk.

The key lives only in the backend's environment. It never reaches the frontend and never
reaches git — `.env` is already in `.gitignore`.

### Do the arithmetic first

One live run = agents × ticks model calls. 16 agents × 12 ticks caps at 192 calls, which
at this sweep's observed usage is somewhere between a few cents and a dollar or so per
run. `DAILY_LIVE_TOTAL=20` therefore means **about $20 a day, maximum**. Set it to a
number you are willing to lose.

---

## 4 · Checking it locally

Run the two servers separately, which is the cross-origin shape you get in production:

```bash
cd personspace && ALLOW_ORIGIN=http://localhost:4178 ACCESS_TOKEN=testtok .venv/bin/python -m api 8099
```

```bash
python3 serve.py 4178 site
```

Temporarily set `window.PERSONSPACE` in `site/index.html` to
`{ base: '', api: 'http://localhost:8099', token: 'testtok' }`, open
http://localhost:4178/index.html, and run a round from the Live panel with **Dry**
selected — that uses the stub and costs nothing. Set the line back to empty when you are
done.
