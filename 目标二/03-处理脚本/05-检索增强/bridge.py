"""Import upstream as a read-only library, never run 2.9 builders."""
from probe210 import HERE,OLDER,KNOW,TMP,load,save,sha,sys,os
from freeze import F,digest
sys.path.insert(0,str(OLDER))
import catalog29 as cat, intent29 as intent, engine29 as engine,model29, service29, evaluation
os.environ['TEMP']=os.environ['TMP']=str(TMP)
REPORT=HERE/'reports'
REPORT.mkdir(exist_ok=True)
def snapshot():
    old=load(F/'upstream.json')
    for p in [cat.DB,cat.CACHE,*KNOW.glob('*.json'),KNOW/'business_rules.yaml']:
        if digest(p)!=old['files'][p.relative_to(cat.ROOT).as_posix()]:raise RuntimeError('unverified release')
    return old['manifest']
