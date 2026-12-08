# 原生复盘报告页签设计与实施计划

> 使用 writing-plans 与 TDD；用户已免设计审批，当前任务直接实施，不另开工作树或并发修改共享源。

**Goal:** 用户在原生机器人第五个“复盘报告”页签看到经确认历史、训练证据阶段与三个目标的差距。

**Architecture:** 新 `native_ui/native_review_panel.py` 提供纯 `format_review_status(data)`、有界只读文件加载和可注入 Tk/ttk 的只读面板。`native_manual_control._install_scroll_layout` 只增加一处挂载；build 的 `EXTENSIONS` 增加该模块。报告是截至 `updated_at` 的快照，3秒刷新仅重读文件，不生成报告，不访问其他文件或服务。

**Tech Stack:** Python3.12 标准库与现有 Tk/ttk；不增依赖，不启动GUI/机器人，不build或替换EXE，不写staging。

## 数据与页面

- schema=`native-review-status-v1`，时间为带时区ISO时间。
- historical：`confirmed_games/hu_games/fire_games/net`，固定29/15/11/−108的历史口径；范围11/13 18:00—11/14 06:00。Hu和曾点炮可同局，不能相加当局数。
- targets：`hu_rate_min=.8/fire_rate_max=.3/net_per29_min=250`，用数值计算点估计是否满足；预测不作为实测。
- candidate：`name/status/evidence_scope/metrics/summary`。status为not_evaluated/evaluating/rejected/passed；scope为none/component/whole_game/live。metrics是null或同historical的四数字对象。passed整局/实战必须有完整数值且满足三个目标；组件通过仍非整局/实战达标。
- new_live：null或完整四数字实测，null明确“暂无已确认新实战数据”，绝不补0成绩。
- 只读可滚动Text、刷新按钮、检查时间与报告更新时间。冻结包默认EXE同目录review_status.json，开发默认模块目录；测试可注入path。
- 文件缺失/读取异常/超过128KiB/非法JSON或schema显示“报告未载入”，不展示路径、脚本或哈希。销毁取消定时器，重复手动刷新不新增定时器。

## 实施顺序

- [x] 先新增formatter/schema、文件界限、Tk替身生命周期测试，以及必要layout/build集成测试，观察RED。
- [x] 实现新面板，最小增加第五页挂载及EXTENSIONS；纯测试Widget补after/after_cancel。
- [x] 跑新测试与无GUI的原手动确认/展示/build测试；原真实Tk布局用例本轮不运行，新增fake布局集成覆盖第五页与原四页/固定操作区。
- [x] 末核改动范围、源码哈希、原文件备份。根随后独立build/deploy，本任务不执行。

## 修改前字节备份

全部保存在`backups/20261115-before-review-tab/`，拒覆盖不同字节：

| 文件 | 修改前SHA256 |
|---|---|
| native_manual_control.py | 4dc18eb307f2bce14aa35571b2ac5fe92a9efb501e977b1c90ac013cc06418f7 |
| build_native_advice.py | ac681b8af53cb0b7ecfb110066a99c6c4c5f11ad767e27cd46d1866168dc3a17 |
| test_native_manual_layout.py | 925e6b156de966eeb6e90f06a4824f77f86e8adeb79a9457b1f6ef42920a615d |
| test_manual_build.py | d00f703f28a6d41c698257723800cc58c5ff1adae3571df0c34feb1f54d3f241 |
| manual_control_test_helpers.py | 7d72385cfe06d597f74dca7cb8fe0d5a1e6c2f392296a8471fdbc2eae555f121 |
