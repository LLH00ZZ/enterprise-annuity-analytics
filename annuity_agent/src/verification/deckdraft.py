from .baseline import OUT
import planning,json,sys
from presentation.outline import make
from presentation.render import write,verify
from PIL import Image
def tiles(dest):
    ls=sorted(dest.glob('page-*.png'))
    board=Image.new('RGB',(1050,300*((len(ls)+1)//2)),'#ccc')
    for i,p in enumerate(ls):board.paste(Image.open(p).resize((520,293)),((i%2)*525,(i//2)*300))
    board.save(dest/'thumb.png')
if __name__=='__main__':
    dest=OUT/'deckdraft';dest.mkdir(exist_ok=True)
    book=json.loads((OUT/'material1/frozen0.json').read_text('utf8'))
    p=dest/'first.pptx'
    print(verify(p,write(make(book,False,[]),p),dest));tiles(dest)
