"""企业年金对话命令行。--sql 显示实际语句和绑定，--offline 本地模式。"""
import sys,argparse,json
sys.dont_write_bytecode=True
from service29 import Service
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('question',nargs='*')
    p.add_argument('--offline',action='store_true')
    p.add_argument('--sql',action='store_true')
    p.add_argument('--json',action='store_true')
    args=p.parse_args()
    app=Service(not args.offline)
    def run(text):
        r=app.ask(text,debug=args.sql)
        if args.json:print(json.dumps(r,ensure_ascii=False));return
        if args.sql and r.get('sql'):print(r['sql'],r['params'],'\n执行路径',r['audit']['path'])
        print('助手 >',r['answer'])
        if r['options']:print('可选　'+' / '.join(r['options']))
        for w in r['warnings']:print('提示　'+w)
        if len(r['rows'])>1:
            print('\t'.join(c['label']+('('+c['unit']+')' if c['unit'] else '') for c in r['columns']))
            for row in r['rows']:print('\t'.join(str(row[c['key']]) if row.get(c['key']) is not None else '—' for c in r['columns']))
        if r['filters'].get('trace'):
            for s in r['sources']:print(s['report_id'],'版本',s['version'],'页',s['page'],'表',s['table_no'],'行',s['row_no'],'列',s['col_no'],s['raw_text'])
    if args.question:run(' '.join(args.question));return
    qs=app.meta['quarters']
    print('企业年金行业智能分析助手',qs[0],'至',qs[-1],'输入「来源」「重置」或「退出」')
    while True:
        try:line=input('用户 > ').strip()
        except (EOFError,KeyboardInterrupt):break
        if line.lower() in ('退出','quit','exit'):break
        if line:run(line)
if __name__=='__main__':main()
