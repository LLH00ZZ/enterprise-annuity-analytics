"""只校验五份公开样本。不写业务数据，不处理任意网址。"""
import hashlib
import re
import subprocess
from pathlib import Path
from decimal import Decimal
import pdfplumber

CACHE = Path(__file__).resolve().parents[1] / ".tmp"
FILES = {
    "cm2025q1": ("https://static.cmfchina.com/fundarticle/20250617/20016277084847.pdf",
                 "3ba474cca41c42a85b944186bb892b39ec32e6ecfca18ba1a3fd425057bef1be"),
    "hx2025q1": ("https://www.chinaamc.com/front/ui/contentcore/resource/download?ID=435905",
                 "e9bfb4af8dc8a3159989680207b5d5237986738c52270f4afedde094776cd8a4"),
    "2024": ("https://www.mohrss.gov.cn/xxgk2020/fdzdgknr/shbx_4216/shbxjjjg/qynjjd/202503/P020250318604858765914.pdf",
             "c67f07525e45a6eae86c2d0fd6e47cb9d586aa10af849552b681f85cc8b2ece1"),
    "prev": ("https://www.mohrss.gov.cn/xxgk2020/fdzdgknr/shbx_4216/shbxjjjg/qynjjd/202411/P020241129683016948994.pdf",
             "572c17dc768037a7dd54b89b5bacbbd54c59ed5e59a96fc7507e65dbe3b4bd7b"),
    "asset": ("https://cdn.efunds.com.cn/owch/data/bulletin/20251126/%E6%98%93%E6%96%B9%E8%BE%BE%E5%9F%BA%E9%87%91%E7%AE%A1%E7%90%86%E6%9C%89%E9%99%90%E5%85%AC%E5%8F%B8%E4%BC%81%E4%B8%9A%E5%B9%B4%E9%87%91%E5%9F%BA%E9%87%91%E6%8A%95%E8%B5%84%E7%AE%A1%E7%90%86%E6%83%85%E5%86%B5-2025%E5%B9%B43%E5%AD%A3%E5%BA%A6.pdf",
              "4b210551f119f6fef76909160a4339d722da732095882c609096f49139448384")
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def page(key, n):
    url, digest = FILES[key]
    CACHE.mkdir(exist_ok=True)
    f = CACHE / (key + ".pdf")
    if not f.exists():
        data = subprocess.check_output(["curl.exe", "-q", "--fail", "--silent", "--show-error",
                                        "--location", "--max-redirs", "3", "--proto-redir", "=https",
                                        "--max-time", "45", "--proto", "=https", url])
        require(hashlib.sha256(data).hexdigest() == digest, f"{key} 下载内容变化，请核对原件")
        f.write_bytes(data)
    require(hashlib.sha256(f.read_bytes()).hexdigest() == digest, f"{key} 文件版本有变化")
    with pdfplumber.open(f) as pdf:
        return re.sub(r"\s+", "", pdf.pages[n-1].extract_text()).replace(",", "")


def match(pattern, text):
    m = re.search(pattern, text)
    require(m is not None, "样本表头或原始值变化 " + pattern)
    return tuple(Decimal(x) for x in m.groups())


if __name__ == "__main__":
    page("2024", 12)  # 首次运行时下载并校验年度附件
    with pdfplumber.open(CACHE / "2024.pdf") as pdf:
        scale = pdf.pages[11].extract_text()
        returns = pdf.pages[12].extract_text().splitlines()
    rows = re.findall(r"公司 (\d+) ([\d,.]+)", scale)
    require(len(rows) == 22 and sum(int(n) for n, _ in rows) == 5632
            and sum(Decimal(v.replace(",", "")) for _, v in rows) == Decimal("357354809.87")
            and "合计 5,632 357,354,809.87" in scale, "年度规模合计不符")
    ratings = [line.split()[1:] for line in returns if "公司 " in line]
    require(len(ratings) == 22 and all(len(row) == 6 for row in ratings)
            and any("嘉实基金管理有限公司 -4.27" in line for line in returns), "收益率列错位")
    print("PASS 年度原表 22 家、5632 个组合、357354809.87 万元，132 个收益率位置含缺值")
    a = page("2024", 4)
    require(all(v in a for v in ["建立企业（个）159287", "参加职工（万人）3241.84",
                                  "积累基金（亿元）36421.88", "投资资产净值（亿元）36054.50"]), "A 失败")
    print("PASS A 全国概况及投资资产净值")
    before, = match(r"易方达基金410([0-9]+\.[0-9]{2})", page("prev", 11))
    after, = match(r"易方达基金管理有限公司416([0-9]+\.[0-9]{2})", page("2024", 12))
    require(after - before == Decimal("1117545.97"), "B 差额错误")
    print("PASS B 规模环比增减", after - before, "万元")
    c = page("2024", 13)
    rates = r"管理有限公司(\d+\.\d{2})(\d+\.\d{2})\d+\.\d{2}\d+\.\d{2}——"
    ef = match("易方达基金" + rates, c)
    hx = match("华夏基金" + rates, c)
    gaps = [x-y for x,y in zip(ef,hx)]
    require(gaps == [Decimal("1.66"), Decimal("0.59")], "C 差额错误")
    print("PASS C 两类组合差额", *gaps, "个百分点，缺值符号保留")
    d = page("asset", 1)
    require(all(v in d for v in ["2025年3季度", "42833259911.34", "固定收益类29741853.231.64",
                                  "含权益类35730603766.996.27"]), "D 失败")
    print("PASS D 投管人报告中全部组合与业绩样本分开核验")
    cm, huaxia = page("cm2025q1", 1), page("hx2025q1", 1)
    for bank in (cm, huaxia):
        require(all(v in bank for v in ("2025年1季度", "本年以来加权平均", "2025年1月1日以前")), "Q1 表头或样本范围变化")
    left, = match(r"固定收益类16804340\.66(\d+\.\d{2})", huaxia)
    right, = match(r"固定收益类15177985\.32(\d+\.\d{2})", cm)
    require(left-right == Decimal("0.25") and "固定收益类00.000.00" in cm and "固定收益类---" in huaxia,
            "Q1 差额或零样本标志变化")
    print("PASS E 2025Q1 单一计划固定收益类 华夏", left, "招商", right, "差额", left-right, "个百分点")
    print("PASS F 其他计划固定收益类 招商零样本、华夏横线，均不纳入排名")
