# 企业年金问数系统测试与复现

## 2.22 源码检查

从 Git 暂存区导出独立副本，在 Windows 和 Python 3.10 下验证。未接入业务数据库时，8 项规划协议、会话状态和执行回执测试通过。补齐本地发布数据与索引后，244 项回归测试全部通过，包含上述 8 项。另有 6 项数据清洗规则测试通过。浏览器实测覆盖收益表切换竖柱、自然语言要求全行业柱状图、多轮更换高亮机构以及 PPT 下载。

下列 PowerShell 命令从仓库根目录开始。不同模块使用独立依赖目录，避免合并不同版本的依赖。已有可用环境时跳过安装步骤。

~~~powershell
py -3.10 -m venv environment/.venv
$py = (Resolve-Path './environment/.venv/Scripts/python.exe').Path
& $py -m pip install -r environment/requirements.txt
Set-Location ./annuity_agent/src
& $py -m pip install --target query/.deps -r query/requirements.txt
& $py -m pip install --target presentation/.deps -r presentation/requirements.txt
& $py -B -X utf8 -m unittest planning.test_213.Contracts planning.test_213.Execution planning.test_213.State
& $py -B -X utf8 database/test_db.py TestRules.test_numbers TestRules.test_bad_numbers TestRules.test_missing TestRules.test_period TestRules.test_compare TestRules.test_rounding
~~~

## 2.22 完整回归

继续在 `annuity_agent/src` 下执行。业务库 `../storage/annuity.sqlite`、查询投影 `query/knowledge/business.sqlite`、检索索引 `retrieval/indexes/current.json` 和对应索引文件须与发布版本一致。PPT 导出使用微软雅黑。测试中的多轮问题来自 [52 组脚本生成的用例](annuity_agent/acceptance/intent/questions.json)。运行时生成的对话记录、测试报告与导出文件保留在本机。

~~~powershell
$tests = @('planning.test_planning', 'planning.test_guards', 'planning.test_213', 'planning.test_revision', 'planning.test_references', 'planning.test_focus219', 'planning.test_plot_focus', 'planning.test_context221')
$tests += Get-ChildItem ./verification -File -Filter 'test*.py' | ForEach-Object { 'verification.' + $_.BaseName }
& $py -B -X utf8 -m unittest @tests
~~~

单独验证收益图表导出可运行 `& $py -B -X utf8 -m unittest verification.test_deck222`。使用 [浏览器验收脚本](annuity_agent/src/verification/browser_deck222.py) 还需 Chrome 和 Playwright。省略端口可离线验证收益总览切图。传入联网服务的端口会调用已配置的模型，实际端口以启动窗口为准。

~~~powershell
& $py -m pip install --target crawler/.deps -r requirements.txt
& $py -B -X utf8 verification/browser_deck222.py
& $py -B -X utf8 verification/browser_deck222.py --port 8230
~~~

## 历史目录迁移验收

以下为早期版本在原有 Windows 工作区中的验收记录。2.22 的入口为 [start.cmd](annuity_agent/src/start.cmd)。

### 测试记录

| 范围 | 结果 |
| --- | --- |
| 采集、清洗、建库 | 10、7、15 项测试全部通过。175 份原件及 7,343 个发布字段通过数据验收 |
| 从清洗包重建 | 18 个数据库对象和 7 个查询视图核对一致，来源下载可用 |
| 检索增强 | 23 项模块测试通过，90 + 40 + 80 道回放题的业务结果摘要保持一致 |
| AI 解读 | 19 项模块及边界测试通过 |
| HTTP 配对回归 | 210 对响应核对通过，原问数 P95 为 54.104 毫秒，接入分析快照后为 58.254 毫秒。使用离线回放和模拟分析出口 |
| 网页端到端 | Edge 离线和真实联网模式均通过，覆盖全国、规模、业绩三类查询及原表链接。联网检查包含新对话和窄屏表单 |
| 命令行启动 | 使用 start.cmd --offline --no-browser 启动本机服务。招商和华夏 2025Q3 单一固收当年累计收益差为 −0.40 个百分点 |

目录迁移改变了查询模块源码摘要，查询版本从 be96bcc5ae06340efdaf 更新为 6937be51ec2c3b1c2565。正式库与查询投影数据库的文件摘要均未改变。原始报告目录沿用数据库登记的相对路径。迁移差异列于 [layout-migration.json](annuity_agent/src/retrieval/frozen/layout-migration.json)。

### 历史模块复跑

下列命令从仓库根目录开始。测试依赖已核验的本地报告、数据库、清洗包、索引、历史验收和回放文件。原始数据与运行缓存未随源码发布。

~~~powershell
$py = (Resolve-Path './environment/.venv/Scripts/python.exe').Path
& $py -B -X utf8 ./annuity_agent/src/run.py test
& $py -B -X utf8 ./annuity_agent/src/run.py verify
& $py -B -X utf8 ./annuity_agent/src/retrieval/verify.py
& $py -B -X utf8 ./annuity_agent/src/analysis/test_insight.py
& $py -B -X utf8 ./annuity_agent/src/analysis/test_regression.py
& $py -B -X utf8 ./annuity_agent/src/analysis/test_web.py
~~~

在有授权服务配置的环境中，给最后一条命令增加 --live 可执行联网验收，会产生模型调用。离线测试不需要传入密钥。
