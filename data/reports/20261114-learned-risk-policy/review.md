风险模型离线介入代码已准备，未生成正式预提交、未运行78200..78215，也未读取这些种子的结果。只新增本目录文件；52共享源、选定模型、旧formal四文件及旧payer源码未改。

`learned_risk_sidecar.py` SHA `fed50fa19a6826b9fff159df6b8b3a8a696f4e5e9d165f9ec04dcbfdec078085`。
`learned_risk_development.py` SHA `96f7ca8b3fb9011080475fcabaa1c9103d7743890647f553baa0dc9b731b08e1`。

API为 `risk_override(strategy, model, features, risk)` 以及公开actor `public_actor(body, mode, live_action, strategy, waits_context, model, features, risk)`；mode只允许None／risk_only／combined。actor不接收env、seed或label。模型加载固定 `original12-model.json`，SHA `3ed8b7888aca674a467ae26b3ea078640bf08d08eb71562160ea0faf88ea3eec`，features顺序12维及训练78100..111／calibration78112..115显式验证；没有打开risk_rows或重新拟合。

临时修改四个通道：S.loss_pressure、I.deal_in_risk聚合表、D.danger_table聚合表、Risk.features原始通道guard。I/D聚合表均输出同一模型P(any legal Ron)；D.per_seat=True始终原shape／原值，绝不把anyP分给某一家。S先在原I/D guard下取得原严重度，再输出P×原各对手公开severity最大值（空时1）。details只有simulated_any_ron聚合项，明确不是净EV或实战概率。

候选组必须满足明确room FengDing5／ZiMo2、my_index等于state.my_index、公开库存verified、候选均在当前本家手牌。任何未知／提取错误／非法候选／非有限预测整组返回原函数结果，不部分替换。物理hard-zero强制0。Risk.features本身、每次public_features和predict均进入原始I/D深度guard，避免模型输入raw_risk／surface使用自身预测形成反馈。四函数以及combined的第五个payer ready函数finally完整恢复，只支持一个owner线程；不同game使用独立进程。

保留原candidate生成、路线、guard与胡牌优先，不激活calibrated_risk_v1及其speed裁剪。native C原有I/D非线性混合仍保留，因此它最终的danger不能再叫纯P_any。combined仅另用已冻结payer helper db2a115f…，将ready_value×2×active；这是启发式权衡，不是校准净收益。baseline已选HU/ZIMO直接保留，不引入学得过胡策略。

固定144 development：16个新seed78200..78215，每seed 1 all-current2bef基线＋4相对hero risk_only＋4相对hero combined，clear8、庄位seed%4、workers2、fresh-spawn/game、数值线程1、native BH2/.5/8。两候选各16seed整簇，同座配对，relative6/8/8/7加权，分别给baseline／candidate／delta CI，不池化候选或把144当独立样本。80/30/+250只列development点目标，不认证最终达标；分类AUC不是游戏曾胡率。

与payer pilot相同执行配置：game-long exact H，policy每次fresh W(50k/10k,env=True)。hero先未patch shadow再patch调用，模型未起数值作用时仍可能因多一次调用／暖缓存／deadline产生不同动作；这类改动作单列。驱动记录每通道calls／guard passthrough／predicted／unknown／fallback及numeric changes。全量保存逐actor公开journal、模型与源SHA、ledger/events、net/hu/ron-fire，每step严格legal／108／零和／账本；首次公开prefix／action差异作数值hero、noop timing或opponent noise诊断，不删seed或重加权主指标。

验证：9项sidecar检查＋3项driver检查GREEN。包含真实PF库存hard-zero、actual original12 x_base在上下文内外精确相同、未调用S时I/D已介入、per-seat不变、wrong acting-seat三通道整组fallback、异常恢复四函数、两组合模式与Hu保留、144排程和16簇统计。只读52源2bef／模型／144合同核验通过，policy FP `4c4bef159e38604952cfe7857b327c35342c1102963e1089372c4fe3955feebf`；只读检查31个已知曝光／计划／reservation元数据，无78200..215重叠。该次核验时输出目录尚不存在；本agent未创建预提交或启动game，root随后可自行预提交。prepare/run仍重查。

准确CLI（仅供root审查后执行，此处没有执行）：

```powershell
$env:OMP_NUM_THREADS='1'; $env:OPENBLAS_NUM_THREADS='1'; $env:MKL_NUM_THREADS='1'; $env:PYTHONUTF8='1'
& 'C:/Users/EDY/AppData/Local/Programs/Python/Python312/python.exe' -B -u diagnostics/20261114-learned-risk-policy/learned_risk_development.py --prepare-only
& 'C:/Users/EDY/AppData/Local/Programs/Python/Python312/python.exe' -B -u diagnostics/20261114-learned-risk-policy/learned_risk_development.py --run-precommitted
```

默认输出 `diagnostics/20261114-learned-risk-policy/development-clear8-78200-v1`。无通用seed／模型／worker／规则参数；独占launch-lock防重复，任一失败使全量无有效summary，不补跑或替换seed。
