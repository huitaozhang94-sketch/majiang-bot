# 同向听进攻差距的公开风险取舍

唯一实际运行exit 0（进程1.20秒，测量约0.45秒）。先冻结上一版67个进攻弱Pareto劣选与25个活听较少根的并集，共78个TRAIN36公开根，再重算风险；没有按输赢挑根。

| 分类 | 根数 |
| --- | ---: |
| 存在同向听、进张／活听／封顶质量全不降，至少一项严格改善的其他选项 | 67 |
| 上述选项均增加至少一家既有相对风险，或增加总loss_pressure | 55 |
| 仍有逐家相对风险不增、总pressure不增的严格进攻改善选项 | 12 |
| 在surface／inferred wait-weight／combined三个通道逐家均不增的更严子集 | 12 |
| 原本是进攻指标之间的取舍，没有全进攻指标不退的替代 | 11 |

12根全部是1向听，有效进张增加；当前活听和当前封顶听口质量均为0，不能据此证明未来番值不变。25个活听较少根没有一个通过上述完整安全替代条件。其他已胡人数0／1／2的78个输入分别45／21／12根，严格安全替代分别5／6／1根。

逐家风险使用现有 `S.loss_pressure(...).detail[seat].relative_risk`，没有新权重。另保存原 `D.danger_table(per_seat=True)`、`I.infer_all`的每张wait-weight、`I.deal_in_risk`以及每座pressure／severity。库存由PF与Stock逐牌完全交叉核对；hard_zero只认 `PF.ron_structure.can_ron is False`，不会把推测清缺或风险分数0当成物理安全证明。

例如78300/step16/hero0，同1向听实际弃8万有效进张12，其他三座relative_risk各0.089334，总pressure0.268002；弃9筒进张15，这些通道全部0。另78312/step63/hero1，实际弃8万进张11，弃7万进张13，两种弃牌各座risk与总pressure均0。这些只是公开启发式中的差距，不能宣布弃牌错误或真实更安全。

12根均满足旧continuation的必要阶段条件：1向听、固定顺序摸牌窗至少2。旧代码已经有Pareto式保护：`srv/continuation_search.py:136`要求两摸模型胡牌机会严格改善，rawfan不退、进张不退、聚合风险和pressure不增；`srv/decider.py:1635`仅在部分普通1向听、非value_scoring／defensive_escape、完整0.45秒搜索且非QIDUI／SPECIAL／flush_on保护时应用。原journal只有step／actor／public／public_sha256／executed_action五字段，未保存搜索analysis；无法追认它当时是否完成、比较了哪些候选，或之后BH是否改选。即使即时进张增加，两摸模型、未来番值或路线仍可能取舍。

旧公开候选训练的失败结论保持不变；本次没有读取或汇合旧／新检查收益，也没有证明修补候选就会改善完整对局。下一步只能在冻结定义后，对这12根作纯公开路线分类与完整两摸整数路径比较，再决定是否有待证伪的新策略假设。

全部36来源在报告中保留（没有入选根的来源计0）。原52源码、公开输入及依赖前后SHA不变。0 actor／CS搜索、0结果文件／隐牌／检查12、0新游戏／拟合。3个纯toy测试通过。

报告SHA：`bee90c1fd1177935d88b25b9416e7e69b9e32474d01ad2c35be31990c7f49b39`。
候选风险JSONL SHA：`4f29e92ad2041cbbe0e4bc25eb2e0bbdc57e52a082275feaaa1fe68251c406dc`。
