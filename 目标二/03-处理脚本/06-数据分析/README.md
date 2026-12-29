# 06 数据分析 · 目标三

**3.2 已接入问数系统。** 双击 [启动问数.cmd](../启动问数.cmd)，在网页查询或筛选，查看结果下方的 AI 解读与证据。示例、离线及关闭方法见[统一说明](../README.md)。[工程验收和复跑](./3.2-问数系统AI解读接入与验收报告.md) · [独立运行配置](./insight32/config.json) · [开发需求](./3.2-大模型数据分析接入问数系统开发需求.md)

3.1 的 [三类分析与模型实测.html](./三类分析与模型实测.html) 只展示固定试验数据。以下命令用于重建 3.1 报告，日常使用和 3.2 验收均无需执行。

- [实测报告](./3.1-分析模型摸底与选型.md) · [06 候选模型配置](./analysis_model.json) · [实习日报](./实习日报-2026-12-28.md)
- [字段、标准答案、来源记录号](./results/run1/tasks.json) · [已复算的解读题](./results/run1/evidence.json) · [独立复核](./results/crosscheck.json)
- [逐题评分](./results/run1/grades.json) · [扣分明细](./results/run1/exceptions.json) · [补测结果](./results/run1/supplement/deepseek-v4-flash/checks.json)

## 重建报告和试验页

以下命令从当前库及已保存的精简响应重算，不请求内部接口。沿用目标一虚拟环境，浏览器冒烟测试复用 04 现有 Playwright 与本机 Edge。

```powershell
Set-Location -LiteralPath 'C:\Users\ASUS\Desktop\工作\实习\目标二\03-处理脚本\06-数据分析'
$py = '..\..\..\目标一\.venv\Scripts\python.exe'
& $py -B -X utf8 grade.py run1
& $py -B -X utf8 report.py --tag run1
& $py -B -X utf8 test_visual.py
```

`report.py` 校验数据库、题集和请求摘要，刷新本批分数、候选配置、报告、HTML 和当日日报。`test_visual.py` 检查 1360 和 390 像素窗口的四个页签、明细、指标切换、筛选和证据展开。需要重新检查原始字段时可单独执行 `crosscheck.py`。

## 新批次联网测试

仅下列带 `--live` 的步骤会使用内部模型额度。复用目标一配置，TLS 正常校验，禁用跨站重定向。接口只接收公开机构、统计值、状态及问题，留档仅存模型名、取数版本、任务、结构化回答、耗时和用量等。请使用新批次名保留历史结果。相同批次会跳过已经留档的请求，包括超时与拒绝。

```powershell
& $py -B -X utf8 probe.py --tag run2 --live
& $py -B -X utf8 insights.py --tag run2 --live
& $py -B -X utf8 grade.py run2
$winner = (Get-Content -Raw -Encoding UTF8 .\results\run2\grades.json | ConvertFrom-Json)[0].model
& $py -B -X utf8 recheck.py --tag run2 --model $winner --live
& $py -B -X utf8 report.py --tag run2
```

| 阶段 | 责任 |
| --- | --- |
| `cases.py`、`crosscheck.py` | 前者通过 2.7 取数和计算，后者独立只读 SQL 和 Decimal 复算关键指标 |
| `probe.py` | 联合初筛与两组跨期明细分析，任务 A、B1–B3、C1–C3 |
| `insights.py` | 给定结构化证据，验证模型能否正确解释、引用和拒绝不当归因，任务 D1–D3 |
| `grade.py` | 比较结构化字段、方向和文字要点，按场景和响应状态汇总。对比较接近的模型还需人工业务复核 |
| `recheck.py` | 给首选模型换证据顺序并澄清字段，补测成绩独立记录 |
| `report.py`、`visual.py`、`template.html` | 生成选型结论、日报和静态试验页。只有首选模型三道解读均通过、补测字段均正确才输出候选配置 |

3.1 候选配置独立于 3.2 的运行配置。2.10 的检索路由和问数模型保持不变。
