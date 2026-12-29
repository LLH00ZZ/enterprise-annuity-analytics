# 企业年金数据处理与查询使用说明

## 双击启动网页问数

1. 在当前目录双击 **[start.cmd](./start.cmd)**。这是整个项目唯一需要双击的启动文件，默认使用 05 的检索增强和内部模型。
2. 浏览器会自动打开。请保留标题为“企业年金智能问数”的窗口。若浏览器没有弹出，复制窗口中的地址打开。默认地址为 [http://127.0.0.1:8210/](http://127.0.0.1:8210/)。
3. 关闭网页后可以再次双击启动文件，复用同一服务。端口被其他程序占用时会自动尝试 8211 至 8219。以窗口显示的地址为准。用完回到启动窗口，按 **Ctrl+C** 停止服务。

日常查询直接使用已有库和索引，无需重新爬取、清洗或建库。04 目录中的旧启动文件已移除。今后只维护本目录的 **start.cmd**，切换查询模式也使用它。

### 查看 AI 解读

启动后先显示查询答案、表格、图表和来源。比较、趋势、概况等问题会自动生成解读。普通单值查询可点击“生成 AI 解读”。每条都可展开“查看依据”。取消“自动解读后续查询”可以在本页改为按需生成。

| 直接复制到问数框 | 可以核对的内容 |
| --- | --- |
| 2026Q3全国基本情况 | 企业覆盖与积累基金的变化方向 |
| 2026Q3招商基金管理规模环比增量 | 名次与市场份额是否同步变化 |
| 2025Q3招商基金和华夏基金单一固收当年收益率对比 | 两家收益率相差 0.40 个百分点 |

遇到超时可点“重试解读”，原查询数据仍可查看。若只想关闭分析而保留联网问数，使用 `& '.\start.cmd' --no-insight`。[3.2 验收结果和复跑说明](./analysis/acceptance.md)

### 试一组多轮提问

在同一会话里按顺序发送以下三句。测试下一组独立问题前，先重置会话。

| 输入 | 本批数据的预期结果 |
| --- | --- |
| 招商2025Q1管理规模环比增量 | 招商基金增加 109,796.41 万元 |
| 改查华夏呢 | 保留 2025Q1 和环比口径，华夏基金增加 14,447.17 万元 |
| 用增长率表示呢 | 保留华夏基金和季度，环比增长率为 0.1241% |

### 启动与维护分工

| 用途 | 入口 | 说明 |
| --- | --- | --- |
| **启动网页问数** | [start.cmd](./start.cmd) | 默认 2.10 联网增强模式。明确问题走规则，口语问题可结合 BM25、向量检索和业务约束。复用 environment 的虚拟环境和内部 API 配置 |
| 切回旧版逻辑 | [05 的设置](./retrieval/settings.json) | 将 `mode` 调为 `legacy`，关闭原服务并重新双击同一个启动文件。恢复增强模式时改回 `enhanced` |
| 维护数据 | [run.py](./run.py) | 负责 01 爬取、02 清洗、03 建库及数据验收。只在需要更新或核验数据时运行，不启动网页 |
| 直接查询正式库 | [database/query27.py](./database/query27.py) | 按参数查询[正式库](../storage/annuity.sqlite)，返回 JSON。示例见第 4 节 |

### 离线使用、单题查询与排查

如需离线启动，从 PowerShell 执行以下两行，仍使用同一个启动文件。离线模式保留本地规则、BM25 和只读查询，不请求内部模型。

~~~powershell
Set-Location -LiteralPath '.\annuity\src'
& '.\start.cmd' --offline
~~~

单题查询和验收不需要启动网页。先切到 05 目录并设置解释器，再按需选择命令。

~~~powershell
Set-Location -LiteralPath '.\annuity\src\retrieval'
$py = '..\..\..\environment\.venv\Scripts\python.exe'

# 只在终端回答一题，回答后退出，不启动网页
& $py -B -X utf8 .\adapter29.py --live --ask "招商25年头一季手上管了多少钱"

# 离线复核 05 模块和 210 道回归题
& $py -B -X utf8 .\verify.py
~~~

- **网页打不开**　检查启动窗口是否仍在运行、有没有报错，以及浏览器端口是否与窗口输出一致。服务只监听本机。
- **想确认是否启用了增强检索**　查看启动行末尾的模式。默认 [settings.json](./retrieval/settings.json) 中的 mode 为 enhanced。shadow 做旁路对照并返回旧版答案，legacy 直接使用旧版。修改后重启 05。双击默认联网，附加 `--offline` 可离线启动。
- **显示 legacy 或提示版本不匹配**　若配置为 enhanced，先核对上游库、知识文件和索引版本。索引失效时可能退回旧版。上游数据发生变更时需重新核验，保留原快照。详见 [05 使用与复跑说明](./retrieval/README.md) 和 [验收报告](./retrieval/reports/验收报告.md)。

---

## 1. 复现数据处理流程（01–03）

以下命令适用于 Windows PowerShell。现有工作区已配置依赖和核准缓存。先切到 annuity，任选一条任务命令执行。

~~~powershell
Set-Location -LiteralPath '.\annuity'

# 完整处理。已归档且指纹一致的原件自动跳过下载，缺件时尝试联网
python -B -X utf8 .\src\run.py all

# 完全离线。复核原件、重新提取清洗、发布、独立空库复验
python -B -X utf8 .\src\run.py all --offline

# 分别测试三个模块。依赖原件及一次成功清洗的中间产物
python -B -X utf8 .\src\run.py test

# 只验收已有库和标准化包，更新覆盖表、查询示例、A–N 记录
python -B -X utf8 .\src\run.py verify
~~~

[run.py](./run.py) 顺序调用子进程，退出码非零就停止。每次执行覆盖同模式的最新 JSON 和日志，请避免多个进程同时写同一批文件。检查 [全流程 JSON](../06-验收/2.8-全流程.json) 的 complete 为 true、每步 exit 为 0，再看[验收记录](../06-验收/验收用例与记录.md)。前一批成功的正式库可能仍然存在，单凭文件存在无法判定本次成功。

## 2. 三个模块的输入与输出

| 单独运行 | 程序及职责 | 交给下一步的文件 |
| --- | --- | --- |
| `run.py crawl` | [crawler](./crawler/) 的 catalog.py 从 2.1 清单列出 175 项。crawler.py 执行 --all，再执行 --verify。加 --offline 只列清单和验档 | [任务清单](../sources/2.5-爬取任务清单.csv)、[原件](../02-原始报告/)、[来源与指纹](../sources/2.2-来源登记表.csv) |
| `run.py clean` | [cleaning](./cleaning/) 的 scope_probe.py 清点版式、检查 2.3 样例。normalize25.py 调用 extract25.py 提取目标表，用 clean24.py 的数值规则、mapping25.py 的分类和 schema24.py 的字段定义生成清洗包。无需预建 SQLite | [中间表格](../04-中间数据/01-原始表格提取/)、[标准化包与 7 张 CSV](../04-中间数据/04-标准化数据/)、[清洗待核](../04-中间数据/05-异常与日志/清洗待核.csv) |
| `run.py build` | [database](./database/) 的 publish26.py 验证清洗包，在隔离库中建表、登记、暂存、对账与发布。db24.py all 检查结构、导出 SQL 和字典。相同批次跳过，变更批次停止等复核 | [annuity.sqlite](../storage/annuity.sqlite)、[schema.sql](../storage/schema.sql)、[数据字典与规则](../2.4-数据库设计、数据字典与清洗规则.md) |

~~~powershell
python -B -X utf8 .\src\run.py crawl
python -B -X utf8 .\src\run.py clean
python -B -X utf8 .\src\run.py build
python -B -X utf8 .\src\run.py verify
~~~

[workspace.py](./workspace.py) 统一目录、导入路径、临时空间、散列和原子写入。分模块指独立运行入口，模块之间复用相同字段、解析和校验代码。请保留三个目录及其相对位置。直接运行 db24.py init 或 all 可以建结构与基础名册，业务发布需运行 publish26.py 或 run.py build。

## 3. 数据范围和可用口径

根据[分析范围](../2.3-数据分析范围与提取方案.md)，只抽取全国概况、投管人规模、六类业绩及其直接需要的对照项。全文和无关附表留在原件。175 份报告分为人社部 21 份、机构 154 份，包括 PDF 126 份、HTML 35 份、DOCX 14 份。

| 查询视图 | 本批记录 | 用途 |
| --- | ---: | --- |
| national_snapshot | 21 | 企业数、职工数、积累基金、运作资产。展示 2021Q4–2026Q3，2021Q3 仅作基期。2022Q4 起运作资产名称变化，禁止跨口径相减 |
| manager_scale | 462 | 21 季 × 22 家，全部组合数、组合资产金额，单位为个、万元 |
| performance | 3,564 | 20 季当年收益率 YTD 共 2,640 个位置。2025Q1 起另有 7 季近三年累计 ROLL3_CUM 共 924 个位置 |
| manager_check | 154 | 机构披露的全部组合、资产和投资收益等。核对全国表，不能拿全部组合数替代收益样本数 |
| national_aux | 109 | 全国分项、收益金额与按期间标识的收益率 |
| scale_total、return_total | 21、120 | 原表合计，仅用于核对。不要重复加进机构明细 |

- 2024Q4 及以前，机构当年收益率来自人社部。2025Q1 起读取各机构同季的本年以来加权平均收益率。三年累计、年平均、单季收益和投资收益金额均不得填入 YTD。
- 业绩按季度、机构、计划、组合、收益口径定位。排名只用 VALID，真实零收益和负收益保留。DASH 为横线，NO_SAMPLE 为样本数零，NOT_DISCLOSED 为原表空白。三种状态都返回空收益，另保留原因与原文。
- [报告覆盖](../06-验收/2.6-报告覆盖.csv)为 175/175。当年收益率有效 1,841/2,640，近三年累计有效 644/924。详见[逐季有效率](../06-验收/2.6-逐季有效率.csv)、[缺失明细](../06-验收/2.6-缺失明细.csv)及[逐季对账](../06-验收/2.6-逐季对账.csv)。
- 解析只使用脚本和本地已核准映射。文本报告按表头、机构和单位定位，HTML 展开合并格，DOCX 解析 XML，扫描件复用核准坐标和 OCR 结果。内部模型只辅助分类表头和脚注，数字均从原格提取。未知表头、重复键、指纹变化、跨来源冲突等会阻止继续发布。

## 4. 直接查询正式库

~~~powershell
$q = '.\src\database\query27.py'
python -B -X utf8 $q overview --start 2024Q1 --end 2024Q4
python -B -X utf8 $q scale --quarter 2024Q4 --ids M04 M02 --sort assets
python -B -X utf8 $q performance --quarter 2025Q1 --plan SINGLE --category FI --kind YTD --ids M02 M06
python -B -X utf8 $q performance --quarter 2025Q1 --plan SINGLE --category FI --kind ROLL3_CUM
python -B -X utf8 $q trace --record 690 --field return_pct
python -B -X utf8 .\src\database\query_example.py
~~~

| 业务问题 | 读取与计算 | 本批实测 |
| --- | --- | --- |
| 全国企业年金规模如何变化 | overview 返回四项指标、单位、环比和同比。缺少相邻自然季则标明原因 | 2024Q4 建立企业 159,287 个，职工 3,241.84 万人，积累基金 36,421.88 亿元，投资资产净值 36,054.50 亿元 |
| 易方达管理规模增加多少 | scale 从 manager_scale 读取两季金额，按万元先做差。assets 按规模排序，change 按增量排序 | 2024Q4 相比 Q3 增加 1,117,545.97 万元，折合 111.754597 亿元 |
| 华夏与招商单一计划固收谁更高 | performance 严格按 --ids 顺序做前者减后者。仅指定一家时不计算差值 | 2025Q1 华夏 0.56%，招商 0.31%，华夏高 0.25 个百分点。招商样本 15 个、资产 177,985.32 万元 |
| 招商这个值来自哪里 | trace 用上一步 items 中的 source.record_id 和字段名查 field_trace。记录号按本批示例给出，应用应从查询动态取值 | M06-2025Q1 第 1 页表 2 第 2 行第 6 列，原文 0.31 |

计划参数 SINGLE、COLLECTIVE、OTHER 分别表示单一、集合、其他。组合参数 FI、EQ 分别表示固收、含权益。不传 --ids 返回全名单。筛选机构后，市场份额分母和排名仍按该季完整可用样本计算。金额和百分数用十进制字符串返回，0.31 代表 0.31%。差值 difference_pp 的单位为百分点。

[查询结果示例](../06-验收/2.7-查询样例.json) · [原有 SQL 示例](../storage/performance-example.sql)。query_example.py 加 --demo 可另在内存样例上执行同一 SQL。

## 5. 核查和异常处理

| 操作 | 命令或说明 |
| --- | --- |
| 单模块测试 | [测试日志](../06-验收/2.8-单模块.log)包含爬取 10 项、清洗 7 项、建库 15 项。分别运行各目录的 test_crawler.py、test_clean.py、test_db24.py 也可以 |
| 全流程 | [常规日志](../06-验收/2.8-全流程.log)与[离线日志](../06-验收/2.8-全流程-离线.log)包含各步摘要。常规测试复用 175 份原件，另做 3 份[官网抽核](../06-验收/2.8-联网抽核.json) |
| 空库验证 | audit28.py 在内存空库中重新装载清洗包，再重复导入。对比正式库与重建库的 18 组逻辑摘要和 6 组查询。report28.py 根据[实测 JSON](../06-验收/2.8-回归结果.json)生成[验收记录](../06-验收/验收用例与记录.md) |
| 重新识别扫描件 | scan25.py 对 10 份原件的 737 格复识别。若不同则输出 candidate.json 并停止，保留核准版本。[复跑日志](../06-验收/2.8-OCR独立复跑.log) |
| 只调试规则 | normalize25.py --reuse-grids 复用 tables.json。交付验收须从 all 或 all --offline 开始 |
| 失败定位 | 先查看对应模式日志末尾和[清洗待核](../04-中间数据/05-异常与日志/清洗待核.csv)、[跨来源差异](../04-中间数据/05-异常与日志/跨来源差异.csv)。若 Windows 持续占用，关闭正在编辑的 CSV 或数据库后重跑。程序对短时日志锁有有限重试 |

~~~powershell
python -B -X utf8 .\src\crawler\catalog.py --live
python -B -X utf8 .\src\cleaning\scan25.py
python -B -X utf8 .\src\database\db24.py check
~~~

## 6. 新环境依赖和模型选项

本机测试环境为 Windows 64 位、Python 3.10.11、SQLite 3.40.1。建议沿用该版本，SQLite 需支持 STRICT 表。现有环境不需重新安装。新环境按下方操作，使用空的依赖目录。若要重跑 OCR，把最后一行的 requirements.txt 改为 cleaning\requirements-ocr.txt，该文件已包含基础依赖。联网抓取动态网页时还要有 Edge。

~~~powershell
New-Item -ItemType Directory -Path '.\04-中间数据\tmp' -Force | Out-Null
$env:TMP = $env:TEMP = (Resolve-Path '.\04-中间数据\tmp').Path
python -B -m pip install --disable-pip-version-check --no-cache-dir --no-compile --target '.\src\cleaning\.deps' -r '.\src\requirements.txt'
~~~

请随项目保留 04-中间数据 中的 2.3、02-OCR识别、03-LLM缓存及 05-异常与日志 中的历史目视证据。01–03 常规数据处理使用已有核准缓存时不调用模型，不需要密钥。缺少匹配缓存时，可以使用 environment 的内部 API 配置显式运行下面两条命令。缓存校验失败应先核对原表和规则，不能直接放行。

~~~powershell
& '..\environment\.venv\Scripts\python.exe' -B -X utf8 .\src\cleaning\scope_probe.py --llm
& '..\environment\.venv\Scripts\python.exe' -B -X utf8 .\src\cleaning\mapping25.py --llm
~~~

## 7. 采集命令和更新边界

本批锁定 21 季、22 家、175 个任务各一个核准版本。新增季度或修订版时，需要先复核原件及名册，更新范围、指纹、模板、预期数量和验收断言，再通过版本发布流程切换。--refresh 可能引入待审新版本，日常复现无需强制刷新。catalog.py --live 只抽核 M01、M06、M17 的 2025Q1 代表样本，不替换原件。

~~~powershell
$c = '.\src\crawler\crawler.py'
python -B -X utf8 $c --latest
python -B -X utf8 $c --all
python -B -X utf8 $c --verify
python -B -X utf8 $c --quarter 2026Q3
python -B -X utf8 $c --ids M06-2025Q1 --refresh
python -B -X utf8 $c --retry-failed
~~~

不加参数时仅处理首批五份。--latest 发现新附件返回 2。--verify 覆盖不全、采集待核、暂停或失败返回 1。可将获准的原件按任务 ID 命名，放入[待导入](../02-原始报告/待导入/) 后用 --import-files 走同样的校验。

### 官网采集细节

1. 读取[全国及机构任务](../sources/report-list.csv)和[机构逐季复核](../sources/manager-disclosures.csv)。按任务 ID 关联，机构使用复核表中的链接。常规运行不读取 2.1 的临时副本，不需要 API 密钥。
2. 固定链接下载原始 HTTP 响应。中金公司按季识别企业年金公告并翻页，建信养老金在季度详情页点击附件。Playwright 通过独立 Edge 会话获取当次公开下载地址，持久记录只保留稳定入口。使用 --workers 1 到 6 调整并发，默认 4，同机构依次访问。遇到访问限制时停止该机构本批后续请求。
3. 检查 HTTP、文件内容和可读性。机构原表检查全称、季度、报告类型、本年以来收益率列及三类计划各两类组合。人社部采用已目视核定的当季原件 SHA-256 复验，避免旧目录文字或扫描页造成误判。华泰扫描版使用[复核指纹](../sources/scan-checks.csv)，变更后须重新核对。
4. 全国报告保存在 02-原始报告/人社部，机构报告保存在 02-原始报告/投管人/机构代码-简称。文件按季度命名，相同任务相同文件只登记一个版本。变更的合格文件用 -v2 等后缀保留，后续发布仍需复核。网页源代码变化也可能产生新版本。
5. 来源登记表每个文件版本一行，保留首次登记来源及获取时间。采集状态表每个已执行任务一行。批次日志保留每次运行的具体结果。跳过任务沿用上次文件的获取时间，批次编号为本次执行时间。日志中的“暂停”表示同站此前已拒绝请求，本项没有发起请求。
