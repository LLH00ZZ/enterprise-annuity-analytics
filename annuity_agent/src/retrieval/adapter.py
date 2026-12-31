"""Independent 05 entry. 04 remains callable as-is."""
from bridge import *
import contextvars,importlib.util,time
def private(name):
    spec=importlib.util.spec_from_file_location('isolated_'+name,OLDER/(name+'.py'))
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
srv=private('service')
srv.ready=snapshot
srv.OUT=REPORT
ctx=contextvars.ContextVar('request')
def parse(*args):
    state=ctx.get()
    if state['mode']=='legacy':return intent.parse(*args)
    from resolve import decide
    return decide(state,*args)
srv.parse=parse
class Service(srv.Service):
    def __init__(self,live=False,mode='legacy',capture=False,**kwargs):
        super().__init__(live)
        self.mode=mode;self.capture=capture;self.audit={};self.settings=kwargs
        if mode!='legacy':
            from resolve import setup
            setup(self)
    def ask(self,text,sid='cli',debug=False):
        state=dict(self.settings,mode=self.mode,live=self.live,trace={})
        token=ctx.set(state)
        try:
            r=super().ask(text,sid,True)
            r['audit']['retrieval']=state['trace']
            if self.capture:self.audit[r['request_id']]=r['audit']
            if not debug:
                for k in ('audit','sql','params'):r.pop(k,None)
            return r
        finally:ctx.reset(token)

from normalize import metric
def parts(p):
    for k in p.get('metrics',[]) or [p['metric']]:
        yield {**{a:b for a,b in p.items() if a!='metrics'},'metric':metric(k)}
def combined_details(p,records):
    rows,excluded=engine.details(p,records)
    for sub in list(parts(p))[1:]:
        stmt,params,*_=engine.compile_sql(sub)
        extra,_=engine.details(sub,engine.execute(stmt,params,sub))
        engine.verify(sub,extra)
        key=lambda x:(x['report_q'],x.get('manager_id'),x['record_id'])
        if list(map(key,rows))!=list(map(key,extra)):raise engine.Rejected('alignment')
        for r,x in zip(rows,extra):r[sub['metric']]=x[sub['metric']]
    return rows,excluded
def sources(p,rows):
    return list({(x['record_id'],x['field_name']):x for sub in parts(p) for x in base_service.sources(sub,rows)}.values())
def summarize(p,rows,diff):
    if not p.get('metrics'):
        lines,warnings=base_service.summarize(p,rows,diff)
        if ctx.get()['mode'] not in ('legacy','shadow') and p['metric'] in ('delta_wan','yoy_wan') and p['start']==p['end']:
            for i,r in enumerate(rows[:5]):
                value=r[p['metric']]
                if value is None:continue
                base='去年同期' if p['metric']=='yoy_wan' else '上季'
                n=cat.D(value)
                lines[i]+='，较'+base+('减少' if n<0 else '增加' if n>0 else '持平')
        return lines,warnings
    lines=[]
    for r in rows[:5]:
        lines.append(r['report_q']+' '+r.get('name','全国')+' '+'，'.join(srv.label(metric(k))[0]+' '+srv.show(r,metric(k)) for k in p['metrics']))
    return lines,[]
srv.cols=lambda p:list(dict.fromkeys(x for sub in parts(p) for x in base_service.cols(sub)))
srv.details=combined_details
srv.sources=sources
srv.summarize=summarize

# A private prompt builder sees only compatible, parameter-free SQL shapes.
base_model=model
base_service=service
model=private('model')
def read_prompt(path):
    state=ctx.get();tr=state['trace']
    if path.name=='sql_examples.json':
        key=tr.get('template')
        if not key:return []
        d=state['ix']['corpus']['docs'][key]
        return [dict(view=d['view'],question=d['text'],sql=d['sql'],params={k:'<绑定>' for k in d['slots']})]
    return base_model.read(path)
model.read=read_prompt
def generate(gateway,text,p,previous,meta):
    state=ctx.get();tr=state['trace']
    if state['mode'] in ('legacy','shadow','rules'):return base_model.generate(gateway,text,p,previous,meta)
    if sha(p)!=tr['plan_sha']:raise engine.Rejected('plan')
    return model.generate(gateway,text,p,previous,meta)
srv.generate=generate
def configured(live):
    config=load(HERE/'settings.json')
    return Service(live,**config)
if __name__=='__main__':
    from argparse import ArgumentParser
    parser=ArgumentParser()
    parser.add_argument('--live',action='store_true')
    parser.add_argument('--port',type=int,default=8210)
    parser.add_argument('--ask')
    args=parser.parse_args()
    service=configured(args.live)
    if args.ask:
        r=service.ask(args.ask)
        print(r['status'],r['answer'],r['options'])
    else:
        print('http://127.0.0.1:'+str(args.port),service.mode,flush=True)
        evaluation.make_server('127.0.0.1',args.port,evaluation.create_app(service),threaded=True).serve_forever()
