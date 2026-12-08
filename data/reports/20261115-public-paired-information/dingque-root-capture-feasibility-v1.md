# 定缺真实到达根：只读可行性核查

**结论：可小量适配；无需新采样器，也无需修改冻结 C／M／52 源。** 本次仅静读源码，未导入运行环境、调用策略、读取牌局结果或执行任何游戏。

**捕获时点可用。** `C._collect_game` 第205行先把真实 `env` 放入外置 `_audit`，第219行调用 `journal_sink(row)`，第220行才 `env.step`。因此外层传入同一个 `audit={}` 和回调，在 `row.actor==hero`、公开 `stage=='dingque'`、三项合法菜单恰为 suit0/1/2 时，深拷贝 `audit['env']`，得到尚未执行定缺的真实根。回调不得更改 env／row；须核 snapshot.observe 的严格公共请求与保存 row 一致，并绑定 root step、原 native action、语义/RNG指纹、完整 prefix 和首动作前 scores/events/ledger 截点。每 source/cap 恰捕一次；零次或多次均失败、不补根。

**原始上下文必须完整保留。** `Env.step:321–334` 在四座换牌全部提交后才进入定缺；根已有4份 `exchange_choices`、`exchange_direction`、交换后的四家手牌、剩余原墙及原 RNG。定缺按绝对座位0→3依次执行，较早座位的 dingque 已确定、较晚者和本家仍为 None。dealer 仍持14张，其余13张；定缺阶段 drawn=False、last_draw_tile/player=None 是正确状态。最后一座定缺后才转 dealer 首打并设置 opening_dealer_turn=True/drawn=True，**不会再摸一张**。禁止用 discard14 库存门控、旧 `M.restore_public`（它会把 dealer 改 None）、sample_root、reset、补牌或重新洗墙。

**完整 main 与三臂续局可复用。** main 用 `_collect_game(job,None,training=False,_api=同一真实native runtime,_audit=audit,journal_sink=...)`，原样跑至终局后 `A.audit_result(result,None,journal=rows)`；model=None 的 episode=None/cutoffs=[] 已受支持。随后从封存根独立 deepcopy 三份，首动作分别为三项真实合法 dingque。`M.continue_branch:321` 实际只检查首动作属于原菜单，并未限制 type=discard，可直接执行 dingque；其财务/事件截点在首动作之前，Hu/everfire 仅计新增事件，包含全桌终局尾账。外层每臂用 H.offline_acceleration，后续 actor 调固定 `C.public_decision(...,model=None,is_hero=False,training=False)`，沿用 strict public payload、BH2/.5/8、cold4、freshW50000/10000、有胡必收。首次强制定缺为0 native calls，其后逐步1次；不需要借用旧 discard RootPhase 适配。

**必要的薄适配与审计边界。** `_collect_game` 是内部接口：必须显式传 `_audit`；它不会提供 `collect_game` 包装器的异常 partial，故外层异常时须从 audit 保留已写公共日志和 env 的终局/中间账目，再失败退出，不重试。model=None 的保存 row.teacher_analysis 为 None；若后续需要公开特征，可用公共 hand/menu/base，但不可假称已有 teacher 表或偷偷重跑 native。suffix 保留原换牌及较早定缺的事件前缀，独立 checker 要从 root 截点复算新增账目，不能拿 A 当普通整局验证 forced suffix。相同 suit 的 branch 与 main 后缀可作公开 trace/账目对照，但 native 墙钟差异应记录，不能通过重跑消除。

**计数与局限。** scenario0/3 分别为 clear8/16、passed none。两 cap 用同 source/dealer；仍需实核交换后物理/RNG指纹相同，不能只凭 seed 声称同 latent world；若 native 前缀分歧，完整保留并报告。64 source ×2 cap 是128个 source-rule 根、128 main＋384 suffix；独立 source 单位仍64，三臂及两 cap 相关。定缺影响其后他家可见信息及策略，这是完整续局反事实的一部分。一个实际到达 latent world 的标签不是已校准公共 EV，也不提供新整局强度验收。

静读字节绑定：C `45d31f90d89dd81c702e295804086b39f47bde610ded0219888444b84e867528`；M `94571171d606fc477b4e2089ce56fd626f8519952024f3bba471734b6e49aee4`；A `f4aee2ef63b0a25786690f91d43b57ed45b517b0c8aa67e7598cf7b98112d20b`；Env `c87d456ca331fba2a4cd7852c04ed7833467c8669dd11c716c0fd51f72346795`。未写 collector、预提交或新训练器。
