# 全量亲友房离线审计

计划：`docs/superpowers/plans/2026-11-14-profit-training.md` Task 1。
规格：`docs/superpowers/specs/2026-11-14-profit-training-design.md`。

此目录为独立、可复现的审计产物。只读原生日志和请求日志，不导入服务或客户端，不连接网络，不执行游戏动作。未修改生产、训练、模型或UI。

## 冻结与复现

在项目根目录使用 Python 3.12：

```powershell
C:\Users\EDY\AppData\Local\Programs\Python\Python312\python.exe -X utf8 diagnostics\20261114-all-friend\audit.py
C:\Users\EDY\AppData\Local\Programs\Python\Python312\python.exe -X utf8 diagnostics\20261114-all-friend\audit.py --verify
C:\Users\EDY\AppData\Local\Programs\Python\Python312\python.exe -X utf8 diagnostics\20261114-all-friend\test_audit.py
```

首次运行冻结23份来源，以后运行只使用这些快照。`source_manifest.json`记录原路径、快照位置、字节数、SHA256及复制时源文件是否追加。`output_manifest.json`记录10项输出及两个脚本哈希。再次运行不会追加新实战，保持此批证据固定。

## 审计裁定

- Ruling：以原生GameStart/重启后的统计恢复标记分局，按时间和事件内容跨源去重。不能以文件名或重复的绝对局号8作为唯一牌局身份。源主日志覆盖现存round滚动文件已经删掉的历史。
- Ruling：11月14日00:18重启后两局记录为疑似亲友，主结论不混入。客户端默认以GameEnd消息35推断公共场，与负的零和累计分及四家余额连续性矛盾；不能直接采纳默认推断，也不把连贯性推测改写成已确认房型。
- Ruling：最终结算与逐笔独立比较。缺最终结算不补成0分；累计余额不重复计作净分。四局其他座位的局末残差保留，原因未知；不能因为本家对平声称整桌无差异。
- Ruling：原生杠向量的4个i64位置21仅在所有已打印数值逐项相等时采用。190段日志交叉检查一致，用来恢复打印器省略的0分；任何不一致都会单独标记并保留打印值。
- Ruling：请求状态不含对手暗手与牌墙。训练输入/历史建议及结果分文件，去除同局同状态重复轮询。建议不冒充真实执行；关键case结果标签不拼入策略输入。最终全局验证必须按整局或整场隔离。
- Ruling：+250作为独立目标记录。实战原始净分−108；只累计正分局为+141，均未达+250。没有对手暗手和未来牌墙，不能声称离线严格反事实重放收入。
- Ruling：按自然日另报，11月13日晚明确亲友+9，11月14日凌晨明确亲友−117；疑似两局另−10。各亲友场次打印增量均为每倍1原始分；现金兑换尺度未知。

## 验证范围

先观察去重/分房/账本/防泄漏测试因缺实现而失败，再实现。补充零杠分、训练轮询去重、跨零点重启恢复、过手杠注记测试；当前9项通过。另检查全部66个GameEnd原始向量与打印的四家净分和余额相符、29个完整明确亲友的本家残差全0且无缺失本家增量、训练输入白名单与case唯一性。全项目集成回归由主任务统一执行。

主报告见`全量亲友房审计报告.md`；JSON/CSV包含全部116局/恢复片段，未截断至最近8局。
