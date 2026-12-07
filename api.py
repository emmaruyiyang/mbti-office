"""只有 API 的后端，给公网部署用。

`serve.py` 是开发用的：静态文件 + API 捆在一起，绑 127.0.0.1，没有鉴权。
公网那份不一样——站点本体在 GitHub Pages 上，这儿只剩「起一局 rollout」
和「把事件推回去」两件事，于是多了三样 serve.py 不需要的东西：

  1. CORS。页面在 username.github.io 上，这儿在别的域名上，跨域。
  2. 额度。/api/run 背后是真花钱的模型调用，裸露在公网等于请全网喝酒。
  3. 口令。额度挡得住顺手点的人，挡不住盯上你的人。

编排逻辑一行都不重写：_spawn / _tail / _exit_note 直接从 serve.py 借，
那套「子进程 + tail 文件」已经在本地跑过上百局了，再抄一份只会抄出分歧。
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from collections import defaultdict
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from serve import MAX_TICKS, MBTI, RUNS, _exit_note, _spawn, _tail


# ------------------------------------------------------------ 配置

def _origins() -> list[str]:
    raw = os.environ.get("ALLOW_ORIGIN", "*")
    return [o.strip() for o in raw.split(",") if o.strip()]


ALLOW = _origins()
TOKEN = os.environ.get("ACCESS_TOKEN", "").strip()
# 真跑的日额度。两条都要：按 IP 的挡住单个人连点，全局的兜住「很多人各点一次」。
PER_IP = int(os.environ.get("DAILY_LIVE_PER_IP", "2"))
TOTAL = int(os.environ.get("DAILY_LIVE_TOTAL", "20"))

_spent: dict[str, dict[str, int]] = defaultdict(dict)   # 日期 -> {ip: 次数}
_spent_lock = threading.Lock()


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _charge(ip: str) -> str:
    """记一次真跑。返回空串表示放行，否则是拒绝的理由。

    先查后记，而且整段在锁里——不然两个请求同时卡在「查到还剩 1 次」上，
    会双双放行，额度就形同虚设。
    """
    day = _today()
    with _spent_lock:
        for d in list(_spent):          # 只留今天，不然内存按天涨
            if d != day:
                del _spent[d]
        today = _spent[day]
        if sum(today.values()) >= TOTAL:
            return "today's shared budget for live runs is used up; try again tomorrow"
        if today.get(ip, 0) >= PER_IP:
            return f"you've started {PER_IP} live runs today; try again tomorrow"
        today[ip] = today.get(ip, 0) + 1
    return ""


def _refund(ip: str) -> None:
    """子进程没起来就把额度退回去，别让一次失败白扣一格。"""
    with _spent_lock:
        today = _spent.get(_today())
        if today and today.get(ip):
            today[ip] -= 1


# ------------------------------------------------------------ HTTP

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    # ---------- 基础件

    def _client_ip(self) -> str:
        # Fly / 多数 PaaS 都在前面加了一层代理，socket 里的地址是代理的。
        for h in ("Fly-Client-IP", "CF-Connecting-IP", "X-Real-IP"):
            v = self.headers.get(h)
            if v:
                return v.strip()
        fwd = self.headers.get("X-Forwarded-For")
        if fwd:
            return fwd.split(",")[0].strip()
        return self.client_address[0]

    def _cors(self) -> None:
        origin = self.headers.get("Origin", "")
        if "*" in ALLOW:
            self.send_header("Access-Control-Allow-Origin", "*")
        elif origin in ALLOW:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Access-Token")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def _json(self, obj, status=200) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self._cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authed(self, query: dict) -> bool:
        """EventSource 发不了自定义头，所以口令也认 query string。"""
        if not TOKEN:
            return True
        given = (self.headers.get("X-Access-Token")
                 or (query.get("token") or [""])[0]).strip()
        return given == TOKEN

    # ---------- 路由

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.send_header("Access-Control-Max-Age", "86400")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self):
        u = urlparse(self.path)
        if u.path != "/api/run":
            self._json({"error": "not found"}, 404)
            return
        if not self._authed(parse_qs(u.query)):
            self._json({"error": "this backend needs an access token"}, 401)
            return
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 64_000:
                raise ValueError
            cfg = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(cfg, dict):
                raise ValueError
        except Exception:
            self._json({"error": "malformed request"}, 400)
            return

        ip = self._client_ip()
        charged = False
        if cfg.get("live"):
            why = _charge(ip)
            if why:
                self._json({"error": why}, 429)
                return
            charged = True

        out = _spawn(cfg)
        if "error" in out and charged:
            _refund(ip)
        self._json(out, 400 if "error" in out else 200)

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path in ("/", "/healthz"):
            self._json({"ok": True})
            return
        if u.path == "/api/runs":
            if not self._authed(q):
                self._json({"error": "this backend needs an access token"}, 401)
                return
            with _spent_lock:
                used = sum(_spent.get(_today(), {}).values())
            self._json({"running": [], "max_ticks": MAX_TICKS, "mbti": MBTI,
                        "live_left_today": max(0, TOTAL - used)})
            return
        if u.path == "/api/stream":
            if not self._authed(q):
                self._json({"error": "this backend needs an access token"}, 401)
                return
            self._stream((q.get("run") or [""])[0])
            return
        self._json({"error": "not found"}, 404)

    def _stream(self, name):
        if not re.fullmatch(r"[0-9A-Za-z\-]+", name or "") or not (RUNS / name).is_dir():
            self._json({"error": "no such run"}, 404)
            return
        self.send_response(200)
        self._cors()
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Accel-Buffering", "no")
        # SSE 是不定长的，HTTP/1.1 下必须显式说明，否则客户端会等一个
        # 永远不来的 Content-Length。
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()

        def send(kind, payload):
            chunk = (f"event: {kind}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
                     ).encode("utf-8")
            self.wfile.write(f"{len(chunk):X}\r\n".encode() + chunk + b"\r\n")
            self.wfile.flush()

        try:
            send("open", {"run": name})
            broke = False
            for kind, payload in _tail(name):
                if kind == "failed":
                    send("failed", {"reason": payload})
                    break
                if kind == "log":
                    send("log", {"line": payload})
                    continue
                if payload.get("type") == "agent_error":
                    broke = True
                send("step", payload)
            else:
                note = _exit_note(name, force=broke)
                send("failed" if note else "end", {"reason": note, "run": name})
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass


if __name__ == "__main__":
    port = int(os.environ.get("PORT") or (sys.argv[1] if len(sys.argv) > 1 else 8080))
    print(f"api on 0.0.0.0:{port} · origins={ALLOW} · token={'yes' if TOKEN else 'no'} "
          f"· live {PER_IP}/ip/day, {TOTAL}/day", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
