"""Public manager directory from the signed release, shared by planner, prompt and UI."""
from . import adapter as ad,HERE
from .contracts import require,pack
from collections import defaultdict
from functools import lru_cache
import re
@lru_cache(maxsize=1)
def directory():
    meta=ad.snapshot()
    aliases=ad.cat.read(ad.cat.KNOW/'aliases.json')
    rows=defaultdict(dict)
    for a in aliases:
        mid=a['manager_id'];entry=rows[mid]
        if not entry:entry.update(id=mid,name=a['short_name'],full=a['full_name'],aliases=[])
        entry['aliases'].append(dict(name=a['alias_raw'],start=a['valid_from'],end=a['valid_to']))
    for q,roster in meta['rosters'].items():
        require(all(rows[mid]['name']==n for mid,n in roster.items()),'name_mismatch')
    return [rows[k] for k in sorted(rows)]
def label(entry):
    names=[entry['name'],entry['full']]
    for x in entry['aliases']:
        if x['name'] not in names:
            names.append(x['name']+(f"（{x['start']} 至 {x['end']}）" if x['start']>'2021Q4' or x['end']<'2026Q3' else ''))
    return ' / '.join(names)
@lru_cache(maxsize=1)
def prompt():
    items=directory()
    return ('以下是正式库收录的全部'+str(len(items))+'家企业年金投管人，依次为编号、简称、法定全称、可用别名。'
            '仅按有效名册解析。不得把银行、集团或同名前缀企业当作投管人。名单外、不唯一、缺少一方均应澄清，不得替换或遗漏。'
            '角色A和B按提问顺序，不能按名册顺序。只换单位时不要替换机构。\n'
            +'\n'.join(r['id']+' '+label(r) for r in items)+'\n')
def wiki():
    meta=ad.snapshot()
    text=['# 企业年金投管人名册','',f"当前发布版本为 {meta['version']}。查询期间为 {meta['quarters'][0]} 至 {meta['quarters'][-1]}。",'',
       '规划模型每次理解问题时都会读取下表。查询前还要核对报告季和别名有效期。问数页面可以直接查看这份名册。','',
       '| 编号 | 简称 | 机构全称 | 其他可用别名及有效期 |','| --- | --- | --- | --- |']
    for r in directory():
        aliases='、'.join(f"{a['name']}（{a['start']} 至 {a['end']}）" for a in r['aliases'] if a['name'] not in (r['name'],r['full']))
        text.append(f"| {r['id']} | {r['name']} | {r['full']} | {aliases} |")
    (HERE/'managers.md').write_text('\n'.join(text)+'\n','utf8')
if __name__=='__main__':wiki()
