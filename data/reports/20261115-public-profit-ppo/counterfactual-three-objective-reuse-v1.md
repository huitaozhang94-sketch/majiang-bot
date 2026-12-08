# 三目标 paired 续局：最小复用方案

2026-11-15，只读审计 `training/counterfactual_runner.py`、`counterfactual_policy.py` 及已冻结 E/P/C/A。未读开发/holdout、未读取训练 margin 或重做 profit agent 的统计，未运行 Env、对局或训练。以下规模只是建议，不是运行授权。

**可复用旧 v6 的抽样与成对续局思想，不能直接调用其 runner/learner。** 旧方案已经在真实到达 world 上 clone，固定后续 actor RNG，比较 teacher/alternative 至真正终局；新方案的区别应是当前规则/公开接口、净分三目标和明确的差分信用，而非宣称首次实现 counterfactual。

| 可借部分 | 必须更换的边界 |
| --- | --- |
| `reservoir_offer` 的公开决策均匀抽样；`proposal_probabilities` 的正支持/importance 思想 | `play_game` 实例化默认 `BloodBattleEnv(seed)`、train 校验 `RulesConfig()`，不是 current observed-friend dealer14 六场景；旧 hero 调度也不同 |
| `run_branch` 保留整局 prefix、clone 隐藏 world 和后续 RNG，直到全桌 terminal | 旧 `_decision` 使用旧编码/双头策略，继承强制收胡；未注入当前 BH2/.5/8、cold4/freshW，每步没有独立 assert。不能恢复旧默认规则或旧执行 profile |
| `_labels` 用 terminal 是否曾胡/曾点炮，multi-Ron 后取 bool | 缺净分；当前应同时保留 whole outcomes 和 root 后增量。E 已将动作稳定排序，不能再用旧 `env.legal_actions()[j]` 还原编码索引 |

## 一次有限 label-only 实验：优先复用 callback

1. **保持主局 C/A 不变，用现成捕获点。** `C._collect_game(job, fixed08, training=False, _audit=private_audit, journal_sink=on_row)` 已在 sink 前把真实 env 存入 `private_audit['env']`，并在 sink 返回后才执行本步。新外层 closure 只按 `row['public']`/合法菜单选择根，获选时保存 `deepcopy(private_audit['env'])`、root 公开 row、ledger/event 截点；env 不传 E/P，不注入伪 Env，不改 C 主循环。主局仍保存完整轨迹并照常交 A 审计。若重调 C 形成新 main，即使沿用已曝光 TRAIN32 source 也不是原日志精确 replay，不可冒称复现原 prefix；若要求原 prefix，则只按原执行动作重放并核各 SHA/账本，不重跑 native 选前缀。
2. **先复用已曝光 TRAIN32，不称 fresh。** 根由公开菜单事先选择：每 source×scenario 最多两个——首次合法 Hu/Zimo，以及非 win-offer 多动作回合的均匀 reservoir 一个。某层无根就保留 0，不按结果补选；这是固定两层的诊断目标，不能套一个 `M/k` 冒称全部回合无偏覆盖。callback 只能暂存 snapshot，先完成原主局/A 验账，再在独立阶段执行分支，避免 branch 运行插入原 native 调用之间造成主局墙钟污染。
3. **每根仅一对强制动作。** 保存 root 的 canonical 完整动作、native 最终 baseline `b`、E867/86/白名单 analysis/公开 memory。非 baseline 候选 `j` 由预登记 proposal 抽样：半数质量按 frozen08 的非 baseline 条件分布，半数按非 baseline type 组均分再组内均分。保存精确 `q(j)>0`，不看暗手、未来或 branch 收益挑动作。Hu/Guo 均可；自摸拒绝必须是已有合法 discard/gang，不能伪造 Guo、篡改 has_drawn 或仅删菜单后重新调用 native。
4. **两个分支共用同一个起点，后续四家全 native。** 完整 env/rules/ledger/events/passed memory/已胡者/暗手/墙顺序/环境 RNG 深拷贝，首动作分别按 canonical 语义强制 `b`、`j`；不再调用 root native/NN 去重选。后续通过 C 的 public-decision 路径、`model=None`、H/cold4/freshW 保持四家原 native（包括收合法胡），每步 physical108/零和、合法动作与真正终局留证。这是 **Q^native**，不是 Qπ08。两个 clone 的初始环境 RNG/墙完全一致，不重排；proposal RNG 独立。后续不采 NN 动作，因此没有可混用的 PPO actor RNG。原 root 不变，隐藏 snapshot 只留在 label driver，绝不传 E/P。
5. **三目标标签是完整续局差。** 分支各保存 `Q=[(terminalScore−rootScore)/32, futureFirstHu, futureFirstFire]`，再保存 `Δ=Q_j−Q_b`；同时保留两边真实 whole-game 净分/Hu/ever-fire。根前已点炮时，未来首次 fire 标签为 0，两边 whole-ever-fire 都为 1，差仍为 0；不能把既往事件再奖惩一次。英雄收胡后继续算全桌尾账。accept 的立即收入不是 terminal net，赢家也不再支付后续 Zimo，仍可能收到非 Zimo 尾款。

**建议预算：** 先 1 个已曝光 source×6 场景：6 main、最多 12 根/24 个 suffix branches，只核语义/差分是否有信息、类型覆盖、吞吐和噪声。通过后再用 4 个预先选定、relative/dealer 尽量均衡的既有 TRAIN 来源：总计 24 main、最多 48 根/96 suffix branches，不重跑已经完成的首 source。六场景/同根分支高度相关，独立来源仍只有 1 或 4；不当作完整新游戏强度结果。禁止读取原开发意向 6251000..6251007、F03/F04 或旧 final。真实秒数应由 smoke 测得，不从旧 runner profile 推算。

## 差分怎样接学习，不能怎样接

强制 `j` 的 proposal 不是 π 的普通 action 采样，后续又是 native。上述来源先只产生 **Q^native 条件差分标签/机制诊断**，不能伪装成新的 on-policy PPO batch，也不能把两条强制分支直接交 `P.update`。C 的主入口会 reset，故仅用来收 main；branch 必须从捕获的完整 env clone 开始。A 全局审计约定正常 NN/native 行为与首次 hero 决策起账，不能原样审计一个带 prefix 旧账的 forced suffix。新增 pair schema/checker 必须显式允许唯一 root override、绑定原 public/actions/root world/prefix，所有后续都是 native；可复用 A 的独立财务数学思路，不能把 forced row 标成正常 greedy/PPO 选择。

若标签有信息，后续另预提交小型差分监督/改进实验，固定 `Δ_net+λHu*ΔHu−λFire*ΔFire` 与 source 权重，先检验受控正差能否跨先验 argmax。旧 v6 的 `π_old(j)/q(j)` 与 root inclusion 权重可供单步 surrogate 数学参考，但不能直接声称这是当前 Qπ/GAE：Q^native 仅评估本步改动后回 native，多个连续改动会改变后续策略。分层 root 要各算目标权重，不盲加现有 actor loss重复计权；若改成后续 π，则应另冻合同、重新采标签。P/C/E/A 不静默改义。

同 RNG 只提供耦合，不保证分歧后的摸牌次数或 native 墙钟策略路径相同；它也不增加独立来源数。预先对首两对做反序重复、保留所有 action/终局差异与耗时，不因噪声丢标签。相比重新均匀采对手暗手，此法保留已到达对手进度及赢家占牌，但仍是模拟策略条件、单实际 world 标签，不能叫公共 EV 或人类校准概率，更不能代替 80/30/+250 的完整新来源验收。
