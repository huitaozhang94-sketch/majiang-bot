# 全动作三目标PPO与逐步收益信用：有限CPU pilot

> For agentic workers: use executing-plans, independent encoder/policy/collector files. User authorized direct offline optimization without another approval. No GUI, live table, bot start/stop or production activation.

## 目的与已有证据

清缺32来源288局已完整核验（full SHA6a64ec505ce0846398f25804041b64d4df21726c04950642dcbda2fec2c69344），194次真实改牌、0基准漂移。安全先打Hu66.06%/fire35.78%/net29−4.09，提前危险牌64.76%/36.21%/−13.41；均未达80/30/+250，没有上线。固定单项口诀不能替代整局收益学习。

现有F.full_policy已是790状态/74动作、32隐层全动作NumPy MLP；candidate为86动作，proximal v5已有clip.2/8epoch/KL.02；profit v2有净分/32、Hu、fire三头且scope all，但未接裁剪PPO。复用这些纯数学、语义和JSON工具，不重造首个MLP，不安装Torch。参考审计`diagnostics/20261115-public-ppo-design/existing-rl-scope-and-next-interface.md`。

旧整局Monte Carlo target贴给各决策可以形成有效策略梯度，不把它称确定性bug；本pilot改为未来增量return与GAE，检验是否改善信用分配和实际动作。神经网络名称、梯度变化和训练奖励均不代表强度达标。

## 公开输入与编码合同

- 新目录`diagnostics/20261115-public-profit-ppo/`；52生产源保持tree2befb4ea042ccd42ba6f3a181dd9ba8483505403273ed52a25165db676bf5d4b/manifest793873542bf0dfa0eeaefa0aea87adecf2aaabbc17af9dcabc9e89ab3731316c。所有新模块是离线sidecar。
- Actor与critic只接strict public request、完整canonical合法动作、一次最终native baseline及白名单teacher数值分析、纯公开历史memory。不得接Env、对手暗手、牌墙、seed/source/场次ID、未来、reward或账本。训练奖励单独存储，不能拼入encoder输入。
- F01真实接口首case f432a9589f797614a39f（2026-11-13 20:11:38）available为dingquewan/tong/tiao，没有Env的stage/current_player/has_drawn等字段。新特征视图从canonical合法动作推导阶段和available，统一pending_tile/current_tile、来源alias与meld kind；不能直接把Env.stage当生产特征。
- 接口`encode(public, legal_actions, baseline_action, teacher_analysis, memory)`返回state向量、合法候选逐项action矩阵、teacher index、prior及public/input digest。动作先按语义去重、稳定排序；换三张保留多重数，明/暗/补杠各自正确消耗；Ron过和自摸后的合法弃牌/杠分开，不伪造zimo-guo。
- 复用F的790状态和D的86动作特征，动作覆盖全部八类，无最小向听/路线/风险guard删减。teacher_analysis只经D.public_analysis白名单；不读Env win_offer、passed_win_rule/value来提供实际接口没有的特权评分特征。
- state追加固定77维：unseen27和counts_known1；memory.ever_fire及known共2；is_my_turn_known1、pending_tile_known1、pending_source_known1；8个已确认room数值及8个known标记；drawn_tile onehot27和known1。共867状态/86动作，hidden32。room数值按字段规范化到[0,1]（二元原值、FengDing/8、ZiMoJiaBei/2），非法值拒绝。
- 新view显式移除Env-only quote/pass-rule/dealer/opening/has_drawn作为直接特征；stage由合法菜单推导。保留公共drawn_tile及其缺失标记。所有新增字段缺失均有unknown语义，不伪造零概率。
- 物理库存只数本家手牌、物理river、公开meld，own mirror只计一次、quad实物4/结构3、已胡暗手仍占未知库存。pending rob仅在明确来源及kind时计公开虚拟第四张，普通Ron来牌不重复加到river。未知库存不可硬猜；counts未知保留native并报告，矛盾溢出拒绝。未见张数不是牌墙概率。
- memory只有`ever_fire:bool, known:bool`，由已经发生的公开Hu事件winner/from/zimo白名单更新，不从对手手牌或私有转账推断。新整局开始为False/True，已点炮后不再重复计首次fire；只有本家视角的公开memory进入网络。模拟公开暗杠等仍有实房观察缺口，不认证实房。

## 网络、先验与优化器

- 复用F._shapes/RMS-centered actor、tanh context/action交互、独立critic trunk、Adam/有限JSON。新schema独立；旧训练或生产loader不能静默接受。
- 零actor_out使确定性argmax等于native。固定native先验质量.92；其余.08先按非baseline动作的type组均分，再在组内均分，避免换牌组合数改变语义组质量。所有真实合法候选都有正支持；不把旧D.fixed_prior的强guard带入。
- 只提供完整实际合法候选，无padding参与均值；非法/重复/缺失菜单拒绝，输出只能来自该集合。训练允许合法Hu/Guo、自摸拒绝的实际discard/gang及所有开局/碰杠动作；生产人工胡确认不变。
- 三critic：未来净分/32线性头、未来首次Hu/fire sigmoid头。critic loss为每步均值`0.5 * [0.5*(Vnet-Gnet)^2+BCE(Hu,Ghu)+BCE(fire,Gfire)]`，G为精确未来MC增量和，事件G只能0/1。值不是已校准实战概率。
- Actor用gamma1、lambda.95逐头GAE，最后全局终局bootstrap0；合成`A_net+lambdaHu*A_Hu-lambdaFire*A_fire`，不另作优势归一化。PPO actor loss按episode平均步骤和；old probs/value/prior/候选和adv在batch内冻结，epoch禁止重跑native或重编码带随机性的输入。
- clip.2、最多8epoch、KL.02停止、lr.003、Adam .9/.999/eps1e-8、全局梯度norm上限5；无额外熵奖励。一个初始化seed1729，固定最终checkpoint，不挑最好seed/epoch。
- 初始dual Hu=1/fire=1，batch内固定；完整24局后按六场景等权训练均值更新`lambdaHu+=.1*(.8-Hu)`、`lambdaFire+=.1*(fire-.3)`，各截[0,100]。双变量只使用训练，不看开发或旧final。

## 轨迹、真实终局与六个场景

- 每步native一次，明确BH2/.5/8/RLoff，用`R.live_baseline_action(..., model=None, with_response=True)`取得最终含BH建议；不能复用旧model非None路径或profit_runner的缺BH入口。native前cold4，每次freshW50k/10k patchEnvTrue；sidecar编码/NN作用域不得改变下一native aliases/缓存语义。
- 每个本家决策至下一本家决策间，累计真实ledger净增量/32、公开首次Hu和首次Ron-fire增量；最后一个决策继续累计到真正全桌终局，包括本家胡退出后的退款/查叫等尾账。不得以本家首次Hu截断或把同笔钱重复奖励。全轨迹reward和逐头对齐最终净分/32、Hu、ever-fire。
- encoder/网络不接私有events/ledger；采集器从public Hu白名单更新memory，奖励与完整账本由独立外层负责。完整108逐步断言，winner退出后不再支付未来Zimo，但保留后续非Zimo结算。
- 场景为clear8/clear16 × passed_win none/until_draw/higher_until_draw；同source六场景永不拆跨集合，不能把192局当192独立来源。共享网络不输入source或场景编号；房规只通过已经确认的公开字段/合法菜单，未确认规则不偷偷提供oracle标签。六场景均是实验假设。

## 固定有限pilot与开发，不自动部署

- 意向训练来源5151000..5151031共32，先作metadata曝光检查；每source六完整场景，共192局，按source升序分8batch，每batch4source×6=24局。dealer=source%4，relative_hero=(source_index//4)%4，hero=(dealer+relative)%4。relative/dealer均衡。
- action RNG seed=15000000+source*8+scenario_index，网络初始化/优化seed1729；随机源只由采集器采样使用，绝不作为feature。每batch只采一个冻结model/dual；每局spawn fresh，2worker、数值线程1、2000步上限，无重采样或跳失败。case失败停整实验并保存原始证据。
- 首source六局先做保存结果smoke，不更新；独立核对后补齐batch0其余18局才首次更新；之后七个24局batch。保存init及8个更新后JSON和原始public/动作/账本、冻结prior/probs/value/feature records。不得在import/prepare自动启动对局。
- 实现前/运行前必须证明：公开字段白名单与schema桥接；零残差native argmax；正优势能在受控合成例跨先验改变argmax；非法动作不受支持；clipped loss/三头critic/RMS梯度独立有限差分；GAE与MC手算及净账本守恒；update不调用native/Env。不是只证明采样概率有变化。
- 训练结束后，用保存的训练公共候选/先验检查最终确定性argmax改动数，不重跑native、不读未来作特征。若梯度无效、实际argmax始终不变、奖励不对平或数据边界失败，判pilot机制失败，不为找好结果反复换初始化或启动开发。
- 只有机制通过才固定最后checkpoint，在意向新开发来源6251000..6251007的8source×6场景×(baseline+4relative_hero)=240完整局比较。开发只greedy、同source配对，先聚合4relative，再按8source共同bootstrap；不能冒称240独立样本。全四座和历史[6,8,8,7]/29均报告，native shadow噪声/所有臂保留。
- 开发逐场景报告Hu>=.8/fire<=.3/net29>=250和区间、各阶段提供/选择/实际argmax变化、梯度/KL/熵、逐笔收益分解及来源。训练/小开发通过不等于最终或实房通过；仍需更大新source和实战追踪。旧F03/F04/test73/final2001400均不读取、不调参。

## 实施分工与有限验收

- `public_ppo_encoder.py`/test：纯公开view、动作语义/合法菜单、867/86、库存/memory、阶段raw/native桥接及缺失语义。
- `public_profit_ppo.py`/test：新model JSON、残差group prior、三头forward/MC/GAE、冻结PPO/duals、独立有限差分与argmax跨越合成例；无Env/native调用。
- `public_ppo_rollout.py`/test：一次native和隔离、只public NN调用、公开Hu memory、逐步reward bucket与真终局，单局采集CLI但不自动启动。
- 根代理统一source合同/编号隔离、batch orchestration、saved独立奖励/模型审计和开发门控。先读审三模块与数学测试，再准备并运行pilot，不能以网络存在或单元测试冒称完成目标。

PPO出处为作者原论文：[Proximal Policy Optimization Algorithms](https://arxiv.org/abs/1707.06347)。它支持采样与多轮裁剪策略更新方法，不证明此实现或血战麻将可达指定指标。
