"""统一入口。python run_query.py web / chat / build / test / full / report。"""
from pathlib import Path
import os,sys,subprocess,webbrowser,threading
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
os.chdir(HERE)
PY=HERE.parents[2]/'environment/.venv/Scripts/python.exe'
if not PY.is_file():PY=Path(sys.executable)
TMP=HERE/'.tmp'
TMP.mkdir(exist_ok=True)
os.environ.update(PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',TEMP=str(TMP),TMP=str(TMP))
def run(file,*args):
    subprocess.run([str(PY),'-B','-X','utf8',str(HERE/file),*args],cwd=HERE,check=True)
def main():
    mode=sys.argv[1] if len(sys.argv)>1 else 'web'
    args=sys.argv[2:]
    if mode=='web':run('app.py',*args)
    elif mode=='open':
        if Path(sys.executable).resolve()!=PY.resolve():return run('run_query.py','open',*args)
        from app import make_server,create_app,Service
        server=make_server('127.0.0.1',0,create_app(Service('--offline' not in args)),threaded=True)
        url=f'http://127.0.0.1:{server.server_port}/'
        print('企业年金查询服务',url,'保留此窗口。按 Ctrl+C 退出。',flush=True)
        threading.Timer(.5,webbrowser.open,args=(url,)).start()
        server.serve_forever()
    elif mode=='chat':run('chat.py',*args)
    elif mode=='build':run('build.py')
    elif mode=='report':run('query_report.py',*args)
    elif mode in ('test','full'):
        run('build.py')
        run('test_query.py')
        run('chain.py')
        run('evaluation.py')
        if mode=='full':
            if '--live' in args:run('evaluation.py','--live')
            run('query_browser.py')
            if '--live' in args:run('query_browser.py','--live')
            run('query_report.py')
    else:raise SystemExit(__doc__)
if __name__=='__main__':main()
