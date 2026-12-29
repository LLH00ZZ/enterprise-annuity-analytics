# 05 检索增强

[验收报告](reports/验收报告.md) · [原需求](../../2.10-检索增强与Text2SQL泛化能力优化开发需求.md) · [切换配置](settings.json)

## 启动

请双击上一级目录的 **[启动问数.cmd](../启动问数.cmd)**。浏览器会自动打开，使用期间请保留服务窗口。按 Ctrl+C 停止。离线启动、端口和切换模式见[统一启动说明](../README.md)。

默认复用目标一的内部配置，仅在需要时向内部检索接口发送规范化短句。DeepSeek 按 2.9 路径接收用户问题和必要的业务上下文。请勿输入个人信息或凭据。

命令行单题可以在实习目录打开 PowerShell 后执行。后续复核命令也使用这里的工作目录和解释器。

```powershell
Set-Location -LiteralPath '.\目标二\03-处理脚本\05-检索增强'
$py = '..\..\..\目标一\.venv\Scripts\python.exe'
& $py -B -X utf8 adapter29.py --live --ask "招商25年头一季比去年年底多管了多少钱"
```

在网页中可以依次输入“招商25年头一季比去年年底多管了多少钱”“那华夏呢”“按百分比呢”。第一问为环比金额，第二问只换机构，第三问保留季度、机构和基期，改看环比增长率。不同 CLI 进程不共用会话。

## 开关与数据流

- 只需修改 `settings.json` 的 `mode` 并重启 05 服务。`enhanced` 启用增强链路，`shadow` 在后台对照但原样回复旧版，`legacy` 直接运行原解析与生成逻辑。原 04 命令和网页仍然独立可用。
- `rerank_families` 是按需精排允许的指标 ID 数组，首版留空。`sql_rerank` 默认 false。兼容 SQL 模板每族最多一个，没有竞争时即使开启也跳过。
- `bridge.py` 校验发布库和业务知识版本。`normalize.py` 处理上下文、时间和单位。`retrieve.py` 计算 BM25 和向量候选，RRF 合并。`resolve.py` 保留硬约束，缺项追问。`adapter29.py` 使用隔离的 2.9 服务实例、只读执行、独立复算和字段证据。兼容模板只提供 SQL 形状和占位符。多指标以期间、机构、记录号对齐。
- `indexes/` 只保存已发布业务语料和固定评测的响应缓存。普通用户查询不保存向量。`reports/requests.jsonl` 只留审计摘要。`reports/` 内的问句和逐题结果属于固定评测。`results/` 是早期接口摸底留档。
- 数据库或 04 知识发生变化时，当前封存版本会拒绝使用未核验的新数据。仅索引失效而上游仍一致时自动退到旧版。新发布应另立版本，重新冻结和验收。不要删除快照绕过校验。

## 复核和重跑

以下操作不调用内部 API，保留首次结果。`verify.py` 重跑模块、90 题、开发集、封存集和上游摘要，把新的回归文件写到 `reports/check-*.json`。

```powershell
& $py -B -X utf8 verify.py
& $py -B -X utf8 browser.py
& $py -B -X utf8 adapter29.py --ask "2025Q2全国企业数和职工数"
```

其他可复用命令如下。评测入口 `--name` 能保留旧批次。未另命名的评测、浏览器截图、对照实验和报告会刷新同名结果，复跑正式批次前先留存证据。

| 命令参数，前面加 `& $py -B -X utf8` | 用途 |
| --- | --- |
| `freeze.py`、`benchmark.py`、`release.py` | 首次冻结上游与旧 90 题、生成 120 条独立标签、固定待验收版本。已有快照时只核对 |
| `index.py` | 从 04 只读构建和校验语料，增量缺失向量会调用内部接口。原子切换当前版本 |
| `experiment.py dev recall`，然后 `experiment.py dev rank` | 先做候选召回，再比较 4、6、10 条精排。缓存未命中时联网。更换为 sealed 可重放封存题 |
| `evaluate.py dev,sealed legacy,rules,bm25,dense,rrf,rank,constrained,enhanced,shadow` | 用相同只读后端和本地 HTTP 服务对比八种识别方案及旁路 |
| `evaluate.py sealed enhanced --live --name another-sealed` | 通过真实本机 HTTP、内部检索与 DeepSeek 联网重测，另存一份 |
| `evaluate.py 90 enhanced --live --name another-90` | 联网复测原有 90 题 |
| `selective.py`，`controls.py` | 固定缓存的按需精排、执行前覆盖和同视图模板实验。加 `--live` 会使用内部额度，后者还测冷、暖延迟 |
| `review.py`、`browser.py --live` | 内部模型盲审、真实 Edge 网页联网测试 |
| `report.py` | 严格核查现有留档，生成报告和错误表 |
| `publish.py` | 通过验收后写入 05 配置和原清单。无需日常执行 |

`frozen/` 内为固定标签、来源摘要及旧系统结果。`dev.json` 用于选方案，`sealed.json` 用于验收。模型盲审没有人工双签效力。后续迭代应另建新的未见样本，避免反复调参造成测试污染。
