"""目标一：只用一条虚构记录验证本机开发环境，不连接业务库或外部 API。"""
import argparse
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from importlib.metadata import version
from urllib.parse import urlsplit

import pdfplumber
import requests
from flask import Flask, jsonify, render_template_string
from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parents[1]
ROW = ("TEST-001", "测试机构（虚构）", "2024Q4", 12345)
FIELDS = ("id", "manager", "period", "amount_100th_wan")
KEYS = ("ANNUITY_BASE_URL", "ANNUITY_MODEL", "ANNUITY_USER", "ANNUITY_API_KEY")


def check(ok, name):
    if not ok:
        raise RuntimeError(name)
    print("PASS", name)


def build_request(cfg, prompt="仅用于本地格式验证"):
    """仅构造请求，不发送。不要打印请求对象。"""
    base, model, user, secret = [cfg.get(k, "").strip() for k in KEYS]
    url = urlsplit(base)
    if (url.scheme != "https" or not url.hostname or url.username or url.password
            or url.query or url.fragment or not model or not user or not secret
            or user.upper().startswith("SX-") or "@" in user
            or any(not 33 <= ord(c) <= 126 for c in user + secret)):
        raise ValueError("配置不完整或格式不符")
    return requests.Request(
        "POST", base.rstrip("/") + "/chat/completions",
        headers={"Authorization": "Bearer " + secret, "Efunds-User-Name": "SX-" + user,
                 "Efunds-Source": "2026-SX"},
        json={"model": model, "stream": False, "temperature": 1.0,
              "messages": [{"role": "user", "content": prompt}]},
    ).prepare()


def check_config():
    import json
    demo = dict(zip(KEYS, ["https://local.invalid/v1/", "demo", "demo", "unused"]))
    req = build_request(demo)
    check(req.method == "POST" and req.url == "https://local.invalid/v1/chat/completions"
          and req.headers["Efunds-User-Name"] == "SX-demo"
          and req.headers["Efunds-Source"] == "2026-SX"
          and req.headers["Authorization"] == "Bearer unused"
          and req.headers["Content-Type"] == "application/json"
          and json.loads(req.body)["stream"] is False, "模型请求格式（虚构配置，未发送）")
    from local_config import load_config
    cfg = load_config()
    missing = [k for k in KEYS if not cfg.get(k)]
    if missing:
        print("SKIP 实际配置检查，未设置", ", ".join(missing))
    else:
        try:
            build_request(cfg)
        except (ValueError, requests.RequestException):
            raise RuntimeError("请对照运行说明检查模型环境变量") from None
        print("PASS 实际配置格式（本项仅离线校验，授权结果见 API 联调记录）")


def read(db):
    with closing(sqlite3.connect(db)) as conn:
        rows = conn.execute("SELECT id, manager, period, amount_100th_wan FROM demo").fetchall()
    if len(rows) != 1:
        raise RuntimeError("演示数据应只有一条")
    return dict(zip(FIELDS, rows[0]))


def app_for(db):
    app = Flask(__name__, static_folder=None)

    @app.get("/api/demo")
    def api():
        return jsonify(read(db))

    @app.get("/")
    def page():
        row = read(db)
        return render_template_string("""<!doctype html><html lang="zh-CN">
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>企业年金 · 本地环境验证</title>
<style>
body{background:#f3f6f8;color:#18354a;margin:10vh auto;padding:0 5%;max-width:640px;font:16px/1.7 system-ui}
main{background:white;border-top:5px solid #087568;padding:6%;box-shadow:0 12px 32px #1430440c}
strong,a{color:#00695d}h1{font-size:1.6rem}b{font-size:2.4rem}small{color:#526374}
</style><main><strong>目标一　/　本地环境验证</strong>
<h1>{{ row.manager }} · {{ row.period }}</h1>
组合资产金额<br><b>{{ amount }}</b> 万元
<p>仅供测试 · 非真实行业数据</p>
<small>SQLite 记录 {{ row.id }}　·　<a href="/api/demo">查看 JSON 原始记录</a></small>
</main></html>""", row=row, amount=f"{row['amount_100th_wan']/100:.2f}")

    return app


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--serve", action="store_true", help="检查后保留网页，Ctrl+C 停止")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--seconds", type=int, default=0, help="服务自动关闭秒数，默认持续运行")
    args = parser.parse_args()
    print("Python", sys.version.split()[0], "SQLite", sqlite3.sqlite_version,
          "Flask", version("Flask"), "requests", requests.__version__, "pdfplumber", pdfplumber.__version__)
    check_config()
    tmp = ROOT / ".tmp"
    tmp.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=tmp) as folder:
        db = Path(folder) / "demo.sqlite"
        with closing(sqlite3.connect(db)) as conn, conn:
            conn.execute("CREATE TABLE demo(id TEXT PRIMARY KEY, manager TEXT, period TEXT, amount_100th_wan INTEGER)")
            conn.execute("INSERT INTO demo VALUES(?,?,?,?)", ROW)
        expected = dict(zip(FIELDS, ROW))
        check(read(db) == expected, "SQLite 写入、提交、关闭并重新读取 TEST-001")
        server = make_server("127.0.0.1", args.port if args.serve else 0, app_for(db))
        url = f"http://127.0.0.1:{server.server_port}"
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with requests.Session() as client:
                client.trust_env = False
                data = client.get(url + "/api/demo", timeout=5)
                check(data.status_code == 200 and data.json() == expected, "GET /api/demo 200，字段与数据库一致")
                page = client.get(url + "/", timeout=5)
                check(page.status_code == 200 and "text/html" in page.headers["Content-Type"]
                      and all(v in page.text for v in [*ROW[:3], "123.45", "非真实行业数据"]),
                      "GET / 200，HTML 含测试标识、机构、季度与金额 123.45 万元")
                check(client.get(url + "/.env", timeout=5).status_code == 404, "未公开本地配置文件路径")
            if args.serve:
                print(url, "按 Ctrl+C 停止", flush=True)
                until = time.monotonic() + args.seconds
                while thread.is_alive() and (args.seconds <= 0 or time.monotonic() < until):
                    thread.join(0.5)
        except KeyboardInterrupt:
            pass
        finally:
            server.shutdown()
            server.server_close()
            thread.join()
    check(not db.exists(), "临时测试库已清理")


if __name__ == "__main__":
    main()
