# 原生日志增量结算核验

仅在此diagnostics目录写检查点、最新摘要及新的已结算单局片段。原生日志只读；不调用游戏、服务、策略、模型或训练接口。冻结解析器`20261114-all-friend/audit.py`仅作为独立模块实例调用`build_hands()`和`finalize_hands()`，不调用其旧时间窗、全日志复制或训练导出流程。

已执行一次`--once`，未启动后台。当前cohort的起点版本为`f375cdbb133d7e9a`，开始时间必须严格晚于`2026-11-14 09:23:50`；秒级边界及跨发布局均排除。起点版本不表示逐局执行版本已认证，更不表示AI建议被采用或造成结果。最新观察至`10:46:58`仍无新局，净分及胡/点炮率均为null。

```powershell
& 'C:\Users\EDY\AppData\Local\Programs\Python\Python312\python.exe' -B 'D:\EDY_桌面\MAJIANG\破解\diagnostics\20261114-live-review\live_log_watcher.py' --once
```

root审查并决定启动后，才使用`--watch --interval 10`。进程不会在导入时或`--once`之后自动转后台。更换发布版本、起始时间或输入日志时使用新的`--output`子目录，避免混合cohort。

- 首次最多读尾部1MiB，之后只读offset后的新增字节；半行/半个UTF8字符保留到下次。源文件ID、前缀anchor用于发现rotation、截断或重写。
- GameStats.win和AI建议均不能触发完整局。必须有真实`[局终-dec]`及一致的四座“本局盈亏”；等待结算相关行安静10秒，或下一GameStart闭合上一局，再冻结该局片段。若仅运行一次并刚遇到结算，可能需要下一次`--once`才能闭合。
- 每局片段附来源路径、文件身份、原字节起止、片段SHA、原始GameEnd SHA及冻结parser SHA。事件语义ID跨rotation去重；checkpoint中断后可复用已写出的相同快照，不重复计局。
- 仅开始时间合格、明确亲友房、已知且无冲突本家座位、raw结算一致且零和的局进入确认净分。未知房、其他房、跨发布、缺开始或冲突局单列；不继承上一局房型。
- 胡/点炮率还要求所有确认局的可见事件账本均核对。任一局缺事件或矛盾则暂不展示总体事件率，保留真实raw净分及覆盖数，不把缺失值补零。
- 输出`current-f375/state.json`、`latest.json`和`latest.md`。没有新结算时不冻结/复制日志，state约851B。进程短暂持有`.scan.lock`防止并发写；硬终止遗留lock时须先确认没有同目录watcher后再处理，不能并发启动第二个writer。
- `--watch`仅捕获专门的`TransientSourceChange`：真实源文件暂时缺失、读取中轮转或截断，默认10秒后重试。错误及恢复状态写独立`monitor-status.json`，不会用错误覆盖已验证的latest结算。`--once`仍抛出这些错误；冻结auditor、cohort配置、输出文件等硬错误始终抛出，不进入重试。

15项纯fixture测试通过，覆盖原始结算、非执行建议、partial、未知房/座位冲突、跨发布、账本缺口、半行、rotation/重写、checkpoint恢复、大日志增量及限定重试/硬错误边界。初版真实一次检查读取1,048,552B尾段，保存0个快照；52源与native UI指纹保持不变。初版证据保留于`verification-v1.json`，连续性补丁证据见`verification-v2.json`。

摘要只描述本家原生实际结算，不能证明AI建议被执行或由某次版本造成；没有实战规则认证、净EV推断、29局利润外推或模型更新。
