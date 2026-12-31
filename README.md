# 企业年金行业数据分析 · 2.22

用自然语言查看企业年金行业概况、投管人管理规模和投资业绩。查询结果包含明细、图表和原始报告依据。模型根据程序复核的指标选择分析重点，应用在展示前校验每一条判断。

当前版本支持多轮追问、全行业对比、重点机构高亮、收益率分口径分析和 PPT 导出。用户可以在网页切换图型，选择报告轮次和顺序。收益总览导出时会保留用户指定或查看过的柱状图，并附可编辑的收益明细表。

## 项目结构

| 路径 | 功能 |
| --- | --- |
| [environment/checks](environment/checks/) | Python 环境验证和模型客户端配置 |
| [annuity_agent/sources](annuity_agent/sources/) | 公开报告的采集清单与核验输入 |
| [crawler](annuity_agent/src/crawler/) / [cleaning](annuity_agent/src/cleaning/) | 采集、归档、解析 HTML、PDF 和 DOCX，规范业务口径 |
| [database](annuity_agent/src/database/) / [storage](annuity_agent/storage/) | SQLite 建库、数据发布、建表 SQL 与查询示例 |
| [planning](annuity_agent/src/planning/) / [web214](annuity_agent/src/planning/web214/) | 任务规划、多轮记忆、会话管理和当前问数网页 |
| [query](annuity_agent/src/query/) / [retrieval](annuity_agent/src/retrieval/) | Text2SQL、查询约束、BM25 与向量混合检索、桌面启动 |
| [metrics](annuity_agent/src/metrics/) / [analysis](annuity_agent/src/analysis/) | 指标计算、AI 解读和证据核验 |
| [charts](annuity_agent/src/charts/) / [materials](annuity_agent/src/materials/) / [presentation](annuity_agent/src/presentation/) | 网页绘图、报告选材和 PPT 导出 |
| [verification](annuity_agent/src/verification/) | 模块测试、浏览器验收与评测脚本 |

## 使用说明

本仓库提供源码、采集清单和测试定义。原始报告、业务数据库、OCR 产物、查询投影缓存、检索索引、运行日志、虚拟环境和服务凭据不随仓库分发。**新克隆的源码需要先准备数据与依赖，不能直接双击运行完整系统。**

- **环境**　使用 Windows、Python 3.10 和 SQLite 3.37 或更高版本。在项目根目录创建 `environment/.venv`，按各阶段 requirements 文件分别配置依赖。查询与 PPT 模块的安装命令见[测试说明](TESTING.md)。完整流程见[操作手册](annuity_agent/src/README.md)。
- **数据**　[run.py](annuity_agent/src/run.py) 负责采集、清洗、建库及验收。来源登记、扫描件和业务映射需完成复核。使用已发布数据时，必须配套准备相同版本的 `annuity_agent/storage/annuity.sqlite`、`annuity_agent/src/query/knowledge/business.sqlite` 和 `annuity_agent/src/retrieval/indexes/`。重新采集产生的新版本需重新验收并登记，不能直接替换冻结清单。
- **联网分析**　需要有权限访问兼容的模型服务。现有适配器限制了服务地址。仅在本地 `environment/.env` 中配置 `ANNUITY_BASE_URL`、`ANNUITY_MODEL`、`ANNUITY_USER` 和 `ANNUITY_API_KEY`。请勿提交凭据或内部资料。

已配置完整工作区后，在仓库根目录使用 PowerShell 启动。默认只监听本机地址。`--offline` 禁止联网，`--no-insight` 只关闭附加分析。

~~~powershell
& '.\annuity_agent\src\start.cmd'
~~~

## 查询示例

- 最近五年全国积累基金走势
- 2026Q3 招商基金管理规模环比增量
- 2025Q3 招商基金和华夏基金单一固收当年收益率对比
- 2026Q3，各投管人的单一计划当年累计收益率怎么样？全行业都画成柱状图，重点标出易方达基金。

[数据表结构](annuity_agent/storage/schema.sql) · [分析模块验收说明](annuity_agent/src/analysis/acceptance.md) · [测试与复现](TESTING.md)

部分历史文档链接指向完整工作区的本地测试产物。分析结果仅用于解释已披露的统计数据。
