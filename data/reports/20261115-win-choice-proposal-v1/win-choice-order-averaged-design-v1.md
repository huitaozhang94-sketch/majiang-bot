# 胡／过失败归因与下一版标签方案 v1

2026-11-15；只读研究草案。证据只取已归档的旧胡／过实验、原训练代码和协议；没有打开F03/F04、封存最终集、本轮新160结果文件、其模型或轨迹。没有重放来源、运行新模拟、拟合或发布。新代码仅是本目录的数学／接口toy。

建议建立**当前房规、真实到达暗手不变、剩墙顺序平均、三个过胡假设分开**的配对标签；直接学习“过减立即胡”的完整终局差值，公开特征绑定真正的第一弃牌。先建立正确合同和小量语义支持，再决定学习器。单纯将旧90标签扩大到48来源、继续同一个RMS网络，尚不足以构成新的有效方法。

## 归档事实及其含义

数值与文件SHA已汇总到 [archived-evidence-summary.json](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261115-win-choice-proposal-v1/archived-evidence-summary.json)，SHA `1ac343412c87de98a0e089d3a43b374fd838f61685a482b1775d581352bf23b2`。

| 证据 | 失败归因／不能据此声称的事 |
|---|---|
| 旧actual数据：32来源、90根、每根1个实际world；60 Ron/30 Zimo，24根有公开杠、仅2根有last-kong、0 rob | 真实到达监督是合法的，不是暗手泄漏；但90根不是90独立来源，特殊情形支持少。 |
| 训练拟合净差 `+0.5333/root`；留整来源净差 `+0.0333`，95%区间 `[-0.2809,+0.3889]`；后者Hu差 `−0.0333`、fire差 `+0.0333` | 拟合收益没有稳定泛化，事件代价已出现。继续降低训练MSE不能证明决策安全。 |
| 已曝光旧first-offer160、32来源：等四座候选Hu70.3125% vs基线72.6563%；fire39.0625% vs35.9375%；净差 `−0.1015625/hand`，CI `[-0.4375,+0.203125]` | 这次策略被证伪，不能把区间跨0说成改善。旧“历史29”使用绝对座位13/8/8/0，已不足以代表当前dealer-relative权重，不再拿它验收+250。 |
| 93个首机会中73收、20过；20过全部Ron，8赚/8亏/4平，净合−13，3次后续未胡、5次后续点炮；37次Zimo全收 | 未证明学会“什么时候拒自摸追高番”。少量大亏能抵掉多数小赚，不能只看过后又胡的比例。 |
| 同报价2：11次过有赚有亏，合+14，但含1次未胡及2次未来点炮；报价1六次合−31 | 报价阈值不足以确定决策。上述是已曝光失败诊断，不能后见硬编码“1分必收／2分必过”。新模型须与仅报价的简单基线比较。 |

来源：[旧训练报告](D:/EDY_桌面/MAJIANG/破解/artifacts/rl/actual-win-q/v1/training-diagnostics.json)、[旧整局汇总](D:/EDY_桌面/MAJIANG/破解/artifacts/rl/actual-win-q/v1/first-offer-validation-2001100/result.summary.json)、[旧改动后果](D:/EDY_桌面/MAJIANG/破解/artifacts/rl/actual-win-q/v1/first-offer-validation-2001100/first-offer-action-outcomes.json)、[90根语义核验](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-sim-win-labels/win-32-semantic-audit-v1.json)。这不是重新解释旧样本为新鲜验证。

旧实现已有正确部分，必须保留：实际完整root克隆、两分支相同暗手/墙、首弃前分数和事件截点、收胡报价核对、accept完整终局、未发生未来本家弃牌允许None、未来标签不进入特征、按来源留一检查。不能将这些已完成的正确工作宣传为本轮新增。[旧collector](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-sim-win-labels/collect_actual_win_labels.py:84)

另外有四个具体限制：

1. **房规／开局已过期。** 旧规则profile为peng-v2，封顶64、海底False、legacy四家13张开局。当前观察子集为庄14、封顶32、自摸×2后封顶、海底开启，并修正对对胡等。因此必须新版本重建标签，不能迁移旧分数当当前房间证据；clear8/clear16及其它未认证规则仍需分开。
2. **特征不绑定实际Zimo弃牌。** 旧28维以公开最优summary作potential特征，但标签第一弃牌是专用 `S.public_discard`；两者本来就未声明相同。旧训练还按root等权，不是source等权。[features](D:/EDY_桌面/MAJIANG/破解/training/actual_win_q.py:178)、[train](D:/EDY_桌面/MAJIANG/破解/training/actual_win_q.py:335)
3. **两个绝对Q的误差相减。** 旧accept事件已解析锚定、accept净分使用报价+非负extra，功能并未错误地只学报价；但选择仍比较两套估计，且固定效用 `net/32+hu−fire` 不等于满足整局80/30。新paired差值目标更直接，仍需事件损失和真实策略验收。
4. **执行profile不同。** 旧标签fresh waits/branch但未清其它cache；旧整局nested fresh front仍可能委托暖outer cache，且π有deadline。不能把所有损失因果归给NN；新标签与未来执行要统一cold4/freshW，并保留反序／重复诊断，不能声称严格时序可复现。

## 与旧actual90相同及真正新增的部分

“原48 TRAIN always-accept轨迹，首次合法机会，actual-world立即胡对一次过后固定π完整终局”与旧actual90的核心估计量相同。48比32只增加16来源；三种锁模式也不是三倍独立经验。这部分是必要的房规修正与覆盖扩充，不能单独解决稀少、重尾的净差标签。

root本轮另报告的公开census（本审计未重复运行）已给出实际支持：原48共136个首胡机会，普通Ron88/rob1/Zimo47，train102/check34，88根已有赢家、32根有公开quad；原动作全收胡且根pass记忆均None。账 `public-firstoffer48-census-v1.json` SHA `bea32301d7a2002c9b82a6a4cf40ed13e0d3687943bb5b4be88f4f88b35af394`。这支持“当前房规、胡后／有杠覆盖扩充”，但47个Zimo仍非47个独立来源，唯一rob只能当支持稀少的单独压力案例。

真正新增的降噪方法是：**保留真实到达的四家暗手（含已胡手）、公开副露、已打牌、pending队列、已有赢家、杠/锁/分数账本，仅在label driver中置换剩余wall的顺序**。这样不会将真实已经清缺／听牌的对手重新随机发成弱暗手；它与旧uniform重发unknown hands的错配不同。每种顺序，accept与decline使用同一份完整root克隆。

成立条件是初始均匀洗牌、π只看其合法观察、根选择不窥未摸牌且为到达信息的停止时刻。给定到达暗手H、过去信息和剩余墙多重集M，剩余顺序可交换。估计的是：

```
平均_w [ net_terminal(decline; H,M,w,rule) − net_terminal(accept; H,M,w,rule) ]
```

这是**固定实际H/M的条件顺序平均**。它不是重新条件化的人类对手posterior，不是单个公开根的校准EV，也已不是原seed原墙顺序逐局反事实。更多来源才增加独立到达暗手支持；四次顺序不能替代它。

当前root-owned helper固定原序0+3个public-rootSHA/ordinal产生的position permutations。每个固定位置置换是双射，原均匀顺序总体经它变换后边际仍均匀，重复牌也成立。四个结果彼此相关；**不保证方差恰降至1/4，也不把重复／空墙重抽成“新样本”**。保存每序标签及分散度，最后在source层聚类。理想iid顺序平均的Var/K只是数学示例，不是此helper的已测性能。

actor/特征/首动作先仅由公开信息冻结；此后才允许driver读取私有wall做置换。保留parent-root原pickle/SHA和每个派生root的完整semantic SHA；除wall顺序外所有字段不变，`env.rng`也不应被重置。双分支必须同派生SHA。wall pop方向、替补摸牌语义和实物108守恒仍按原环境。

## 胡、过和标签的精确定义

Ron的过是原合法 `guo`；保留原响应次序、多Ron、已有winner和pending。过后可能直接终局或再胡而从未轮到本家弃牌，不能删这些根，也不能虚构一次弃牌。

Zimo菜单没有可执行的guo。先固定一个公开、真实合法discard，再开始任何wall排列／私有续局。不能仅删available中的zimo再调用通用 `R.live_baseline_action`：[decider自动推断](D:/EDY_桌面/MAJIANG/破解/srv/decider.py:379)仍会重新zimo；也不能谎报 `has_drawn=False`。草案选用：

```
D.decide_discard(hand, meld_k, canonical_public_state,
                 ['discard'], request=original_full_public_body)
```

随后按原始legal_actions映射／校验结果。原 `has_drawn`、房规、BH2/.5/8和其它公开控制保持；这只绕过收胡前置，没有操作游戏或新增自动过。既有S虽已直接调discard evaluator，其旧request合同不含当前完整外层BH控制，故不能不加说明沿用。阶段一固定一个弃牌，所有合法Gang明确列为未比较，未来仍用native，不能称求得最优过法。

按每rule、每order保存两条完整未来账本：

- `Δnet = decline_terminal_net_since_root − accept_terminal_net_since_root`，直接作为主要回归目标；不用“过的点估计−accept报价”替代。
- `missed_hu = 1−decline_future_hu`，accept未来胡解析为1，不训练一个可能低估它的event头。
- `future_fire`及`Δwhole_hand_ever_fire`分别保存。根前已点炮则未来再点炮不再增加整手ever-fire，现金损失仍在Δnet；prior-fire若仅driver知道，只作标签审计，绝不回灌成actor特征。
- 即时报价、当前收胡转账、accept终局额外金额分开。旧显式profile中已核验完整accept≥报价，但真实房规未全认证，不能把此下界无条件推广；新差值标签不需要强迫accept净分永远高于报价。

在固定always-accept基线和相同到达前缀下，遇合法胡时baseline的ever-Hu已为1，过后最多仍为1，所以**这个模块不能单独把基线72%左右胡率推到80%**。它只能研究保留胡率预算时能否提高净收益；成胡之前的打法与真实人工执行兑现须另外改善，再做完整组合策略独立验收。

## 必须补的公开特征，而非再加一个大网络

新encoder应直接收“原公开body、已冻结accept/decline动作及合法菜单、公开stock／context”，不读sourceID、真实暗手、wall多重集／排列、将来的第一次弃牌/下次报价或终局。旧28维不可原样重用并声称已经包含下列条件。

| 信息 | 新方案中的确切用途 |
|---|---|
| 当前报价总额、每家、付款人数，kind，remaining/活跃对手/模型窗口 | 当前机会成本与以后付款人数分开；高raw fan超过自摸封顶不再虚增候选质量。 |
| 绑定实际Zimo discard后的13等效summary、live outs、wait种类、capped wait mass | 描述这个真正被执行的候选，不借另一“最优potential”冒充。Ron过无即时弃牌，单列这种动作类型。 |
| 本家／全桌／活跃对手的公开碰杠、赢家数、明确暗杠provenance | 杠4实体/3结构；winner暗牌保占用，其公开牌仍在stock，winner不进可Ron风险人数。 |
| 每个实际discard的active必要Ron／顺子伴张可行性、原公共risk/pressure及max active quad | 已知4-copy耗尽可作硬排除，unknown保possible。不能将“能搭顺子”当持牌、听牌或放炮概率。 |
| 定缺及获证clear状态、听口的active缺门支持比例 | 只作公开释放倾向；不能把对手定缺等同已经清完。完整模拟前缀可证明来源，真实手局需独立来源证据。 |
| 过胡mode/threshold及known标记、公开可证明的杠后/海底/rob上下文 | 缺失不填normal。当前quoted offer可保当次报价；不要把driver `last_kong` 或 `initial_context_audit`当公开输入。 |

新Hu库存不能冒用只认14等效discard的旧 `public_phase_stock.audit`：普通Ron为13等效，pending实体已在实河只计一次；Zimo为14等效，胡张在本人手里；rob第四张若已公开宣布但仍由来源持有，要有专门custody和容量处理，不能同时放入完成杠与河。当前合法第四张仍可收胡，即使未来unseen为0。原始Counter矛盾要拒绝，不能靠`visible_counts`截到4掩盖。

## 锁和房规不明时的处理

none、until_draw、higher_until_draw分开作为实验假设。真正相同的父root须逐前缀证明所有legal Hu此前均被接受，且锁记忆确实为空；“本家首次机会”本身不能证明其它座位历史。新rule-view必须另记fingerprint/public hash，不偷偷改旧root的passed_win_rule。过后让各假设的合法菜单各自演化，不能把更高番限制清空。

以同一order配对得到各mode的均值和离散后，报告最差mode净差、最大miss/fire风险；**不为三个未知规则捏造1/3先验**。最差均值也不是置信下界，只有4顺序时更不能伪报强条件置信度。若要复用accept分支省计算，须先证明mode只改pass mask及accept续局语义等价；否则各自执行并披露时间预算噪声。

clear8/clear16、呼叫转移及未认证特殊计分也必须明确范围。当前模拟可信quote不是native完整房规报价已接通的证明。任何真实room、锁记忆或当前报价来源不可信，Guo建议应unsupported，保留原合法胡及人工确认，不用实验模型替用户过牌。

## 最小后续合同与验收

当前只交设计，不启动以下作业。后续可先重放4个已授权TRAIN来源做至多12根的语义smoke；保留无根来源，先公开首动作和特征冻结，再原序+3固定排列×三mode配对。它最多为288个分支上限，但仍仅4个独立来源，不是288局强度证据。原48的36/12均已曝光，只可训练／内部开发；分割source在root/排列前固定，所有同父根及rule分支不可跨角色。

拟合前再冻结轻量学习器与源等权（source→root→order，mode分别处理），比较constant、仅income/kind与完整公开action-bound特征。别把降低MSE或train有正净差直接当作“该过”。至少报告：source-out／内部检查的错误过胡损失、missed-Hu、additional ever-fire、每mode净差、实际触发量、各报价/active/winner/phase/kong支持，以及零触发来源。不能按结果换mode、删亏根或重抽有利排列。

只有内部策略选择的已实现净收益／事件代价满足预先冻结标准，才进入新的、未见来源、同profile完整局对照；完整局失败即拒绝，不因组件MSE好而放行。胡≥80%、点炮≤30%、可比29局+250及真实亲友房表现仍须分别验收；本草案不证明任何目标已达到。

## 本轮toy与root helper独立审查

本目录4项toy测试通过（0.07s），验证：完整accept额外收入改变优劣；根前点炮不重复算新增ever-fire；过后无本家弃牌也能有终局标签；固定暗手的微型剩墙顺序枚举；已胡quad仍会堵死active对手必要顺子；过滤菜单仍被自动zimo的stub与direct-discard正确路径。它们不构成学习或游戏胜率证据。

root-owned `diagnostics/20261115-hu-terminal/conditional_wall_orders.py` 独立只读审无必要问题：6 tests/12 subtests GREEN，helper SHA `efe979e0e8477a71b1ee1560f81add208b0f0c48ed0031f7860091dfc836f06e`，test SHA `378de9ca38eb2b5c5a3bc2d9cef9f205520385c9cd7ab61771444498a2117c49`。public-rootSHA+ordinal种子不取wall/hash，原序与空／重复样本保留，真实暗手和其它root字段不变须由未来driver额外保证；本次未运行该driver。
