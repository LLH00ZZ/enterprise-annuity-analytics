# 目标二 · 2.9　企业年金自然语言查询

日常使用请双击上一级目录的 **[启动问数.cmd](../启动问数.cmd)**，默认打开 2.10 增强版。旧版查询逻辑可通过[统一入口的模式设置](../README.md)启用。本目录保留 2.9 代码与回归工具。

### 单独调试 2.9（从实习目录运行）

```powershell
Set-Location -LiteralPath '.\目标二\03-处理脚本\04-自然语言查询'
python -B run29.py web
```

打开 [本机问数页面](http://127.0.0.1:8729/)。固定端口被占用时可指定 `--port 8730`。以下命令均在这个模块目录执行。

```powershell
# 查看最终 SQL、绑定参数和真实返回值
python -B run29.py chat --sql "2025年第一季度哪三家投管人管理规模最高？"
# 交互式提问，可继续问「华夏呢」「换成含权益类比较」「来源」「重置」「退出」
python -B run29.py chat
# 不发起模型请求
python -B run29.py chat --offline --sql "2025Q1招商单一计划固收当年收益率"
python -B run29.py web --offline
```

如需明确的前三名，也可使用“2025Q1管理规模前三的投管人”。该查询输出如下，参数为 `q=2025Q1` 和 `n=3`。机构名、排名、份额与来源从同一版本的记录补全。

```sql
SELECT record_id, report_q, manager_id, assets_wan, rank
FROM v_manager_scale_rank
WHERE report_q = :q
ORDER BY assets_100 DESC, manager_id ASC LIMIT :n
```

| 可以这样问 | 预期行为 |
| --- | --- |
| 2025Q1 招商基金收益率是多少？ | 依次确认计划、组合与累计期间，亦可按类别分组 |
| 招商和华夏 2025Q1 单一固收当年收益率对比 | 0.31% 与 0.56%，招商低 0.25 个百分点，附排名和来源 |
| 换成含权益类比较一下 | 保留两家和期间，重新查得 0.29% 与 0.61% |
| 2025Q1 招商基金其他计划固收当年收益率 | 无样本，原表 0.00 不参与排名 |
| 近五年全国积累基金趋势 | 逐季折线和可核对的数据表 |
| 2024 年末管理规模超过 1000 亿元的机构 | 元、万元、亿元统一按整数倍率筛选 |
| 过去五年规模增量最大的五家投管人并分析其单一计划固收类当年收益率 | 用首末季规模差排序，列出入选机构期末业绩 |

### 模块边界与独立调用

- [catalog29.py](./catalog29.py) 只读打开 `../../05-数据库与查询/annuity.sqlite`。调用第三模块 `query27.py` 的已验收函数。生成的本地 `knowledge/business.sqlite` 只有查询所需的定点值、预计算指标、维度和证据。它是可重建的查询投影。正式库仍是发布来源。
- [build29.py](./build29.py) 生成 [7 个视图与列字典](./knowledge/schema.json)、[指标](./knowledge/metrics.json)、[口径](./knowledge/business_rules.yaml)、[枚举](./knowledge/dimension_mapping.json)、[别名](./knowledge/aliases.json) 和 [42 条已执行示例](./knowledge/sql_examples.json)。口径文件采用兼容 YAML 1.2 的 JSON 写法。发布文件变化时刷新投影并使旧会话失效。更新正式库或计算代码后也可手动运行 `python -B run29.py build`。
- [intent29.py](./intent29.py) 规范化时间和机构。条件不足先追问，拒绝写库、内部配置、口径冲突和范围外请求。[model29.py](./model29.py) 复用目标一既有客户端和本地凭据，不修改原模型配置。联网模式会把问题文字、必要的结构与公开指标交给实习单位接口，请勿输入私人或密钥信息。
- [engine29.py](./engine29.py) 按确认的业务条件编译可验证的查询。灵活筛选由模型生成参数化 SQL，标准指标由模型确认槽位后复用业务函数。只允许匹配计划的查询语法树和受限单层只读 CTE。执行还要求只读连接、SQLite 授权、最长 2200 字符、进度回调约 0.6 秒上限、至多 500 行。复杂分组会要求缩小范围。SQL 生成失败时最多纠错两次，越权不纠错，服务不可用时仅按已确认的条件使用本地查询。
- [service29.py](./service29.py) 将结果与现有查询核对，按同组计算排名和差值。两家对比或要求解读时可调用模型组织核验过的中文事实句子。不接受新增数字、虚构原因或无依据的预测。简单结果直接使用模板。默认会话在进程内保留 30 分钟，最多 500 个，重启清空。
- [app.py](./app.py)、[web](./web/) 和 [chat.py](./chat.py) 共用查询服务。PDF 打开原页，HTML、DOCX 按附件下载，文件必须与发布哈希相符。服务仅用于本机实习演示，未实现外网部署所需的用户认证与权限分级。

Python 调用示例在模块目录中运行。普通用户网页不会接收 SQL、内部路径、调试信息或凭据。

```python
from service29 import Service

chat = Service(live=False)
r = chat.ask("2025Q1管理规模前三是谁", sid="demo", debug=True)
print(r["sql"], r["params"])
print(r["answer"], r["rows"], r["sources"])
```

### HTTP 协议

`GET /api/meta` 返回报告季、投管人、枚举和已发布版本。`POST /api/ask` 使用 JSON。首次可省略 `session_id`，跟进时传回上一轮的编号。澄清选项可直接作为下一次 `question` 或 `choice`。使用 `GET /api/source/<record>/<field>` 查看响应中列出的证据。

```powershell
$body = @{ question='招商基金2025Q1单一计划固收类当年收益率是多少？'; session_id='demo' } | ConvertTo-Json
$result = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8729/api/ask' -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body))
$result.answer
$result.rows
```

响应包含 `status / answer / filters / columns / rows / sources / comparisons / exclusions / warnings / options / chart_type / request_id / data_version`。成功为 `ok`，无有效样本为 `no_data`，需要澄清为 `need_clarification`，范围外或无记录为 `unavailable`，不支持为 `unsupported`，越权为 `denied`，重置为 `reset`，查询核对失败为 `error`。HTTP 400 表示载荷格式错误。普通调用无需提交 SQL。

### 验收与复跑

```powershell
# 重建投影、模块测试、核对原件并在内存重建、离线 HTTP 测试
python -B run29.py test
# 全部测试，包含真实模型与浏览器，会使用内部接口额度
python -B run29.py full --live
# 检查当前报告和代码、正式库哈希，重新生成验收报告
python -B run29.py report
# 仅在全部证据通过后同步原需求文档勾选
python -B run29.py report --check-off
```

模块测试与清洗包重建无需网络。`full` 不加 `--live` 时仅运行离线与本机浏览器测试，再核对已有的同版本联网证据。已有依赖在本机可直接使用。迁移时保持实习目录结构，使用目标一虚拟环境，并在本模块内补装依赖。

```powershell
$env:TEMP = $env:TMP = (New-Item -ItemType Directory -Force .tmp).FullName
$py = '..\..\..\目标一\.venv\Scripts\python.exe'
& $py -B -m pip install --no-cache-dir --no-compile --target .deps sqlglot==27.29.0
& $py -B -m pip install --no-cache-dir --no-compile --target .tmp/browser playwright==1.51.0
```

[验收报告](./reports/验收报告.md) · [独立测试](./test29.py) · [链路校验](./chain29.py) · [题集生成](./cases29.py) · [HTTP 评测](./evaluation.py) · [浏览器测试](./browser29.py) · [原需求](../../2.9-自然语言查询与Text2SQL开发需求.md)

**已知边界**　当前数据窗口为 2021Q4–2026Q3。2021Q3 仅作基期，近三年累计从 2025Q1 开始。不同报告、年份与样本规则不可任意混算。系统只支持已建模的企业年金场景，复杂自由表达可能要求补充或重述。评测以当前数据和有限题型为准。联调按正式库、清洗包和原件验证，未重新爬取网站。
