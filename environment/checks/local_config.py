"""仅加载本项目配置。密钥不会被回显或写入进程全局环境。"""
import hashlib
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# 只允许 PDF 中已核对的服务根地址，拒绝凭据被改发至其他服务器。
APPROVED = "4db773dcc93a4ce2f8bbe6ea40d6b03fe1d3788403549d2c112f349daf42c40c"
NAMES = ("ANNUITY_BASE_URL", "ANNUITY_MODEL", "ANNUITY_USER", "ANNUITY_API_KEY")


def load_config():
    cfg = {}
    endpoint = ROOT / ".local" / "endpoint.json"
    if endpoint.exists():
        data = json.loads(endpoint.read_text("utf-8-sig"))
        cfg.update({k: data.get(k, "") for k in NAMES[:2]})
    local = ROOT / ".env"
    if local.exists():
        for line in local.read_text("utf-8-sig").splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            key, _, val = line.partition("=")
            key, val = key.strip(), val.strip()
            if key in NAMES:
                if len(val) > 1 and val[0] in "'\"" and val[-1] == val[0]:
                    val = val[1:-1]
                cfg[key] = val
    for k in NAMES:
        if os.getenv(k):
            cfg[k] = os.environ[k].strip()
    base = cfg.get(NAMES[0], "").rstrip("/")
    if base and hashlib.sha256(base.encode()).hexdigest() != APPROVED:
        raise ValueError("地址与内部说明不符，已停止")
    if cfg.get(NAMES[2]) and not re.fullmatch(r"[A-Za-z0-9._-]+", cfg[NAMES[2]]):
        raise ValueError("请仅填写邮箱前缀")
    return cfg
