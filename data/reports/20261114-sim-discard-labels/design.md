# 实际模拟轨迹弃牌成对标签设计

仅新增本目录诊断脚本与版本化输出。先4局训练源 smoke，不读历史 F03/F04，也不生成新验证样本；64局正式采集需 root 确认资源后启动。

1. **实际轨迹来源。** 显式 peng-v2 实验规则，四座当前公开 baseline 从发牌、换牌、定缺打到终局。拟固定 train 游戏种子 `76100..76163`，smoke 为前4个；source game 是分组单位，所有同局根只能是 train，未来验证必须独立游戏种子。smoke 算训练暴露，不重新称未见。启动前将完整64局计划、源/脚本/规则/缓存哈希写入预案，当前仅执行前4局。

2. **公开固定选根。** 按每座在实际轨迹中的 discard 阶段回合计数，固定第3和第7次，最多每座2根、每局8根。若该预定回合有合法胡牌或 baseline 选择杠，则记录公开原因并跳过，不按结局补选。允许强制清缺和候选重合，按真实覆盖报告，不为了得到非零优势或“好标签”筛选。根选择只看本座公开观察、阶段、计数、合法菜单和公开 baseline 动作。

3. **先生成、后分叉。** 完整来源轨迹单独生成，遇根立即固定公开 case 和实际隐藏 world 的内存快照；所有根ID/公开哈希在标签采集前固定。然后才对每根计算公开排序的 top2 合法弃牌（向听、进张、等待价值、牌码），与来源 baseline 弃牌取并集。每个候选从同一实际模拟快照深拷贝，保留同一未来墙顺序、过胡记忆、杠上下文、既有账本和随机状态；不重采样，不重新洗墙。

4. **固定续局与标签。** 首动作后各座仍调用当前公开 baseline，策略只能收到该座合法 `observe()`。每步做108张守恒、零和和账本检查，必须打到终局。标签是此刻后的净分增量、胡事件、点炮事件及候选减 baseline 的三项差值；事件只扫描 root 之后，既有账本保留以正确处理未来退税。一个 root 只有一个实际 world 标签，不伪装成条件期望或独立多世界证据。同局根相关，后续训练/置信区间必须按 source game 分组。

5. **文件契约和性能。** 新 schema `actual-sim-paired-discard-labels-v1`：`public_root`、`actions`、`baseline_action`、`target`、`world_targets`、`source_game/selection/label_scope`、各指纹。完整暗手和未来墙不落入 public_root/features；只在 label metadata 保存审计用 world 哈希。`actual_worlds_per_root=1`，不是 MC16。`execution_profile` 显式启用 fast_shanten 和 single-thread-only fast_waits（每已知engine 50k hu/10k waits、env直绑），绑定两个helper SHA及kernel源，不能与旧label contract混同。每分支新 fast_waits context 冷启动，其他向听和 V._fan 缓存仍可暖；续局顺序固定并记录，不声称严格可复现。前2个多动作根逆序重复所有分支，比较轨迹和终局，单列 repetitions，不增加样本量。

初版设计时发现模拟公开适配对暗杠门清估值有差异；root已修正 runner/S 的暗杠来源并冻结新源。自家或任一对手已经有公开杠的预定根仍暂记 OOD skip，不补选，本版本只采无公开杠根。另外，本家公开结构已经成胡且花色合法、但没有胡菜单的碰后根，也按 `complete_structure_outside_advantage_support` 公开跳过不补选，以对齐当前模型支持边界；只检查本家公开手牌/副露/定缺，不调用环境暗手判定。旧结果不追认为新 source 的数据。

smoke 单进程，逐局输出进度和退出状态；报告实际根数、各座/第3或第7回合/清缺状态/合法候选数覆盖、重复候选数、终局分支与决策数、异常/截断、wall/CPU与标签规模，再估算64局耗时和推荐workers。预期上限32根、96分支；因预定回合未到达、合法胡/杠或候选重合，实际数可更少。
