# Open-source Mahjong Benchmark Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans for the harness and superpowers:dispatching-parallel-agents for the two isolated adapters.

**Goal:** 实测两个固定版本的开源弃牌策略，决定借鉴或融合。

**Architecture:** 冻结本地规则基线和模拟器。候选只接收公开观察，弃牌分支离线替换；同一发牌种子四座轮换比较。失败明确计入，不接触实时进程。

**Tech Stack:** Python 3.12、Node 20、标准库、项目现有 pytest。

**Spec:** docs/superpowers/specs/2026-11-17-open-source-mahjong-benchmark.md

## Global Constraints

- 工作目录没有Git元数据，使用带SHA256清单的源代码快照代替worktree；所有修改限于诊断、计划和报告。
- 禁止修改生产策略/EXE；保留第三方MIT许可证，不安装或加载未知模型权重。
- 公开牌计数不得重复扣除被碰杠拿走的弃牌；已胡玩家不再动作。
- 相同规则、种子、冻结基线；统计单位为发牌种子。

## Review Focus

- 获胜者退出和最终账本守恒。
- 弃牌历史与真实牌河的区别。
- 非法动作、异常、超时不得被静默回退或遗漏。
- 同公开信息不同隐藏牌得到相同动作，输入不被修改。
- 评分受未核实规则及小样本影响，结论不得夸大。

## Tasks

- [x] 1. 冻结本地Python源码并记录哈希；编写评估门禁和聚类统计测试，先失败再通过。
- [x] 2. 并行实现 ebony 和 compromise 的公开观察适配及各自单元检查。
- [x] 3. 运行开发种子校准并固定留出数量，执行同规则四座配对评估；保存失败和时间记录。Ebony 耗时失败后停止后续单元并显式标记，Compromise/对照全部完成。
- [x] 4. 独立复查适配、数据和统计；验证快照未变化，输出中文结论及可复现命令。
