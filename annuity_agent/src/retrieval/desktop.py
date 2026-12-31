"""Windows 双击入口的本机服务。查询逻辑和开关沿用 adapter。"""
import argparse
import hashlib
import http.client
import os
from pathlib import Path
import socket
import webbrowser

from adapter import configured, evaluation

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
            from insight.service import Analysis, register, VERSION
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
    import sys
    sys.path.insert(0,str(ROOT.parent))
    from planning import webapp
    parser.add_argument('--mode',choices=['off','shadow','enabled'],default=webapp.CFG['mode'])
    parser.add_argument('--planner',choices=['legacy','compare','unified','v3'],default='unified')
    parser.add_argument('--no-decks',action='store_true')
    parser.add_argument('--no-deck-model',action='store_true')
    parser.add_argument('--no-chart-model',action='store_true')
    parser.add_argument('--serial',action='store_true')
    parser.add_argument('--no-aggregate',action='store_true')
    args = parser.parse_args()
    for flag,name in ((args.no_decks,'ANNUITY_DECKS'),(args.no_deck_model,'ANNUITY_DECK_MODEL'),(args.no_chart_model,'ANNUITY_CHART_MODEL')):
        if flag:os.environ[name]='0'
    os.chdir(ROOT)
    print('正在启动企业年金智能问数…', flush=True)
    service = configured(not args.offline)
    if args.mode=='enabled':
        app,analysis=webapp.application(service,not args.no_insight,planner_strategy=args.planner,parallel=not args.serial and webapp.CFG['parallel'],aggregate=not args.no_aggregate and webapp.CFG['aggregate'])
    else:
        app,analysis=application(webapp.Shadow(service,args.planner=='v3') if args.mode=='shadow' else service,not args.no_insight)
    mode = args.mode+' · '+service.mode + (' · 联网' if service.live else ' · 离线')
    mode += ' · AI 解读' if service.live and not args.no_insight and analysis != 'off' else ' · 仅查询'
    # Avoid reusing an older in-memory planner after installing a local fix.
    sources = ROOT.parent / 'planning'
    revision = hashlib.sha256(b''.join((sources / name).read_bytes() for name in (
        'planner.py', 'revision.py', 'metric_choice.py', 'understanding.py', 'router.py', 'memory.py', 'coordinator.py', 'executor.py',
        'webapp.py', 'aggregate.py', 'contracts.py', 'roster.py', 'settings.json'))).hexdigest()[:12]
    revision=hashlib.sha256((revision+args.planner).encode()+b''.join((sources / name).read_bytes() for name in (
        'schema213.py','state_transition.py','context.py','compiler.py','validator.py','reducer.py','offline213.py',
        'unified_planner.py','web/app.js','web/index.html','web/styles.css'))).hexdigest()[:12]
    if args.planner=='v3':
        h=hashlib.sha256((revision+str((args.no_decks,args.no_deck_model,args.no_chart_model))).encode())
        for base in ('planning','charts','analysis','metrics','materials','presentation','query'):
            for path in sorted((ROOT.parent/base).rglob('*')):
                rel=path.relative_to(ROOT.parent)
                if path.suffix in ('.py','.html','.js','.css','.json','.txt') and len(rel.parts)<=3 and not any(p.startswith('.') for p in rel.parts):
                    h.update(rel.as_posix().encode());h.update(path.read_bytes())
        for name in ('MEMORY','SUMMARY','RECENT','SESSIONS','DECK_SELECTION','DECKS','DECK_MODEL','CHART_MODEL'):
            h.update((name+'='+os.getenv('ANNUITY_'+name,'')).encode())
        h.update(str((args.serial,args.no_aggregate)).encode())
        revision=h.hexdigest()[:12]
        mode+=' · 2.22'
    mode+=' · '+args.planner
    if args.mode=='enabled' and args.planner=='unified' and service.live:
        mode+=' · 2.13 修复版'
    marker = f"annuity-agent/{args.mode}/{service.meta['version']}/{service.mode}/{service.live}/{analysis}/{revision}".encode()

    @app.get(HEALTH)
    def ready():
        return marker

    for port in range(8230, 8250):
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
    raise SystemExit('本机端口 8230 至 8249 均不可用，请检查已有服务。')


if __name__ == '__main__':
    main()
