# Broad reached-state net：独立设计审查 v1

审查日期：2026-11-15。结论：可按下列门控实现；本次仅静态读取既有源码，没有重放48局、读取新结果、解封私有根、运行策略/分支/模型。52策略源码继续固定在 `2befb4ea042ccd42ba6f3a181dd9ba8483505403273ed52a25165db676bf5d4b`；旧实验文件保持原样。

1. **公开选根和实际世界必须分开。** 仅用原 TRAIN48（78300–78347）的完整记录重放；78300–78335 为 train，78336–78347 为已曝光 internal development check。按原时间顺序，对每个 `(source, actor, winner_count, window_bucket)` 取首个全部合格根。资格、结构向听、候选和完整性/超时判断只能读该 actor 当时的严格公共请求，不得读私有世界、后来输赢或对手听牌程度。必须保留完整房规和 controls，以及实际 draw/dealer/passed/context；不经历史 partial adapter 重建。私有根只用于标签驱动器封存、深拷贝与同世界验证；禁止把 seed、case ID、private fingerprint、未来字段或跨座位私牌拼接成特征。重放到终局后逐公共请求/动作、ledger/events/终局核对原记录，不能只验证已选前缀。

2. **支持赢家/杠不等于推断未知手牌。** 新资格可复用 `public_phase_stock.audit` 的稳定 own-discard 容量检查：本家14等效、已清缺、未胡退出、菜单仅合法 discard、无 Hu/gang、`pending_kind is None`。quad 算4张实物/3张结构；本家 meld mirror 一致后只数一次；历史 discards 不再次加入 physical river。同炮来牌仍只在 river 一份。`U=108-known_physical`，`R=U-wall-Σother(13-3m)` 必须在 `0..other_winners`；它只限定模拟表示下赢家13/14等效占用的可能性，不能指定某席胡法，也不是墙牌分布或战术分布。实际封存 env 保留所有赢家暗牌、杠账、passed 状态与墙顺序，不重新抽样。

3. **临墙窗口独立冻结。** 按最新设计固定 `window=min(2, wall//active_count)`，2 为 two，0/1 合并 short；这是“不再碰杠或退出”下的公开观察窗，不保证后续实际摸数。新 `public_window_rank` 应分别验证 two 的整数 ordered pairs、one 的 direct copies/pool、zero 的0/空续摸路径，完整候选组含 baseline，拒 int/string 重复键及 aggregate/path 不一致。旧 `P.choose_candidate` 明确要求 `draws==2`，不能直接处理 short；零窗若无不同候选应记录无支持，不能为凑根凭结果另选。原始 executed discard 仍须合法且在 same-best 结构向听组，候选规则/并列规则/超时处理须在标签前冻结。

   每源24根是安全的松上限，不是支持数承诺：同一血战轨迹中 active actor 的 winner-count 0/1/2 至多分别4/3/2个，乘两个 bucket，实际上限18；多响跳阶段、临墙或无合格候选还会减少。无根来源保留在48源覆盖账本，不补样或伪造零收益根。

4. **旧续局函数可以复用，但冷缓存需新增 wrapper 与证据。** `paired_root_continuation.py:88` 的 `continue_branch` 先深拷贝实际根，在首弃前取 scores/events/ledger 起点，再执行固定首弃，直到 `env.terminal`；每步核合法动作、可胡必胡、108和零和。它因此能包含首弃直接放炮、临墙结算，以及 hero 胡后仍收到的花猪等终局款项。`environment.py:359` 的花猪付款遍历所有非花猪席，包含已胡席，故不能在 hero 胡时截断。三头须由根后 ledger/events 重算；net/32 是有符号分值，不是概率或[0,1]标签；多响 fire 是曾放炮指示，不是胡家数量。

   `H.offline_acceleration()` 仅替换/恢复函数别名，**不会清缓存**。可不改旧 P，在它的 public actor callback 中，每次恰好一次 native 调用前清 `H._xiangting_cached`、`H._options`、`D.V._fan`、`D._exchange_choice`，保存 hits/misses/currsize 全0，随后建立 fresh W(50000/10000, patch_environment=True)，调用 current native BH2/.5/8、RLoff。四座及两条分支同一规则；原生可胡和后续碰杠保持。确认清的是实际 native 所引用的 D/V/H 别名，finally 恢复全部 context。旧 P 的 journal 不含 cache stamp/native-call-count，新驱动须另存与 actor/public SHA/step 对齐的调用记录；step0是固定首弃，不能虚构一次 native 调用或另打 shadow。使用新 profile，不把旧 scope-only H 描述追认成冷缓存。冷缓存仍不能消除墙钟超时噪声；固定顺序、无重试、失败不换根/换候选/换世界。

5. **模型/估计单位仍是 source game。** 同源 actor、赢家阶段与临墙根共享一条轨迹，多个 continuation 的未来区间还可能重叠，不能当独立牌局。各有根训练 source 总权重相同，源内各根等分（例如 `1/(G*n_source)`）；报告计划36/12与实际贡献来源数，两者不混用。无根来源没有可拟合样本，不补成标签0；覆盖分母仍含原48源。分折、LOO和区间均整 source 分组，不能按 actor、bucket 或 root 拆组。旧 `ridge_advantage.feature_matrix` 只接受最多24维，32–48维需新版本、冻结精确维数/尺度/定义及正则合同，不能直接喂旧核或覆盖其源码。公开 winner/active/杠/窗口可入特征，身份和未来字段不可入。

6. **后续最小验收。** 在分支前封存全部公共根、actions、options、window模型和新特征及源SHA；私有根另封存仅标签使用。先用纯 toy 验证多响/quad/赢家占用、pending rob 拒绝、0/1/2窗、首弃Ron起点、胡后花猪尾款、异常恢复和每调用4缓存归零；外层私有/未来 metadata 改动不得改变公共候选/特征。每对核同一原根的两份完整上下文与原对象未变、首弃前起点、完整 room/controls、逐步菜单与守恒、事件账本/三头重算、全源文件前后hash、独占 launch 及失败禁重试。保存 JSON 独立 checker 应核所有固定根/分支，不挑有利子集；任何截断不得生成有效终局标签。

这批标签是原 on-policy reached world 上的单次干预回报，减轻了 uniform 暗手错配，但不是已校准的公共 EV。12来源 internal check 已曝光，不能称 fresh holdout。模型反复接管整局会改变后续到达分布，仍需冻结策略后在新 source、完整四座与固定相对庄位权重下另做全局验证；当前审查不构成收益、80%/30%/+250或原生房规认证。

静态依据：`prepare_reached_roots.py:50,115`、`run_reached_pair.py:108,132`、`paired_root_continuation.py:73,88`、`public_phase_stock.py:audit`、`public_progress_development.py:171`、`training/fast_shanten.py:15`、`training/environment.py:359`、`ridge_advantage.py:16,22`。未修改这些文件。
