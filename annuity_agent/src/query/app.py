"""仅在本机运行的查询网页及 JSON 接口。"""
import sys,uuid,re,argparse
sys.dont_write_bytecode=True
from flask import Flask,request,send_from_directory,send_file,abort,jsonify
from service import Service,base,ro,HERE,ROOT,DIM,RULES,closing
from werkzeug.serving import make_server
WEB=HERE/'web'

def create_app(service=None):
    app=Flask(__name__,static_folder=None)
    app.config.update(MAX_CONTENT_LENGTH=8192)
    app.json.ensure_ascii=False
    srv=service or Service()
    @app.before_request
    def guard():
        if request.host.split(':')[0] not in ('127.0.0.1','localhost'):abort(403)
        if request.method=='POST' and request.headers.get('Origin') not in (None,request.host_url.rstrip('/')):abort(403)
    @app.after_request
    def headers(res):
        res.headers.update({'X-Content-Type-Options':'nosniff','Cache-Control':'no-store',
         'Content-Security-Policy':"default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; style-src 'self' 'unsafe-inline'"})
        return res
    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(405)
    @app.errorhandler(413)
    @app.errorhandler(500)
    def error(e):
        return jsonify(base('error','请求无效或资源不可用。')),e.code
    @app.get('/')
    def home():return send_from_directory(WEB,'index.html')
    @app.get('/assets/<name>')
    def assets(name):
        if name not in ('app.js','styles.css'):abort(404)
        return send_from_directory(WEB,name)
    @app.get('/api/meta')
    def meta():
        m=srv.meta
        return jsonify(quarters=m['quarters'],managers=m['rosters'][m['quarters'][-1]],dimensions=DIM,reasons=RULES['null'],
                       version=m['version'],live=srv.live)
    @app.post('/api/ask')
    def ask():
        obj=request.get_json(silent=True)
        if not isinstance(obj,dict) or set(obj)-{'session_id','question','choice'}:abort(400)
        sid=obj.get('session_id') or uuid.uuid4().hex
        text=obj.get('choice') or obj.get('question')
        if not isinstance(sid,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',sid) or not isinstance(text,str) or not text.strip():abort(400)
        ans=srv.ask(text,sid)
        ans['session_id']=sid
        return jsonify(ans)
    @app.get('/api/source/<int:record>/<field>')
    def source(record,field):
        if not re.fullmatch('[a-z_]{1,48}',field) or record>2**63-1:abort(404)
        with closing(ro()) as db:
            row=db.execute("select path,sha256 from field_trace where status='ACTIVE' and record_id=? and field_name=?",(record,field)).fetchone()
        if not row:abort(404)
        path=(ROOT/row['path']).resolve()
        from query_catalog import digest
        if not path.is_relative_to((ROOT/'02-原始报告').resolve()) or path.suffix.lower() not in ('.html','.docx','.pdf','.htm') or not path.is_file() or digest(path)!=row['sha256']:abort(404)
        return send_file(path,as_attachment=path.suffix.lower()!='.pdf')
    return app

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--offline',action='store_true')
    p.add_argument('--port',type=int,default=8729)
    args=p.parse_args()
    server=make_server('127.0.0.1',args.port,create_app(Service(not args.offline)),threaded=True)
    print('http://127.0.0.1:'+str(server.server_port),flush=True)
    server.serve_forever()
