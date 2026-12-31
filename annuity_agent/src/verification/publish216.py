"""Publish a v216 replay from the same frozen test set, without changing the v215 site."""
import sys
import shutil
import re
from . import bench215_publish as report
from .replay import code

def build(name):
    assert re.fullmatch(r'[A-Za-z0-9_-]{1,40}',name)
    old=report.OUT
    dest=old.parents[1]/'v216'/'benchmark'
    run=old/'runs'/name
    assert report.load(run/'run.json')['source']==code()
    dest.mkdir(exist_ok=True,parents=True)
    for file in ['frozen.json','frozen.sha256']:
        shutil.copyfile(old/file,dest/file)
    try:
        report.OUT=dest
        report.publish(run)
    finally:
        report.OUT=old
    path=dest/'README.md'
    text=path.read_text('utf8').replace('verification.bench215 demo_new --publish','verification.publish216 demo_new')
    path.write_text(text.replace('本目录的展示文件','2.16 目录的展示文件'),'utf8')

if __name__=='__main__':
    build(sys.argv[1])
