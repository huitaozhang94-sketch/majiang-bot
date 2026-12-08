# 血战到底公开状态、胡后库存与碰杠覆盖审计 v1

2026-11-15。只读源码及已完成开发批次的公开行动日志；没有实例化环境、读取私有 pickle/暗手/抽样世界、读取 heldout 特征或结果标签，也没有调用模型、策略、拟合或运行新对局。52 个冻结源码文件逐一 SHA 核对一致，源树 `2befb4ea042ccd42ba6f3a181dd9ba8483505403273ed52a25165db676bf5d4b`。

当前新进攻工具的覆盖限制确实很大，不能代表用户要求的完整血战打法。可先扩大**已确认公开库存下的结构进攻与活跃对手防守**，但不能直接删掉 `not_all_active` / `noKong` 门控便宣称现有概率、模型或整局强度成立。赢家保留的暗牌仍占 108 张库存；碰杠、接炮共享张、自摸保留张必须分清实体与成牌结构。

## 已有公开链路实际提供什么

本次请求中的 conceptual `public_observation` / `observation_for` 在当前 `training/` 没有同名函数。实际链路是 [Env.observe](D:/EDY_桌面/MAJIANG/破解/training/environment.py:105) → [L.public_payload](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-immediate-risk-labels/risk_labels.py:37) → 严格白名单 → [R.live_baseline_action](D:/EDY_桌面/MAJIANG/破解/training/runner.py:66) 的 native canonical 转换。

| 公开字段 | 当前语义与边界 |
|---|---|
| `hand` | 仅本观察者当前暗手；不是四家暗手。不能拼接别座行动日志中的 `hand`，给当前 actor 当公开信息。 |
| `melds`, `meld_kinds` | 本家实体副露及种类。 |
| `opponent_melds`, `opponent_meld_kinds` | Env 原始列表包含四座，**也含本家及已胡者**；canonical 转换排除本家，再与 `melds` 合并计数一次。 |
| `river` | 当前未转入碰杠的实体河牌。Env 按座位拼接，**不是全局时间排序**；不能把全局末张无条件认成最新弃牌。 |
| `discards` | 每座普通弃牌历史，含后来被碰/杠取走的那一张。不能与 `river` 累加作实体库存。 |
| `won_players` | 已胡座位列表，不包含每座胡牌方式、胡牌张或完整亮牌手牌。 |
| `current_tile`, `pending_source`, `pending_kind` | 当前响应机会的牌、来源及普通接炮/抢杠上下文；pending 解除后不是永久胜者记录。 |
| `has_drawn`, `drawn_tile`, `opening_dealer_turn` | observed profile 下 actor 自己的摸后资格；实际摸牌身份只在 actor 有资格且身份已知时给出。庄家初始 14 张没有伪造 `drawn_tile`。不是他家自摸胡张的公开广播。 |
| `remaining_tiles`, `room_options`, `scores` | 实际剩墙张数、已知房规及当前分数。剩墙张数不是 27 种牌的墙内构成。 |
| `win_offer` | 本次合法胡机会的公开报价；不能代替以后所有人的完整结算/杠退款账本。 |
| `zimo_tiles` | RPC 白名单允许此字段，但 Env 不生成它，本批所有公开帧也没有它；仅凭名字不能确定其 custody/展示语义。 |

[RPC PUBLIC_STATE](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-observed-rules-policy/public_policy_rpc.py:18) 没有胜者完整暗手/亮牌实体列表。当前 `visible_counts` 也不消费这种列表。实际 native 房间是否在胡后向其他三家公开完整手牌、暗杠牌身份、以及公开胡牌张保存在何字段，**本次未取得可信接口证据**；模拟器暴露全部杠牌身份不能自动证明真实房间也如此。

## 退出、碰杠和胡牌的实体变化

以下为当前 Env 源码的确切表示，不把它自动推广为未知 native 解码格式。`m` 是该座结构副露组数，碰或杠均算一组；`k` 是其中杠组数。

| 状态/事件 | 暗手与实体位置 | 墙与参与者 |
|---|---|---|
| 稳定普通弃牌轮到本家 | 暗手 `14−3m`；加全部副露实体后为 `14+k` 张 | 其它仍活跃且非刚摸/响应来源座通常 `13−3m` 暗手。 |
| 碰后待弃 | 两张从暗手转入碰组，来源河取走一次；暗手仍是 `14−3m` 等效 | 不摸牌、墙不减，`has_drawn=False`；完整形状不能据此推断合法自摸。 |
| 暗杠/明杠后补摸 | 暗杠转出暗手 4 张；明杠转出 3 张并取来源河 1 张。副露实体均为 4 张 | 补摸消耗墙 1 张，补摸后仍 `14−3m` 暗手。不能把杠当 4 个结构格。 |
| 补杠成功 | 暗手转出 1 张，原碰组由 3 变 4，`m` 不变 | 补摸消耗墙 1 张。原碰的实体三张不重复新增。 |
| 自摸胡退出 | **保留 `14−3m` 暗手**，胡张已在其中；不另往河加一张 | 被 `_active` / `_next` 跳过，手中所有实体牌仍保留到终局。 |
| 普通接炮胡退出 | **保留 `13−3m` 暗手**；胡张仍在来源实河，仅在成牌判断时虚拟加入 | 一炮多响共享同一实体弃牌，不复制成每名赢家的一张手牌。 |
| 抢补杠响应中 | 原碰仍为 3 张；待抢第四张尚在来源暗手，不能同时计作完成杠、河牌、各赢家胡张 | 待来源阶段可能是 14 等效，不能套“其他家一律 13”的稳定弃牌式。 |
| 抢杠有人胡、响应结束 | 来源暗手取走第四张、放入来源实河一次；原碰仍三张，赢家仍 13 等效暗手 | `_after_hu` 才完成此转移；这里未追加普通 `discard_history`，所以“历史弃牌减碰杠”也不是所有阶段的完整河重建算法。 |

证据：[胡及响应](D:/EDY_桌面/MAJIANG/破解/training/environment.py:215)、[抢杠结算](D:/EDY_桌面/MAJIANG/破解/training/environment.py:267)、[杠转移](D:/EDY_桌面/MAJIANG/破解/training/environment.py:288)、[普通弃牌/碰](D:/EDY_桌面/MAJIANG/破解/training/environment.py:337)。模块头“winning hands retain 13”不能覆盖自摸实际实现；`_win` 不修改暗手，`step(zimo)` 直接跳到下一活跃者。

`_draw` 在第三家胡后结束，没有把赢家牌放回墙。抽完墙时，仍可能对赢家结花猪收入，对未胡者结查叫/退税；“退出出牌循环”也不等于“以后财务变化为零”。[终局结算](D:/EDY_桌面/MAJIANG/破解/training/environment.py:360)

## 不变式：未见库存、暗手容量与牌墙必须分开

当前内部实体守恒精确为：墙 + 四家暗手 + 四家当前实河 + 全部副露实体 = 每牌四张、合计 108；**不加入历史弃牌，不加入虚拟胡张**。[assert_invariants](D:/EDY_桌面/MAJIANG/破解/training/environment.py:383)

对有完整且可信实体副露/河的公开帧，可定义：

```
V[t] = 本家暗手[t] + 当前实河[t] + 四家副露实体[t]
U[t] = 4 - V[t]
U_total = 真实墙张数 + 其余三家暗手实体张数
```

赢家的未公开暗牌包含在 `U`，是已退出者的占用，不能摸入、不能由赢家再打出。当前不知道其每牌构成，不代表这些牌可以当成墙内牌。没有经过证实的赢家亮牌时，不能从 `U` 擅减某个猜测赢家手牌；也不能把未知赢家删掉、让容量自动转给墙或其它对手。

在**本版模拟表示、稳定 own-discard 阶段**（不在抢杠响应等中间阶段）还有一个可用容量一致性条件：

```
R = U_total - remaining_tiles - sum_other_seats(13 - 3*meld_count[seat])
0 <= R <= other_winner_count
```

这里 `R` 恰为其它已胡者中自摸人数，每名自摸保留的一张形成余量；接炮不增加赢家实体暗手。此式不要求知道每名赢家分别是哪一种，但不能凭它给未知真实协议逐席硬补胡法，更不能把其余三座一律设为 13 等效。真实解码器若把接炮胡张虚拟显示进 `hand`，必须先有经过证实的 custody 规范，再用实体式。

[tile_state.visible_counts](D:/EDY_桌面/MAJIANG/破解/srv/tile_state.py:20) 优先使用实河，计本家一次、每座副露一次；无实河时尝试按有 `from_who` 的取牌扣历史弃牌。返回值会 `min(4,n)`：这是容错显示，**不是矛盾库存通过严格验证的证据**。[public_feasibility.inventory_evidence](D:/EDY_桌面/MAJIANG/破解/srv/public_feasibility.py:28) 有未截断 Counter 和一致性标记，但调用者还应证明全座副露已完整给出，不能用缺字段当空列表。

另一个外部兼容边界是 [runner 无 river 时的回退](D:/EDY_桌面/MAJIANG/破解/training/runner.py:78)：直接把历史弃牌拼成 `river` 后，下游会将它视为实体河，从而不再走扣已取牌的回退。当前 Env 始终给出实河，本批没有触发；扩大真实输入范围不能沿用此分支来证明实体精确。来源不明的碰/明杠也不能凭暗杠规则补 `from_who=self`。

## CS2 与现有防守实际能支持到哪里

[CS2.evaluate_discards](D:/EDY_桌面/MAJIANG/破解/srv/continuation_search.py:20) 以 `unseen=4−known`，`pool=sum(unseen)` 作均匀无放回两摸模型。本家初始弃牌仍已知，假想第二次弃牌不返回池，这一点正确；`pool` 包括活跃对手暗手、已胡暗手和墙，**不是牌墙**。函数文档已明确模型不包含对手事件、碰杠、接炮及未来出牌危险。

在完全交换对称、未按赢家牌形/策略等信息条件化的物理均匀先验里，单个墙位置的边际可以等于整个未见袋比例，因此“pool 大于墙”本身不能单独证明算术 bug。有人胡后已知该座合法成牌、清缺；部分座位也有获证清缺历史。若仍均匀混入其暗牌，就忽略了这些条件，不能称真实墙后验或实战胡率。重采样/后验若扩展，必须保留赢家占用及合法条件，不能随机把赢家暗牌重新投入活跃牌流。

CS2 目前只以 `min(draws,pool)` 限制窗口，不使用真实墙/本家剩余摸牌机会。`S.own_draw_horizon` 已按显式活跃人数计算固定次序下的 `remaining // active_count`，但也不预测未来碰杠、有人胡或提前终局。这两个窗口语义需要对齐；补摸应另列真实消耗，不能把“换了活跃人数”或“杠一次多摸”当免费无限机会。[S.horizon/ready_value](D:/EDY_桌面/MAJIANG/破解/srv/strategy_value.py:17)

扩大普通 discard 结构评估并非全无现成基础：

- [D.alive_opponents](D:/EDY_桌面/MAJIANG/破解/srv/defense.py:88) 明确排除已胡者；部分 `present_seats` 不会错误删活人。[I.infer_all](D:/EDY_桌面/MAJIANG/破解/srv/infer.py:470) 和 [S.loss_pressure](D:/EDY_桌面/MAJIANG/破解/srv/strategy_value.py:231) 复用此集合。赢家仍应计库存，但不再列为可接炮对手。
- [V.summary / live_waits](D:/EDY_桌面/MAJIANG/破解/srv/decision_value.py:128)、CS2 自家副露校验均能表达 3/4 张实体组，结构组数使用 `m`。单纯有碰并非禁用条件；自家清一/对对/杠根的正确估值仍需完整副露种类和来源。
- V 的 cap-aware `self_draw_base_wait_value` 与 S 是归一自摸进攻分数；D/I 风险和 S pressure 是公共启发量，均不是完整净收益。CS2 内部 `fan_value` 仍是结构 fan 项，也不能用它代替封顶后的现金收益或安全性。
- 当前 [C.support](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261115-reached-state-net/offline_reached_controller.py:60) 在任何赢家或任何四张公开组时早退。其 `108−visible == wall + sum_other(13−3m)` 等式有四家都活跃的限定，不能未经修改用于胡后。只有碰的结构本已支持。

当前报价可保住这一次 Hu/Zimo；未来杠上花/炮、抢杠、海底、擦挂付款/退税等涉及事件上下文和活跃付款人数。观察中有 `pending_kind`、本家真实 `drawn_tile` 和当前 `win_offer`，**没有完整 `last_kong` / 公共杠付款历史**。不能为未知上下文填普通值后声称完整即时精算。学习“要不要杠”还需要按真实结算、可能被抢、补摸和退税的完整分支目标，不能只放宽 discard 的 noKong 条件便称已学会杠。

## 已完成 288 开发局的公开覆盖计数

只读 `public-progress-development-clear8-2851500-v1/*-public.jsonl`，没有打开 `*-result.json`；计数 artifact 含全部 288 份 journal SHA：[public-bloodbattle-coverage-v1.json](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261115-reached-state-net/public-bloodbattle-coverage-v1.json)。共有 32 个来源 seed，多 policy/hero/重复分支，不是 288 个独立来源。

| 计数 | 数量 | 分母含义 |
|---|---:|---|
| 全部 acting-seat 公开帧 | 16,652 | 288 份完整日志中的所有阶段 |
| candidate hero 回合 | 3,711 | 包括换牌 256、定缺 256、discard 2,790、meld_response 296、hu_response 113 |
| hero 合法赢机会原样保留 | 176 | 适配器未调用，不当成缺失评估 |
| qualified public turn | 427 | 11.51% hero 全阶段回合；15.30% hero discard 阶段帧 |
| 真正改变动作 | 36 | 新启发式的动作覆盖；不是获益次数 |
| hero discard 阶段已有赢家 | 1,254 | 581 帧已有一人胡，673 帧已有两人胡；占 2,790 的 44.95% |
| hero discard 阶段存在任一公开杠 | 972 | 占 2,790 的 34.84% |
| 已有赢家或公开杠的并集 | 1,638 | 占 2,790 的 58.71%，不能把上两行直接相加 |
| hero discard 阶段存在任一公开碰 / 自家碰 | 2,387 / 1,393 | 普通碰已经常见，不能把 noKong 误写成禁止全部副露 |

首个适配器返回原因：`not_all_active=1182`、`public_kong_or_unknown_meld=378`、`own_lack_not_clear=601`、`non_discard_baseline=848`；其余 `baseline_progress_best=372`、`no_nonbaseline_best_candidate=87`、`baseline_outside_best_shanten=4`、`non_discard_menu=8`、raw 选择/guard 相关 55。原因受判断顺序影响，是首拒分类，不能加总当成互不重叠的物理阶段。

16,652 帧全部有 `won_players / pending_kind / has_drawn`；11,251 帧有本 actor 的 `drawn_tile`。无一帧有 `zimo_tiles` 或本审计检索的完整胜者暗手字段。该事实只描述本模拟公开接口，不证明真实房间不公开胡牌手牌。

## 下一版所需的最小边界，尚未实施

1. **先独立公开 phase/stock 合同，再拓策略 scope。** 明确本家唯一计数、全座副露完整性、实河来源及 claimed tile custody；若原始 `opponent_melds[own]` 是本家镜像，先核它与 `melds` 一致再只计一次，不能丢掉冲突镜像来追求守恒。未知身份的暗杠只能保留数量约束，不能填某牌四张。稳定 discard 与 pending rob/claim 的容量验证分开。矛盾用原始 Counter 拒绝，缺项说明 unknown，不靠截断过关。
2. **胡后保库存、减风险参与者。** 用显式 `won_players` 决定活跃对手；赢家暗牌继续保留占用。当前帧只给 won seat 时，允许确定的结构/公共防守计算，概率/采样模型必须披露未知赢家构成，不能默认全部 13。若将来使用胡牌方式/亮牌张，只接受被证实的公开事件或字段，并标出实体/虚拟胡张、座位及公开时点；不把动作建议或 type39 发送包当服务器确认。
3. **有杠不必一律禁 discard 分析，但实际杠行动仍单独负责。** own/root 的 `len(hand)+3m` 与物理 `len(hand)+3m+k` 双重验证，碰后不摸/杠后补摸保阶段。杠后原 baseline、结构评估可扩展，未有分支数据前不能把旧 all-active/noKong 模型直接推广。保留合法 Hu、原用户手动路线与完整房规/big_hand 控制。
4. **把窗口和计分目标写清。** 有 1/2 个对手退出后重新计算可剩本家机会；CS2 未见池仍只能叫条件模型。下注/杠/追大牌需同时处理封顶、活跃付款人数、放炮损失及结算退款；对手少一人不能只被解释为多摸一次的利好。
5. **新的完整轨迹证据应覆盖全局。** 2/3/4 家活跃、own/other peng、明/暗/补杠、抢杠上下文、临墙及清缺期分开报告支持/拒绝。不重标旧 156 root 的 narrow 训练合同，不迁移旧失败模型的意义；未来完整局才验证新 scope，不以本次公开计数推断策略强度。

本次没有提出或执行新大规模训练。已失败的 288 开发结果保留；胡率≥80%、点炮≤30%、净收益提高、29 局同尺度 +250 的独立估计和真实人工执行兑现仍是完整目标，本审计没有证明任何一个已经达标。

## 可复核证据与冻结点

- 公共计数 JSON SHA256：`38a82f928cbee8e07c6b3856263b63e4deca1ae9184a991b85a7667dcf2f4d3a`。每行仅读 `public.state` 的 stage/won/meld shape/字段存在与 actor/hero_mode/adapter reason/动作类型；不跨 actor 拼手牌，不导出 tile multiset。
- 52-source manifest：`backups/capped-selfdraw-v1-2befb4ea042ccd42/source_manifest.json`，SHA `793873542bf0dfa0eeaefa0aea87adecf2aaabbc17af9dcabc9e89ab3731316c`；52/52 当前文件逐项一致。
- Env `c87d456ca331fba2a4cd7852c04ed7833467c8669dd11c716c0fd51f72346795`；runner `4517a24312edf9b665d4a28ce426663ef955df04cdb2f019c83479c209bdf816`。
- tile_state `f87703518755eef9728223bb6c64660f27c2e6b21a4411f4132d4f6dfc829fe4`；CS2 `d2159d9713942f5da907332e2431701c8603373cfde7eb95df08e443bf7f029c`。
- V `eef696ae07eb504d4a5adf30a5341aa066f2398a71af61bd293a3ccb5e32c44b`；S `03ee512cfe51b8cadd1fd52485ae2fbacd36b984a261ba9b8c38e69166f5b17a`；D `26607f6eed25355b32f53b5db07105bed6f78706119ff278a3f4baa3d046b876`。
- L `d59c9ad7206024157fff8ccdb5eb53836e5166f14bf2916e36606a93d4ae5d02`；RPC `be60d91fa178b8db5e2d04088e90f00f792128ade87e5f289cf8c410e78a59d5`。
- C `b0301234df2851f8b16c4a76089de8ebc5d4a9c7be43882d521e5f79691623ef`；进攻 adapter `2bcac718be30184fad8f30aaee04a733609df2f061c4c39f0820534ad6e864b8`；批次 driver `25c998c304962973c728236fe380d99847ae2b6f5730f9a2a8d6fb13d7696ada`。

本次只新增本报告和公共计数 JSON，没有修改上述文件、旧产物或任何模型。
