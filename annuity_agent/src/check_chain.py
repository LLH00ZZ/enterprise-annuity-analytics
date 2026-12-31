"""Replay the reviewed rename manifest against the previous independent chain test."""
from pathlib import Path
import sys,os,json
SRC=Path(__file__).resolve().parent
os.chdir(SRC/'query')
sys.path.insert(0,str(SRC/'query'))
import query_catalog as catalog
old=catalog.OUT
catalog.OUT=SRC.parent/'acceptance'
import chain
def main():
    migrations=catalog.read(SRC/'retrieval/frozen/names.json')['files']
    before=catalog.read(old/'upstream-before.json')
    updated={}
    for k,h in before.items():
        canonical=(Path.cwd()/k).resolve().relative_to(SRC.parent).as_posix()
        if canonical in migrations:
            c=migrations[canonical]
            assert h==c['before']
            h=c['after']
            k=os.path.relpath(SRC.parent/c['path'])
        updated[k]=h
    assert updated==chain.upstream()
    catalog.dump(catalog.OUT/'upstream-before.json',updated)
    chain.run()
if __name__=='__main__':main()
