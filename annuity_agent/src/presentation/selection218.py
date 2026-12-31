"""Selection by verified turn only. Never deserialize user-provided material."""
from planning.contracts import require,Invalid
from planning.memory import digest
from .outline import make
import os
def select_book(book,turns=None):
    if turns is not None:
        require(type(turns)==list and 0<len(turns)<=40 and all(type(t)==str for t in turns)
                and len(set(turns))==len(turns),'selection')
        lookup={t:x for x in book['items'] for t in x['turns']}
        require(all(t in lookup for t in turns),'stale')
        items=[]
        for t in turns:
            x=lookup[t]
            requests={k:v for k,v in x['requests'].items() if v==t}
            items.append(dict(x,turns=[t],turn=t,requests=requests,analyses={k:v for k,v in x['analyses'].items() if k in requests},
                              explanations={k:v for k,v in x['explanations'].items() if k==t}))
        book=dict(book,items=items,ordered=True,checksum=digest(items),summary=dict(turns=turns,items=len(items),count=len(turns),skipped={}))
    book['content_id']=digest([book['journal'],book['data_version'],book['checksum'],bool(book.get('ordered')),'white222.1',os.getenv('ANNUITY_DECK_MODEL','1')])
    return book

def preview(book,turns):
    options=[]
    for item in book['items']:
        for t in item['turns']:
            pages=make(select_book(book,[t]),False,[],preview=True)['pages']
            charts={p['chart']['id']:p['chart'] for p in pages if 'chart' in p}
            options.append(dict(turn=t,title=item['title'],pages=len(pages),table=any('table' in p for p in pages),
                                charts=[dict(kind=c['kind'],kinds=c['kinds'],unit=c['unit'],basis=c['basis']) for c in charts.values()]))
    selected=select_book(book,turns)
    total=sum(x['pages'] for x in options if x['turn'] in selected['summary']['turns'])
    basis={c['basis'] for i in selected['items'] for c in i['charts'] if c['basis']}
    return dict(options=options,skipped=book['summary']['skipped'],turns=selected['summary']['turns'],
                pages=total,allowed=total<=48,content_id=selected['content_id'],
                notice=('包含多个收益口径，分开展示。' if len(basis)>1 else '')+
                ('超过 48 页，请取消长图或将其切换为热力图。' if total>48 else ''))
