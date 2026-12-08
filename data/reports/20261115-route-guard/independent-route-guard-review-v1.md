# Route guard 独立保存结果审查 v1

日期：2026-11-15。范围是设计、源码与合成 JSON；未创建实验预提交、保留新种子、运行烟测/正式牌局、读取旧 final/test 或执行策略/Env/pickle/模型。已冻结 UI 和 52 策略源未修改。

## 交付与冻结

| 文件 | SHA256 |
|---|---|
| independent_route_guard_check.py | 461f1b99fe9c3fa948d4eff4e29cc7d570838bd01ca3751db954c5a578b50540 |
| test_independent_route_guard_check.py | 2458857491eda260e5627d1c41dff6bf6d0a99d3c8f0acec780ab8c55bc05329 |
| 被审 driver route_guard_wholegames.py | 2410fccced2fc835b6274e09891ba8e7df9b4076b96aaedaa3e782888a3fbb43 |
| driver test | a7113430b05e1c2d4ec1adcf66f6a62524524477498cf7341495c3dd4ed0b2cc |
| 被审 helper offline_route_guard_policy.py | 971d66230d2b899712c27c02dcd86938da32b0d4677605a038d382fdfd208af6 |
| helper test | 2b8066d87b5d315792d90bfc75320919365d33275e2b6483733412a2a11faab8 |

本检查器不 import 上述 actor/driver 来做真实决策。测试中仅调用 driver 的源码/AST 合同函数，核52源、传递依赖和自身 pin；没有 prepare、exposure 扫描或 game 调用。正式检查只导入已 pin 的严格公共 schema、库存和整数窗口数学，以及旧纯 JSON 账本/事件函数。

## 必要审查发现及处理

1. 初版 driver 的 sidecars 漏了 actor 实际使用的三个公共 audit helper。已向作者指出；最终 driver 用 AST 解析唯一 literal `SOURCE_PINS`，把这三项及其余传递依赖收进事前合同，并核当前字节。本检查器独立核同闭包，不靠运行时才发现。
2. checker 的资格门控已与最终 helper 对齐：`current_player` 必须显式整数且等于本家，`has_drawn` 为布尔，`pending_kind` 必须存在且为 None。未知/抢杠阶段退回原动作，不能误判为稳定弃牌。
3. 检查器自身 header 的 SHA 与 sidecars 再独立交叉核对，避免只核其中一套字段。

当前没有阻止按计划进行开发烟测的已知源码问题。这不是算法强度放行或生产批准。

## 检查内容

- 固定3051700..3051731、clear8、32×(baseline+4relative hero)，dealer/hero关系和160个唯一key逐项匹配；不接受删失、额外归档、改名、重试遗留或 failed-experiment。
- 外部 precommit SHA、完整合同FP、52源集合/快照树、actor/driver/checker/test及所有 sidecar 字节。所有路径限制在工作区，游戏三类文件必须在本输出目录内。
- 烟测只认证3051700固定5局；证书字段含 `status=passed_saved_route_guard_smoke`、precommit/FP、精确checked_keys、三个 basename→SHA maps、checker/test SHA。rest lock必须绑定原证书SHA；full再次核原5个文件没有被改写。
- 每步严格公共 request/hash/房规/BH2/.5/8/RLoff；native调用一次、四LRU零缓存和W50k10k记录；非hero保持基准，所有合法Hu/Zimo保留；完整诊断与实际执行一致。
- stable own-discard 库存重算：river只计实物一次，meld镜像不重复，杠4实物/3结构；赢家暗手保留，容量仅作模拟表示一致性。不把该约束称为精确牌墙或对手分布。
- 全部同最佳向听候选、完整两摸路径、整数hit/ready与公开副本数；route/flush保护谓词、逐家三个风险通道、总pressure、fan容差及字典序重新计算。超时/不完整模型只能保基准。
- 逐笔支付零和、每步公共scores/winners与事件连续、Hu报价/活跃付款人和已胡退出、完整终局、曾Hu/曾点炮二元指标从事件重算。退出后其他终局结算保留；不是胡后直接截断。
- 所有128同source/同seat对照保留。首公开前缀分歧、shadow不等于同public基准、非hero改牌、无改牌但终局不同均单列；不以噪声为由删种子。
- 全160结果才计算统计。每source先聚合四相对位，再对32 source做固定seed3051732、2000次整簇bootstrap；主权重6/8/8/7除29，另报全四座。baseline/candidate/delta分别给CI；net_per29是均值乘29，不改写历史盈利。点目标80%/30%/+250与CI分开；零干预明确不能称改进，完整性passed不等于晋级。

## 实际验证

先观察缺检查器的RED，后逐项实现；unknown/conflicting phase也观察RED再补齐。最终命令：

```powershell
python -B -m pytest -q -p no:cacheprovider diagnostics/20261115-route-guard/test_independent_route_guard_check.py
```

结果：**8 passed，21 subtests passed，7.07秒，exit0**（工具记录1974e9）；`--help` exit0。覆盖篡改动作/整数/路径副本/风险/route/stock/公开输入/fan/控件、未完成CS、Hu优先、逐笔ledger/event/指标/cache/native次数、已胡后自摸付款、32source权重、额外归档，以及合成5→证书→155→full160全链和篡改summary引用。没有实际新牌局或新终局标签。

pytest退出时本机 pyreadline3 有 Console析构的 Windows句柄提示；测试进程 exit0，测试本身无失败。本次不修改该环境依赖。

## 可运行检查命令（仅供root在实际完成后执行）

```powershell
python -B diagnostics/20261115-route-guard/independent_route_guard_check.py --output OUT --precommit-sha256 PRECOMMIT_SHA --phase smoke --report OUT/independent-smoke-v1.json
python -B diagnostics/20261115-route-guard/independent_route_guard_check.py --output OUT --precommit-sha256 PRECOMMIT_SHA --phase full --smoke-certificate OUT/independent-smoke-v1.json --smoke-certificate-sha256 SMOKE_SHA --report OUT/independent-full-v1.json
```

报告独占创建，不覆盖。未完成时不认证，也不读取未完成的逐局数据。

## 仍有的边界

原生基准、V选项、启发式逐家风险和route plan是来源绑定的保存测量，不在本检查器重新运行；这可避免额外时限/缓存噪声，却不能独立证明原测量公式最优或概率校准。逐步108/bytecode隔离依赖运行时断言及源码记录，本检查器不读取暗手重建。仅终局事件/合法菜单与已知wall/退出边界能被纯JSON复核，不能认证真实房间全部规则。即使开发点估计达标，也仍需未曝光完整对局、两clear分别验证和真实追踪。
