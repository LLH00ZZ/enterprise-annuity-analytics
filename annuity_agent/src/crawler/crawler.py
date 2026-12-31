"""企业年金公开报告爬虫。默认实时采集首批五份，--all 处理全量清单。"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import workspace
import argparse
import csv
import hashlib
import html
import io
import os
import re
import subprocess
import time
import zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = workspace.ROOT
LISTS = ROOT / "sources"
RAW = ROOT / "02-原始报告"
STATE = ROOT / "04-中间数据"
TMP = STATE / "tmp"
BOOK = LISTS / "2.2-来源登记表.csv"
STATUS = LISTS / "2.2-采集状态.csv"
RUNS = ROOT / "06-验收" / "2.2-采集日志"
SAMPLE = ["N-2024Q4", "N-2024Q3", "M04-2025Q3", "M02-2025Q1", "M06-2025Q1"]
EXT = {"PDF": "pdf", "HTML": "html", "DOCX": "docx"}
INDEX = "https://www.mohrss.gov.cn/shbxjjjds/SHBXJDSzhengcewenjian/"
LIMIT = 32 * 1024 * 1024
sys.path.insert(0, str(HERE / ".deps"))
import pypdfium2 as pdf

FIELDS = "任务ID 报告期 发布方 载体 批次 获取方式 状态 HTTP 获取时间 原始链接 公告入口 版本号 SHA256 相对路径 字节 校验说明".split()
OK = {"新归档", "版本更新", "内容相同", "已跳过", "首次登记"}
DOMAINS = set("""
mohrss.gov.cn hftfund.com chinaamc.com nffund.com efunds.com.cn jsfund.cn
cmfchina.com fullgoal.com.cn bosera.com yhfund.com.cn cicc.com citics.com htam.com.cn
pingan.com cntaiping.com gtfund.com icbcubs.com.cn taikangasset.cn cj-pension.com.cn
clpc.com.cn ccbpension.com picc-pension.com.cn newchinapension.com
""".split())


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def digest(b):
    return hashlib.sha256(b).hexdigest()


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def save(path, data, fields=FIELDS):
    path.parent.mkdir(parents=True, exist_ok=True)
    stage = path.with_suffix(".part")
    with stage.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(data)
    workspace.replace_file(stage,path)


def official(url):
    p = urlsplit(url)
    host = p.hostname or ""
    if (p.scheme != "https" or p.username or p.port not in (None, 443)
            or not any(host == d or host.endswith("." + d) for d in DOMAINS)):
        raise ValueError("链接超出已核官网范围")
    return url


def tasks():
    # 仅取 2.1 的公开链接、机构映射和已核全国原件指纹，不读取临时副本。
    base = read(LISTS / "report-list.csv")
    review = read(LISTS / "manager-disclosures.csv")
    by_id = {r["任务ID"]: r for r in review}
    scans = {r["任务ID"]: r["SHA256"] for r in read(LISTS / "scan-checks.csv")}
    result = {}
    for r in base:
        k, q, name = r["任务ID"], r["报告期"], r["发布方简称"]
        code = k.split("-")[0]
        if (k in result or not re.fullmatch(r"(N|M\d\d)-20\d\dQ[1-4]", k)
                or k.split("-")[1] != q or not re.fullmatch(r"[\w-]+", name)):
            raise ValueError("任务编号重复或与报告期、机构名冲突 " + k)
        if code == "N":
            fmt, url, entry = "PDF", r["报告或详情URL"], r["官方公告或入口URL"]
        else:
            t = by_id[k]
            if (t["机构"], t["报告期"], code) != (name, q, r["机构代码"]):
                raise ValueError("两张清单不一致 " + k)
            fmt, url = t["核查载体"], t["原表固定链接"]
            detail = t["分季公告或报告"]
            entry = detail if detail and detail != url else t["官网入口"]
            if not url and code not in ("M10", "M20"):
                raise ValueError("缺固定链接和动态规则 " + k)
        result[k] = dict(id=k, code=code, q=q, name=name, full=r["发布方全称"],
                         fmt=fmt, url=official(url) if url else "", entry=official(entry),
                         known=r["SHA256"] if code == "N" else scans.get(k, ""))
    if len(by_id) != len(review) or set(by_id) != {k for k in result if k.startswith("M")}:
        raise ValueError("清单任务不配对")
    return result


def fetch(url):
    """只访问清单和公开页面解析出的 HTTPS 地址，不接受重定向至第三方。"""
    from urllib.parse import urljoin
    if urlsplit(url).hostname == "www.yhfund.com.cn":
        # 该站在本机 curl 下返回 HTML 提示页。按公开的 PDF 地址请求原件。
        import requests
        with requests.get(official(url), timeout=(15, 35), stream=True, allow_redirects=False) as r:
            if r.status_code != 200:
                raise ValueError("HTTP " + str(r.status_code))
            data = bytearray()
            for chunk in r.iter_content(65536):
                data.extend(chunk)
                if len(data) > LIMIT:
                    raise ValueError("响应超出 32 MiB")
            return bytes(data)
    for _ in range(5):
        args = ["curl.exe" if os.name == "nt" else "curl", "-q", "-sS", "--compressed",
                "--connect-timeout", "20", "--max-time", "60", "--max-filesize", str(LIMIT),
                "-w", "\n%{http_code}\t%{redirect_url}", "--url", official(url)]
        p = subprocess.run(args, capture_output=True, timeout=68)
        if p.returncode:
            raise ValueError("网络错误 curl " + str(p.returncode))
        body, _, tail = p.stdout.rpartition(b"\n")
        code, _, location = tail.decode("utf-8", "replace").partition("\t")
        if code in ("301", "302", "303", "307", "308") and location:
            url = urljoin(url, location)
            continue
        if code != "200":
            raise ValueError("HTTP " + code)
        if not body or len(body) > LIMIT:
            raise ValueError("响应为空或超出 32 MiB")
        return body
    raise ValueError("重定向次数过多")


def text_of(b, fmt):
    if fmt == "PDF":
        if b.lstrip().lower().startswith((b"<!doctype", b"<html", b"<script")):
            raise ValueError("附件实际为 HTML 提示页，未归档")
        if not b.startswith(b"%PDF-") or b"%%EOF" not in b[-2048:]:
            raise ValueError("非完整 PDF，可能为网页或截断响应")
        with pdf.PdfDocument(b) as doc:
            if not 1 <= len(doc) <= 100:
                raise ValueError("PDF 页数异常")
            pages = []
            for i in range(len(doc)):
                page = doc[i]
                try:
                    pages.append(page.get_textpage().get_text_bounded())
                finally:
                    page.close()
        return "".join(pages)
    if fmt == "DOCX":
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            f = z.getinfo("word/document.xml")
            if f.file_size > LIMIT:
                raise ValueError("Word 正文过大")
            root = ET.fromstring(z.read(f))
            if root.find(".//{*}tbl") is None:
                raise ValueError("未识别到 Word 表格")
            return "".join(x.text or "" for x in root.iter() if x.tag.endswith("}t"))
    if fmt != "HTML":
        raise ValueError("未知格式")
    try:
        s = b.decode("utf-8-sig")
    except UnicodeError:
        s = b.decode("gb18030", "replace")
    s = re.sub(r"(?is)<!--.*?-->|<(script|style)\b[^>]*>.*?</\1>", "", s)
    if not re.search(r"<table\b", s, re.I):
        raise ValueError("缺少 HTML 表格，可能是脚本页或访问提示")
    return html.unescape(re.sub(r"<[^>]+>", "", s))


def validate(t, b):
    q, fmt = t["q"], t["fmt"]
    y, n = q[:4], int(q[-1])
    s = re.sub(r"\s+", "", text_of(b, fmt))
    if t["code"] == "N":
        # 目录可能带旧的隐藏文字。扫描件和旧版用已人工核定的本期 SHA256 绑定。
        if t["known"] and digest(b) == t["known"]:
            if q in ("2023Q4", "2025Q4", "2026Q3"):
                return "扫描版与人工核过的本季 SHA256 一致，取值仍需 OCR 或人工复核"
            return "PDF 可读，与人工核过的本季人社部 SHA256 一致"
        if len(s) < 1000:
            raise ValueError("新扫描版未核对，须人工复核")
        period = y + ("年度" if n == 4 else "年第?[" + str(n) + "一二三"[n-1] + "]季度")
        if not (re.search(period, s) and "社会保险基金监管局" in s and
                "全国企业年金基金业务数据摘要" in s and "投资管理情况" in s):
            raise ValueError("全国报告题名、机关或期间不符")
        if t["known"]:
            raise ValueError("与已核全国版本不同，请对照新公告并复核指纹")
        return "已核全国摘要题名、发布机关和报告期"
    if fmt == "PDF" and t["known"] and digest(b) == t["known"]:
        return "扫描版与已逐期核对机构、期间及表二的 SHA256 一致，取值仍需复核"
    if fmt == "PDF" and len(s) < 100:
        raise ValueError("未核扫描件，需目视核对机构、期间及表二后登记 SHA256")
    if t["full"] not in s or "企业年金基金投资管理情况" not in s:
        raise ValueError("投管人或报告类型不符，可能是扫描件或集合计划报告")
    period = y + "年第?[" + str(n) + "一二三四"[n-1] + "]季度"
    if not re.search(period + r"投资管理(?:基本|收益)", s):
        raise ValueError("原表报告期不符")
    head = "本年以来加权平均收益率"
    if head not in s or "样本组合数" not in s:
        raise ValueError("缺本年以来加权平均收益率或样本列")
    table = s.split(head, 1)[1].split("注", 1)[0]
    if (not all(w in table for w in ("单一", "集合", "其他")) or
            any(table.count(w) != 3 for w in ("固定收益类", "含权益类"))):
        raise ValueError("计划或组合分类不完整，需复核版式")
    return "机构、期间、本年以来收益率列和六类组合已核"


def browser_link(ctx, t):
    """从中金企业年金公告与建信公开产品详情点击报告。临时预览地址不落盘。"""
    page = ctx.new_page()
    page.set_default_timeout(18000)
    page.goto(t["entry"], wait_until="domcontentloaded", timeout=30000)
    q = t["q"]
    if t["code"] == "M10":
        items = page.locator(".notice_content")
        pattern = re.compile(q[:4] + "年" + q[-1] + "季度.*企业年金基金投资管理情况")
        for _ in range(6):
            items.first.wait_for()
            choice = items.filter(has_text=pattern)
            if choice.count() == 1:
                break
            before = items.first.inner_text()
            btn = page.locator(".btn-next").first
            if not btn.is_enabled():
                raise ValueError("公告目录未找到该期")
            btn.click()
            page.wait_for_function("old => document.querySelector('.notice_content')?.innerText !== old",
                                   arg=before)
        else:
            raise ValueError("公告目录翻页超限")
        path = "https://sip.cicc.com/api/productFilePreview"
    else:
        choice = page.locator(".itemNameClass").filter(has_text=re.compile(r"企业年金.*投资管理情况.*\.docx", re.I))
        path = "https://www.ccbpension.com/api/downloadWithFormData"
    with ctx.expect_event("request", predicate=lambda r: r.url.split("?")[0] == path, timeout=18000) as event:
        choice.click()
    return official(event.value.url)


def latest():
    """从人社部公告目录发现最新期，再从详情页取实际附件链接。"""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page()
        page.goto(INDEX, wait_until="domcontentloaded")
        link = page.locator("a").filter(has_text=re.compile(r"20\d\d年.*全国企业年金基金业务数据摘要")).first
        from urllib.parse import urljoin
        title = link.inner_text().strip()
        article = official(urljoin(page.url, link.get_attribute("href")))
        page.goto(article, wait_until="domcontentloaded")
        att = page.locator("a[href$='.pdf']").first
        url = official(urljoin(page.url, att.get_attribute("href")))
        print(title, article, url, sep="\n")
        return url


def archive(t, b, rec, versions):
    """原件只增不改。同任务已有相同内容则复用原路径。"""
    note = validate(t, b)
    sha = digest(b)
    directory = RAW / ("人社部" if t["code"] == "N" else "投管人/" + t["code"] + "-" + t["name"])
    directory.mkdir(parents=True, exist_ok=True)
    ext = EXT[t["fmt"]]
    previous = next((v for v in versions if v["SHA256"] == sha), None)
    version = int(previous["版本号"]) if previous else len(versions) + 1
    while True:
        suffix = "" if version == 1 else f"-v{version}"
        path = directory / (t["q"] + suffix + "." + ext)
        if not path.exists():
            # 文件名仅由校验过的任务码和机构简称构造。
            stage = path.with_suffix(path.suffix + ".part")
            stage.write_bytes(b)
            stage.replace(path)
            status = "版本更新" if versions else "新归档"
            if previous:
                status = "内容相同"
                note += "，原件缺失已补回"
            break
        if digest(path.read_bytes()) == sha:
            status = "内容相同" if previous else "首次登记"
            break
        if previous:
            raise ValueError("归档文件摘要异常，拒绝覆盖")
        version += 1
    rec.update(状态=status, 版本号=str(version), SHA256=sha, 相对路径=path.relative_to(ROOT).as_posix(),
               字节=str(len(b)), 校验说明=note)
    if not previous:
        versions.append(rec.copy())


def error(e):
    # 防止浏览器异常将带临时参数的预览链接写入日志。
    if type(e).__module__.startswith("playwright"):
        return "官网动态页面加载或点击失败 " + type(e).__name__
    return re.sub(r"https?://\S+", "[URL]", str(e))[:180] or type(e).__name__


def browser_html(url):
    """网页直取发生连接故障时，读取同一公开网址的浏览器响应。"""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page()
        res = page.goto(official(url), wait_until="commit", timeout=35000)
        if not res or res.status != 200:
            raise ValueError("HTTP " + str(res.status if res else "无响应"))
        official(res.url)
        data = res.body()
        browser.close()
        return data


def get_group(group, queue):
    """同一发布方串行，不同发布方可并行。失败项不会中止整批。"""
    dynamic = not group[0]["url"]
    browser = pw = None
    try:
        if dynamic:
            from playwright.sync_api import sync_playwright
            pw = sync_playwright().start()
            browser = pw.chromium.launch(channel="msedge", headless=True)
        for ix, t in enumerate(group):
            ctx = None
            if ix:
                time.sleep(0.8)
            try:
                if dynamic:
                    ctx = browser.new_context(accept_downloads=False)
                url = browser_link(ctx, t) if dynamic else t["url"]
                try:
                    b = fetch(url)
                except ValueError as exc:
                    if not str(exc).startswith(("网络错误", "HTTP 50", "HTTP 408")):
                        raise
                    time.sleep(2)
                    if t["fmt"] == "HTML" and str(exc).startswith("网络错误"):
                        t = dict(t, browser=True)
                        b = browser_html(url)
                    else:
                        b = fetch(url)
                queue.put((t, b, "", now()))
            except Exception as exc:
                queue.put((t, None, error(exc), now()))
                if str(exc) in ("HTTP 403", "HTTP 429", "HTTP 401", "HTTP 412"):
                    for rest in group[ix+1:]:
                        queue.put((rest, None, t["id"] + " 返回 " + str(exc) + "，同站暂停，未请求", now()))
                    break
            finally:
                if ctx:
                    ctx.close()
    finally:
        if browser:
            browser.close()
        if pw:
            pw.stop()


def verify(todo):
    """离线重读版本登记表，缺任务和损坏文件分别汇报。"""
    if not BOOK.exists():
        raise ValueError("尚无来源登记表")
    keys, seen, passed = set(), set(), set()
    bad = 0
    for r in read(BOOK):
        k = r["任务ID"]
        key, fingerprint = (k, r["版本号"]), (k, r["SHA256"])
        try:
            if key in keys or fingerprint in seen:
                raise ValueError("重复版本或内容")
            keys.add(key)
            seen.add(fingerprint)
            path = (ROOT / r["相对路径"]).resolve()
            if not path.is_relative_to(RAW.resolve()):
                raise ValueError("归档路径越界")
            b = path.read_bytes()
            if len(b) != int(r["字节"]) or digest(b) != r["SHA256"]:
                raise ValueError("文件大小或 SHA256 不符")
            validate(todo[k], b)
            passed.add(k)
        except Exception as exc:
            print(k, "异常", error(exc))
            bad += 1
    missing = sorted(set(todo) - passed)
    print(f"清单 {len(todo)} 项，离线验证通过 {len(passed)} 项，异常版本 {bad}，未覆盖 {len(missing)} 项")
    if missing:
        print("未覆盖", " ".join(missing))
    return 1 if missing or bad else 0


def cli():
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--all", action="store_true", help="覆盖全部任务，默认跳过已登记且摘要相同的原件")
    g.add_argument("--ids", nargs="+", help="指定若干任务 ID")
    g.add_argument("--quarter", help="指定一个报告期，例如 2026Q3")
    g.add_argument("--retry-failed", action="store_true", help="仅重试状态表中的失败或待核项")
    g.add_argument("--import-files", action="store_true", help="只导入 02-原始报告/待导入 中按任务 ID 命名的文件")
    g.add_argument("--latest", action="store_true", help="实时检查人社部公告目录，不修改清单")
    g.add_argument("--verify", action="store_true", help="离线复核已归档文件及清单覆盖率")
    p.add_argument("--refresh", action="store_true", help="强制联网复查，内容相同不新增版本")
    p.add_argument("--workers", type=int, choices=range(1,7), default=4)
    args = p.parse_args()
    TMP.mkdir(parents=True, exist_ok=True)
    os.environ["TEMP"] = os.environ["TMP"] = str(TMP)
    import tempfile
    tempfile.tempdir = str(TMP)
    todo = tasks()
    if args.verify:
        return verify(todo)
    if args.latest:
        url = latest()
        match = [k for k, t in todo.items() if t["url"] == url]
        print("清单已有 " + match[0] if match else "新公告或新版附件，请复核并更新来源清单")
        return 0 if match else 2

    versions = {k: [] for k in todo}
    if BOOK.exists():
        for r in read(BOOK):
            versions[r["任务ID"]].append(r)
    states = {r["任务ID"]: r for r in read(STATUS)} if STATUS.exists() else {}
    incoming = RAW / "待导入"
    incoming.mkdir(parents=True, exist_ok=True)
    manual = {}
    if args.import_files:
        for f in incoming.iterdir():
            if f.is_file() and f.suffix.lower() in (".pdf", ".docx", ".html", ".htm"):
                if f.stem not in todo or f.stem in manual or f.is_symlink():
                    p.error("导入文件名必须为唯一任务编号 " + f.name)
                manual[f.stem] = f
        if not manual:
            p.error("未找到待导入文件")
        ids = list(manual)
    elif args.retry_failed:
        ids = [k for k, r in states.items() if r["状态"] not in OK]
    elif args.quarter:
        ids = [k for k, t in todo.items() if t["q"] == args.quarter]
        if not ids:
            p.error("清单中没有这个季度")
    else:
        ids = list(todo) if args.all else (args.ids or SAMPLE)
    if len(set(ids)) != len(ids) or set(ids) - todo.keys():
        p.error("任务重复或不在来源清单中")
    if not ids:
        print("没有需要重试的任务")
        return 0

    batch = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    RUNS.mkdir(parents=True, exist_ok=True)
    log = RUNS / (batch + ".csv")
    result = {}
    print(f"批次 {batch}，共 {len(ids)} 项", flush=True)

    def finish(t, b=None, reason="", stamp="", skip=None):
        k = t["id"]
        mode = "人工导入" if k in manual else ("官网直取" if t["url"] else "官网动态")
        if t.get("browser"):
            mode = "官网浏览器"
        rec = dict.fromkeys(FIELDS, "")
        rec.update(任务ID=k, 报告期=t["q"], 发布方=t["name"], 载体=t["fmt"],
                   批次=batch, 获取方式=mode, 获取时间=stamp or now(),
                   原始链接=t["url"] or t["entry"], 公告入口=t["entry"])
        if skip:
            rec.update(skip)
            rec.update(状态="已跳过", 批次=batch, 获取方式="本地复验", HTTP="",
                       校验说明="已登记文件 SHA256 一致，本次未联网")
        elif reason:
            rec.update(状态="失败", 校验说明=reason)
            if "同站暂停" in reason:
                rec.update(状态="暂停", 获取方式="未请求", 获取时间="")
            if reason.startswith("HTTP "):
                rec["HTTP"] = reason[5:]
        else:
            rec["HTTP"] = "" if k in manual else "200"
            try:
                archive(t, b, rec, versions[k])
            except Exception as exc:
                rec.update(状态="待核", 校验说明=error(exc))
        states[k] = result[k] = rec
        # 每项落盘，意外中断后可重新执行；PDFium 仅在此主线程中运行。
        save(BOOK, [v for group in versions.values() for v in group])
        save(STATUS, [states[x] for x in todo if x in states])
        save(log, list(result.values()))
        print(f"{len(result):3}/{len(ids)} {k} {rec['获取方式']} {rec['状态']} {rec['校验说明']}", flush=True)

    groups = {}
    for k in ids:
        t = todo[k]
        if k in manual:
            f = manual[k]
            if f.stat().st_size > LIMIT:
                finish(t, reason="导入文件过大")
            else:
                finish(t, f.read_bytes())
            continue
        last = states.get(k)
        if last and last["状态"] in OK and not args.refresh:
            f = ROOT / last["相对路径"]
            if (f.resolve().is_relative_to(RAW.resolve()) and f.is_file()
                    and digest(f.read_bytes()) == last["SHA256"] and
                    any(v["SHA256"] == last["SHA256"] for v in versions[k])):
                finish(t, skip=last)
                continue
        groups.setdefault(t["code"], []).append(t)

    from queue import Queue, Empty
    queue = Queue(maxsize=8)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        jobs = {pool.submit(get_group, g, queue): g for g in groups.values()}
        while not all(j.done() for j in jobs) or not queue.empty():
            try:
                item = queue.get(timeout=0.3)
            except Empty:
                continue
            try:
                finish(*item)
            except BaseException:
                # 登记表被占用等中断情况下，避免工作线程在满队列上永久等待。
                while not all(job.done() for job in jobs):
                    for job in jobs:
                        job.cancel()
                    try:
                        queue.get(timeout=0.2)
                    except Empty:
                        pass
                raise
        for job, group in jobs.items():
            for t in group:
                if t["id"] not in result:
                    finish(t, reason=error(job.exception()) if job.exception() else "无响应")

    bad = [r for r in states.values() if r["状态"] not in OK]
    save(RUNS / "待补采.csv", bad)
    cnt = Counter(r["状态"] for r in result.values())
    print("本批", dict(cnt), "有效登记任务", sum(bool(v) for v in versions.values()), "待补采", len(bad))
    print(log)
    return 1 if any(s not in OK for s in cnt) else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(cli())

