# 三种定缺的真实到达根净收益标签

执行前冻结此计划；用户已授权持续实现、训练与验证，无需逐步审批。当前目标见 `docs/superpowers/specs/2026-11-15-net200-current-goal.md`：同等29局净收益严格超过200分。此阶段生成训练标签，不自动拟合或部署，也不是独立强度验收。

## 来源与规则

固定64个新TRAIN来源5353000..5353063。来源索引i，dealer=source%4，relative_hero=(i//4)%4，hero=(dealer+relative_hero)%4，四个相对座位各16来源。每来源scenario0及3，分别使用已冻结C的clear8/16、passed none，共128个来源-规则任务。prepare前仅扫描曝光元数据确认来源未使用，不读F03/F04、test73、旧final或6251预留开发来源。

每任务运行1个全native完整main，捕获1个本家定缺前根；从同根克隆3个定缺动作续至真终局，共128 main+384 suffix=512次执行，统计单位仍64来源。main和同动作suffix是复放对照，不重复计入训练标签。两规则臂须核实际换牌后物理状态及RNG指纹，不能仅凭同seed声称相同。

沿用 `observed_friend_rules`、自摸乘2再封顶32、BH2/.5/8、cold4、freshW50000/10000，四家后续均native且有胡收胡。现模拟定缺按座位0→3逐次公开；其与实房时序未认证，明确保留此限制。actor只读取当前捕获的公共请求，不能补入snapshot中未公开的他家定缺或暗手。

## 捕获及完整上下文

复用C._collect_game(job,None,training=False,_audit=audit,journal_sink=on_row)。回调发生在env.step前；只在actor==hero且stage==dingque、合法菜单恰为suit0/1/2时deepcopy audit.env，保存公共请求、一次native建议、原全局step、事件／账本截点和完整状态指纹。每任务恰好捕获一次；回调不修改原env或row。

根须完成四家换牌且未开始打牌：庄家14张、其余13张、墙55张，四家无副露／弃牌／胡牌／转账，本家定缺None、前家已选、后家未选；drawn=False、last_draw为空、opening_dealer_turn=False。保留真实dealer、交换方向和choices、原墙顺序、RNG、其余既有字段，不能使用discard根恢复器、未知世界采样器、重洗牌、补牌或把dealer设为None。

main原样跑至终局后用冻结A.audit_result(result,None,journal)独立核验。保存完整公共逐步记录与事件账本；snapshot只为标签生成器私有控制状态，绝不传入R/E/P网络输入。内部C入口异常须从audit保留partial，不自动重试。

## 配对续局

复用冻结M.continue_branch和C.public_decision原生执行核心，明确新profile及旧continuation core指纹，禁止monkeypatch原模块。三臂强制首动作分别为dingque suit0/1/2；其后四家全native。保留根以前的真实events/ledger前缀与首动作前截点，不重置或伪造历史。每步断言合法及108张守恒，最多2000步，真正终局后才结束。整局Hu/ever-fire为0/1，净分逐笔包含自摸扣款、杠分和退休后尾账。

强制首动作0次native调用，其后每步1次。保留与原native定缺相同的复放臂：比较main从根到终局和该臂的公共请求、动作序列、完整events、ledger、终局得分及Hu/fire。允许差异的只有局部step编号、forced/native调用及memory等包装元数据；公共输入或执行语义差异是复放噪声。噪声来源完整保留、不得重跑／删除／替换，不能作为已证干净的训练样本。若任何来源有噪声，拟合门控不通过；不能筛掉噪声后宣称成功。

## 执行与保存

只新增诊断侧车及必要纯测试，冻结52生产源、C/A/M/P/E和已有实验保持不变。prepare只写元数据，固定source/schedule、源码及规则闭包，不创建Env或模型。

2个spawn worker，每进程1个source-rule任务，数值线程1。先首来源两任务（2 main+6 suffix共8执行）的完整保存证据独立审计，通过后再运行剩余126任务。每任务先排他launch记录，失败保留partial并停止新派发，不重试、换源或填补。保存源、公共轨迹、原始main、三臂、指纹和字节SHA；审计者能独立核验完整账本、截点、动作、复放及公共输入边界。

## 结果及训练门控

训练标签每source/scenario仅3个动作各一份，包含捕获的公共根、canonical动作、net/32、Hu、ever-fire及相对native差。它是实际latent world上的Q_native干预标签，不是校准公共EV或on-policyPPO轨迹，禁止直接伪装成P.update输入。

只报告baseline、三个固定动作与native之差、来源间离散度、复放噪声、是否有三目标一致或相互冲突的替代信用，按source分组。历史座位权重[6,8,8,7]/29采用相对座分层均值，不能套用每source四旋转的公式。事后按标签选每根最优是oracle上界，不是可运行公共策略，不能用其宣称净分>200。

此阶段不按结果丢弃来源、挑规则或自动拟合。若有可学习支持，另行固定source分组的训练／校验和公共特征；后续策略仍需新独立来源达到净分目标并核对点炮，不能将本轮64已见来源作为最终验收。
