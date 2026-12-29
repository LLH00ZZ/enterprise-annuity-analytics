# 项目目录迁移验收

代码按功能分为 environment 和 annuity，统一启动文件为 [start.cmd](annuity/src/start.cmd)。本次在原有 Windows 工作区迁移后，先使用同一版业务数据库验收，再发布到 GitHub。

## 测试记录

| 范围 | 结果 |
| --- | --- |
| 采集、清洗、建库 | 10、7、15 项测试全部通过。175 份原件及 7,343 个发布字段通过数据验收 |
| 从清洗包重建 | 18 个数据库对象和 7 个查询视图核对一致，来源下载可用 |
| 检索增强 | 23 项模块测试通过，90 + 40 + 80 道回放题的业务结果摘要保持一致 |
| AI 解读 | 19 项模块及边界测试通过 |
| HTTP 配对回归 | 210 对响应核对通过，原问数 P95 为 54.104 毫秒，接入分析快照后为 58.254 毫秒。使用离线回放和模拟分析出口 |
| 网页端到端 | Edge 离线和真实联网模式均通过，覆盖全国、规模、业绩三类查询及原表链接。联网检查包含新对话和窄屏表单 |
| 命令行启动 | 使用 start.cmd --offline --no-browser 启动本机服务。招商和华夏 2025Q3 单一固收当年累计收益差为 −0.40 个百分点 |

目录迁移改变了查询模块源码摘要，查询版本从 be96bcc5ae06340efdaf 更新为 6937be51ec2c3b1c2565。正式库与查询投影数据库的文件摘要均未改变。原始报告目录沿用数据库登记的相对路径。迁移差异列于 [layout-migration.json](annuity/src/retrieval/frozen/layout-migration.json)。

## 完整工作区复跑

下列命令从仓库根目录开始。测试依赖已核验的本地报告、数据库、清洗包、索引、历史验收和回放文件。原始数据与运行缓存未随源码发布。

~~~powershell
$py = (Resolve-Path './environment/.venv/Scripts/python.exe').Path
& $py -B -X utf8 ./annuity/src/run.py test
& $py -B -X utf8 ./annuity/src/run.py verify
& $py -B -X utf8 ./annuity/src/retrieval/verify.py
& $py -B -X utf8 ./annuity/src/analysis/test32.py
& $py -B -X utf8 ./annuity/src/analysis/test32_regression.py
& $py -B -X utf8 ./annuity/src/analysis/test32_web.py
~~~

在有授权服务配置的环境中，给最后一条命令增加 --live 可执行联网验收，会产生模型调用。离线测试不需要传入密钥。
