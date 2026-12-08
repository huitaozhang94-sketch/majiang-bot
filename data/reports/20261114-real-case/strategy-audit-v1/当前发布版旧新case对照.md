# 当前发布版旧新case对照

**优先级摘要：**历史9次自动防守退听在当前发布版条件回放中均已保活听，3组碰/杠比较基线问题也不再退听。人工指定清筒的取舍分开记录，未据此证明新增实存错误。优先继续验证胡/过的真实净收益学习，不把历史缺陷重复列成当前待修项。

回放版本：`c24c5b89ad0b33ec`。逐文件核对发布manifest一致；仅直接调用`decider.decide_state`，未HTTP调用、未设diagnostic=True、未操作游戏。保留当时人工控制并关闭RL；每case重复3次检查动作稳定性，重复不增加独立历史样本数。

|时间 / case_id|旧建议及听口|当前建议及听口|当前结论|
|---|---|---|---|
|20:19:28 [6c702d8f30550374f54c](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/training_observations.jsonl:168)|打2万；活口0|打3筒；1万(0未见)、4万(4未见)|当前保留活听|
|20:34:20 [0667dde21977ed0227b1](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/training_observations.jsonl:367)|打3万；活口0|打8条；4条(0未见)、7条(1未见)|当前保留活听|
|20:34:25 [0c3404cb77ea1983455c](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/training_observations.jsonl:369)|碰8条；碰后打Tile(tiao,6)：向听1→0，活进张3|碰8条；无活听/非弃牌|当前前序动作，后续另列|
|20:34:27 [cf941cbc9c5b04ac7fff](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/training_observations.jsonl:370)|打4万；活口0|打6条；3万(1未见)、6万(2未见)|当前保留活听|
|00:14:26 [0520e53fc7d5a4306989](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/training_observations.jsonl:804)|打2万；活口0|打7筒；4筒(3未见)|当前保留活听|
|00:14:58 [ea9c3d3a79adc90f4fcf](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/training_observations.jsonl:815)|打8万；活口0|打4筒；7万(3未见)|当前保留活听|
|00:15:53 [b3a7762d84a6c75e0733](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/training_observations.jsonl:835)|打4万；活口0|打8筒；5筒(2未见)|当前保留活听|
|00:29:07 [14f538262d7877a7f99c](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/training_observations.jsonl:1030)|碰1万；碰后打Tile(wan,5)：向听1→0，活进张6|碰1万；无活听/非弃牌|当前前序动作，后续另列|
|00:29:09 [4baeb73b3fa27c7b134a](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/training_observations.jsonl:1031)|打7条；活口0|打2万；4万(3未见)、7万(2未见)|当前保留活听|
|00:29:13 [96e6a5d1568eac943a5e](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/training_observations.jsonl:1034)|打9条；活口0|打6万；8条(4未见)|当前保留活听|
|00:29:23 [60683bfcd8ceead4e259](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/training_observations.jsonl:1037)|过；杠后向听0→1，破坏当前进度，不杠|过；无活听/非弃牌|当前前序动作，后续另列|
|00:29:26 [ad9c7f51d9601cd3c917](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/training_observations.jsonl:1038)|打7条；活口0|打6万；5条(1未见)、8条(4未见)|当前保留活听|
|00:36:05 [d063aaff716eeeac600f](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/training_observations.jsonl:1125)|打3条；活口0|打3条；无活听/非弃牌|仍弃活听（保留原人工路线）|

d063aaff716eeeac600f的人工路线控制完整恢复后，当前仍打3条，解释为“人工指定清一色·筒，优先清杂色并保留目标门结构”，manual_plan.status=active。原公开阶段为本家可弃牌、余47张、14张暗手、无副露，原请求人工清筒仍有效。首轮脱敏控制对象缺scope_id曾触发保护等待，具体理由是“人工路线缺少有效的本局标识或选择版本，请重新选择”；这是对不完整回放输入的正确保护，不是服务端新缺陷。本报告最终回放保留冻结原请求的scope_id/generation，不修改公开牌面或人工路线。

## 三处比较基线的当前回放

- [0c3404cb77ea1983455c](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/training_observations.jsonl:369) → [cf941cbc9c5b04ac7fff](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/training_observations.jsonl:370)：碰牌理由用保活听弃牌作基线，后续建议改为弃活听；后续公开快照中原保听选项仍有活口。当前前序建议{'action_type': 'peng', 'tile_label': 'Tile(tiao,8)', 'reason': '碰后打Tile(tiao,6)：向听1→0，活进张3'}；历史后续快照当前建议{'action_type': 'discard', 'tile_label': 'Tile(tiao,6)', 'reason': None}；该后续快照已保活听。
- [14f538262d7877a7f99c](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/training_observations.jsonl:1030) → [4baeb73b3fa27c7b134a](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/training_observations.jsonl:1031)：碰牌理由用保活听弃牌作基线，后续建议改为弃活听；后续公开快照中原保听选项仍有活口。当前前序建议{'action_type': 'peng', 'tile_label': 'Tile(wan,1)', 'reason': '碰后打Tile(wan,5)：向听1→0，活进张6'}；历史后续快照当前建议{'action_type': 'discard', 'tile_label': 'Tile(wan,2)', 'reason': None}；该后续快照已保活听。
- [60683bfcd8ceead4e259](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/training_observations.jsonl:1037) → [ad9c7f51d9601cd3c917](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/training_observations.jsonl:1038)：过补杠理由是保护0向听，3秒后同手牌同副露却建议打7条退听；仍可打6万保5/8条共5张未见。当前前序建议{'action_type': 'guo', 'tile_label': None, 'reason': '杠后补摸前向听0→1；补摸直接胡0张、恢复活听11张（公开未见不等于牌墙），暂不杠'}；历史后续快照当前建议{'action_type': 'discard', 'tile_label': 'Tile(wan,6)', 'reason': None}；该后续快照已保活听。

这些是相同公开快照的条件回放，不是重新执行整局。若前序动作改变，历史后续状态不保证仍会出现。动作改变或保听均不能证明该历史亏损会减少，也不生成任何反事实收益。

当时人工指定清筒的弃活听与AI自动防守问题分列；保留用户明确路线所产生的取舍，不能直接当作自动策略尚未修复。
