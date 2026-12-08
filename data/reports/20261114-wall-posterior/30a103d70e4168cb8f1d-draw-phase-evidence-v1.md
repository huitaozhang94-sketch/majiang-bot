# 30a103d70e4168cb8f1d：真实摸牌后可自摸，菜单未同步

结论：这是F01真实摸入8筒后完成胡牌的状态，不是碰后未摸，也没有证据表明C建议了协议禁止的胡。仅凭原请求available只有discard，将它称为生产非法动作是不正确的。

绑定来源为[decide_20261113.jsonl第2640行](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/source_snapshots/decide_20261113.jsonl:2640)，时间20:16:33；公共hash为37100797705742f018a1727e01ef3a45cd7b0204486b867da74098f5d5d01fe9，与研究根完全匹配。

原字段：my_index=1，is_my_turn=true，drawn_tile=8筒，ownmelds=[]，won_players=[]，game_over=false；has_drawn与pending_source缺省，pending_tile=null、pending_actions=[]。缺省has_drawn不能改解释为False。原AI响应当时已经是zimo（revision efe5d3343aa9a3f8），不是本轮override才产生的动作。

证据链来自同一F01原生日志：

1. [L210049](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/source_snapshots/weile-bot.log:210049)为此前13张自家手牌。
2. [L210055–210060](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/source_snapshots/weile-bot.log:210055)：type36/msgId34接收；SendCard明确P1摸8筒，HAND-TRACK到14张，与该请求手牌逐张吻合。
3. 当前14张可明确拆为：4万一对；789万、123筒、678筒、789筒。没有定缺条牌。此窗口没有P1碰、杠、弃牌或再次摸牌。
4. [L210311](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/source_snapshots/weile-bot.log:210311)在20:16:36已打印Available actions=['hu','pass']。
5. [L210315](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/source_snapshots/weile-bot.log:210315)在20:16:37有type39 SEND，msgId仍34。
6. [L210323–210334](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/source_snapshots/weile-bot.log:210323)明确服务端接受P1自摸8筒：609B HuInfo的actionType4、seat1、card0x28及分数向量[-4,+12,-4,-4]均独立核对。

type39发包只有header，不能据此还原其body或判断谁点击；成功自摸由后续服务端203确认，不是由AI建议反推执行。

研究处理：保留原请求、菜单及shadow原status不变，新增这个来源sidecar；该根不属于未胡阶段的弃牌策略比较。C合法收胡时S.ready_value调用0次是正常早返，先前唯一attack tie细分亦不能当非胡阶段最终弃牌改变证据。无需为此改生产自摸判断，更不应对当前活跃正式源码加菜单缺失即否决的补丁。

[机器证据](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-wall-posterior/30a103d70e4168cb8f1d-draw-phase-evidence-v1.json)包括源行、字段presence、行文本hash、独立手牌拆解及raw确认；[复核脚本](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-wall-posterior/audit_30a103_draw_phase.py)执行exit0。未重新运行C决策、游戏、训练或正式种子，未使用F03/F04特征或未知对手暗手，未修改共享源码。

