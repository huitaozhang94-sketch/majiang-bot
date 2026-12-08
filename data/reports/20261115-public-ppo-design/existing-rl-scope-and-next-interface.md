# 现有 RL 范围与全阶段残差 PPO 接口建议

2026-11-15，只读源码审计。未读本轮 288 局结果、check/holdout、私有状态或新胡过标签，未运行模型、策略、训练或对局。

**已有全动作 MLP 和 PPO 式更新，缺的是把当前公开状态、净分三目标和全阶段训练接成一致合同。不能把现状概括为“只有七特征”，也不应再从零造一个 MLP/PPO。**

| 实际实现 | 输入与算法 | 实际学习边界 |
| --- | --- | --- |
| `training/policy.py:extract_features/choose_action/reinforce_update` | 7 维线性打分、整局 REINFORCE；另有规则残差模式 | 主要改弃牌；普通模式只比较最小向听组，换牌/定缺/响应沿用规则 |
| `full_policy.py:encode_state/encode_action/_forward` | NumPy 单隐层 MLP actor+独立 critic，默认宽 32；state 790/action 74 | 已编码 discard/dingque/huanpai/peng/gang/hu/zimo/guo 八类；但 `distribution` 有胡就屏蔽全部非胡动作 |
| `candidate_policy.py` + `proximal_policy.py` | state 790/action 86；增加 12 项公开规则分析；RMS actor；v5 有 likelihood-ratio clip .2、最多 8 epoch、KL .02 停止 | 已是 PPO 式多轮裁剪更新；仍是胡/点炮双头、整局二元标签重复用于各决策，无逐步 GAE；仍强制收胡 |
| `counterfactual_policy.py` + `counterfactual_runner.py` | 复用 v5 网络/裁剪；每局默认 reservoir 选 2 个状态做真实续局对照 | 分支目标只有胡/点炮差，没有净分；仍继承强制收胡。runner 默认 `BloodBattleEnv(seed)`，不能直接当当前 observed-friend-v3 协议 |
| `profit_policy.py:encode_state/distribution/gradients` | state 798/action 87；净分/32 线性头+胡/点炮 sigmoid 头；公开报价/过胡记忆进入 state | 已允许胡/过；默认仅 win_choice，显式 `scope='all'` 才覆盖全阶段；当前是单次整局 AC 更新，没有接 v5 clipped PPO |

在 `training/*.py` 未发现 PyTorch/CNN/GRU/LSTM 实现。已有 root 局部 Q/回归器也不能等同于整局控制器。现有 790 维编码有本家牌、相对座位河/副露/定缺/赢家/分数、末四次弃牌、阶段/来牌/来源/墙数；却没有完整编码当前 room_options、dealer/opening、has_drawn/真实摸牌身份、pending_kind 等语义。profit 仅补报价和过胡字段。`_hist` 的截 4 不是物理合法性验证。

近期候选只能小修，首先是 sidecar 只准特定阶段/向听/路线且多重 guard，绝大多数动作直接回 native；这不证明全动作网络只能小修。旧全动作模型另受强 native 先验、强制胡 mask、稀疏终局信用分配和旧房规/编码限制。扩大网络本身不能解除这些边界。

## 建议的一个可实现接口

```text
forward(public_state, legal_candidates, baseline_index, frozen_teacher_public)
    -> residual_logits[N], V_future_net32, V_future_first_hu, V_future_first_fire
act(...) -> action, old_logp, old_value3, legal_mask, frozen_log_prior, public_sha
update(on_policy_rollouts, batch_frozen_duals, frozen_ppo_config) -> losses/KL/clip/entropy
```

1. **复用动作语义，更新公开合同。** 候选仍是八类的 type、tile 多重集、定缺 suit、gang kind、合法动作后的本家结构；变长候选逐项共享评分，用 ragged/padded mask。换三张保留重复牌数；碰/明暗补杠消耗不同；Ron 的 Guo 与自摸后的合法 discard/gang 分开，绝不伪造 Zimo Guo。候选来自当前明确规则的合法菜单，不先用“同最小向听/CS2 胜出”删掉防守、长期路线或开局动作。
2. **小 MLP 残差，保留一次 native 最终动作先验。** 共享公开 context MLP 与动作 embedding 交互打分，另接三头 critic；可沿用现有 RMS/零输出初始化。有限先验保证零残差的贪心动作等于 native+BH，合法替代动作保留探索支持；每步只调用一次原基线。PPO epoch 复用采样时冻结的候选、prior、old logp/value，不重跑带墙钟截止的 teacher。全局报价/过胡/房规必须进入 state，不能只作为会被动作减均值抵消的常量列。
3. **全阶段公开 state。** 相对座位牌张通道+公开事件序列/缺失标记，补齐房规、定缺、庄家14/真实 draw、pending kind、过胡阈值/假设、已胡者、杠来源与活跃付款者。物理 validator 先校河/已领取牌、own-meld mirror、quad 实物4/结构3、赢家残留容量；未知库存不硬猜，未见牌不等于牌墙。actor 与 critic 都不收对手暗手、wall 顺序、seed/source ID 或未来标签。先用 MLP，不以引入 CNN 作为必要条件。
4. **把 profit 三目标接到 v5 更新，而非复刻旧 AC。** 每个本家决策间累计真实净转账/32，以及首次胡、首次点炮事件增量；公开历史事件旗标区分已经发生的事件。三头预测后续回报，优势按 `A_net + λ_hu*A_hu − λ_fire*A_fire` 合成，dual 在 batch 内冻结。逐步 rollout/GAE 是新增部分；保留整局 MC 对照检查目标一致性。英雄胡后仍推进至真正整局终结，结清退款/查花猪等尾账，不把收胡时立即收入当整局净分，也不把净分裁成奖励正负号。

这是新 schema/encoder/rule/source 指纹的离线实验，旧模型不能静默改义或强行续训。先验证全阶段合法支持、零残差/native 一致、PPO ratio/梯度与奖励守恒，再按独立 source 做完整局评估；分阶段熵/改动作覆盖应单列。80% 胡、≤30% 点炮和同尺度 29 局估计净分≥250仍需分别验收，任何网络名称、局部 MSE 或训练收益都不能代替。未知过胡/清对倍率等继续用显式假设与敏感性报告，保持实战人工胡确认，不接生产。

源码定位均为本工作区 `training/` 当前只读文件；PyTorch 官方依赖与 CPU 可行性由 root 独立核验，本报告未作吞吐承诺。
