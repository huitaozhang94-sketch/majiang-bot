# 脱离原生先验的公开策略预训练

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Complete inline, then one independent review.

**Goal:** 建立可独立选全阶段合法动作的学生策略，为更多净收益强化训练提供起点；最终仍需同等29局净分>200、同源点炮不增及实战／UI验收。

**Architecture:** 先对已验TRAIN64原生主局的所有行动者公共帧做行为预训练。不运行原生建议、不使用teacher-selected输入或原生prior；teacher仅是loss的标签。保留来源分组和全部阶段。模仿准确率、策略变化及速度均不是盈利证明，模型不发布。

**Tech Stack:** Python3.12/NumPy，固定原F全动作公开基础编码、E的纯公共菜单／库存规范化、M的37维定缺材料。新代码只在`diagnostics/20261115-public-student/`，52生产源码不改，不安装依赖。

**Spec:** `docs/superpowers/specs/2026-11-15-net200-current-goal.md`及本文件。

## 读取新编码／teacher标签前固定

1. 只用5353000..5353063、scenario0的64个原生main-public.jsonl，绑定完整独立证`473ebbcb…db1165`。每行每个actor只能看到该actor当时的public。只取真实baseline_shadow；强制首动作无shadow行不补标签。本批原主局本身没有强制干预。不得读F03/F04/test73、最终测试或新验证来源。
2. 前48 source拟合、后16 source为已曝光内部检查，整源不拆；两个集合各自相对庄位平衡。全阶段编码按teacher-free input hash在source内去重，相同输入但teacher冲突使整批失败，不挑标签。所有单动作行保留，但不用于梯度，另报非单动作准确率；source等权，来源内非单动作帧等权。
3. 输入仅严格public+规范化合法菜单。复用E._menu/_view的四张物理库存、抢杠虚拟张、赢家暗手占用与room-known掩码；未知库存不能学习或自造零。状态为F790+库存28+E尾47+公开过胡9+庄位5=879维。过胡规则none/until_draw/higher_until_draw/unknown四槽、已过值/32、是否有值、值字段已知、has_drawn值/已知；庄位相对四槽+已知。
4. 动作为F74+定缺37材料及flag38+真实after手牌pair_units/quad/max_suit三材料+所涉单牌五处未见份数与顺子伴张支持六材料=121维。后手短牌只叫材料，不冒称完整七对向听。非定缺的37槽全零；不含teacher flag、rule score、teacher analysis、未来／seed／来源／终局标签。输入散列和预测API不接teacher参数。合法Hu/Guo均保留在菜单，学习层不暗中强制Hu。
5. 学生为共享64隐单元tanh动作评分器：`h=tanh(XWs + AWa + b)`、`logit=h·v`，分组softmax。没有原生先验、teacher索引或原生调用。初始seed45202511，Ws/Wa按输入维缩放高斯，v按0.01/sqrt(64)高斯，b零。
6. 唯一训练：source等权交叉熵，L2=0.0001（Ws/Wa/v、bias不罚），Adam学习率0.003、batch64、固定20epoch，每epoch按seed45202512的同一生成器洗牌；梯度全局范数截5，Adamβ=.9/.999、ε1e−8。无网格／早停／按检查挑轮次。保存初始和固定最终模型、每轮训练loss/准确率、更新数与参数差，全部检查在最终模型SHA写出后才开16源检查标签。

## 实施与检查

- [ ] TDD纯编码／评分／交叉熵梯度：无teacher输入、动作顺序不改变排序、四张两对、公开库存不返池、Hu/Guo可比较、finite difference、toy loss下降与JSON完整性。
- [ ] 单次只读构建teacher bank及precommit，记录source hash/排除/重复/每源每阶段计数和字节散列；无Env、native、私有快照、拟合或模拟。
- [ ] 独立审查编码与数据、冻结source后唯一实际20epoch预训练；禁止运行中改参数或源码。
- [ ] 最终固定模型开内部16源检查；按非单动作、阶段、Hu/Guo、开杠等分别报告错误，记录是否有确定性选择变化。若模仿不可靠，不发布或宣称盈利。
- [ ] 若机制可靠，再另行冻结完整净收益训练及全新来源对照；目前不保留新种子、不执行新游戏、不宣称200达标。后续Hu／过的收益、对手可能顺子风险、付款时间和终局净分仍是全目标，不能以模仿替代。

用户已经授权直接优化实施，本计划不要求重复审批。360处理仍待用户选择，本工作不启动机器人或绕过防护。
