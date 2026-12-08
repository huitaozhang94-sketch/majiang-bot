# 64局实际模拟轨迹训练标签采集

2026-11-14。两个唯一作业均有效退出0，并经严格 `load_many` 验收：64个模拟来源游戏、63个实际贡献标签的游戏组、399个公开根、662个主终局分支。数据全部为训练角色，没有读取历史 F03/F04、验证局或 test73，也没有在本任务拟合模型或发布生产策略。每根只有**一个实际模拟隐藏世界**，不是 MC16、公共状态期望收益或实战校准概率。

| 作业 | source game seeds | roots | 主终局分支 | 主分支转移检查 | wall 秒 | CPU 秒 |
|---|---|---:|---:|---:|---:|---:|
| smoke，exec6641，exit0 | 76100–76103 | 26 | 45 | 1,714 | 30.869 | 29.500 |
| remaining，exec11858，exit0 | 76104–76163 | 373 | 617 | 20,339 | 421.420 | 403.297 |
| 合计 | 76100–76163 | 399 | 662 | 22,053 | 452.289 | 432.797 |

合计21,391次主分支 baseline 决策。转移检查数不包含完整来源游戏本身和逆序重复分支的额外检查；各执行器保留每步108张守恒、零和及账本检查。规则是显式 peng-v2 实验规则，不声称已认证亲友房计分。

## 公开选择和覆盖

每座固定选择 discard 阶段第3、7次，最多每局8根。先打完所有来源 baseline 游戏、固定根身份，再采分叉标签；不按最终输赢、实际隐藏结构或标签优势选根。同一根的 baseline 与 top2 公开合法候选共用实际隐藏牌、墙顺序、过胡记忆、杠上下文和历史账本的克隆，后续所有座仍只看本家及公开观察执行 baseline。

| 覆盖 | 根数 |
|---|---:|
| 尚在清缺 / 已清缺 | 206 / 193 |
| 只有1 / 2 / 3个不同候选动作 | 153 / 229 / 17 |
| 第3 / 第7次 discard 阶段 | 240 / 159 |
| seat0 / seat1 / seat2 / seat3 | 97 / 105 / 102 / 95 |

662条主分支中399条是 baseline，263条是不同候选，不能把它们当作662个独立游戏样本。153个单动作根仅可提供该动作的绝对后续价值，不能产生动作排序证据。

512个预定回合名额中，399个采为根；公开跳过合法胡菜单2个、已有任意公开杠43个、baseline 非弃牌4个；其余64个预定回合没有到达。不补选，没有为了得到多动作、非零优势或好结果重新挑根。`complete_structure_outside_advantage_support` 跳过数为0。seed76135因公开筛选没有根，仍保留为已模拟、已曝光的训练来源游戏；模型分组单位是实际 source game，不是固定的 collector cohort 字段。

## 标签和执行身份

`world_targets[0].actions` 保存各动作此刻之后的净分增量、胡和点炮指示。`target` 与 `minus_baseline` 保存候选相对 baseline 的三项差值。胡/点炮只扫描 root 后事件；保留原账本以处理未来杠退款等结算，不能混称整局之前没有点炮。完整暗手和未来墙不写入 `public_root`，仅在 label metadata 保存世界指纹。

当前 source SHA 为 `402327708e3dc009a16e67c37724acf2a95cf4ce8932e379b65c821bb90464a0`，包含 root 冻结后的离线暗杠来源适配。collector SHA 为 `b432852f3ea334c85b211970e42617cb0cdf379514c670d164922b6215cecceb`。新标签不追认为修复前 source 的结果。

执行 profile 是 `actual-sim-baseline-paired-discard-cold-waits-v1`：单进程、单线程、显式 fast_shanten，及 helper SHA `07ebc70ae03d8d07414ba8bc9606fe125a0134a58e515104b1060aef71ce74dd` 的 fast_waits。每分支新建空 waits/hu 缓存 context，其他向听、V._fan 等缓存仍可暖。每已知 engine 上限50,000个布尔条目和10,000个听牌条目；没有测量本次进程峰值内存。模型实际标签合并保留两个原 job 的独立 seed-plan 执行指纹，不能把派生 manifest digest 当作任一原始指纹。

每个作业最先的2个多动作根逆序重跑全部动作，共8条重复终局分支，观察到轨迹和三项终局标签差异0；重复分支不增加 world 或 sample 数。这仅是4根的顺序敏感性诊断。墙钟截止、其他缓存和负载仍可能影响固定算法的后续动作，不保证一般严格可复现。

## 验收与交付

采集前5项独立 contract 检查已 RED→GREEN。smoke 后逐文件 SHA、计划、固定根身份、公开字段、来源 seed、配对世界和目标差值检查通过；36份既有预案/manifest/曝光 metadata 中未发现剩余60个 seed 的登记冲突。workspace 固定曝光登记现将64个来源 seed 全标记为 completed/train。

全量结束后由独立严格 loader 对两个原 manifest 执行 `load_many(..., expected_kernel_source=...)`，核对完整来源游戏、根集合、文件/公开哈希、角色与 seed、合法候选、成对世界、绝对标签及差值、重复分支和汇总。验收退出0，未删除或修写任何原始标签，也没有将无根游戏补成训练样本。

原始作业：[smoke manifest](smoke-4-train-76100-v1/manifest.json)、[remaining manifest](remaining-60-train-76104-v1/manifest.json)。验收：[collector-final-audit-v1.json](collector-final-audit-v1.json)、[smoke-postaudit-and-reservation-v1.json](smoke-postaudit-and-reservation-v1.json)、[source-game-exposure-registry.json](source-game-exposure-registry.json)。入口：[collect_actual_sim_labels.py](collect_actual_sim_labels.py)，严格适配：[load_actual_labels.py](load_actual_labels.py)。原始日志完整保留。

这批数据可用于按 source game 分组的训练与留一游戏诊断；同局根和候选相关，一个世界标签含较大偶然性。它没有提供新候选80%胡牌率、30%点炮率或250分目标的验证证据，后续强度必须由独立游戏验证。
