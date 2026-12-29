"""业务规则原型。所有收益率均以百分数表示，0.31 表示 0.31%。"""
from dataclasses import dataclass, replace
from decimal import Decimal


@dataclass(frozen=True)
class Return:
    period: str
    plan: str
    portfolio: str
    basis: str
    sample_rule: str
    pct: Decimal | None
    count: int | None = None


def gap_pp(a: Return, b: Return) -> Decimal:
    """只接受已复核的同口径 YTD。本函数不从其他区间反推。"""
    for field in ("period", "plan", "portfolio", "basis", "sample_rule"):
        if not getattr(a, field) or getattr(a, field) != getattr(b, field):
            raise ValueError("缺少或不一致的比较维度 " + field)
    if a.basis != "weighted_ytd":
        raise ValueError("仅允许本年加权平均收益率")
    for row in (a, b):
        if row.pct is None or not row.pct.is_finite():
            raise ValueError("无有效收益率")
        if row.count is not None and row.count <= 0:
            raise ValueError("无有效样本")
    return a.pct - b.pct


def check_scales():
    # 年度摘要全国概况与机构规模表独立核算，统一为亿元后仍单列。
    from samples import page, match
    overview = page("2024", 4)
    fund, = match(r"积累基金（亿元）([0-9]+\.[0-9]{2})", overview)
    nav, = match(r"投资资产净值（亿元）([0-9]+\.[0-9]{2})", overview)
    amount, = match(r"合计5632([0-9]+\.[0-9]{2})", page("2024", 12))
    managed = amount / Decimal("10000")
    if (fund, nav, managed) != tuple(map(Decimal, ("36421.88", "36054.50", "35735.480987"))):
        raise ValueError("金额或单位与已核对的样例不符")
    print("PASS 积累基金、投资资产净值、投管人合计分别为", fund, nav, managed, "亿元")


if __name__ == "__main__":
    check_scales()
    a = Return("2025Q1", "single", "fixed", "weighted_ytd", "operating_before_year", Decimal("0.56"), 16)
    b = replace(a, pct=Decimal("0.31"), count=15)
    if gap_pp(a, b) != Decimal("0.25") or gap_pp(b, a) != Decimal("-0.25"):
        raise ValueError("机构对调错误")
    if gap_pp(replace(a, pct=Decimal(0)), b) != Decimal("-0.31"):
        raise ValueError("真实零值被丢弃")
    print("PASS 同口径比较、反向差值与正样本零收益")
    changes = [dict(period="2025Q2"), dict(plan="collective"), dict(portfolio="equity"),
               dict(basis="quarter"), dict(sample_rule="all"), dict(pct=None),
               dict(count=0, pct=Decimal(0))]
    pairs = [(a, replace(b, **change)) for change in changes]
    pairs.append((replace(a, basis="3y"), replace(b, basis="3y")))
    for left, right in pairs:
        try:
            gap_pp(left, right)
        except ValueError:
            continue
        raise ValueError("未拦截不可比样例")
    print("PASS 拦截", len(pairs), "组无效比较，含零样本及三年累计误用")
