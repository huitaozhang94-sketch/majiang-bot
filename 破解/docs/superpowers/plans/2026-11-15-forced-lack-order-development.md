# 强制清缺顺序的双向整局消融

> For agentic workers: use executing-plans; independent policy/driver/checker files. User has authorized direct optimization without another design approval. No GUI/table/bot start/stop.

**Goal:** 检验合法清缺期间的出牌顺序是否影响对手碰胡、己方首胡速度和终局净分；不再仅调整已清缺1向听的稀少局面。

**Evidence:** routeguard开发32来源/160局已拒绝，9178步零执行漂移，但1338本家弃牌只改2次，均在他家已胡2人后；569次强制清缺未覆盖。见`diagnostics/20261115-route-guard/coverage-guard-bottlenecks-v1/中文诊断.md`。这只是覆盖缺口，不证明原清缺顺序有错。

## 冻结假设

原native `srv/decider.py`强制清缺分支计算profiles、综合threat和逐牌loss_pressure；threat>=.6才按最小pressure优先，低威胁按同张数量升序、点数降序。BH遇未清缺保留原动作。现在事前冻结两种相反方向，禁止依据本批成绩调阈值：

1. `safe_first`：在所有合格强制清缺帧按`(pressure, own_same_tile_count, -rank)`最小值出牌。
2. `early_risk_first`：threat<.6时按`(-pressure, own_same_tile_count, -rank)`最小值；threat>=.6保留原native。

复用原.6边界，不增加权重、花色偏好或基于将来结果的规则。pressure是相对模型评分，最高/最低不等于真实点炮概率；提前打较危险牌可能马上点炮或帮助对手碰牌，不能预称改进。

## 资格和公开边界

- 新目录`diagnostics/20261115-forced-lack-order/`。52生产源仍为tree2befb4ea042ccd42ba6f3a181dd9ba8483505403273ed52a25165db676bf5d4b，manifest793873542bf0dfa0eeaefa0aea87adecf2aaabbc17af9dcabc9e89ab3731316c。
- actor API只接strict public request、一次最终native baseline、固定mode。不得接Env、seed、隐牌、未来或结果。没有RL/训练模型。
- 接口`choose(public, baseline_action, *, mode, api=None)`，返回schema、mode、public_sha256、baseline_action、action、qualified_public_turn、selected_candidate、reason、measurements。`default_api()`须提供与native一致的D/V/S/CS/H/W别名给driver预核；测量本身不使用CS。可复用冻结routeguard的纯公共canonical/Stock/作用域，不能调用旧actor去选牌或修改共享API。
- 当前本家稳定discard/is_my_turn/current_player、has_drawn明确bool、pending_kind明确None、完整14等效、公开物理库存/赢家保留容量通过Stock.audit、全部定缺已知，且本家手中仍有缺门牌。
- baseline必须是合法弃缺；至少2种不同缺门牌才测。完整合法discard集合必须恰等于手中缺门不同牌。允许同菜单同时提供gang；只改原native已经选择的discard，不主动改杠、碰、胡或其他动作。
- canonical公开状态与原native一致；V.inventory必须等于严格Stock visible；原I.infer_all/S.loss_pressure/Defense.threat_level计算原分支所用的同一threat和pressure，所有值须有限。独立记录逐家风险及物理可行性。
- 先独立重建原分支排序，并验证其选牌等于最终native baseline。若不一致，停止该运行留存，不能把中间pick冒充最终baseline，也不能悄悄猜测修复。
- 本轮不改变换牌、定缺、碰杠、清缺后的任何弃牌或合法胡/自摸；当前可胡一律接受。手动胡确认及生产策略不变。

## 整局合同

- 意向新开发来源3151800..3151831，在prepare前扫描既有metadata去重；禁止读F03/F04/test73/旧final2001400或把先前曝光32来源当新验收。
- 32来源，每source1个四座native基准+两mode各4条单hero相对座0..3，共288完整局、每mode128相关配对臂。dealer=seed%4，hero=(dealer+relative)%4。固定两mode，保留全部source、臂及失败产物，不重试/补样/挑样。
- 每个actor每步native恰一次，最终baseline含明确BH2/.5/8、RLoff。native前cold4LRU，native每次freshW50k/10k patch_environment=True；候选测量H/W scope须还原aliases，W不得patchEnv，下一native再cold4。
- source/依赖/actor/driver/checker及测试SHA在事前合同冻结。每局spawn新进程，2workers，数值线程1，2000步上限，逐步108物理与环境断言、真终局、四座完整账本事件/公开journal/launch留证。不能在import或prepare自动执行对局。
- 房规仍clear8 FP027f940560208abf2366171dfdaf578c250dd15017fbf0551d98f8db33005b53；自摸加番、cap32子集，非实房完整认证。
- 先固定首source9局smoke，独立saved JSON certificate绑定原9份result/journal/launch和precommit/execution fingerprint/checker/test SHA；通过后才其余279。无失败重跑入口。
- 两mode分别按32完整source计算全四座及历史相对权重[6,8,8,7]/29；2000次固定source bootstrap，四座先聚合；同时保留native shadow首差异、零改牌却轨迹漂移等噪声，不能过滤后报收益。
- 三目标Hu>=.8、ever_fire<=.3、expected_net_per29>=250。288开发局不等于最终独立验收；即使点估计通过，也需更多全新来源、clear8/16和亲友房实战追踪。未达到不得部署。

## Tasks

- [ ] policy+toy tests：public-only、两排序/边界/tie、原baseline重建、所有非资格动作保留、库存/非法拒绝、scope恢复；无新游戏探测。
- [ ] driver+toy tests：288固定调度、9/279分段、source闭包/checkerpins、一次native/cold4及不可重跑留证。
- [ ] 独立saved checker+tests：资格、当前胡保留、排序、库存/ledger/retirement、每mode128首差异及32source统计；明确测量source-bound限制。
- [ ] 根审查与合并测试通过后才prepare；smoke保存核验后继续279；独立全批统计，不中途择优。
- [ ] 两mode完整结果均纳入开发复盘；下一训练只能使用明确的训练划分，不能以本批当最终验收。
