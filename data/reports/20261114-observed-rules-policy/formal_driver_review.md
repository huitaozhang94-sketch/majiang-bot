固定 formal 驱动已可审查，尚未生成正式预提交、运行正式种子或重跑旧 smoke。本轮仅新建诊断驱动／检查，并按 root 指令扩展诊断 RPC 的可选 `big_hand` 公共字段；52个共享源、快照和模型未改。

主配置为32个新seed `2001300..2001331`，每seed分别在clear8／clear16下运行1局全旧基线、4局单hero更新，共320局。庄位为seed%4，hero=(dealer+r)%4；每个相对庄位在四个绝对座位各出现8次。规则假设分别报告，主指标权重是相对庄位 `[6,8,8,7]/29`，全四座等权为伴随结果。

候选快照必须由 `--current-snapshot` 明确提供，准备和每局前后均核其manifest、完整52源及livecurrent；当前核验通过 `backups/capped-selfdraw-v1-2befb4ea042ccd42`。旧策略始终独立进程加载 `backups/actual-win-q-v1-e9a1e6dcb371ea24`。主进程新环境负责双方所有座位结算。4个spawn worker、每game新建current Python进程；各game另有一个持久旧策略子进程，不跨game共享policy缓存。current／旧worker均禁止pyc读取和写入，记录模块来源路径。

双方每次公开输入都明确加入 `big_hand={"level":2,"step_penalty":0.5,"min_draws":8}`，来自 `native_ui/native_manual_control.py:70` 默认设置及`:353`请求注入。合同绑定该文件SHA `81222a74db4cae008bf2b721e7bef79cd80a4e27aef440aff811604851e622c3`，并用AST只读核对默认字典；不导入UI。RPC只允许这三个配置字段、严格类型／范围；旧无字段输入依旧合法。没有注入manual_plan或manual_hu。这里模拟源码默认AI建议被自动执行（包括胡牌），不能冒充用户当前设置、人工操作或实战执行记录。此前无big_hand的单seed smoke走legacy S；formal是明确的native BH配置。

两侧均固定use_rl=False，无学得模型。actor只接收公开body／菜单，不接收环境、其他暗手、牌墙、种子或标签。旧worker在candidate hero回合同时给同public的shadow动作作审计，实际执行当前hero动作。保留每次请求H加速＋fresh W(50k/10k,env=True)的配置与helper SHA。H/V进程内缓存及墙钟限时仍可受调用顺序、CPU影响；来源冻结不等于严格墙钟策略重现。

统计按每个seed同绝对hero的基线和候选配对，再先聚合四个相对座位，bootstrap32整个seed簇。每clear分别给baseline／candidate／paired delta均值和各自95%区间；`ci95`兼容字段明确只指delta，新增命名字段消除混淆。净分使用原始分数，`per29_expected_points`仅为每手期望×29，不能叫实际29局盈利。各指标标记bootstrap退化和经验区间局限。主点目标保持曾胡≥80%、点炮≤30%、净分×29≥250，分别给每clear的布尔及两clear都通过的布尔，不池化样本、不宣称实战或置信保证。

任一未终局、非法、超时、源变动或失败将使整批无有效汇总，不补动作、不静默回退或选择性保留。准备只读曝光／计划元数据并拒重叠；启动再查曝光，并用独占launch-lock防重复。每局记录完整公开journal、终局账本、合法性及每步108／零和／账本守恒；保留旧worker关闭审计。

验证结果：`formal_driver_checks.py` 6 tests GREEN；`isolated_policy_checks.py` 7 tests GREEN，含真实持久旧worker带默认BH请求、8个已曝光公开fixture独立快照一致及RPC超时／隐藏／非法／额外输出拒绝。只读合同核验：52源、320排程、native默认来源均匹配；未生成正式预提交或运行游戏。旧 `smoke_checks.py` 的9bc/live source检查当前会拒绝2bef，符合旧版本冻结限制；不改旧结果。旧RPC字节保存于 `rpc-archive-pre-native-v1/public_policy_rpc.py`。

供root审查后执行的最小命令（此处没有执行）：

```powershell
$env:OMP_NUM_THREADS='1'; $env:OPENBLAS_NUM_THREADS='1'; $env:MKL_NUM_THREADS='1'; $env:PYTHONUTF8='1'
& 'C:/Users/EDY/AppData/Local/Programs/Python/Python312/python.exe' -B -u diagnostics/20261114-observed-rules-policy/formal_observed_policy.py --prepare-only --current-snapshot backups/capped-selfdraw-v1-2befb4ea042ccd42
& 'C:/Users/EDY/AppData/Local/Programs/Python/Python312/python.exe' -B -u diagnostics/20261114-observed-rules-policy/formal_observed_policy.py --run-precommitted --current-snapshot backups/capped-selfdraw-v1-2befb4ea042ccd42
```

默认输出目录为 `diagnostics/20261114-observed-rules-policy/formal-clear8-16-2001300-v1`；CLI仅允许另选该诊断目录下新输出子目录，不能修改种子／座位／规则／worker配置。任何策略源变化都需重新审查和预提交。
