"""开发用静态服务器：禁用缓存，避免改了 ES module 浏览器还拿旧文件。

另外带一个很小的「现场 rollout」接口，给 3D 播放器用：
  POST /api/run     提交 {cast, mode, question, ticks, live, ...}，起一个 sim.run 子进程
  GET  /api/stream  SSE，把那次 run 正在写的 events.jsonl 一行一行推给浏览器
  GET  /api/runs    当前这台机器上还在跑的 run

为什么是「子进程 + tail 文件」而不是把模拟器 import 进来：events.jsonl 本来就是
逐行 flush 的真数据源，跟着它读，网页看到的和落盘的永远是同一份；
而且一次 rollout 崩了只会崩掉那个子进程，不会把服务器带走。
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs


ROOT = "."
SIM_ROOT = Path(__file__).resolve().parent     # 模拟器在这儿，和站点根不是一个目录
RUNS = SIM_ROOT / "runs"

MBTI = ["INTJ", "INTP", "ENTJ", "ENTP", "INFJ", "INFP", "ENFJ", "ENFP",
        "ISTJ", "ISFJ", "ESTJ", "ESFJ", "ISTP", "ISFP", "ESTP", "ESFP"]
MODES = ("market", "swarm", "team")

# 花钱的那一头：真跑时每一轮每个 agent 都会调一次模型，所以轮数和人数都要封顶。
# 这两个上限和前端那两个输入框是同一套数，改这儿要连前端一起改。
MAX_TICKS = 12
MAX_AGENTS = 16

_jobs: dict[str, dict] = {}        # run_dir 名 -> {proc, live}
_lock = threading.Lock()


def _python() -> str:
    """跑子进程用哪个解释器。

    优先项目自己的 .venv —— anthropic 装在那儿。用 sys.executable 的话，
    谁用系统 python3 起的服务器，真跑就会死在「没装 anthropic」上，
    而命令行里同一条命令是好的，查起来很费劲。
    """
    venv = SIM_ROOT / ".venv" / "bin" / "python"
    return str(venv) if venv.exists() else sys.executable


def _live_running() -> bool:
    with _lock:
        return any(j["live"] and j["proc"].poll() is None for j in _jobs.values())


def _spawn(cfg: dict) -> dict:
    """校验配置、起子进程。返回 {"run": 目录名} 或 {"error": 原因}。"""
    cast = [str(x).strip().upper() for x in cfg.get("cast") or []]
    bad = [c for c in cast if c not in MBTI]
    if bad:
        return {"error": f"unknown persona: {', '.join(bad)}"}
    if not 1 <= len(cast) <= MAX_AGENTS:
        return {"error": f"pick between 1 and {MAX_AGENTS} personas"}
    if len(set(cast)) != len(cast):
        return {"error": "duplicate personas in the cast"}

    mode = str(cfg.get("mode") or "market")
    if mode not in MODES:
        return {"error": f"mode must be one of {', '.join(MODES)}"}

    question = str(cfg.get("question") or "").strip()
    if not question:
        return {"error": "the question is empty"}
    if len(question) > 4000:
        return {"error": "the question is too long (4000 characters max)"}

    try:
        ticks = int(cfg.get("ticks", 4))
    except (TypeError, ValueError):
        return {"error": "ticks must be a number"}
    if not 1 <= ticks <= MAX_TICKS:
        return {"error": f"ticks must be between 1 and {MAX_TICKS}"}

    live = bool(cfg.get("live"))
    model = str(cfg.get("model") or "claude-sonnet-5-5")
    if not re.fullmatch(r"claude-[a-z0-9.\-]+", model):
        return {"error": "unrecognised model id"}
    provider = str(cfg.get("provider") or "anthropic")
    if provider not in ("anthropic", "cs2680"):
        return {"error": "unrecognised provider"}

    # 一次只许有一个真跑。两个一起跑的话账单翻倍，而页面上只看得见一个。
    if live and _live_running():
        return {"error": "a live run is already going; wait for it to finish"}

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    name = f"{stamp}-{mode}-live-{len(cast)}a"
    k = 2
    while (RUNS / name).exists():
        name = f"{stamp}-{mode}-live-{len(cast)}a-{k}"
        k += 1
    (RUNS / name).mkdir(parents=True)

    argv = [_python(), "-m", "sim.run",
            "--cast", ",".join(cast),
            "--mode", mode,
            "--question", question,
            "--ticks", str(ticks),
            "--model", model,
            "--provider", provider,
            "--tag", "live",
            "--run-dir", name]
    if live:
        argv.append("--live")

    log = (RUNS / name / "live.log").open("w", encoding="utf-8")
    proc = subprocess.Popen(argv, cwd=str(SIM_ROOT), stdout=log,
                            stderr=subprocess.STDOUT,
                            env=os.environ | {"PYTHONUNBUFFERED": "1"})
    with _lock:
        _jobs[name] = {"proc": proc, "live": live}
    return {"run": name, "live": live, "ticks": ticks, "cast": cast, "mode": mode}


def _tail(name: str):
    """同时跟着 events.jsonl 和 live.log 读，yield ("step", 事件) / ("log", 文本行)。

    两个都要：事件流画图，live.log 才看得出「它还活着」——两轮之间模型在想的
    那几十秒里事件流是空的，只有 live.log 会打出轮次和累计花费。
    错误原文也只在 live.log 里。

    结束条件是「子进程退出 + 两个文件都再没有新行」。只看进程退出不够：
    进程刚退出时缓冲区里可能还压着最后几行，那样 rollout_end 就丢了，
    页面会一直停在倒数第二步。
    """
    base = RUNS / name
    ev_path, log_path = base / "events.jsonl", base / "live.log"
    deadline = time.time() + 90          # 子进程起步 + 预检的等待上限
    while not ev_path.exists():
        if time.time() > deadline:
            yield ("failed", "the run produced no events")
            return
        time.sleep(0.2)

    fhs, bufs = {}, {"step": "", "log": ""}
    fhs["step"] = ev_path.open("r", encoding="utf-8")
    try:
        def drain() -> bool:
            """把两个文件现有的内容读干净，吐出完整的行。有新内容就返回 True。"""
            if "log" not in fhs and log_path.exists():
                fhs["log"] = log_path.open("r", encoding="utf-8", errors="replace")
            moved = False
            for kind, fh in list(fhs.items()):
                chunk = fh.read()
                if not chunk:
                    continue
                moved = True
                bufs[kind] += chunk
                while "\n" in bufs[kind]:
                    line, bufs[kind] = bufs[kind].split("\n", 1)
                    line = line.strip()
                    if not line:
                        continue
                    if kind == "log":
                        out.append(("log", line))
                    else:
                        try:
                            out.append(("step", json.loads(line)))
                        except json.JSONDecodeError:
                            pass
            return moved

        while True:
            out: list = []
            moved = drain()
            yield from out
            if moved:
                continue
            with _lock:
                job = _jobs.get(name)
            if job is None or job["proc"].poll() is not None:
                out = []
                if drain():          # 再扫一遍，确认真的没有尾巴了
                    yield from out
                    continue
                return
            time.sleep(0.15)
    finally:
        for fh in fhs.values():
            fh.close()


def _exit_note(name: str, force: bool = False) -> str:
    """出问题时，把子进程最后几行输出带回页面。

    不带的话页面只会看到「0 个事件就结束了」，而原因（没密钥、余额不够）
    全在那个日志文件里，用户看不到。

    force 是给「退出码 0 但中途其实挂了」用的：rollout 撞上不可重试的错误时
    run.py 会中止、照常收尾、然后返回 0，页面就只看到一句 finished，
    一个事件都没有也不说为什么。见 _stream 里对 agent_error 的统计。
    """
    with _lock:
        job = _jobs.get(name)
    code = job["proc"].poll() if job else None
    if not code and not force:
        return ""
    log = RUNS / name / "live.log"
    text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
    lines = [l for l in text.splitlines() if l.strip()]
    return "\n".join(lines[-6:]) or f"the run exited with code {code}"


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()

    def log_message(self, fmt, *args):
        pass

    # ------------------------------------------------------------ API

    def _json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if urlparse(self.path).path != "/api/run":
            self.send_error(404)
            return
        try:
            n = int(self.headers.get("Content-Length") or 0)
            cfg = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(cfg, dict):
                raise ValueError
        except Exception:
            self._json({"error": "malformed request"}, 400)
            return
        out = _spawn(cfg)
        self._json(out, 400 if "error" in out else 200)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/api/stream":
            self._stream(parse_qs(u.query).get("run", [""])[0])
            return
        if u.path == "/api/runs":
            with _lock:
                busy = [k for k, j in _jobs.items() if j["proc"].poll() is None]
            self._json({"running": busy, "max_ticks": MAX_TICKS, "mbti": MBTI})
            return
        super().do_GET()

    def _stream(self, name):
        # 目录名只能是我们自己发出去的那种形状，挡掉 ../ 之类
        if not re.fullmatch(r"[0-9A-Za-z\-]+", name or "") or not (RUNS / name).is_dir():
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()

        def send(kind, payload):
            self.wfile.write(f"event: {kind}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
                             .encode("utf-8"))
            self.wfile.flush()

        try:
            send("open", {"run": name})
            broke = False
            for kind, payload in _tail(name):
                if kind == "failed":
                    send("failed", {"reason": payload})
                    return
                if kind == "log":
                    send("log", {"line": payload})
                    continue
                # agent_error 不一定致命（重试可能就好了），但要是 rollout 因此
                # 提前收场，页面得说得出原因，而不是干巴巴一句 finished
                if payload.get("type") == "agent_error":
                    broke = True
                send("step", payload)
            note = _exit_note(name, force=broke)
            send("failed" if note else "end", {"reason": note, "run": name})
        except (BrokenPipeError, ConnectionResetError):
            pass          # 用户关了页面或者换了 run，正常情况


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 4178
    if len(sys.argv) > 2:
        ROOT = sys.argv[2]        # 可以把站点根指到别的目录（例如 office-3d）
    print(f"serving {ROOT} on http://127.0.0.1:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
