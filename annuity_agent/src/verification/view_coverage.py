"""Replay one real, compatible scope for each catalog item. No model calls."""
from pathlib import Path
import json
from .panel import application,ad,query
from metrics.catalog import CATALOG
from charts.draw import scene
from presentation.outline import panels
from presentation.render import picture


def run():
    app,_=application(ad.configured(False),False,planner_strategy='v3')
    app.testing=True
    out=Path(__file__).resolve().parents[2]/'acceptance'/'v217'
    out.mkdir(exist_ok=True,parents=True)
    cases=[]
    try:
        with app.test_client() as c:
            for metric,spec in CATALOG.items():
                ids=['M04','M06','M08'] if spec['grain']=='manager' else []
                o=query([metric],ids,'2025Q1','2025Q3')
                if metric=='annualized_pct':o['series'][0]['kind']='ROLL3_CUM'
                r=c.post('/api/series',json=o).get_json()
                case=dict(metric=metric,label=spec['label'],status=r.get('status'),plots=0,pictures=0,kinds=[])
                cases.append(case)
                if not r.get('charts'):
                    case['reason']=r.get('answer','')[:96]
                    continue
                for item in r['charts']:
                    if len(item['kinds'])<2 or not item['valid']:case['reason']='no valid points or alternative kinds'
                    for kind in item['kinds']:
                        try:
                            layer=scene(item,kind)
                            assert layer['items']
                            case['plots']+=1
                            if kind not in case['kinds']:case['kinds'].append(kind)
                            for page in panels(dict(item,kind=kind)):
                                picture(page)
                                case['pictures']+=1
                        except Exception as exc:
                            case.setdefault('errors',[]).append([kind,type(exc).__name__,str(exc)[:80]])
    finally:
        app.extensions['planning'].close()
        (out/'chart-coverage.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2),encoding='utf8')
    failed=[c for c in cases if c.get('errors') or c.get('reason') or c['status']!='ok']
    print(len(cases),'entries,',sum(c['plots'] for c in cases),'views,',sum(c['pictures'] for c in cases),'PPT panels')
    if failed:
        for case in failed:print(case)
        raise SystemExit(1)


if __name__=='__main__':run()
