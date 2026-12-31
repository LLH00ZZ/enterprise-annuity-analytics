"""一条只读查询。--demo 另用 2.3 招商原表小样，在独立内存库验证相同 SQL。"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import workspace
import argparse
import json
from contextlib import closing
from hashlib import sha256

import db as storage

SQL = storage.OUT / "performance-example.sql"


def query(db, sql):
    db.execute("PRAGMA query_only=ON")
    return [dict(row) for row in db.execute(sql)]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--demo", action="store_true", help="同时验证内存样例，不写入正式库")
    args = cli.parse_args()
    sql = SQL.read_text(encoding="utf8")
    before = sha256(storage.DB.read_bytes()).digest()
    with closing(storage.connect(storage.DB, readonly=True)) as db:
        results = {"正式库（只读）": query(db, sql)}
    if args.demo:
        from test_db import TestDB
        from clean import publish
        TestDB.setUpClass()
        fixture = TestDB()
        try:
            fixture.setUp()
            fixture.stage()
            publish(fixture.db, "b1", "内存演示", "2.3 招商样表，仅用于验证查询")
            sample = query(fixture.db, sql)
            if len(sample) != 1:
                raise ValueError("演示仅适用于默认的招商基金单一固收示例")
            keys = ("report_id","state","sample_count","sample_assets_wan","return_pct","page","table_no","row_no","col_no")
            observed = tuple(sample[0][k] for k in keys)
            expected = ("M06-2025Q1","VALID",15,"177985.32","0.31",1,2,2,6)
            if observed != expected:
                raise ValueError("内存样例与原表核查值不符")
            results["演示库（仅内存，不属于正式发布）"] = sample
        finally:
            fixture.doCleanups()
            TestDB.doClassCleanups()
    if sha256(storage.DB.read_bytes()).digest() != before:
        raise RuntimeError("运行期间正式库有变化，请检查并发任务")
    print(json.dumps(results, ensure_ascii=False, indent=2))
    print("正式库运行前后 SHA256 一致。")


if __name__ == "__main__":
    main()
