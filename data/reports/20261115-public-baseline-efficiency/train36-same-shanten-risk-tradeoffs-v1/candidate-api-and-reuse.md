# 供下一协议冻结的公开接口边界

这里是只读接口设计，未实现新policy／driver，没有建议生产启用。

建议把测量与筛选分开：`measure_public_candidates(body, native_action)`返回完整合法弃牌options、严格Stock、canonical SHA、active seats、逐候选逐家risk及总pressure；`qualifying_alternatives(body, native_action, options, measurements)`只返回候选集合和逐条件证明。筛选层不接env、seed、source ID、标签、模型或未来动作。多个合格候选的执行规则、是否每回合应用及新种子预算，仍需root先冻结，不能沿用旧探索排序替代这项决定。

`body`必须是未删字段的RPC公开请求，含原state／available／legal_actions、big_hand2／0.5／8、use_rl=False。保留全部公开房规、当前回合／摸牌／庄家、已胡座、实河、各座历史弃牌、所有碰杠和暗杠来源。合法Hu／Zimo及非弃牌动作直接保留，不在本工具内选择过胡或杠。

支持条件与本次审计一致：本家仍active，稳定14等效、清缺，完整合法集合仅discard；允许其他玩家已胡和公开碰杠。Stock必须验证每种牌不超过4、own mirror不重复、杠4实物／3形状位、赢家保留暗手容量；任何缺失或冲突不能用截到4掩盖。

先用冻结L.canonical_state及原wire转换，保留完整房规和暗杠from_who；V对每个合法弃牌的13等效after-hand调用summary，显式visible为根Counter，弃出的牌不返回未见。基线必须在最小向听组；候选限所有同最小向听。封顶质量只有明确Feng5／ZiMo2时计算sum(count×min(2fan,32))，未知fan降级不能作为“不退”的证明。待比较本家未来番值或两摸机会，应另有模型，不把1向听的当前质量0当成未来质量相同。

风险测量一次传入全部同组tile：D.danger_table(...,per_seat=True)、I.infer_all／deal_in_risk、S.loss_pressure。PF库存必须与Stock逐牌相等；PF未知保留possible。每座risk沿用S.detail的既有relative_risk，另保留surface、inferred weight和severity；不能只比较max／sum而漏掉某一座升高。条件为shanten不退、ukeire／liveouts／capmass不退且进攻至少一项严格改善、各座relative_risk不增、总pressure不增；附加三通道不增可单列。risk与pressure皆为启发式。

可复用的冻结组件及边界：

- `20261115-bloodbattle-net/public_root_selector.py:frame`（SHA65903e…）提供纯公开阶段／房规／清缺／赢家碰杠库存检查；可以复用验证，不调用nativeactor。
- 同文件`select_root`会跑有3秒期限的CS并强制选择非baseline作为监督探索，即使baseline最好也挑另一个。这个选择行为不适合本次严格安全集合，不能直接拿其candidate_action上线。
- 同文件`group_key`返回actor／已胡人数／two或short，只适合旧“每组首次qualified”配额。当前诊断来自所有合格回合，复用配额会改变覆盖范围，需要新协议明确。
- `public_window_rank.window_metrics(base,完整合法options,完整cs,room,stock.unseen_counts)`（SHA2ccc39…）核0／1／2窗的全部同best候选和路径；2窗复用exact_cs2_counts（SHAf58f60…）。它是未见物理池均匀模型，不是实际牌墙后验。
- `broad_wholegame_development.py:public_actor`（SHA4a8f10…）的nativeonce、4LRU cold／freshW、合法Hu保留、全部public journaling与quota在gate拒绝时也耗用的机制可供新driver仿照。原函数必须model、固定旧实验scope与contract，不能把新规则冒称该旧实验。
- 原wholegame的schedule／exposure／source-model-mathcert／result审计绑定了旧政策和种子。新实验要新文件、新源指纹／输入合同／种子登记，不能改旧pin或把已曝光数据重新叫fresh。

root已批准的下一诊断仍不选policy：固定12根，R为`srv/route.py`，重算plan_route与D._flush_profile／_flush_potential，标可能QIDUI／SPECIAL／flush保护；共同draws=2、CS deadline=None、H/W离线，再调用上述整数路径验证，比较记录基线与安全候选。保存完整同best集合；若模型机会或未来rawfan更差，先解释取舍，不能直接进入整局候选。
