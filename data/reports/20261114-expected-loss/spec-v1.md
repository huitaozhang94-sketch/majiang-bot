准备阶段完成，未生成78300..78363的实际预提交、未运行新游戏或拟合。新代码仅在本目录，52共享源与既有模型／策略未改。

只读证据：旧 `risk_labels.immediate_label` 已经返回所需 `gross_ron_loss`。它复制根环境、执行指定合法discard，对所有仍活跃且 `_ron_allowed` 的对手分别取当前 `_value(..., zimo=False, current_context)`，再求和。单位就是本环境原始score分；clear8/base1/cap32下每家最多32、最多三家，目标0..96。当前Ron中的海底／杠上炮等计分context由该函数沿用，但不含另一笔杠支付、未来自摸／查叫／花猪、未来损失或整局净收益。`y`仅是any-Ron辅助标记，新的训练目标显式名为 `target_gross_loss`，不除32、不当概率。

旧概率替换有可直接验证的通道差异：native C仍计算`.45*D + .55*min(1,3.2*I)`；当I、D都替成P=.1时，其合成值是.221，不是.1。这证明它没有保留校准概率恒等映射，不能仅凭此认定1000局失败的唯一原因。下一层若学score单位的条件平均gross loss，只考虑接S.loss_pressure，I/D保持原始relative risk；不应再乘一次public severity。attack的2×active付款人缩放另作独立配置，不叫whole EV。本轮不实现或拟合该模型。

固定采集为64个新source：78300..78363，每source仅一局all-current2bef baseline、clear8、dealer=seed%4、nativeBH2/.5/8、RL off。前48个source为train，后16个为calibration，不按行重分；2workers，每game新spawn，数值线程1。使用exact H贯穿阶段，生成baseline时每次policy fresh W(50k/10k,env=True)。仍有native墙钟预算与缓存profile限制，不冒称真实房规认证。

每game分两步，避免隐牌oracle的结构缓存间接影响后续baseline决策：先不调用oracle，完整生成并冻结逐步公开body／legal menu／executed action journal直到终局；之后新建同seed环境，只重放记录动作、不再调用policy，逐步重建公开payload及SHA、合法性、108张、零和，终局scores/winners/ledger/events必须精确一致。只有重放阶段才调用oracle。

所有实际discard阶段的unique legal discard都保留，包括当前有胡／自摸offer时仍合法的弃牌替代，并用metadata注明；不按baseline实际出什么或未来结果筛选。每根先算齐所有候选的public20，再调用任何private label；源env必须逐次pickle不变，oracle自己clone。`L.public_payload`和`canonical_state`供公开快照，`public_features`供原始20维，`immediate_label`只供标签。私手／墙／私有世界fingerprint、source seed、prefix、actor、step和Ron席损失均不进入model_input；model_input仅返回12base＋8公开扩展组成的x20。

行去重键是source_seed＋完整已执行(actor,action)prefix SHA链＋actor＋tile。重复同key必须public/features/targets全等，否则整批失败；相同public hash但不同prefix不合并。每source有独立public journal、loss rows、终局账本；父进程按source顺序合并并记录文件SHA、48／16分组、52源／sidecar/native与执行指纹前后检查。任何失败、非法、源漂移或hard-zero与标签矛盾使全部64无有效summary，不选择性保留或替换source。

3项toy检查GREEN：actual旧oracle多Ron8＋16返回raw24；更换私有损失只变target不变public20，且所有features先于任何label；固定48／16分组、完整prefix去重与冲突拒绝。只读源合同核验通过：64jobs、52source、20features；34个已知曝光／计划元数据未见78300..363重叠。全局检查只读预提交／曝光元数据，没有读取final2001400..1499的outcome或F03/F04。collector SHA `aa0d46864dbe8cb757fe41e3a43743637c1c2fe8e2265766ca674613ebcba0b9`；只读执行合同FP `c719774cc12479a9c0a20eb7ddd6e6673d37e6956345be96d8dcd0d295e77a32`。

供root审查后执行（本轮没有执行）：

```powershell
$env:OMP_NUM_THREADS='1'; $env:OPENBLAS_NUM_THREADS='1'; $env:MKL_NUM_THREADS='1'; $env:PYTHONUTF8='1'
& 'C:/Users/EDY/AppData/Local/Programs/Python/Python312/python.exe' -B -u diagnostics/20261114-expected-loss/collect_expected_loss.py --prepare-only
& 'C:/Users/EDY/AppData/Local/Programs/Python/Python312/python.exe' -B -u diagnostics/20261114-expected-loss/collect_expected_loss.py --run-precommitted
```

默认输出`baseline64-clear8-78300-v1`；prepare/run分离并重新查曝光，独占launch-lock拒重复。20-feature Poisson/quasi-Poisson mean-loss IRLS λ1只是后续暂拟方向，本轮无fit、无模型搜索、无策略接入。
