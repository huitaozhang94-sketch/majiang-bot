# 今晚实战复盘与策略修复

**Goal:** 复盘北京时间18:00—19:39:15的全部实战，修复有公开状态和执行证据的问题，验证后更新本地服务。

**Architecture:** 保留日志快照与旧源码。复盘按局开始时间去重，逐笔核对胡杠分；实战策略只读公开牌。暂停的RL训练不恢复，无长期胜率承诺。

**Tech Stack:** Python 3.12 / unittest+pytest / 本地HTTP服务。

**Spec:** 用户“今天晚上的对局全部复盘然后重新优化”；前次实证位于diagnostics/20261113-manual-review。

- [x] 审计：diagnostics/20261113-evening-review/analyze.py、review.json、audit.md；补齐总日志中的轮转局，分开胡牌率/盈利率/点炮次数。
- [x] 公开损失压力：srv/strategy_value.py，tests/test_evening_loss_pressure.py；合法公开杠根提高风险严重度，缺门及已胡对手除外，不推断未知暗手和封顶。
- [x] 安全退听：srv/decider.py、srv/advice_text.py，tests/test_evening_ready_defense.py；在还有摸牌机会时，允许比较全体未胡对手的共同缺门安全牌。使用退听进攻值0作为保守下界，只有原保听方案相对收益减损失压力为负才可能选中，不把不同向听的进张直接比较。
- [x] 杠牌：srv/decider.py的_gang_value_ok，tests/test_evening_gang.py；复现进张33→13问题，再比较可公开推导的补牌改善和结构损失，保留合法胡优先。
- [x] 检查边界：宽听/低威胁保持进攻；缺门未知不宣称安全；不能忽略仍活跃的其他对手；不在无下一摸时用零进攻值假定弃听没有查叫代价；模拟模型关闭情况下合法动作不改变协议。
- [x] 综合验证：相关回归、项目pytest、全部晚间可执行建议前后重放、独立代码审查。
- [x] 部署：确认当前服务身份和空闲状态，备份后重启单一服务，健康检查及关键只诊断请求核验，写部署记录。完整报告区分缺陷修复与未经实战验证的收益变化。

