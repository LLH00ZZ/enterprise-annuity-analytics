"""Windows 双击入口的本机服务。查询逻辑和开关沿用 adapter29。"""
import argparse
import http.client
import os
from pathlib import Path
import socket
import webbrowser

from adapter29 import configured, evaluation

HOST = '127.0.0.1'
HEALTH = '/api/desktop/ready'
ROOT = Path(__file__).resolve().parent


def running(port, marker):
    conn = http.client.HTTPConnection(HOST, port, timeout=0.6)
    try:
        conn.request('GET', HEALTH)
        res = conn.getresponse()
        return res.status == 200 and res.read(len(marker) + 1) == marker
    except (OSError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def show(port, mode, open_browser):
    url = f'http://{HOST}:{port}/'
    print(f'{url}  {mode}', flush=True)
    if open_browser:
        try:
            if webbrowser.open(url):
                return
        except (OSError, webbrowser.Error):
            pass
        print('请复制上方地址到浏览器。', flush=True)


def application(service, enabled=True):
    import sys
    module = str(ROOT.parent / 'analysis')
    if module not in sys.path:
        sys.path.insert(0, module)
    if enabled and service.live:
        try:
            from insight32.service import Analysis, register, VERSION
            active = Analysis(service)
            if active.enabled:
                app = evaluation.create_app(active)
                register(app, active)
                return app, VERSION + '-' + str(active.cfg['automatic'])
        except Exception as exc:
            print('分析模块未启动，保留原查询功能。', type(exc).__name__)
    return evaluation.create_app(service), 'off'

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--offline', action='store_true')
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--no-insight', action='store_true')
    args = parser.parse_args()
    os.chdir(ROOT)
    print('正在启动企业年金智能问数…', flush=True)
    service = configured(not args.offline)
    app, analysis = application(service, not args.no_insight)
    mode = service.mode + (' · 联网' if service.live else ' · 离线')
    mode += ' · AI 解读' if analysis != 'off' else ' · 仅查询'
    marker = f"annuity-desktop/32/{service.meta['version']}/{service.mode}/{service.live}/{analysis}".encode()

    @app.get(HEALTH)
    def ready():
        return marker

    for port in range(8210, 8220):
        # 先检查端口归属，不打开其他程序占用的地址。
        with socket.socket() as probe:
            probe.settimeout(0.3)
            occupied = probe.connect_ex((HOST, port)) == 0
        if occupied:
            if running(port, marker):
                print('已在运行，复用原服务。', flush=True)
                show(port, mode, not args.no_browser)
                return
            continue
        try:
            server = evaluation.make_server(HOST, port, app, threaded=True)
        except SystemExit as exc:
            if exc.code != 1:
                raise
            continue
        with server:
            print('请保留这个窗口。按 Ctrl+C 停止服务。', flush=True)
            show(server.server_port, mode, not args.no_browser)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
        return
    raise SystemExit('本机端口 8210 至 8219 均不可用，请检查已有服务。')


if __name__ == '__main__':
    main()
