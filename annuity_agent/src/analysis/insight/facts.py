"""Only official read-only values enter a model task. Proof links and answers stay local."""
from contextlib import closing
from decimal import Decimal as D
import re
from query_catalog import ro, q, DIM, LABELS, NAT

class Insufficient(ValueError):
    pass

def require(test, message='结果与正式库不一致，请重新查询。'):
    if not test:
        raise Insufficient(message)

def show(x, places=None):
    return format(D(q.fmt(D(x), places)), ',f')

def signed(x, places=None):
    return ('增加' if x > 0 else '减少' if x < 0 else '变化') + show(abs(x), places)

def direction(value):
    return 0 if value > 0 else 1 if value < 0 else 2

def ref(item, key):
    source = item.get('source')
    require(source, '原始记录缺失，暂不分析。')
    return source['record_id'], key

def match(row, item, fields):
    require(item.get('source') and item['source']['record_id'] == row['record_id'])
    for k in fields:
        if k in row:
            require(row[k] == item[k])

def scope(p):
    tag = p['end'] if p['start'] == p['end'] else p['start']+' 至 '+p['end']
    if p['topic'] == 'performance':
        tag += ' · '+''.join(DIM[k].get(p[k], '多口径') for k in DIM)
    return tag

def eligibility(text, r):
    p = r.get('filters', {})
    if r['status'] != 'ok' or not r['rows'] or p.get('trace'):
        return 'skip'
    if p.get('combined') or any(p.get(k) == '*' for k in DIM):
        return '请先选择同一组数据进行分析。'
    s = re.sub(r'\s+', '', text.upper())
    dates = re.findall(r'(20\d\d)年?的?(?:Q|第?)([1-4一二三四])(?:季)?', s)
    periods = {year+'Q'+n.translate(str.maketrans('一二三四','1234')) for year,n in dates}
    allowed=set(r['quarters'])
    if p.get('period') in ('qoq','yoy') and len(p['ids'])<=1:
        allowed.add(q.prev(p['end'],4 if p['period']=='yoy' else 1))
    if periods - allowed:
        return '识别的季度与原问题不一致，请确认查询条件。'
    if re.search('规模|管理资产',s) and re.search('业绩|收益率',s):
        return '本次仅返回一个主题，请分开查询规模和业绩。'
    if p['topic'] != 'overview' and len(p['ids']) == 1 and re.search(r'(两家|两者|和|与).*(对比|相差|比较)',s) and not p.get('metrics'):
        return '仅识别到一家机构，请确认比较对象。'
    return ''

class Book:
    def __init__(self, r):
        self.p, self.rows = r['filters'], r['rows']
        self.scope = scope(self.p)
        self.checks, self.proof, self.notes = {}, {}, []
        self.names = {row['manager_id']:row['name'] for row in self.rows if row.get('name')}
        self.keys = self.p.get('metrics') or [self.p['metric']]

    def add(self, title, data, options, answer, formula, refs):
        if len(self.checks) >= 24:
            self.note('仅分析前 24 项可核验的比较，请缩小范围查看其余项目。')
            return
        keys = list(dict.fromkeys(refs))
        require(keys and len(options) > 1 and len(set(options)) == len(options))
        eid = 'E'+str(len(self.checks)+1)
        self.checks[eid] = dict(title=title, data=data, options=options, correct=options[answer])
        self.proof[eid] = dict(label=title, value=data, formula=formula,
                               source_keys=[f'{rid}/{key}' for rid,key in keys])

    def note(self, s):
        if s not in self.notes:
            self.notes.append(s)

    def overview(self, db):
        p = self.p
        periods = q.overview(db, p['start'], p['end'])['items']
        rows = {x['report_q']:x for x in self.rows}
        require(len(rows)==len(self.rows))
        metrics = NAT if 'overview' in self.keys else self.keys
        for item in periods:
            require(item.get('source') and item['report_q'] in rows, '期间有未披露季度，无法判断连续变化。')
            match(rows[item['report_q']],item,NAT)
        last = periods[-1]
        changes = {}
        for k in metrics:
            label, unit = LABELS[k]
            if len(periods) > 1:
                if k == 'operating_assets_yi' and len({x['asset_label'] for x in periods}) > 1:
                    self.note('运作资产统计口径变更，不比较跨口径增幅。')
                    continue
                if any(x[k] is None for x in periods):
                    self.note(label+'存在缺口，未计算连续变化。')
                    continue
                vals = [D(x[k]) for x in periods]
                falls = [x['report_q'] for x,a,b in zip(periods[1:],vals,vals[1:]) if b<a]
                d = vals[-1]-vals[0]
                data = f'{label}从{show(vals[0])}{unit}变为{show(vals[-1])}{unit}，下降{len(falls)}季'
                if vals[0]>0:
                    data += f'，首末累计变化{show(d*100/vals[0],2)}%'
                opts = ['全期逐季增加','首末净增，但并非逐季增加','首末净减','首末持平']
                idx = 0 if all(b>a for a,b in zip(vals,vals[1:])) else 1+direction(d)
                self.add(label+'走势',data,opts,idx,'以首季为基准，逐季核对。下降季度为'+('、'.join(falls) or '无'),
                         [ref(x,k) for x in periods])
                continue
            if last[k] is None:
                continue
            refs = [ref(last,k)]
            data = label+' '+show(last[k])+unit
            delta = []
            for rel, tag, step in [('qoq','环比',1),('yoy','同比',4)]:
                ch = last[rel][k]
                if ch['delta'] is None or not ch.get('base'):
                    if ch['reason']=='ASSET_BASIS_CHANGED':
                        self.note('运作资产统计口径变化，跨口径增幅留空。')
                    continue
                require(ch['base']['report_q']==q.prev(p['end'],step))
                d = D(ch['delta'])
                if rel == 'qoq':
                    changes[k] = (d,[refs[0],(ch['base']['record_id'],k)])
                delta.append((tag,d))
                refs.append((ch['base']['record_id'],k))
                data += '，'+tag+signed(d)+unit
                if ch['pct'] is not None:
                    data += '（'+show(ch['pct'],2)+'%）'
            if delta:
                opts = ['环比和同比均为正增长','环比下降、同比仍增长','环比增长、同比下降','环比和同比均下降','至少一项持平']
                if len(delta)==2:
                    a,b = [x[1] for x in delta]
                    idx = 4 if not a or not b else int(a<0)+2*int(b<0)
                else:
                    opts = [delta[0][0]+s for s in ('增长','下降','持平')]
                    idx = direction(delta[0][1])
                self.add(label,data,opts,idx,'相对上季和去年同期核算，增幅为增量除以正基期。',refs)
        if all(k in changes for k in NAT[:3]):
            a,b,c = [changes[k][0] for k in NAT[:3]]
            self.add('覆盖与积累','企业数、职工数、积累基金环比增量依次为'+
                     '、'.join(show(x)+u for x,u in zip((a,b,c),('个','万人','亿元'))),
                     ['覆盖面扩大，积累基金同步增长','覆盖面扩大，但积累基金下降','三项未呈现以上两种关系'],
                     0 if min(a,b,c)>0 else 1 if min(a,b)>0 and c<0 else 2,
                     '同时核对两项覆盖指标与基金积累的变化方向。',[r for k in NAT[:3] for r in changes[k][1]])
        self.note('基金余额还受缴费和待遇支付等因素影响，不能据此判断投资盈亏。' if any(k in metrics for k in NAT[2:]) else '参与人数和企业数反映覆盖规模，不能据此推断人均缴费。')

    def series(self, db):
        """A series of AUM observations or independent, same-quarter return comparisons."""
        p=self.p
        dates=[p['end']]
        while dates[-1]>p['start']:
            dates.append(q.prev(dates[-1]))
        dates.reverse()
        ids=p['ids']
        k=p['metric']
        is_perf=p['topic']=='performance'
        by_date={d:[x for x in self.rows if x['report_q']==d] for d in dates}
        require(all(by_date.values()) and sum(map(len,by_date.values()))==len(self.rows),'期间存在缺失季度，未作连续分析。')
        if is_perf:
            require(len(ids)==2 and k=='return_pct','多期业绩请指定两家同口径投管人进行逐季对照。')
            wins=[0,0,0]
            pairs=[]
            links=[]
            for d,rows in by_date.items():
                require(len(rows)==2 and {x['manager_id'] for x in rows}==set(ids))
                res=q.performance(db,d,p['plan'],p['category'],p['kind'],ids)
                for row in rows:
                    require((row['plan_type'],row['portfolio_type'],row['return_kind'])==(p['plan'],p['category'],p['kind']))
                    item=res['items'][ids.index(row['manager_id'])]
                    match(row,item,('return_pct','basis_id'))
                if res['difference_pp'] is None:
                    self.note(d+' 双方缺少可比收益，不计入统计。')
                    continue
                wins[direction(D(res['difference_pp']))]+=1
                pairs.append(d+' '+res['difference_pp'])
                links.extend(ref(x,'return_pct') for x in res['items'])
            require(pairs,'没有同季可比的业绩。')
            a,b=[self.names[m] for m in ids]
            self.add('同季收益比较',f'{len(pairs)}个可比报告期中，{a}领先{wins[0]}期，{b}领先{wins[1]}期，持平{wins[2]}期',
                     [a+'领先期数较多',b+'领先期数较多','两家领先期数相同'],direction(wins[0]-wins[1]),
                     '仅按季比较，首家减次家（百分点） ' + '，'.join(pairs),links)
            self.note('累计收益的观察窗口可能重叠。领先期数不等于独立季度胜率，不能据此推断长期表现。')
            return
        aggregate=k in ('total_wan','cr5_pct')
        require(aggregate or (ids and k in ('assets_wan','assets_yi','share_pct','portfolio_count')),
                '该类时间序列请指定机构和规模指标，或选择一个季度分析。')
        slices={d:q.scale(db,d) for d in dates}
        for mid in ([None] if aggregate else ids):
            vals,refs=[],[]
            for d,rows in by_date.items():
                cur=slices[d]
                found=[r for r in rows if r.get('manager_id')==mid]
                require(len(found)==1)
                item=cur if aggregate else next(x for x in cur['items'] if x['manager_id']==mid)
                if not aggregate:match(found[0],item,(k,))
                require(item[k] is not None and found[0][k]==item[k])
                vals.append(D(item[k]))
                if aggregate or k=='share_pct':
                    refs.extend(ref(x,'assets_wan') for x in cur['items'])
                else:
                    refs.append(ref(item,'portfolio_count' if k=='portfolio_count' else 'assets_wan'))
            down=[d for d,x,y in zip(dates[1:],vals,vals[1:]) if y<x]
            label,unit=LABELS[k]
            title=self.names.get(mid,'')+label
            idx=0 if all(x<y for x,y in zip(vals,vals[1:])) else 1+direction(vals[-1]-vals[0])
            self.add(title,f'{title}由{show(vals[0])}{unit}变为{show(vals[-1])}{unit}，期间下降{len(down)}季',
                     ['全期逐季增加','首末净增，但并非逐季增加','首末净减','首末持平'],idx,
                     '逐季按同期口径计算，下降季度为'+('、'.join(down) or '无'),refs)
        self.note('区间首末值不能代替每个季度的变化。')

    def scale(self, db):
        p, rows = self.p,self.rows
        k = p['metric']
        season = p['end']
        require(p['start']==season, '请选取一个季度查看规模及基期对照。')
        cur = q.scale(db,season)
        group = {x['manager_id']:x for x in cur['items']}
        ids = p['ids'] or [r['manager_id'] for r in rows if 'manager_id' in r]
        selected = {x['manager_id']:x for x in rows if 'manager_id' in x}
        require(cur['total_wan'] and D(cur['total_wan'])>0, '行业分母不完整。')
        total = D(cur['total_wan'])
        refs = [ref(x,'assets_wan') for x in group.values()]
        if k in ('total_wan','cr5_pct'):
            require(rows[0][k]==cur[k])
            top = cur['items'][:5]
            self.add('行业集中度',f'行业总规模{show(total)}万元，规模前五家合计占{cur["cr5_pct"]}%',
                     ['前五家合计过半','前五家合计不足一半','前五家恰好占一半'],direction(D(cur['cr5_pct'])-50),
                     '规模前五家合计除以完整行业规模。前五为'+'、'.join(x['name'] for x in top),refs)
            return
        require(set(ids)==set(selected))
        for mid in ids:
            match(selected[mid],group[mid],('assets_wan','rank','delta_wan','qoq_pct','share_pct','share_change_pp','portfolio_count','mean_wan'))
        if len(ids)==2 and p['ids']:
            a,b = [group[m] for m in ids]
            for field in self.keys:
                if field not in ('assets_wan','assets_yi','portfolio_count','mean_wan','share_pct'):
                    continue
                label,unit = LABELS[field]
                if a[field] is None or b[field] is None:
                    continue
                scale_diff = D(a['assets_wan'])-D(b['assets_wan'])
                d = scale_diff*100/total if field=='share_pct' else scale_diff/10000 if field=='assets_yi' else D(a[field])-D(b[field])
                sources = refs if field=='share_pct' else [ref(x,'assets_wan') for x in (a,b)]
                if field in ('portfolio_count','mean_wan'):
                    sources = sources+[ref(x,'portfolio_count') for x in (a,b)]
                self.add(label+'对照',f'{a["name"]}{a[field]}{unit}，{b["name"]}{b[field]}{unit}，相差{show(abs(d),6 if field=="share_pct" else None)}'+('个百分点' if field=='share_pct' else unit),
                         [a['name']+'更高',b['name']+'更高','两家持平'],direction(d),
                         '按提问顺序比较。'+('两家规模差除以行业总规模。' if field=='share_pct' else ''),sources)
        if len(ids)>1 and not p['ids']:
            subtotal = sum(D(group[m]['assets_wan']) for m in ids)
            self.add('所列机构占比',f'所列{len(ids)}家合计{show(subtotal)}万元，占行业{show(subtotal*100/total,4)}%',
                     ['所列机构占全行业一半以上','所列机构占全行业不到一半','所列机构恰占一半'],direction(subtotal*2-total),
                     f'仅对返回机构求和，分母为全部{len(group)}家合计{show(total)}万元。',refs)
        if len(ids)>2:
            self.note('逐家变化仅展开结果首家，其余机构见数据表。')
        step = 4 if k.startswith('yoy') else 1
        prev = q.prev(season,step)
        label = '同比' if step==4 else '环比'
        prev_group = {}
        if db.execute('select 1 from quarter where report_q=? and is_display=1',(prev,)).fetchone():
            before = q.scale(db,prev)
            prev_group = {x['manager_id']:x for x in before['items']}
        for mid in (ids[:1] if len(ids)>2 else ids):
            a,b = group[mid],prev_group.get(mid)
            name = a['name']
            if k in ('portfolio_count','mean_wan'):
                if a['portfolio_count'] and b and b.get('portfolio_count'):
                    self.add(name+'组合数',f'{prev}为{b["portfolio_count"]}个，{season}为{a["portfolio_count"]}个',
                             ['组合数增加','组合数减少','组合数不变'],direction(a['portfolio_count']-b['portfolio_count']),
                             '比较两季全部组合数量。',[ref(x,'portfolio_count') for x in (a,b)])
                continue
            if not b or not b.get('assets_wan') or not before['total_wan'] or D(before['total_wan'])<=0:
                if step==1 and a.get('previous_source') and a.get('previous_wan') and a.get('delta_wan'):
                    diff=D(a['assets_wan'])-D(a['previous_wan'])
                    require(diff==D(a['delta_wan']))
                    self.add(name+'环比',f'{name}由{a["previous_wan"]}万元变为{a["assets_wan"]}万元',
                             ['规模增长','规模下降','规模持平'],direction(diff),
                             prev+'仅作上季基期使用。',[ref(a,'assets_wan'),(a['previous_source']['record_id'],'assets_wan')])
                self.note('上期行业数据不足，未作行业份额对照。')
                continue
            a1,b1 = D(a['assets_wan']),D(b['assets_wan'])
            t0 = D(before['total_wan'])
            ds = (a1/total-b1/t0)*100
            dr = b['rank']-a['rank']
            if step==1:
                require(q.fmt(ds,6)==a['share_change_pp'] and D(a['delta_wan'])==a1-b1)
            else:
                require(a['yoy']['delta'] is not None and D(a['yoy']['delta'])==a1-b1)
            self.add(name+'规模与行业',f'{name}规模{label}{signed(a1-b1)}万元，行业规模{label}{signed(total-t0)}万元，份额变化{show(ds,6)}个百分点',
                     ['机构增速高于行业，份额上升','机构增速低于行业，份额下降','份额不变'] if b1>0 else ['份额上升','份额下降','份额不变'],
                     direction(ds),f'补充对照 {prev} 至 {season}。机构规模从{show(b1)}到{show(a1)}万元，行业合计从{show(t0)}到{show(total)}万元。两季机构规模分别除以同期行业总额后相减。',
                     refs+[ref(x,'assets_wan') for x in prev_group.values()])
            self.add(name+'排名与份额',f'{prev}第{b["rank"]}名，{season}第{a["rank"]}名，份额变化{show(ds,6)}个百分点',
                     ['排名不变但份额发生变化','名次和份额均未变化','排名提升','排名下降'],
                     (0 if ds else 1) if not dr else (2 if dr>0 else 3),
                     '按各季完整名册重排名次，份额采用未舍入金额计算。',refs+[ref(x,'assets_wan') for x in prev_group.values()])
        self.note('期末管理规模的变化不能单独证明客户净申购或净赎回。')

    def performance(self, db):
        p,rows = self.p,self.rows
        require(p['start']==p['end'],'跨季度收益期间不同，请按季解读。')
        for r in rows:
            require((r['report_q'],r['plan_type'],r['portfolio_type'],r['return_kind'])==
                    (p['end'],p['plan'],p['category'],p['kind']),'存在不同业绩口径，无法合并排名。')
        ids = p['ids'] or [r['manager_id'] for r in rows]
        require(len(set(ids))==len(rows) and set(ids)=={x['manager_id'] for x in rows})
        args = (db,p['end'],p['plan'],p['category'],p['kind'])
        res = q.performance(*args)
        members = {x['manager_id']:x for x in res['items']}
        n = res['valid_count']
        for r in rows:
            x = members[r['manager_id']]
            require((x['excluded'] or 'VALID')==r['return_pct_status'] and r['valid_count']==n)
            match(r,x,('rank','return_pct','basis_id','sample_count','sample_assets_wan','method','weight_dates','sample_rule_id'))
            require((r['period_start'],r['period_end'])==(res['period_start'],res['period_end']))
        valid = [members[m] for m in ids if not members[m]['excluded']]
        if len(valid)!=len(ids):
            self.note('仅有效值参加排名，未披露和无样本不补零。')
            if len(ids)==2:
                details = '，'.join(members[m]['name']+('无样本' if members[m]['excluded']=='NO_SAMPLE' else '无有效值' if members[m]['excluded'] else members[m]['return_pct']+'%（有效）') for m in ids)
                raise Insufficient(details+'。两家不能计算差值。')
        require(valid,'没有可比较的有效收益率。')
        refs = [ref(x,'return_pct') for x in res['items'] if x.get('source')]
        title = '当年累计' if p['kind']=='YTD' else '近三年累计'
        if len(ids)==2 and p['ids']:
            a,b = valid
            d = D(q.performance(*args,ids)['difference_pp'])
            self.add('同组收益差',f'{a["name"]}{title}收益率{a["return_pct"]}%，{b["name"]}{b["return_pct"]}%，相差{show(abs(d))}个百分点',
                     [a['name']+'收益率更高',b['name']+'收益率更高','收益率相同'],direction(d),
                     f'同计划、组合和期间，按提问顺序相减，结果为{show(d)}个百分点。',[ref(x,'return_pct') for x in valid])
            if a['rank'] and b['rank']:
                self.add('行业位置',f'同组{n}家有效机构，{a["name"]}第{a["rank"]}，{b["name"]}第{b["rank"]}',
                         [a['name']+'排名靠前',b['name']+'排名靠前','两家并列'],direction(b['rank']-a['rank']),
                         '有效机构按收益率降序排名，并列时名次相同。',refs)
        elif len(valid)>1:
            a,b = max(valid,key=lambda x:D(x['return_pct'])),min(valid,key=lambda x:D(x['return_pct']))
            d = D(a['return_pct'])-D(b['return_pct'])
            self.add('所列机构收益区间',f'所列{len(valid)}家有效机构，最高{a["name"]}{a["return_pct"]}%，最低{b["name"]}{b["return_pct"]}%，极差{show(d)}个百分点',
                     ['所列收益存在差距','所列收益全部相同'],int(not d),'只比较返回的有效行，最高减最低。',[ref(x,'return_pct') for x in valid])
        for x in valid[:1 if len(ids)!=2 else 2]:
            if x.get('sample_count_status')=='VALID' and p['metric']=='sample_count':
                self.note('样本数量是入样组合数，与排名的有效机构数不同。')
            if x.get('peer_median_pct') is None:
                continue
            diff = D(x['vs_median_pp'])
            self.add(x['name']+'与同业',f'{x["name"]}{title}收益率{x["return_pct"]}%，其余有效机构中位数{x["peer_median_pct"]}%，相差{show(abs(diff))}个百分点',
                     ['高于同业中位数','低于同业中位数','与同业中位数一致'],direction(diff),
                     f'同组有效{n}家，计算中位数时排除本机构。',refs)
        self.note('单个报告期的收益差距不能证明长期择时能力，也不能直接归因于持仓。')

    def build(self):
        with closing(ro()) as db:
            db.execute('BEGIN')
            if self.p['topic']!='overview' and self.p['start']!=self.p['end']:
                self.series(db)
            else:
                {'overview':self.overview,'scale':self.scale,'performance':self.performance}[self.p['topic']](db)
            require(self.checks,' '.join(self.notes) or '缺少可核验的比较依据。')
            sources = {}
            self.records = {}
            if self.p['topic'] in ('scale','performance'):
                table = 'manager_scale' if self.p['topic']=='scale' else 'performance'
                self.records = dict(db.execute('SELECT record_id,short_name FROM '+table+
                    ' JOIN manager USING(manager_id) WHERE report_q BETWEEN ? AND ?',
                    (q.prev(self.p['start'],4),self.p['end'])))
            for e in self.proof.values():
                for key in e['source_keys']:
                    if key in sources:
                        continue
                    rid,field = key.split('/')
                    items = q.trace(db,int(rid),field)
                    require(items, '原始依据不完整，已暂停解读。')
                    sources[key] = [{**{k:x.get(k) for k in ('report_id','page','table_no','row_no','col_no','raw_text','unit_raw')},
                                     'name':self.records.get(int(rid),''),
                                     'url':'/api/source/'+key+('#page='+str(x['page']) if x.get('page') else '')} for x in items]
        self.sources = sources
        return self
