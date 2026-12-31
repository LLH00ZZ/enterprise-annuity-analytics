"""Versioned, JSON-only component boundaries used by the v3 pipeline."""
from .contracts import require,pack,decode
from .memory import digest
from functools import lru_cache
from pathlib import Path
import json,copy
VERSIONS={'proposal':'plan.proposal.v3','verified':'plan.verified.v3',
          'bundle':'result.v1','facts':'facts.v1','chart':'chart.v1',
          'material':'material.v1','deck':'deck.v1'}

def document(kind,version,**fields):
    require(kind in VERSIONS and type(version)==str and 0<len(version)<=128,'contract_version')
    obj=dict(schema_version=VERSIONS[kind],data_version=version,**fields)
    pack(obj)
    return copy.deepcopy(obj)

def check(obj,kind,version):
    require(isinstance(obj,dict) and obj.get('schema_version')==VERSIONS[kind]
            and obj.get('data_version')==version,'contract_version')
    return obj

def seal(kind,version,**fields):
    obj=document(kind,version,**fields)
    return dict(obj,checksum=digest(obj))

def open_seal(obj,kind,version):
    check(obj,kind,version)
    plain={k:v for k,v in obj.items() if k!='checksum'}
    require(digest(plain)==obj.get('checksum'),'changed_material')
    return copy.deepcopy(plain)

@lru_cache(maxsize=1)
def _load():
    return json.loads(Path(__file__).with_name('roles214.json').read_text('utf8'))

def role_config(role):
    return copy.deepcopy(_load()['roles'][role])
