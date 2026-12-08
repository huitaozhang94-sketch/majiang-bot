# 本地强化学习与对战验证

11 月 13–18 日两种亲友房房规的完整牌局训练使用 `training.observed_ron_environment.ObservedRonEnvironment`。新一轮传入种子和庄家即可使用晚间房规；复盘较早的房规可传入 `ObservedRonRules(huazhu_ready_only=False)`。两种配置都会核对完整房规。普通点炮只有一人接胡时，从胡牌者的下一个在场座位摸牌。本家已胡后退出付款，第三家胡时本局结束。新训练环境复现了 106 次有付款记录和下一摸的实战单响。两种房规都缺少能验证一炮多响或抢杠胡后轮转的实战证据，这两个分支沿用旧模拟假设。复算旧试验时使用原实验冻结的源码及规则指纹。[逐次实战核对](../diagnostics/20261119-ron-rotation/real.json)

新增离线公共条件比较 `training.public_win_search`：从严格白名单公开根重新抽未知手牌／牌墙，成对比较“收胡”与“固定公共弃牌后继续原规则策略”。它不会复用真实环境的暗手或未来墙；碰杠来源、来牌、过胡记忆不完整时拒绝相应场景。当前仅支持来源下家接炮根，不能冒称完整复原历史一炮多响顺序。`public_provenance` 将case/hand/快照行/原始公开菜单哈希及源文件SHA绑定到逐座清缺证据；精确DP按组合完成数均匀分配未知牌，未获证座位不强行清缺。已胡玩家只约束必要的缺门清除，尚未按完整胡牌形状条件化。

```powershell
python -m training.public_win_search --input public-root.json --worlds 16 --world-seed-start 120000 --rollout-seed-start 220000 --clearance-catalog diagnostics/20261114-real-case/discard-provenance-v1/discard_history_current_hand_verified.json --output comparison.json
```

根抽样与牌墙顺序种子分开；重复世界不是独立历史牌局。报告分别列独立根、历史手局、世界、主分支和逆序诊断分支。原策略有墙钟时限，会额外重跑首个世界并交换收／过执行顺序，不能仅凭源码相同就声称严格可复现。已知杠上花／抢杠等特殊根暂拒绝；缺上下文时明确采用未重建的普通胡实验假设，生成根的公开胡报价还必须与重建报价一致。标签是根时刻之后的净分和胡／点炮事件，不包含此前账本；不能冒称整局此前未点炮。事件率使用Wilson范围，配对事件差使用Hoeffding范围；小样本或零方差净分正式区间保持未知，bootstrap只单列为探索。此阶段输出比较数据，始终不自动推荐或接入实战。

独立小试 `training.semantic_win_q` 使用公开状态与accept/continue两项语义，学习根后净分／32、根后胡和点炮三个头；按公共根等权，训练与验证在抽世界前按真实hand或模拟game种子分开。accept净分至少为公开当前胡收入，额外终局收入非负；continue净分不裁剪。收胡网络误差不能压低已知当前收入。候选只比较根行动，后续固定原规则策略，不递归重入Q。当前7个训练根／4个验证根仅供方法小试，验证排序50%、平均相对全收胡净分−0.3125／根，没有提升证据；不涉及80%／30%整局验收或250分实战认证。文件位于 `artifacts/rl/public-win-search/q-data-v1/`，最终test73未动。

2026-11-14新增独立 `training.profit_runner` 实验：允许模型收胡或继续，使用完整终局未裁剪净分（除32只是数值缩放）作为收益目标，另以整局胡牌率≥80%、整局点炮率≤30%更新两项独立约束。收益、胡牌率、点炮率与250分目标分别报告，旧90%/25%实验及旧模型默认不会被静默改写。模型只读本家手牌、完整公开历史、剩余墙张数和本家过胡记忆，不读对手暗手、牌墙内容或未来结果。

```powershell
$env:OMP_NUM_THREADS='1'
$env:OPENBLAS_NUM_THREADS='1'
python -m training.profit_runner train --episodes 512 --seed-start 61000 --workers 4 --batch-size 16 --output artifacts/rl/profit/candidate-v2-61000-512.json
python -m training.profit_runner evaluate --model artifacts/rl/profit/candidate-v2-61000-512.json --pairs 100 --seed-start 2000200 --workers 4 --output artifacts/rl/profit/validation-v2-2000200.json
```

默认 `--scope win_choice` 只学习可胡时的收胡／过胡（拒绝自摸通过合法弃牌或杠实现）；其他动作沿用原规则策略。`--scope all` 才允许训练整局动作，使用现有公开候选特征与规则先验。默认实验过胡规则为 `none`，64倍封顶仍未经房间核实；显式 `--rules JSON路径` 可指定 `ProfitRulesConfig` 的 `passed_win`：`until_draw`（过胡后到本家实际摸牌前禁止接炮）、`higher_until_draw`（仅允许更高的单家接炮收益）。碰牌或改手不解锁，正常／杠后摸牌解锁；拒自摸按未加自摸番的接炮价值记录门槛。这些是需做敏感性比较的实验假设，不代表亲友房真实规则。规则完整写入模型并参与指纹，旧 `RulesConfig` 字段和指纹不变。

训练种子固定在[60000,1000000)，验证在[2000000,3000000)，最终测试在[3000000,4000000)。模型每批保存Adam状态、规则／源码／模型指纹与整局指标；同名新模型禁止覆盖。`--resume` 可同源码续训，必须用未尝试过的训练种子。完整结果逐局写入模型同名 `.games.jsonl`。任一批次出现非法／截断／账本错误或源码变化则整个批次不更新。指纹包含全部 `srv/*.py`、`engine/*.py` 和实际调用的训练模块。

跨源码版本复用同schema、同规则的已学参数，必须显式 `--pretrained 父模型路径`；该模式记录父模型／源码指纹、父阶段局数和祖先，重置Adam，新阶段完整局计数从0开始，保留所有历史训练种子及真实公开根课程记录。根课程采样种子也加入防重用列表，不把中途续局冒称为从开局完成的整局。`--pretrained` 与 `--resume` 不能同时使用，旧父文件不改写。

验证集可用于调参；最终测试可加 `--split test --seed-start 3001000`，其种子统一在工作区固定的 `artifacts/rl/profit/evaluation-exposure-global.json` 中在运行前记录，失败也视为已暴露。3000000曾用于真实模拟回归，已登记为暴露；不可用作最终独立验收。所有模型目录共享此记录，迁移模型后重复测试同一批种子会拒绝。记录采用独占预留，避免同时运行时丢失曝光信息。报告按独立配对种子计算胡／点炮保守区间，以及净收益和相对基线的区间。教师搜索仍有墙钟限制，固定种子跨负载不保证逐动作一致。

当前profit模型schema为v2：收胡收益、付款家数及过胡规则／记忆作为公开状态输入同时供策略与价值网络使用；共同动作列不会再被动作居中操作抵消。检查点分开报告actor与critic参数变化，并在相同采样训练状态上比较训练前后过胡概率和确定性动作。这些诊断只证明网络改变，不能当成独立强度提升。v1候选及其失败记录保留，不隐式迁移或覆盖；v2需使用新的训练种子和版本文件。

`evaluate --aggregate-games N --aggregate-target 250` 额外提供模拟每局净分乘显式局数N的合计估计及区间；未提供N则合计保持未知。单位明确为实验基础分，未核实的真实局数／单位和不同局的局势分布不能由此替代，`historical_counterfactual_verified` 始终为false。`--compare-wins 1` 默认对每局首个可胡场景分别收胡、继续跑到终局，写入逐局 `win_comparisons`；这是同一模拟隐藏状态下的结局诊断，既不送入策略观测，也不能当成实战公共信息条件期望。需要速度可设0。模型是候选实验，没有实战加载接口；人工胡牌确认继续保留。

本目录提供可实际运行的 CPU 离线训练流程。当前默认是 `rule_residual_v1`：保留完整规则策略作为基准，让线性 softmax 模型学习弃牌选择的小幅修正，通过完整牌局最终净分做批次 REINFORCE 更新。换三张、定缺、碰杠和胡牌使用当前机器人规则；对手也使用当前规则。明确的清一色、七对、特殊牌型路线及防守退让受保护。零修正权重严格保留原出法，不会再次用最小向听筛选撤销防守选择。

另有独立整局策略实验 `training.full_runner`：使用NumPy神经策略与价值网络，790项公开状态、74项候选动作表示，覆盖合法换三张、定缺、碰杠和弃牌，保留可胡必胡。它采用带规则先验的批次actor/critic策略梯度，奖励为 `2*整局胡牌指示-2*整局点炮指示+.05*裁剪净分/64`。它不是PPO，也不属于现有生产模型格式，不能直接激活。示例：

```powershell
$env:OPENBLAS_NUM_THREADS='1'
python -m training.full_runner train --episodes 256 --seed-start 52000 --workers 4 --batch-size 16 --output artifacts/rl/full/candidate-52000-256.json
python -m training.full_runner evaluate --model artifacts/rl/full/candidate-52000-256.json --pairs 100 --seed-start 1001200 --workers 4 --output artifacts/rl/full/evaluation-1001200.json
```

本实验沿用修正后的完整弃牌历史与独立牌河，包含源码/规则指纹、批次失败不更新、断点续训和独立配对评测。默认使用Adam自适应优化器，检查点保留一、二阶矩和步数；`--optimizer sgd`保留普通梯度下降实验。训练时的随机改牌次数不代表强度；评测使用确定性动作，并报告实际偏离教师的次数。教师仍有墙钟搜索时限，因此固定种子不能保证跨负载逐步一致。默认每次命令仅运行指定局数，不会创建定时任务、后台自动操作真实游戏或在线学习模型。价值网络输出的是目标奖励估计，不是校准后的胡牌概率或点炮概率。

旧版 `train` 命令及 shape 模型仅保留作历史实验；它们使用简化对手、碰杠基本跳过，不能与当前真实规则训练混用。新训练命令为 `train-live`，一个批次内冻结权重，完整收集对局后按平均梯度更新，失败批次不更新。

生产机器人开关现已接入模型加载与校验接口。没有通过验证、匹配房间的活动模型时，开启 RL 会明确显示回退规则策略。不会把任意训练完成的文件直接用于实战。

另有 `training.constraint_runner` 双约束实验：分别训练整局胡牌、整局点炮的两个二元事件价值头，根据胡牌不足90%及点炮超过25%的幅度更新对应训练压力，不用总奖励取代两项达标条件。一个批次内冻结模型与压力，全部牌局通过后，用采样时的旧压力更新策略，随后提交新压力。非法、缺失或来源变化的批次不更新模型、Adam或压力。

```powershell
$env:OPENBLAS_NUM_THREADS='1'
python -m training.constraint_runner train --pretrained artifacts/rl/full/candidate-adam-54000-1024.json --episodes 256 --seed-start 56000 --workers 4 --output artifacts/rl/constrained/candidate-56000-256.json
python -m training.constraint_runner evaluate --model artifacts/rl/constrained/candidate-56000-256.json --pairs 100 --seed-start 1001400 --workers 4 --output artifacts/rl/constrained/evaluation-1001400.json
```

`--pretrained` 是显式参数迁移：保留旧模型指纹、源代码与所有训练种子，新阶段局数从0计，新事件头及优化器重置。`--resume` 才是同源码检查点续训；两者不能同时使用。报告会按完整局等权统计两个事件估计的Brier/logloss，但这些数值只是模拟器诊断，不是已认证的实战概率。新格式没有生产加载入口，仍需独立验证目标和真实房间规则。

## 当前规则边界

模拟器支持108张四人血战、换三张、定缺、胡后退出、一炮多响、碰、暗/明/补杠、抢杠与补牌、可配置流局结算和零和账本。训练评分单独修正了全手中张和暗杠门清，未修改生产牌型引擎。

当前默认规则配置是实验环境。用户已于2026-11-13确认自摸“加番”，默认采用自摸倍数×2，保留 `zimo_mode=add_base` 供旧实验对照。真实日志没有完整 room_options/overrides；封顶、余额不足支付、过水及特殊天地胡等尚未全部核实。暂定64倍封顶并在加番后封顶，这两项仍是实验假设，不能宣称模拟器已与真实房间完全一致。计分模式计入规则指纹，旧加底模型不能在新模式下续训或沿用旧评测。详见 `diagnostics/20261113-rl/房间规则核验.md`。

## 使用

在项目根目录执行，使用已安装的 Python 3.12。无需 GPU、PyTorch 或额外安装训练依赖。

```powershell
python -m training.runner train-live --episodes 256 --seed-start 40000 --workers 4 --batch-size 8 --learning-rate 0.3 --rules artifacts/rl/rules-addfan.json --output artifacts/rl/residual/candidate-40000-256.json
python -m training.runner evaluate --model artifacts/rl/residual/candidate-40000-256.json --baseline live --pairs 100 --workers 4 --seed-start 1000200 --rules artifacts/rl/rules-addfan.json --output artifacts/rl/residual/evaluation-1000200.json
```

`--baseline shape` 只用于旧基础策略调试；新修正模型必须用 `--baseline live` 评估。后者使用当前本地决策代码及准备部署的规则+RL组合，发送的都是模拟状态，不连接真实游戏。

一条命令完成新版本训练、对战评测、检查是否可以晋升：

```powershell
python -m training.cycle --episodes 256 --pairs 100 --workers 4 --learning-rate 0.3 --rules artifacts/rl/rules-addfan.json --output-dir artifacts/rl
```

再次运行同命令，会从该目录上轮模型接着训练，选择未用过的训练种子和下一批评测种子。每版文件独立保存；未达到上线条件时保留当前线上模型。生产服务固定读取 `artifacts/rl`；其他输出目录仅用于实验，写入其中的活动清单不会被生产服务读取。没有创建后台定时任务；这条命令运行一个完整学习周期后退出。

断点续训也可以显式指定：

```powershell
python -m training.runner train-live --resume artifacts/rl/residual/candidate-40000-256.json --episodes 256 --seed-start 40256 --workers 4 --learning-rate 0.3 --rules artifacts/rl/rules-addfan.json --output artifacts/rl/residual/candidate-40256-256.json
```

训练和评测种子不得重叠。若反复依据同一批评测结果挑模型，这批数据就成了验证集；正式晋升前必须重新选未用于调参的测试种子。固定种子不能消除当前规则策略中按时限回退带来的硬件负载差异，报告会标明这一点。

## 模型与晋升

模型文件是有尺寸、数值、特征版本和指纹校验的 JSON，不加载 pickle。候选策略只读取本家手牌与公开牌面，不读取对手暗手或未来牌墙。

自动晋升要求：

1. 实际部署的组合策略相对当前规则版本至少100个独立配对种子，全部正常终局，无非法/截断/账本错误。
2. 配对净分差置信区间下界大于0；仅平均分为正、胡率高或训练次数多都不够。
3. 模型、评测、规则、源代码版本一致；模型变化或规则策略更新后重新评估。
4. 有依据的房间规则认证档案且与实战请求精确匹配。实验规则不得伪标为认证。
5. 新修正模型在评测中实际改变过出牌，逐局计数与汇总一致；零改牌时的运行时限波动不能算学习提升。

认证档案尚不存在时不晋升。未来核对完成后，可将真实认证档案通过 `training.cycle --profile 路径` 交给流程检查；不要手改 certified=true 来绕过规则核验。

生产 `artifacts/rl/active.json` 引用经过校验的固定版本文件。每次加载核对哈希，篡改或丢失回退规则策略；上个清单保留在 previous-active.json。服务仍保留合法动作与可胡必胡约束。

## 验证入口

```powershell
python -m pytest -q
python tests/verify_live_strategy.py --output diagnostics/20261113-rl
```

测试包含真实环境完整对局、物理牌张和账本守恒、响应优先级、模型更新方向、隐藏信息隔离、序列/并行评测一致、房间/模型指纹、上线条件及回退。

方法参考：[Policy Gradient Methods for Reinforcement Learning with Function Approximation，原始论文页](https://papers.nips.cc/paper_files/paper/1999/hash/464d828b85b0bed98e80ade0a5c43b0f-Abstract.html)。本文献说明策略梯度方法，不是本项目强度证明。
