# V6 Task3 独立审查（恢复目标后的当前源码）

审查人：rl_environment。仅新增 diagnostics 审计脚本与报告，未修改生产或训练源码。本结论来自恢复任务后重新执行的检查，不沿用暂停前未完成的审查结论。

审查 source SHA256：`d3bc96213f2f80016ed511d1c506a845850d5b9f7776ea4de8e2a937e144dc50`。
规则指纹：`acfa4cb7bbe971bb213086d56070543f1289e9e0d0a996141e3479d576978e0e`。

核心算法、数据边界、回滚与评测隔离检查通过；未发现阻断学习正确性的漏洞。发现一项诊断统计字段命名问题，已单独报告主代理，见最后一节。没有据此宣称90%/25%目标达成或允许实战激活。

## 实际运行证据

执行 `python -m unittest tests.test_counterfactual_policy tests.test_counterfactual_runner tests.test_fast_shanten -q`：17项测试通过，21.125秒。包含有限差分、两侧剪裁、proposal期望、模型迁移、来源覆盖、reservoir均匀性、加速别名及异常恢复等测试。

另运行 `audit_counterfactual_task3.py`，原始公开结果保存在 `counterfactual_task3_audit.json`：

1. **真实 prior-dealin 吸收**：使用当前源码自然打完诊断seed59023，本家P3，在global_step40捕获已经存在的真实事件 `{type:hu,winner:0,from:3,zimo:false,value:2}`。没有注入假事件。之后teacher和alternative都跑至66步终局，整局标签均为 `[hu=0,dealin=1]`，故该样本点炮差值为0。两分支都通过环境终局物理/账本不变量检查。
2. **相同世界与续策随机状态**：两次 `run_branch` 接受同一snapshot对象，各自深拷贝环境；拦截 `random.Random.setstate`，实际记录恰好两次恢复保存的actor状态。相同续策状态SHA256为 `cd1e399218cc265a05e75193aa18ef275ef46df345c1a79bc1ed633d86d41eb6`。分支后原snapshot的events和wall未变。报告只输出公开历史事件和终局标签，不保存隐藏快照。
3. **主轨迹不受采样影响**：seed59020、P0，collection关闭与开启均49步终局、9条本家记录，完整主局summary及所有public records哈希完全一致；6个eligible状态。输出包无env/wall/hands/snapshot/rng_state。
4. **四进程采集**：59040—59043通过真实 `ProcessPoolExecutor(max_workers=4)` 运行；输出顺序与输入一致，seat为0/1/2/3，主局步数42/74/60/62，主记录数13/13/17/18，每局一个对比、两个完整分支；全部通过 `validate_training_result`。不把这些诊断局当强度结果。
5. **失败原子性**：分别注入来源漂移、第二次Adam梯度调用失败、worker pool失败。三种情况参数逐元素不变、无新增Adam状态、episodes=0、dual updates=0，尝试种子59020仍保存到曝光列表，并保留错误原因。迟发梯度失败发生于已完成首次梯度操作之后，验证的是完整回滚而非入口早拒绝。
6. **混合局长权重补验**：使用T=5与T=2的两个batch，K=1；actor梯度等于分别计算两局梯度再等权平均，actor对比权重比2.5，数值容差1e-12。批内长局不会被错误等权成一个采样状态，也没有把事件BCE的按状态平均误用到actor的按局归一。
7. **续训与评测隔离补验**：旧 `smoke-59000.json` resume被拒绝为`counterfactual source changed`；当前 `smoke-59010-efe5.json` 评测1001800被floor拒绝，评测59010被训练种子重叠拒绝，均未运行这些评测对局。

## 静态链路核验

- `play_game`先完成原局，再按record_index顺序生成分支。actor、reservoir、proposal使用三个独立本地Random，种子分别由seed/seat固定派生；进程没有共享可变模型或全局采样器。reservoir是标准Algorithm R，T增长后以K/T保留状态；仅入样时深拷贝，snapshot位于主动作采样后、env.step前。
- teacher rollout在抽alternative之前执行，teacher标签不依赖被选的j。两分支恢复同一环境和动作后续RNG；共同随机数不强求分支不同长度后还逐事件对齐，但各自边际续策仍是正确随机策略。
- proposal排除teacher，只在allowed中分配正概率，使用等权策略条件分布和均匀分布混合。更新权重为T/K/N乘old_p/q。teacher差值为零，不需要抽teacher。clip符号与两侧导数正确；old_p/q、终局差值和dual在epoch内固定；mean old||new KL超过阈值后停止后续epoch，并非声称硬KL上限。
- main轨迹的两个BCE目标保持整局二元hu/dealin；branch仅生成训练差值标签，不进入总体hu/dealin或dual统计。main/branch保存完整终局scores/ledger摘要，真实生成路径先执行env不变量检查。
- `observe`及teacher adapter只供给公开观测，candidate public_analysis白名单只保留公开候选数值。隐藏环境仅存在于worker局部snapshot；actor/critics不接收分支结果、对手暗手或牌墙顺序。
- 训练批次先验证全部结果再在副本更新；model提交在source二次核验后。模型save采用临时文件replace。source链覆盖srv/engine、模拟器/规则/adapter，以及counterfactual/fast_shanten三个新文件；显式v5 pretrained保留参数、dual权重、曝光种子、祖先来源，重置优化器/阶段计数；resume强制当前source一致。
- fast_shanten context同时替换模拟器与规则决策所引用的两份engine alias，finally恢复，所有座位都在同一加速环境内。精确向听不代表墙钟搜索完全确定：已有规则搜索仍有时间预算，执行profile对此做了声明。
- evaluate没有生成分支，pairs只包含原始完整对局；候选/规则对照使用交叉座位0/1，均值只计两个main games。来源漂移、训练seed重叠和评测floor检查生效。正式训练后的floor至少1001900；CLI默认1001800会安全拒绝，正式评测应显式指定尚未曝光的1001900及之后种子。

审查新曝光诊断种子：59020、59023、59040—59043；此外执行已有测试会再用已有测试seed58400/58403/1001800。没有运行正式1001900—1001999验证段。训练段可包含训练测试已曝光状态，独立验证段不得包含这些诊断种子。

## 非算法阻断：生成分支计数字段语义

`train`中的 `contrasts` 只在完整批次成功提交后累加，但checkpoint字段名为 `branch_games_generated=2*contrasts`。因此分支已跑完、随后梯度或结果校验失败时，已实际生成的分支会报告0。本次迟发梯度失败回滚测试显示该输出；真实worker在同类失败中也会有相同语义。

这个字段目前准确含义是“成功提交批次对应的分支数”，不是总实际生成量。它不影响训练目标率、actor权重、dual或曝光种子保存。建议最小改名为accepted_branch_games，或者另增generated计数并保留失败工作量；若暂不改代码，运行报告必须按成功接纳分支解释。未修改冻结源码，交主代理决定如何处理。

主代理已确认本轮保持冻结源码继续训练，不为诊断字段改名改变指纹；运行报告将该字段明确解释为成功接纳批次的分支数。此项作为已知非阻断边界保留，不要求中断或改源码后续训。
