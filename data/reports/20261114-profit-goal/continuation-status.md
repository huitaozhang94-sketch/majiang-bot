# 01:40 附近继续状态

## 05:42 更新（最新，当前无计算作业）

- N首次offer全对局唯一20877已terminal exit0，67.46s，fresh2001100..1131共160game/9602steps，全108/零和/合法菜单/52源与model保持校验passed。目录artifacts/rl/actual-win-q/v1/first-offer-validation-2001100，result.summary/independent-verification已存在，中文报告agent正在收尾。
- all4候选HU70.3125%vsbaseline72.65625、fire39.0625vs35.9375，net paired−.1015625 CI[-.4375,+.203125]；historical29seat HU70.3664vs73.4914、fire37.8233vs33.8362，net paired−.1616379 CI[-.568966,+.206897]。未证明收益优势，继续不部署，不达80/30/29net250。
- 93首次机会93模型比较，73accept20decline（全是普通ron Guo），20实际动作改动，17后续offer均baseline，support rejects0。93个介入前prefix完全一致；108零改变games全terminal+publictrajectory一致；candidateHu<=base/fire>=base理论反例0。总少3HUgame、多4firegame，拒胡没有样本外净收益证据。主结论：不能把搏自摸当提升曾胡率的手段；要提高HU80主要优化beforeHu换牌/定缺/route/进攻效率。
- root已更新人类总报告训练与发布进展.md及本状态。N model94be / source607826 / module d570 /52snapshot e9a1保持，最新full865passed1271subtests已exit0。生产22仍c24/native2d8b保持，05:29:19 freshlog游戏窗口未找到，未新增实战，无新CUA。
- 当前所有训练/采样/验证句柄均terminal：3263、33686、62567、29063、6641、11858、71721、66447、87247、10016、85238、20877。勿重复起旧job或调参回看旧val。agent real_case仅整理最终中文报告；其他agents完成，可followup新独立任务。
- 后续goal仍ACTIVE而非完成/blocked：已全量真实复盘、UI/当前修复已部署、数据/环境/Hu训练与多次独立验证做完，但量化目标失败。下一个有效方向应重新读既有opening/risk/selfplay实验（20261113-goal90已有风险分类/多种opening试验，不要盲目重做），聚焦beforeHu而非继续小样本Hu过模型长训。用户要持续到达标，但不能宣称必达或把训练fit当实战；cap/过胡房规仍不认证，actual实时仍无新game。最终历史73root、fullseed3001000+仍封存。

## 05:37 更新（最新唯一运行句柄）

- Hu32 actual corpus完成且独立审 passed：smoke4+remaining28，source76200..231共32game90root（60ron30zimo），180primary/2905checks、8reverse0变化；24publickong/2lastkong/63priorledger/0rob。90 accept即时转账=quote，fullnet>=quote，实际90fullnet都恰等quote（extra onlyfixture）；hero firstfuturediscardNone9合法，不能塞进features。两个joblineage/FP独立、registry32completed。loader SHA731a04be43be1fe740f741ad7f4229e976df65f06d67d76eb9183101cf46f71b，13tests16subtests reviewer独立绿，strictload_many90全通过，review artifacts在sim-win-labels。
- 新training/actual_win_q.py+tests/test_actual_win_q.py已18passed（275参数全部FD）。source d570c886fe16913d43a5ac7e1f411827c2c3293e6a1d2f8391642ce8638ad5f3，Nsource607826b8c508f692b1c88603419a3a9c41d57fffa15873aa2d0d5633b6b473d4；producer S402327...不变。新schema experimental-actual-public-offer-win-q-v1，28紧凑公共features，最后wait-lack-support（替换opp历史长度），无tile-ID/800dim。只读public当前quoted offer收入anchor/32+Softplus extra，accept hu1/fire0解析锚，loss accept事件BCE/dz0，仅continue事件学习，选择fixednet/32+hu-fire/tieaccept。报价缺/phase冲突/普通ron未确认拒model回baseline。monolithicriver seat拼接不是时间，60/60ron以source-seat历史tail+physicalriver membership+consistentinventory获支持。0实际rob不外推。
- root formalprecommit artifacts/rl/actual-win-q/v1/precommitted-training-plan.json 绑定N source/config固定8/200/.01/1729/两jobplan和manifestSHA/strictloaderSHA/driverSHA；纯feature H/W acceleration无timedπ，world1。唯一fit66447已exit0 260.01s：model94be44525299ffb1241ff737cc1f7c721d7fbea27bda6eb6a824198a43f5be5c，train90选20过，net+.533/rootCI[.200,.926],hu/fire0；LOO32source选18过 net+.0333CI[-.281,.389]、HU−3.333pp/fire+3.333pp，无优势不部署。baseline是已可胡条件hu1/fire0，不是整局Hu100。
- 新52源snapshot backups/actual-win-q-v1-e9a1e6dcb371ea24；broad tests+native_ui+audit唯一87247已terminal exit0 865passed1271subtests190.25s，log pytest-actual-win-q-v1.log。旧51、生产22源原hash仍无变化；05:29:19 installed native新鲜log仍gamewindow未找到。无新CUA/游戏。
- 正式first-offer-only N candidate全对局唯一20877 RUNNING（须poll/等agent，勿重启），fresh2001100..1131 32簇×5=160game，当前4/32无fail。目录artifacts/rl/actual-win-q/v1/first-offer-validation-2001100；policyFP73828b817838e6acd7337c73492ff74219e4e5f95d1ebeb66e324982681716bb。real_case agent负责，不改N/52源/超参/cache/旧结果。actor只在hero本局首次legalwin调用一次（publiclocaltracker），其后原baseline；zimo decline同collector nestedfreshW+S.public_discard，ron Guo；unknown报价/来牌/rob→baseline。不能把initial_context_audit/privateenv作input。
- toyactor5green；30train zimo只public executor兼容N.features暖+outerW/nestedW，30/30与保存decline_root_action一致，0差/合法；这不是新样本也不保证所有未来timedπ一致，outerwrapper底层仍可warm已披露。
- prefixhash在firstHu前记录，理论prefix相同时candidate.hu<=baseline、candidate.fire>=baseline，因为只放弃baseline已可胡机会，不能把新seed baseline高当Hu/Guo提升；反例只读诊断缓存/actor，不重打或调参。whole阶段主测netrisk，80Hu的提升需要前段做牌。
- 当前其他agent：win_training完成N、profit_review完成N/loader审；real_case只20877及结果后验。root下一步等其terminal/全部源hash/invariants/CI，结果若弱继续不部署；更新报告并推进前段做牌优化与实战核验。目标ACTIVE未达到80/30/29net250，不因865测试或训练fit称完成。

## 04:49 更新（最新，优先）

- fit3263已terminal exit0 45.25s，399root/63有labelgame compactΔ model fp6923606e9fbea42f9eaf162a8f466935ec3e398e168f881cef0a30586252d4ff，artifact actual-v2；alpha1/36features/λ1,1固定。LOO sourcegame net+.197995/root CI[-.361,+.752]、hu−1.0025pp、fire0，不是强度改善。原始计划/各jobmanifestLineage/common执行合同/derived标记入modeltraining。
- 新model allturn fullgame唯一10016已exit0：2000900..931 32fresh×5=160games、9609steps合法守恒，原datasetprofile同cachepergamecontext不同寿命显式记录。全4净差−1.2422 CI[-2.5469,.0469] hu65.625 vs73.4375，fire44.53125vs38.28125；历史29净差−1.67996 CI[-3.0843,-.2392] hu61.6379vs73.8147、fire48.2759vs39.8707。actor657比较451改、155候选G阻、0越盾；7零改牌局终局一致。FP08264b...；报告/independent验证在actual-v2/full-game-validation-2000900。失败不部署。
- 覆盖诊断不重打旧seed，只原public journals：657比较仅123(18.72%)在train支持3/7，451改仅81在3/7，370outside。399train原packet rootturn=ownpublicdiscardslen+1逐项0mismatch，240根3/159根7。新diag actual_advantage_supported_turn_policy.py只publichistory门控3/7，unknownfallback，限定GameStart完整offlinehistory，不能照搬到线上断线截断history。4tests green，旧M/G/actor/权重/结果不改。
- SUPPORTED-policy唯一85238已terminal exit0：fresh2001000..1031 160games 66.62s 9675steps全合法、完整coldcache；all4净差−.4921875 CI[-1.9611,.7656]，HU73.4375等baseline、fire35.15625vs35.9375；历史29净差+.29849 CI[-2.1972,2.3472]，hu70.7974vs71.3362、fire35.4526vs32.1121。无优势/不达80/30，继续不部署。110比较70改均3/7，926outsidefallback25candidateG阻0越盾，71零改牌局终局一致。新policyFP87f45e71...；报告actual-v2/supported-turn-validation-2001000即交，无需重跑。仅点差不作跨seed两政策配对改进。
- win_training agent正新建diagnostics/20261114-sim-win-labels/ collector+5语义tests（5RED→5GREEN）：first合法offer/seat、不按fan/outcome选；actual clone root完整wall/ledger/kong/rob/pass、accept vs decline。zimo走S.public_discard bypass autoHU，ron Guo；root后events/net增量，offerimmediateincome仅accept下界。物理108fixture已测zimo/ron/rob-context/暗杠旧ledger、lowerincome与实际即时转账、拒隐牌features。只新diagnostics，51shared不改。
- 已授权先fresh train76200..203 4game smoke（先曝光查重/预提交，firstoffer最多3root/game），85238完成后可自动唯一启动，root已通知无其他CPUjob。尚待其真实handle，勿重复。4game只语义/成本核验，不32长跑/不模型。推荐后续fresh76200..231 32source训练，旧64train可复用但必须marked seen-train/notfresh；先读4结果再扩。
- 下一步：等Hu4真实exit0+反序/收入/阶段覆盖核验，独立审新schema后纳入直接胡/过训练。普通discard两policy均失败，不能不断同模型长训冒充进步。必须换有证据支撑的策略/数据改进。目标ACTIVE未达；无新真实game、生产c24/native2d8b保持、51源冻结7e699...仍匹配847/1271全回归。

## 04:29 更新（最新活动句柄）

- remaining60唯一11858已exit0：60source/373root617primarybranch/20339checks/421.42s，errors[]，4reverse0变化。smoke4+remaining60完整load_many独立验收passed/finalizer exit0 2.22s；合计64sourcegame但只有63game贡献labels（76135零根），399roots662primary/22053checks/21391baseline决策，8reverse0变化。forced206/cleared193，actions1/2/3=153/229/17。source40232770...稳定、exposure-registry64completed/disjoint。collector-final-audit-v1.json保存各manifestlineage和派生摘要。
- loader最终SHA67fa265b535bbbdfcfa93bca4c75545ecb6c2952ddade71e6311159de784b727，21tests22subtests，独立reviewer通过真实smoke及注入hidden/future/IDs不改Mfeatures；无阻塞。load_many4个lineagekeys已入driver/modeltraining。
- root已唯一启动fit_actual_advantage.py，真实session3263（须poll，别重启）。固定alpha1/36features/λ1,1，训练64来源sim数据并按63个完整sourcegame逐留一开发诊断，非独立强度验证。配置预提交在artifacts/rl/public-discard-advantage/actual-v2/precommitted-training-plan.json，输入两jobplanSHA已绑定，未读val/test。
- 输出candidate-v2.json/training-diagnostics.json同actual-v2目录，日志diagnostics/20261114-sim-discard-labels/fit-actual-advantage-v2.log。模型仅候选，必须等真实exit0、LOO诊断再决定fresh all4整局验证，无生产接入。当前无其他计算job，所有agent当前仅收尾/idle。

## 04:18 更新（优先于所有旧段）

- 生产22源仍c24c5b89ad0b33ec，root重新逐SHA核验全匹配；installed native SHA仍2d8b5d…，未新部署。04:04:58日志新鲜显示游戏窗口未找到等待重连；没有新实战。无新CUA，保留之前Esc意图。
- old raw Q完整all4 160falsification净差−3.9844、hu−20.31pp/fire+10.94pp，强拒绝。动作精确replay128/128匹配，596改牌234break-live-ready或XTincrease。newpublic_discard_guard.py阻止baselineXT增加/活听变非听或死听，允许同XT减活张收益风险取舍；8tests。
- oldrules+guardfresh160 seeds2000700..731 exit0，历史seatweight hu63.58/fire43.43，仍不行。
- 新peng-v2 profile/rules fp33827377...保留legacy default fp f8d830...，只允许清缺期碰非缺门，不扩大杠；实际截图/4fixtures支持。32 exposedseed old/new敏感性64game exit0，new实际25次清缺期间碰，墙不变/不摸/强制lack。旧全suite813/736通过。
- 新peng-v2标签26root416world重采完41293exit0；rawQ重新训练candidate artifacts/rl/public-discard-q/peng-clearing-v2/candidate-v2.json fp d4f341ff...，没用旧规则权重。
- 新rules matching guarded all4验证唯一28088已exit0，32seed2000800..831/160game，9486steps无错误。全4hu65.625 vs71.875 baseline，fire37.5vs35.156，净差−.8203 CI[-2.438,+.610]；历史29seat hu63.9009/fire33.8362/net−.66056，净差−.8502 CI[-3.031,+.963]。654比较319改牌，446candidate被盾挡，0违规。不部署，不把不同规则不同种子批次说配对改进。中文报告及independent核验在其guarded-full-game-validation-2000800目录。
- 新training/public_discard_advantage.py 36维紧凑公共动作差φ−φbase、无截距3head ridge alpha1固定，train-only26root：fit净差−.024/root，LOO hand净差−.269/root hu−1.44pp，仍不行，未读新val/未跑新整局。原artifacts/rl/public-discard-advantage/v1/candidate-v1.json负结果保留，后source修漏bindS以及load_model默认源码漂移拒绝，所以旧model不可用新版loader载入，不追改来源。
- newfast_waits.py+13tests单线程离线boundedLRU两engine，返回freshmutable，nested/异常restoration；独立同2world reference cold/warm1.886/1.537s缓存.910/.971s，24重复branch总0轨迹差异。仅单根试验，非整pipeline吞吐。两线程交错退出不支持，必须独立单线程processworker，未接生产/旧标签。
- 暗杠适配bug：runner.live_baseline_action、S._canonical_state原typegang/kindan/无fromwho令V漏门清。同手8 vs16番已新tests6项（2RED→GREEN）。仅显式an数组meld填from_who所属seat；native dict保持来源，ming/bu/unknown不伪装；reviewer60组合+20native组独立验证无新阻塞。只改offline runner/S，不改srv；旧source标签/模型保留原合同。
- 当前51源冻结 backups/offline-kong-provenance-v1-7e699f808a0570a2；完整tests+native_ui+audit pytest29063已terminal exit0 847passed1271subtests148.31s，日志pytest-offline-kong-provenance-v1.log。前一个tests-only33686 exit0 767/1250不含native/audit，且早于暗杠补丁，不混说覆盖后续。
- actualsim新采样collector只新增diagnostics/20261114-sim-discard-labels/collect_actual_sim_labels.py+5contractchecks（RED→GREEN）。sourcegame公开baseline，固定各seat第3/7discardturn选根，公开hu/杠/结构完整OOD跳过不补，不按结果选。每root克隆同实际simworld baseline+top2公开候选，完整续局根后净增/hu/fire，1world/root不是EV，隐牌不落features；perbranch fresh singlethreadcache、explicitnewexecutionprofile/source/cacheSHA。
- win_training agent4game唯一session6641已exit0：76100..103，26roots45terminal+4reverse，1714step，13forced/13cleared19multi7single，seat7/6/7/6，turn3 16/turn7 10，reverse0差异，30.87s。目录diagnostics/20261114-sim-discard-labels/smoke-4-train-76100-v1，loader不得读futurelabels作features。
- root已授权winagent完成smoke后验核验/seed曝光校验后唯一启动remaining60 train76104..163，singleworker同脚本，勿重跑4局；预计8min，无需再问。尚待其真实handle，别自行重复起job。所有模型训练由root后续执行，不先val。
- real_case_curriculum agent正在只新增diagnostic load_actual_labels.py及临时fixturetests：严格绑定manifest/plan/executionfp、root前置身份、公有hash、sourcegame唯一、pathSHA、pairedfingerprint、rolloutlabels重算。需load_many支持两job按共有执行合同合并（kernel/rules/profile/cache/collector），不伪称同seedplanFP，拒跨jobseed重复；data roots兼容M.train，groups按sourcegame，actualworlds1。
- profit_review agent已完成只读模块/数学/来源/暗杠审，无运行任务；可followup审newloader稳定后结果。
- 全29真实ledger根时序再核验 elimination-ledger-consistency.json：21局3赢家/8局2赢家，无同seat重复赢，无已胡者为后Hu付款，支持bloodbattle退出，非血流。未知cap/过胡映射仍不认证，maxpayer32只是下界。
- 下一步：完成剩余60标签且0error才能合并64sourcegames，独立loader/lineage核验后固定alpha1训练compactΔ模型，先按sourcegame留一开发诊断，不根据val调参；有可信开发信号再冻结+freshall4完整benchmark。80/30/29net250仍未达，goal ACTIVE。

## 02:50 更新（最新，优先于其后旧段）

- 全部实际来源绑定已跑：训练catalog87/100根、202seat（35双帧敏感性），validation42根另catalog35根/71seat获证，test73未采样/训练/评测。训练catalog SHA822239...，val catalog0a9545...；public_provenance.py+12tests只授予获证seat/globalFalse，双publichash、case/hand/source、文件hash绑定。helper/source冻结且无production源修改。
- S actual gated smoke已exit0：3历史zimo+2新simron，20world/50terminal（含10逆序），0错误，5次逆序0差异但time-budgeted不保证总复现；n4净CIunknown。summary artifacts/rl/public-win-search/conditioned-smoke-v2-summary.json。
- root新training/public_discard_search.py+4tests：非胡阶段明示最多4候选+baseline，成对公共世界/固定π，public/source+conditioned hashes、pure provenance、future net/events标签。已修结构完整可胡但无draw字段被误标非胡：unknown_draw_phase_for_complete_hand拒绝，RED→GREEN。review无剩余离线实验阻塞，逆序diag下一增强，本模块无推荐/不生产。
- 最新完整测试23535 exit0：792passed736subtests(228.69s)，日志pytest-public-conditioned-v2_1.log。snapshot46源 backups/public-conditioned-v2_1-8008a04799ca7149。该全量早于semantic Q，不能声称覆盖后续Q。Qv1 47源另冻结semantic-win-q-v1-11e8a4855d18ac08。
- root非胡单根16world48branch有效，当前baseline最好点均值，未证明改进。批量train非胡dataset已完整exit0 session25656：26roots/14historical hands/416world/912branches，18roots多动作(496非baseline branches)，8root仅1action只value。路径artifacts/rl/public-win-search/discard-data-v2，label hash和候选重算已独立核验。每hand first/last选择在world前预提交。v1仅路径记账错误，8558精确CtrlC exit1，旧目录interrupted.json保留，未称fresh样本。
- root已启动F03验证非胡数据：exec82362仍需poll，目录discard-validation-v1，使用新val catalog、所有eligible validation root先固定列表、N16/world seeds2180000起/rollout2280000起/workers4。不得重复启动；源D/S/C/helper冻结，新Q代码不在D sourcefp所以不会中断此作业。
- real_case_curriculum agent在新建training/public_discard_q.py+tests，仅此新模块，不改D/S/C等。固定RMS hidden16 seed1729 epochs600 Adam.005；root等权root内action均分，net/32+1hu-1dealin主selection、net-only第二诊断；模型与计划先冻结，再只一次读取F03 val，不能调参回看，test73禁用。已给其train完整数据和val进行中信息。
- win_training agent新semantic_win_q.py v1 TDD3项过，但7train/4val/176world小试失败：val排序50%，delta-.3125/root。根因85.7%tanh饱和，hidden行std5e-5、continue预测几乎恒3.855分，梯度代数无误(独立47coord误差1.99e-11)。RMS v2 schema/TDD4项已green，旧val已曝光作为dev，防饱和后过拟合：dev排序25%、delta-.59375，不能叫提升。
- win agent当前优先TDD硬化semantic Q loader：必须绑定world前根计划SHA、record/packet身份与split/source-game、文件SHA、world/rollout seed与同pair world指纹/语义动作/差值。v1实际数据7/4和pair无错，但内存篡改packet.split/case_id/world指纹原loader会放行；旧manifest不改，补posthoc_integrity_for_development只作开发证据。新64000train/66000val数据在world前写完整计划；固定v2配置一次新验证，不将旧val重称fresh。
- Qv1 evaluate是net-only（三头event仅诊断），原metadata knownhu/dealin forselection过强；已要求winagent改明确口径。accept即时收入是下界，已胡者还可能后来收花猪，所以anchor+nonnegative额外收入合理，不能把immediate当完整net。pred accept事件若作风险选择应锚定已知hu1/dealin0，但实际net-only不参与，80/30全局门禁仍未实现/验证。
- reviewer profit_review 已完成collector/hash/实际v1数据无泄漏核验，正在审semantic Q，可followup审v2/新discardQ稳定源。
- 新计划docs/superpowers/plans/2026-11-14-public-discard-values.md说明必须改成胡前选择才可能提高alwaysaccept75%基线。当前整局独立指标仍75/32.5/+39(29局估计)，80/30/250均不达；service c24/PID20740、native2d8b/PID7360维持，无新真实游戏。

## 02:15 更新（最新）

- 29局逐局策略报告最终完成且root已逐产物哈希验证：real-case/strategy-audit-v1/29局逐局策略诊断.md + JSON + 当前发布版旧新case对照.* + verification.json。13case×3回放稳定；9自动退听、3比较基线已在c24修复，d063人工清筒按原scope控制仍打3条是人工取舍。未证明新增生产bug。发布22源hash仍匹配c24，未再部署。
- root发现旧根采样漏清缺硬约束。新diagnostic check_sampler_clearance.py：旧100train×8world=800，687world给已有非缺门弃牌的active对手又分缺门（1320seat-check中1260违规）。旧output sampler-clearance-v1.json不覆盖。sampling-limitations-v1.json解释旧课程/中途验证的局限；独立完整发牌200局75/32.5不使用该sampler，仍有效实验结果。
- win_training agent已TDD修C.sample_root：精确条件均匀DP ways×prodcomb、整数randrange，零ways拒绝；has_drawn bool不伪造drawn_tile；可信currenthand bool+逐seat list门控，loader不自动信任。root用显式历史诊断假设全flag做800world独立对照：800成功、1320seat-check、0违规0reject，结果sampler-clearance-conditioned-v2.json + comparison.json。但这不是实际catalog来源认证。
- public_win_search.py+tests新建。固定公开decide_discard作继续第一步，不用旧actor首张；同world两分支、只publicπ、108/zero-sum每步。ron仅source下家hero，其他前序响应未知拒绝。3旧zimo uniform smoke仅旧诊断，准备实际来源门控后重跑。20定向green，后续source仍修改中，暂勿跑全套直到冻结。
- reviewer确认新DP 20k exact toy分布正确；小样本CI需Wilson事件/paired Hoeffding，net小n/零方差CI unknown（另存exploratory），recommendation=None。public hash必须统一原始{白名单observation,available}，before trustflags注入，再留conditioned hash。已通知win agent修；special root_context已知就拒，未知明示plain-context assumption、不准确即时收益认证。
- real_case_curriculum agent正在交付真实discard provenance catalog。首版35root/74seat严格双帧，后发现单帧权威同root原生计数+无中间事件也够，预计87/202但需最终数据核验。保持35敏感性子集。catalog要每root case/hand+obs和obs/available双hash+source文件hash+native支持行。不要盲目全root true。
- 已授权real_case agent只新建training/public_provenance.py+tests/test_public_provenance.py，做source路径限定/哈希和apply_verified_clearance纯绑定。win agent负责S接helper、sourcefp含helper，实际new smoke必须用catalog获证seat，未证保留未知。两个agent会直接协调API，别重复实现或覆盖。
- 源冻结前不用起全套。root新增freeze_experiment_sources.py（尚未运行）可在稳定后归档srv/engine/training全部.py到backups新hash目录，禁止覆盖，供后续实验可复现。
- 下一步等catalog/helper+search冻结，先root运行实际gated smoke与全套pytest、独立review，再对分组simulation public win roots采Q标签（三头未来净分/hu/dealin），先不要再起同配置512。真实房间上限/过手字段仍未完全映射；生产c24和native2d8b维持，最终test73封存，目标active未达。

## 01:55 更新（优先于旧记录）

- 512训练48030已exit0，512/512 accepted，0errors，529.79s。训练hu64.84375%、dealin38.867%、均净-.7363；395win状态继续概率.2959->.0919，确定性win变化0。
- 正式validation66845已exit0，100pair200局完整、valid true、0errors，231.74s。artifact artifacts/rl/profit/validation-v2-curriculum-2000400-100.json。候选和baseline完全相同：hu75%、dealin32.5%、净1.345/局，自摸25.5%，2908决策changed0；paired delta0。aggregate29=39.005 CI[.895,77.115]，80/30/250均未通过。最终test仍保留。
- 确定性不变不是梯度消失：模型学会更倾向收胡。lambda_hu2.01=64.32实验分，lambda_dealin.82125=26.28分。真实可用win root只有3个不同状态、均自摸，42验证根无直接win root。
- 150个同隐牌branch继续减收胡均-6.5不能当最佳过胡价值：旧decline执行器为actor非胡argmax，均匀时是首张合法弃牌，非条件规则最佳。
- 新plan docs/superpowers/plans/2026-11-14-public-win-search.md。win_training agent正在TDD新training/public_win_search.py+tests，允许对real_case_curriculum adapter最小扩展has_drawn支持（不假造drawn_tile），其他旧srv/training不改。多个合法未知世界配对收胡/过，拒胡后固定公开合法discard规则，第一smoke3真实自摸根＋新生成ron。不要再起同配置512。
- profit_review agent只读数值诊断产物 profit-logit-diagnostic.json，并在评审新public search方案。特别ron sampler hero前响应者未知不能假定全过；生成root选hero为source下家，历史无法证实则拒绝或明确假设。
- real_case_curriculum agent已产29局策略报告但最终核验中；5局10次弃活听（9AI防守1人工清筒）执行与协议对应；3处碰/杠比较与后续弃牌不一致。已要求其纯函数回放当前c24发布源，区分已修旧问题与仍存bug，不改srv。等其case_id/old-new对照后修当前实存问题。
- 新中文总进度 diagnostics/20261114-profit-goal/训练与发布进展.md已写。仍未完成目标，生产srv/UI保持01:45版本。

## 01:45 更新（下列较旧状态以此为准）

- 全量冻结回归session89806已terminal exit0：766 passed、736 subtests passed，271.71s。pyreadline析构打印Windows句柄告警，pytest无失败。
- 服务已发布revision c24c5b89ad0b33ec，新PID20740。9原回归+3 has_drawn HTTP检查通过。原机器人未因服务更新重启。
- 原生紧凑面板已空闲安装2d8b5d...，旧PID21044退出，新PID7360存活。01:43:53日志明确`[NativeAdvice] scrollable panel ready; layout=notebook`，01:43:56 UI connected auto_play=False。游戏窗口仍未找到；不要假称完成实战视觉检查。原EXE备份在backups/20261114-compact-ui-installed。
- 42验证根×2样本有效完成source匹配，课程与初始模型结果完全相同；90.48%hu/9.52%dealin只是单场7历史手局的中途续局，不达成整体指标。详见real-case/validation-root-v2.summary.json。
- --pretrained独立审查通过，来源/种子/优化器重置证据新增independent-review-pretrained.*。
- 正式512从真实课程参数迁移后已启动，win_training agent exec48030，日志artifacts/rl/profit/train-v2-curriculum-61000-512.log，模型candidate-v2-curriculum-61000-512.json。观察到352/352 accepted0errors；其随后直接validation100pair seed2000400，aggregate29/+250。所有production profit模型仍未启用。
- real_case_curriculum agent新增只读29局逐局策略诊断（账本报告之外），正在追查F02/F04自摸付款−34、人工路线和防守退听证据。仅写独立diagnostics，未改冻结源。
- 目标仍active。下一步监视既有48030不要重复启动，读正式独立验证并据证据优化；接入后续实战核验等待真实开局，不要启动赌博局替用户测试。

目标保持 active：全量亲友复盘、训练/实战80%胡/30%点炮及29局同尺度+250净分仍未达标；不得按局部测试宣称完成。

- 当前生产仍 service revision 8cacba10da53e929，PID29232；机器人PID21044，EXE旧46cac...，未发布新源/新UI。
- 原生UI stage2d8b5d...已构建；compact_preview.json证实离线过和胡均已记录、无游戏输入。上轮Esc停止CU，本轮未调用CU。
- srv/decider.py修显式has_drawn=False碰后非法自摸；随后审查补False/None轮次迟到zimo菜单。tests/test_selfdraw_phase.py8项。与profit_environment/public_feasibility合计22定向通过。
- 全量69718 terminal exit1：762passed736subtests，1failed是module加载时real_case_curriculum root_scope未完成但测试中途更新，当前13项已单独通过。全量4726因评审补丁主动Ctrl+C exit1，不是绿。需要所有源冻结后重新完整pytest。prepare_release.py必须读取最终绿pytest-integrated-frozen.log，未运行。
- 真实课程200/200续局完成exit0，100个F01/F02公开root每个2种未知牌样本，diagnostics/20261114-real-case/curriculum-v2.json与.games.jsonl。根模拟不冒充历史反事实。42 validation与73 test完全未训练。
- Agent win_training正在TDD实现显式--pretrained迁移：课程source旧693048...，srv guard改变后不能直接--resume，必须保留父fingerprint/source/训练seed/课程元数据并记录optimizer reset；禁止重写历史hash。随后512episodes seed61000及validation100pair seed2000400 aggregate-games29，test保留。
- Agent real_case_curriculum将用独立diagnostic脚本评估42 validation roots×2样本与初始基线配对，单场手局聚类区间，不能当84独立历史局。等待其live handle。
- Agent profit_review：PF物理可胡3224例无误排除；v2四缺陷基本修复，actor概率实际变但确定性动作还没变化，自动停滞中止未实现。独立证据json在本目录。新--pretrained尚需复核。
- 全量历史29confirmed friend净-108，15/29胡、11/29点炮，完整报告 ../20261114-all-friend/全量亲友房审计报告.md。
- game window当前closed，机器人日志一直等待重连；部署前重新检查精确PID、revision及<=3秒新鲜终局/无窗日志。service-only deploy保留客户端decoder。原生更新必须空闲再精确重启，勿在局中重启。
