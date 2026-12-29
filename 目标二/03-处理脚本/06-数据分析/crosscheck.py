"""Independent read-only benchmarks from official SQLite views. No network or query modules."""
from contextlib import closing
from decimal import Decimal as D, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path
import sqlite3

BASE = Path(__file__).resolve().parent
DB = BASE.parents[1] / "05-数据库与查询" / "annuity.sqlite"
END = "2026Q3"
PREV = "2026Q2"


def fmt(x, places=4):
    return str(x.quantize(D(1).scaleb(-places), rounding=ROUND_HALF_UP))


def growth(current, base):
    if base <= 0:
        raise ValueError("增长率的基期必须大于零")
    return fmt((current - base) * 100 / base)


def national(db):
    periods = ("2021Q4", "2025Q3", PREV, END)
    out = {}
    for q in periods:
        row, = db.execute("SELECT * FROM national_snapshot WHERE report_q=?", (q,))
        out[q] = row
    results = {}
    for q in periods[:-1]:
        item = {"record_ids": [out[q]["record_id"], out[END]["record_id"]]}
        for key in ("enterprise_count", "employee_wan", "accumulated_yi"):
            assert all(out[p][key + "_status"] == "VALID" for p in (q, END))
            start, end = D(out[q][key]), D(out[END][key])
            item[key] = dict(start=str(start), end=str(end), delta=str(end-start),
                             growth_pct=growth(end, start))
        results[q + "-" + END] = item
    return results


def group(rows):
    by_id = {row["manager_id"]: row for row in rows}
    assert len(rows) == len(by_id) == 22
    return by_id


def rank(values, manager):
    return 1 + sum(v > values[manager] for v in values.values())


def scale(db):
    def one(q):
        data = group(db.execute(
            "SELECT * FROM manager_scale JOIN manager USING(manager_id) WHERE report_q=?",
            (q,)).fetchall())
        assert all(row["assets_wan_status"] == "VALID" for row in data.values())
        return data, {k: D(row["assets_wan"]) for k, row in data.items()}
    old_rows, previous = one(PREV)
    rows, current = one(END)
    assert current.keys() == previous.keys()
    total = sum(current.values())
    prior = sum(previous.values())
    delta = {k: v - previous[k] for k, v in current.items()}
    assert sum(delta.values()) == total - prior

    def info(k):
        share = current[k] / total * 100
        last = previous[k] / prior * 100
        return dict(manager_id=k, name=rows[k]["short_name"],
                    record_ids=[old_rows[k]["record_id"], rows[k]["record_id"]],
                    assets_wan=str(current[k]), previous_wan=str(previous[k]),
                    delta_wan=str(delta[k]), qoq_pct=growth(current[k], previous[k]),
                    share_pct=fmt(share, 6), previous_share_pct=fmt(last, 6),
                    share_change_pp=fmt(share-last, 6), rank=rank(current,k),
                    previous_rank=rank(previous,k))

    top = sorted(current, key=lambda k: (-current[k], k))[:3]
    subtotal = sum(current[k] for k in top)
    return dict(report_q=END, base_q=PREV, count=len(rows), total_wan=str(total),
                top3=[info(k) for k in top], top3_wan=str(subtotal),
                cr3_pct=fmt(subtotal*100/total, 6),
                max_delta=info(max(delta, key=delta.get)), min_delta=info(min(delta, key=delta.get)),
                zhaoshang=info("M06"))


def perf(db, q, plan, portfolio, ids):
    rows = group(db.execute("""
        SELECT * FROM performance JOIN manager USING(manager_id)
        WHERE report_q=? AND plan_type=? AND portfolio_type=? AND return_kind='YTD'
        """, (q, plan, portfolio)).fetchall())
    start = q[:4] + "-01-01"
    end = q[:4] + {"1": "-03-31", "3": "-09-30"}[q[-1]]
    assert all((r["period_start"], r["period_end"]) == (start, end) for r in rows.values())
    valid = {k: D(r["return_pct"]) for k, r in rows.items() if r["return_pct_status"] == "VALID"}
    assert all(rows[k]["basis_id"] and rows[k]["sample_count"] > 0 for k in valid)

    def info(k):
        r = rows[k]
        return dict(manager_id=k, name=r["short_name"], record_id=r["record_id"],
                    report_id=r["report_id"], sample_count=r["sample_count"],
                    status=r["return_pct_status"], return_pct=r["return_pct"],
                    rank=rank(valid,k) if k in valid else None)
    result = dict(report_q=q, period_start=start, period_end=end, plan=plan,
                  portfolio=portfolio, kind="YTD", valid_count=len(valid),
                  items=[info(k) for k in ids])
    if (q,plan,portfolio) == ("2026Q3","SINGLE","EQ"):
        result["top3"] = [info(k) for k in sorted(valid,key=lambda k:(-valid[k],k))[:3]]
    if ids == ("M02","M06"):
        result["difference_pp"] = str(valid["M02"] - valid["M06"])
    if ids == ("M22","M09"):
        assert valid["M22"] == 0 and rows["M09"]["return_pct_status"] == "NO_SAMPLE"
        assert rows["M09"]["return_pct"] is None and rows["M09"]["sample_count"] == 0
    return result


def calculate():
    digest = hashlib.sha256(DB.read_bytes()).hexdigest()
    with closing(sqlite3.connect(DB.as_uri()+"?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA temp_store=MEMORY")
        db.execute("BEGIN")
        results = dict(database_sha256=digest, national=national(db), scale=scale(db),
                       performance=[
                           perf(db,"2025Q1","SINGLE","FI",("M02","M06")),
                           perf(db,"2026Q3","SINGLE","EQ",("M06",)),
                           perf(db,"2025Q1","COLLECTIVE","FI",("M22","M09"))])
    assert hashlib.sha256(DB.read_bytes()).hexdigest() == digest
    return results


if __name__ == "__main__":
    target = BASE / "results" / "crosscheck.json"
    target.parent.mkdir(exist_ok=True)
    result = calculate()
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
