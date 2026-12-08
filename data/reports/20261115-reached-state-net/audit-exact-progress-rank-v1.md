# Exact公开排序独立审查

全部427个合格公开根通过：progress211、guarded216；独立Fraction复算2014个候选、9730条路径。定向5tests/9subtests已通过。

旧提议55，新提议45；变化10根。分类：{"qualified_roots": 427, "mode:progress": 211, "unchanged": 417, "old_proposals": 55, "new_proposals": 45, "top_set_changed": 12, "mode:progress_guarded": 216, "old_proposal_removed": 10}。

| 公开来源 | step | 旧提议 | exact提议 | 分类 |
|---|---:|---|---|---|
| seed2851513-progress-r3-public.jsonl | 22 | {'type': 'discard', 'tile': 20} | None | old_proposal_removed |
| seed2851513-progress_guarded-r3-public.jsonl | 22 | {'type': 'discard', 'tile': 20} | None | old_proposal_removed |
| seed2851515-progress-r0-public.jsonl | 13 | {'type': 'discard', 'tile': 6} | None | old_proposal_removed |
| seed2851515-progress_guarded-r0-public.jsonl | 13 | {'type': 'discard', 'tile': 6} | None | old_proposal_removed |
| seed2851517-progress-r0-public.jsonl | 28 | {'type': 'discard', 'tile': 14} | None | old_proposal_removed |
| seed2851517-progress_guarded-r0-public.jsonl | 28 | {'type': 'discard', 'tile': 14} | None | old_proposal_removed |
| seed2851523-progress-r1-public.jsonl | 15 | {'type': 'discard', 'tile': 17} | None | old_proposal_removed |
| seed2851523-progress_guarded-r1-public.jsonl | 15 | {'type': 'discard', 'tile': 17} | None | old_proposal_removed |
| seed2851530-progress-r2-public.jsonl | 14 | {'type': 'discard', 'tile': 5} | None | old_proposal_removed |
| seed2851530-progress_guarded-r2-public.jsonl | 14 | {'type': 'discard', 'tile': 5} | None | old_proposal_removed |

数学审查：direct Hu按copies*(pool−1)计数；延后胡按copies*整数outs计数，共同分母pool*(pool−1)。ready计数排除直接Hu，与冻结原CS源码定义一致。容差只验证保存float是否落在该整数格点附近，最终排序使用整数，不按容差选动作。独立有界分母Fraction重构、根时公开物理库存、全部candidate/path及aggregate核验均通过。

只读已保存公共根与路径，无CS/native/env或新局，不读取终局标签、不评估新策略收益。JSON逐根保存publicSHA、原journal/resultSHA、源码路径、全部候选的新旧rank。新guard决策未推断；新候选可能需要未保存的风险测量。旧实验与PINS保持不变。

None表示保留baseline。10次提议取消对应5个唯一公开根，每根在两模式各出现一次：此前两根概率差约1e−18，另3根在主概率完全相同后，仅靠ready浮点累加差胜出。它们的ready分别是0.13749999999999998与0.1375、0.1954022988505747与0.19540229885057475、0.17241379310344826与0.1724137931034483；重构后对应整数分子相同。progress旧25提议→20，guarded旧30→25；取消的旧提议中原记录实际选中分别5和2次，这不是新策略的选择覆盖或收益预测。

另2次只改变最高rank并列集合，均为2851503/r3/step15（两模式相同publicSHA 3ae3b00a77ed3e156bf2881e20cb38316d65938824121bbf6bae7f56a11592a8）：旧top为[10]，exact为[10,16]；baseline10仍保留，提议未变。因此top集合变化12次，提议变化10次。

保存值相对独立有理数重构的最大绝对误差：hit为1.6653345369377348e−16，ready为6.661338147750939e−16，均小于验证容差2.842170943040401e−14。条件outs格点间距至少1/107，远大于该容差，所以有效保存值的整数格点重构无近邻歧义。通过条件限定为当前冻结的完整两摸模型、同一根时unseen库存及其已保存正收益路径；不泛化到其他时间窗、后验墙模型或被省略路径的独立完备性证明。
