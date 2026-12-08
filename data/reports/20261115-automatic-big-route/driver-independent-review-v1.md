# 连续追大牌 driver 独立只读复核

受审 `route_pilot.py` SHA `e38842fb7282e6f8210fd93ecefea252cadc322fdd5cdeba532c89121a31a4df`。未见当前对照完整性阻塞；未修改 driver／policy／checker，未运行、重启任何游戏，未读取 rest 未完成结果。

- **公共数据流**：`make_decision`（81–102行）仅把严格公共请求、真实 native 回包及原生动作的副本交给 `Policy.choose`，其 `route_api` 只有 D／R／L 公共模块。捕获 parent、source、scenario、Env 实例和他家暗手的外层 `run_job` 不作为 policy 参数；`hero` 只决定哪一座使用候选。按受审源码未发现隐牌／未来标签流入选择。
- **真实 baseline 与调用次数**：内部 wrapper 实际调用 `R.live_baseline_action(..., with_response=True)`，保存真实 response，断言恰好一次；C 原生动作仍保留为 `baseline_shadow`。没有用简化 response 或人工动作冒充原生回包。根首动作由冻结 M 强制原 native 定缺，0 次 native；后续每步 C 单次调用。
- **cache 与控制**：冻结 C 在每次 native 前清四个 LRU、核全零 stamp，并使用 freshW50000/10000、`patch_environment=True`；两臂都在 H 离线 scope。额外路线计算的 W scope 为 `patch_environment=False`，下次 native 再 cold4。BH2/.5/8、RL关闭由 C 的公共控制合同检查。此机制隔离额外路线的 cache 暖化，不保证所有 wall-clock deadline 完全相同。
- **同根与完整尾账**：原证书及每 job 的13份旧文件先核 SHA，再解码本地快照；parent 和每个 deepcopy clone 均核原 semantic fingerprint（包含规则／RNG／物理字段），每臂结束再核 parent 未变。M 保留真实首动作前 ei/li 与完整原前缀，逐步检查合法／108守恒，直到全桌真终局，含本家先胡后的后续付款与退款；不是本家胡后截断。
- **保护与留证**：候选仅本家后续回合启用；动作须在原合法菜单内，所有当前 Hu／Zimo 保留，新动作只准 discard／guo。每个 job 目录排他创建，原输出存在即拒绝，无重试／补源代码。异常保留 failure 与 partial，完整 checker 拒绝残缺文件；control 与原 main 语义复放噪声、candidate 前缀噪声由独立 checker 留在全样本并阻止归因。

执行细节边界：`run_stage` 使用 `ProcessPoolExecutor.map`，会预提交待执行任务；**不能声称某 worker 失败后立即停止所有已排队任务**。它没有重试机制，任一失败仍使该批缺少合格 full 证书；此点不要求改变正在执行的冻结实验。

已只读核对 PRE `c3d9eb222b474ad3ffa826e96c7b756df42a19202e606694cf7c581c17fdfffb`、首 source 两规则4次执行 smoke证 `b68b457ed304182b509e52ee5508eed4f9aece306efee67f2114a43b5e1afc71` 与其中全部13份文件 SHA：140步，control／candidate 前缀噪声均0，`attribution_eligible=True`。这只验证首 source 和数据执行合同；完整结论等待冻结 checker 验账，仍仅曝光 TRAIN64 组件否证，不是独立强度或净分>200认证。
