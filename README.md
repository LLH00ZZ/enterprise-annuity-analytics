# 企业年金行业数据分析

用自然语言查看企业年金行业概况、投管人管理规模和投资业绩。查询结果包含明细、图表和原始报告依据。模型根据程序复核的指标选择分析重点，应用在展示前校验每一条判断。

## 项目结构

| 路径 | 功能 |
| --- | --- |
| [environment/checks](environment/checks/) | Python 环境验证和模型客户端配置 |
| [annuity/sources](annuity/sources/) | 公开报告的采集清单与核验输入 |
| [annuity/src/crawler](annuity/src/crawler/) | 采集、归档及文件完整性校验 |
| [annuity/src/cleaning](annuity/src/cleaning/) | 解析 HTML、PDF 和 DOCX，规范业务口径 |
| [annuity/src/database](annuity/src/database/) | 构建 SQLite、发布数据和复核指标 |
| [annuity/storage](annuity/storage/) | 数据库建表 SQL 与只读查询示例 |
| [annuity/src/query](annuity/src/query/) | Text2SQL、查询约束、Flask 服务和网页 |
| [annuity/src/retrieval](annuity/src/retrieval/) | BM25、向量检索、业务约束与桌面启动 |
| [annuity/src/analysis](annuity/src/analysis/) | AI 解读、证据核验和自动化测试 |

## 使用说明

本仓库提供源码、采集清单和测试定义。原始报告、业务数据库、OCR 产物、查询投影缓存、检索索引、运行日志、虚拟环境和服务凭据不随仓库分发。**新克隆的源码需要先准备数据与依赖，不能直接双击运行完整系统。**

- **环境**　使用 Windows、Python 3.10 和 SQLite 3.37 或更高版本。在项目根目录创建 `environment/.venv`，按各阶段 requirements 文件分别配置依赖。不同模块的版本约束有差异，参见[处理脚本说明](annuity/src/README.md)。
- **数据**　[run.py](annuity/src/run.py) 负责采集、清洗、建库及验收。来源登记、扫描件和业务映射需完成复核。使用已发布数据时，必须配套准备相同版本的数据库、查询投影与索引。重新采集产生的新版本需重新验收并登记，不能直接替换冻结清单。
- **联网分析**　需要有权限访问兼容的模型服务。现有适配器限制了服务地址。仅在本地 `environment/.env` 中配置 `ANNUITY_BASE_URL`、`ANNUITY_MODEL`、`ANNUITY_USER` 和 `ANNUITY_API_KEY`。请勿提交凭据或内部资料。

已配置完整工作区后，在仓库根目录使用 PowerShell 启动。默认只监听本机地址。`--offline` 禁止联网，`--no-insight` 只关闭附加分析。

~~~powershell
& '.\annuity\src\start.cmd'
~~~

## 查询示例

- 最近五年全国积累基金走势
- 2026Q3 招商基金管理规模环比增量
- 2025Q3 招商基金和华夏基金单一固收当年收益率对比

[数据表结构](annuity/storage/schema.sql) · [分析模块验收说明](annuity/src/analysis/acceptance.md) · [迁移测试记录](TESTING.md)

部分历史文档链接指向完整工作区的本地测试产物。分析结果仅用于解释已披露的统计数据。
