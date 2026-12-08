# 公开算法复核与本机试验边界

2026-11-15，仅研究与已有本机训练诊断；没有安装外部模型或调用第三方专家服务。

- [PPO 原论文](https://arxiv.org/abs/1707.06347)支持用保存行为概率对同一批经验进行裁剪策略更新；[GAE 原论文](https://arxiv.org/abs/1506.02438)讨论优势估计的方差与偏差。采用这些算法并不能保证在当前川麻规则上提升收益。
- [Suphx 原论文](https://arxiv.org/abs/2003.13590)包含全局奖励预测、训练辅助和运行时适应，但对象为立直麻将；它的评估结果不能移作本房间血战到底的胜率证据。
- [四川麻将 PPO2 工程](https://github.com/daydream-wjh/sichuan-mahjong-rl)确有换三张、定缺和27种牌的实现。本次通过 GitHub 插件读取了[实际训练脚本](https://github.com/daydream-wjh/sichuan-mahjong-rl/blob/master/sbln_learning/training_files/train_with_raw/train_ppo2_with_resnet18.py)（blob `c1218caaf4c3b3200fc26bcb20954c125db1005c`）：脚本配置一亿训练步、TF/PPO2，并包含形状或奖励设置。仓库 README 同时说明专家服务为内网地址、存档未公开，不能仅凭名字把它直接接入本机或认定更强。
- [TanyaoDojo 作者项目说明](https://github.com/twu3202/TanyaoDojo/blob/master/README.md)同时介绍立直与四川血战训练，使用相同发牌的四座轮换对照，并报告多个训练失败案例。作者强调对手基准、目标计分、数据多样性和测量噪声会影响结论；这些是作者自报，不是本机独立验证。它支持我们先查动作收益标签的信息量，不支持“换大网络或增加训练步数必然改善”的承诺。

本机固定192局试验已证实更新数学正常，却没有学出确定性动作调整。下一步按[预登记信息量小试](../../docs/superpowers/plans/2026-11-15-public-paired-information-pilot.md)，在同公开根、同采样未知世界下对比两种合法动作的完整后续净分、胡和点炮差异。只验证标签是否稳定，先不拟合；条件物理先验也不冒充已校准的对手策略概率。

本机历史29局的-108分和80%／30%／每29局+250目标仍分别保存；公开工程成绩、训练组件检查、模拟续局结果都不能代替真实房间验收。
