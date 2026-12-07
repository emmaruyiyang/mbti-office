# 后端镜像：只装模拟器和 API，不含站点本体（那部分在 GitHub Pages 上）。
FROM python:3.12-slim

WORKDIR /app

# 先装依赖再拷代码，这样改代码不会让依赖层失效
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 只拷后端真正用到的：模拟器、开发服务器（api.py 从它借编排逻辑）、API 本体。
# data/entcollab 那 7M 故意不拷——网页上的 live 一律是自由提问（--question），
# 走的是 free 场景，碰不到 benchmark 数据。
COPY sim/ ./sim/
COPY serve.py api.py ./

# 子进程要往这儿写 events.jsonl / live.log。容器重启就没了，这没关系：
# 事件在产生的同时就通过 SSE 推给浏览器了，这里只是中转。
RUN mkdir -p runs

ENV PYTHONUNBUFFERED=1 PORT=8080
EXPOSE 8080
CMD ["python", "-m", "api"]
