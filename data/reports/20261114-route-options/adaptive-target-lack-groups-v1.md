# 清一色目标门与对手定缺：既有79根开发证据

只分析已曝光的16个模拟来源。所有79个选项根完整保留；清一色按目标花色分组，七对没有目标门，单列。没有训练、调阈值或新增对局。

活跃对手定义为本家以外且尚未公开胡牌的座位。定缺该门只表示不能用该门胡牌，不能解释为已经清完、当前不持有或一定会及时释放所需牌。

|活跃对手缺目标门家数|清色选项根|来源局|不同实际根前缀|根等权 Δ净分|Δ胡事件|Δ点炮事件|来源等权 Δ净分|
|---:|---:|---:|---:|---:|---:|---:|---:|
|0|5|3|5|-1.8000|0.2000|0.2000|-2.5000|
|1|31|12|31|-1.7097|-0.1935|0.0968|-1.4861|
|2|21|15|21|-1.8571|-0.0476|0.0952|-2.0556|
|3|0|0|0|—|—|—|—|

总计清色 57 根；七对 22 根单列于JSON。净分单位为根后续局的模拟分；胡和点炮是根后事件指示差，不能读作整局胜率。

公共原始逐根信息、目标门、活跃定缺座位、物理可见/未见目标门数量，以及每个分组的来源和配对差均在JSON。自家清色形状8..14、对子0..7、余牌0..55与缺门家数的全量交叉格（含零支持），以及所有实际完整四因素联合格已列出；没有按输赢挑选格子。

旧route12确实没有对手目标门定缺数量及物理库存特征。这里最多提供后续研究线索，不能确认加入特征会改善策略，也不能证明两家缺该门使清一色更盈利。稀疏或空分组只能记为支持不足。

## 限制

- All16 source games/original12train+4cal are already exposed development; not fresh validation, F03/F04 or final holdout.
- 79 option pairs are not79 independent games; repeated root prefixes/options and correlated seats must not inflate support. Source-equal means are supplied.
- One actual simulator hidden allocation/root; paired continuation differences are realized labels, not public expected values or causal effect of number of lack suits.
- Root-after event Hu/fire deltas are not whole-game winning/deal-in rates. No score is extrapolated to29 games.
- Route eligibility selected flush shape>=8, own lack already cleared and first seat/option opportunity; counts cannot describe arbitrary early hands.
- Dingque is a suit prohibition; opponents may still hold or later discard that suit. It is not current clearance, tile-release timing or guaranteed Ron supply.
- Public unseen count includes all unknown opponent hands and wall together; it is not a wall-only target concentration.
- Fixed time-budgeted adaptive/native branches can have cache/deadline variation; no noise filtering or favorable subset selection.
- Existing route12 has own shape/pairs/remaining/active count but lacks opponent target-lack identities/count and physical public inventory; this analysis does not train or establish their incremental predictive value.
