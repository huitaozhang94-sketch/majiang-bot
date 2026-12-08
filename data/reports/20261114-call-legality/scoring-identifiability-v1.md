# 亲友房评分独立审计：可冻结的分量与剩余假设

结论：已有证据超过“最大见过32，所以cap至少32”。原生房规直接打印“封顶5番、自摸加倍、对对胡两番”；低额结算加一次理论每家64、实际每家32的完整事件，在明确列出的乘法评分家族中，仅允许自摸翻倍后、每付款人封顶32。对对胡基值为4。完整房规尚未全部重建。

本次仅读取冻结历史结算、事件前公开动作及本地二进制静态常量；未读F04最终73条观测特征、未采样/训练/验证、未修改生产或旧共享源。

## 证据范围

29个完整明确亲友手局，79条去重HuInfo、80个赢家。一条是一炮双响，不能把同一放炮者合计支出当成单赢家倍数。

609B原始消息逐条独立核对：根数4i32@4；BeiShu4i32@20；主/附加胡型4u32@36/52；分数4i64@68。两套分数向量、打印、账本及根数全部一致。

[完整JSON证据](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-call-legality/scoring-identifiability-v1.json)保存80行、源行号、raw SHA、前100字节及公开动作回放。

## cap32与dui4的独立约束

[原日志L200098](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/source_snapshots/weile-bot.log:200098)和[L405440](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/source_snapshots/weile-bot.log:405440)均打印“13张 封顶:5番 自摸加倍 … 对对胡两番 … 夹心五 绝张加番”。

本地core.pyd静态常量中MAX_FAN的5对应“5番”；utils.pyd把byFengDing格式化为“封顶:%d番”。仅读取字节，没有导入或执行原生模块。文件SHA、偏移及片段在JSON。

| 事件与来源 | 旗标/根 | 实付 | 约束 |
|---|---|---:|---|
| [20:43:04 L248555](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/source_snapshots/weile-bot.log:248555)，根、接炮 | 0x80010000，根1，type2=0 | 2 | 一根×2 |
| [20:25:26 L224773](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/source_snapshots/weile-bot.log:224773)，对对胡+根、接炮 | 0x80010002，根1，type2=0 | 8 | 对对胡4 |
| [20:20:08 L216288](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/source_snapshots/weile-bot.log:216288)，对对胡+金钩钓、接炮 | 0x80020002，根0，type2=0 | 8 | 金钩额外×2 |
| [20:22:24 L219942](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/source_snapshots/weile-bot.log:219942)，清一色+根、接炮 | 0x80010004，根2，type2=0 | 16 | 与清一色4、两根×4一致 |

决定封顶的事件为[20:44:57 L252458](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/source_snapshots/weile-bot.log:252458)：

- P0自摸，对对胡+根+金钩钓；huType=0x80030002，根2，type2=0。
- 原始向量是[+64,-32,0,-32]，两家各付32。
- 按低额约束，未封顶每家为对对胡4×金钩2×两根4×自摸2=64。
- cap64/128会预测[+128,-64,0,-64]；cap32之后再自摸翻倍也会如此，均冲突。
- 赢家打印x64是两家付款合计64，不能把该打印本身当成“每家理论64”；理论数值由独立因子推导。

## 比较结果与精确剩余集合

家族限定：主型取最高、奖励相乘、根数累乘、自摸结算后按付款人封顶。因子域完整列在JSON；对对胡允许2/4、清对允许8/16、各奖励允许关闭/改变，caps比较16/32/64/128。

全部80赢家精确拟合仅两组：共同为dui4、金钩2、每根2、门清2、中张2、清一色4、七对4、海底2、杠花2、type2 bit0为2、自摸×2、最终cap32。两组仅清对基本倍率8或16不同。未命名主型bits 0x01000000/0x02000000/0x40000000分别需×2/×4/×2，名字不认证。

| cap/顺序 | 清对8错误数 | 清对16错误数 |
|---|---:|---:|
| 全部奖励后16 | 6 | 6 |
| 全部奖励后32 | 0 | 0 |
| 全部奖励后64 | 1 | 3 |
| 全部奖励后128 | 1 | 3 |
| 先32再自摸翻倍 | 1 | 2 |

自摸改加底1，错误22；关闭自摸加成，错误28。关闭门清/中张/绝张/海底/杠花亦产生冲突，详见JSON。

[20:45:02清对+根自摸L252701](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/source_snapshots/weile-bot.log:252701)和[00:06:40清对+根+中张接炮L375683](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/source_snapshots/weile-bot.log:375683)都付32：清对8时理论32，清对16时理论64被封顶。因此这两例本身不能认证清对必为16。

区分所缺事件：清对无根无额外奖励接炮，8对16；或清对一根无额外奖励接炮，16对32；或清对无根无额外奖励自摸，16对32。

零误差使用的是服务器已经给出的旗标。未知奖励的结构条件未重建；这不是可直接前向运行的完整房规评分器，也不是对任意非乘法服务器规则的唯一性证明。

## 绝张与unknown bit30

公开出牌/碰/杠逐步重放河和副露，碰/明杠移除被取走的河牌，补杠不重复累计旧碰，全部回放无缺失claim。

type2&1的9个赢家与公开第四张完全对应：8次接炮在本次来牌入河后公开4张，1次自摸在入手前公开3张；其余71个赢家均不满足，且不设此位。

[20:12:34 L202824](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/source_snapshots/weile-bot.log:202824)是平胡type2=1实付2。之前8筒公开弃牌L202009/L202114/L202335，本次第四张L202764。普通无该位平胡实付1。结合byHuJueZhangJiaFan=1，支持正常接炮/自摸绝张×2。9例公开来源完整列在JSON。

0x40000000唯一事件[20:42:38 L247698](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/source_snapshots/weile-bot.log:247698)为P1自摸5筒；此前仅[P0 L247047](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-all-friend/source_snapshots/weile-bot.log:247047)公开丢过1张5筒，无5筒副露。它在上述9个公开第四张事件里也全部缺席。因此不能把bit30命名为绝张，虽该事件需要额外×2。

## 新observed-subset profile边界

可冻结分量：dui4、cap32 after zimo、正常来牌公开绝张×2；清对8/16分别显式版本和指纹。庄家14另由opening独立证据负责。本profile仍保持room_certified=false。

已确认配置缺口：byKaErTiao=0但当前_pattern_of_decomp无条件认卡二条；byDuiDuiHu2Fan=1但基础dui仍2；byHuJueZhangJiaFan=1未接入。生产若只修standalone dui4和关闭卡二条，应显式传房规，缺省沿用legacy，不推导清对叠乘。

未证/不应顺便认证的组合：

- 清对8/16的根、中张、自摸组合的未封顶值；两个显式假设不得混成同一个认证规则。
- 龙七对/清七对/清龙七对/将对/幺九、一条龙及其多根/门清/中张叠加规则。
- 三个unknown奖励位的名称、触发结构和优先级；不能仅用事后服务端flag替代模拟器的结构判定。
- 抢杠绝张、杠上炮/杠上花与呼叫转移、返税、海底、天胡/地胡交叉时点及封顶次序。
- 开关已打印不等于支付语义完整复现；例如呼叫转移、擦挂、点杠花(多人)仍须各自覆盖。
- 杠支付已有明确待对齐差异：20:42:26明杠2万原向量[-1,+4,-2,-1]（L247424及L247428–247431）；当前env明杠仅点杠者付2。此项不在本次hu公式零误差范围，不应宣称整桌结算已等价。

新合同建议明确cap_fan=5与cap_multiplier=32的单位、自摸模式/封顶顺序、dui与compound参数、奖励开关、绝张的来牌计数时点。对旧dataclass直接加asdict字段会改变旧fingerprint，须保留原profile的序列化/指纹和全部旧标签。旧标签不能仅改metadata追认为新房规；规则纠正也不构成策略强度或真实盈利证据。

复现脚本：[audit_scoring_identifiability.py](D:/EDY_桌面/MAJIANG/破解/diagnostics/20261114-call-legality/audit_scoring_identifiability.py)。Python312以-X utf8运行；首次创建JSON，后续重新计算并严格比较冻结结果。独立复核exit0，日志scoring-identifiability-verify-v2.log。

