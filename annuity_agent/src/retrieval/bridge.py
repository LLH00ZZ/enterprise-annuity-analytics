"""Import upstream as a read-only library, never run 2.9 builders."""
from retrieval_probe import HERE,OLDER,KNOW,TMP,load,save,sha,sys,os
from freeze import F,digest,expected
sys.path.insert(0,str(OLDER))
import query_catalog as cat, intent as intent, engine as engine,model, service, evaluation
os.environ['TEMP']=os.environ['TMP']=str(TMP)
REPORT=HERE/'reports'
REPORT.mkdir(exist_ok=True)
def snapshot():
    old=expected()
    for p in [cat.DB,cat.CACHE,*KNOW.glob('*.json'),KNOW/'business_rules.yaml']:
        if digest(p)!=old['files'][p.relative_to(cat.ROOT).as_posix()]:raise RuntimeError('unverified release')
    return old['manifest']
