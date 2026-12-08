# 大牌路线保护的受约束整局对照

> **For agentic workers:** Use superpowers:executing-plans task-by-task. Implement independent files; do not change the frozen52 production sources.

**Goal:** 检验在清一色/七对路线保护中，何时可用更好的短窗进攻替代，同时保留逐家风险约束；不把公开评分差距当作实战提升。

**Architecture:** native每步仅调用一次并保留最终baseline（含BH2/.5/8）。新公开侧层仅在本家已清缺、14等效、仅合法弃牌、最优结构1向听、baseline也在同组且当前顺序窗口至少2摸时测量。对所有同向听候选完整测量，只有存在潜在路线保护时允许受约束替代；候选全部由当前公开信息选择，不能读取真实暗手/牌墙或seed。

**Tech Stack:** Python3.12；原H/W离线加速；严格公共RPC和L规范化；原V/D/I/S/route/CS；已核整数window_metrics，不拟合。

**Spec:** 本文件；动机报告`diagnostics/20261115-public-baseline-efficiency/train36-safe12-route-window-v1/README.md`。12根是原TRAIN36中的曝光诊断，不是最终成绩；7个替代分布6根满足旧CS短窗谓词，却全有潜在路线保护。这只是有边界的新实验假设。

## Global Constraints

- tree2befb4ea042ccd42ba6f3a181dd9ba8483505403273ed52a25165db676bf5d4b/manifest793873542bf0dfa0eeaefa0aea87adecf2aaabbc17af9dcabc9e89ab3731316c不改。
- 新目录`diagnostics/20261115-route-guard/`；不读F03/F04/test73/最终2001400。新开发seed3051700..3051731先查元数据重叠后事前冻结。
- 每source baseline全四座+四条单hero相对座0..3，hero=(dealer+relative)%4、dealer=seed%4。32source/160完整局、128配对；所有source保留，不重试/替换/删失。
- 房规clear8 FP027f940560208abf2366171dfdaf578c250dd15017fbf0551d98f8db33005b53；clear16及真实房规未认证，不作最终验收。
- 所有可胡必收、本轮不改变胡/过/杠/碰/交换/定缺。每个hero合格弃牌都可测，不沿用旧first-group配额。
- 每步native前清H._xiangting_cached/H._options/V._fan/D._exchange_choice；每native单独freshW50k/10k；每局spawn新进程，两个worker、数值线程1。actor只收public/基准action，不能收Env/seed。
- 只读stock物理四张、结构三张杠；赢家暗手占用及退出均保留。输入未知/矛盾拒绝，不补猜测。

## Frozen Candidate Gate

1. 当前route为QIDUI，或实际有效SPECIAL（未晚/未高威胁），或重算native flush_on（>=.55、双方候选存在、最多让3进张）；不从当局输赢选择阶段。
2. baseline及candidate同最优1向听；V.live_ukeire不低于baseline。风险使用原严格PF库存，每一家S.relative_risk、D.surface与I.wait-weight均不增加，S总pressure不增。
3. 原CS对所有同向听候选用共同两摸窗口，单次3秒上限，超时/不完整保留基准，禁止局部结果选牌。integer window_metrics验证所有路径副本。
4. candidate的两摸命中整数严格大于baseline、首摸活听整数不低于baseline；原raw fan_value不降（容差1e-12），不把它称现金EV。1向听当前wait mass均0，不冒称未来封顶价值已保留。
5. 如多项合格，按(hit integer, ready integer, raw fan_value, ukeire, -pressure, -tile code)字典序取最大。不存在则原样保留。明确这是实验性放宽路线保护，不宣称免费优化或人类概率。

## Review Focus

- native只调用一次；策略测量不能改变下次native缓存或公共输入；记录所有未干预前shadow差异和实际轨迹差异。
- route与独立flush_on不同，FAST也可能在flush保护；基准为BH之后的最终action，不以D中间pick替代。
- 满足短窗条件仍可能牺牲长期大牌/后续安全。完整净账本及曾Hu/曾点炮需同时评估。
- 非法/未完成/噪声整局不能静默删失；所有160结果完整才可出成绩，噪声独立列示但保留原样本。
- 历史相对权重[6,8,8,7]/29、bootstrap按source聚类，不能将128臂或多根当独立source。+250是可比29局期望，不是改写历史29局盈利。

## Tasks

- [ ] `offline_route_guard_policy.py`与test：先RED后GREEN；仅public测量、固定门槛、完整诊断/超时保基准；冻结SHA。
- [ ] `route_guard_wholegames.py`与test：新contract/schedule/exposure/prepare/run、native-once cold4 H/W、完整journal/terminal/event/ledger；前置source/test/helper SHA验证，无自动启动。
- [ ] 独立review与保存JSON checker（与driver/actor分离）：测试合法性/当前Hu保留、coldcache、rootstock、选择门槛、真终局与逐笔支付，以及首差异归因。
- [ ] root确认代码与检查器后，事前prepare160任务，跑第一source5局并独立核验，再跑其余155；首source不是选择试验，失败保留且不替换。
- [ ] 完整160独立核验后按32source出统计；净收益不升、Hu/fire不满足或噪声未解即拒晋级。三目标80%/30%/29局+250未通过不得上线。
- [ ] 有用组件才能更大新source、clear8/16独立最终验收和实际亲友场追踪；保留人工胡确认。本开发不部署策略。

用户已授权直接优化，无需再审批本离线工作。UI复盘页是独立展示改进，不作为策略强度证据。
