# Five Module Redesign Implementation Plan

> **For agentic workers:** Use inline execution plus independent settings/report page subtasks under dispatching-parallel-agents.

**Goal:** 让五个下方模块按客户任务呈现内容与操作。

**Architecture:** 主代理处理native_workspace_pages（建议、总览、诊断）和装配；独立子任务负责设置页native_settings_page和复盘页native_review_panel，避免共享编辑。

**Tech Stack:** Python3.12/Tk，纯展示增量归档，无新增依赖。

**Spec:** docs/superpowers/specs/2026-11-16-five-module-design.md

## Global Constraints

不修改游戏、策略、网络、许可、原按钮回调和确认门禁。不将模拟当实战，不将空状态当0成绩。

## Review Focus

等待和历史建议混读、窄窗裁剪、重复滚动区、暂停显示误停机器人、报告刷新丢失阅读位置。

- [x] 当前页面证据及现有变量/报告口径检查。
- [x] 独立实现设置和复盘；主代理实现建议分组、状态总览、诊断搜索与显示暂停。
- [x] 集成页签、样式与轮询，补充真实行为回归验证。
- [x] 全部原生测试、150%DPI及五页实际检查、独立复核。
- [x] 在当前安装版本上构建一次合并更新，等待正常退出，不覆盖并发更新。

已停止上轮本任务创建的旧安装助手4452；未停止机器人。两个选中态修正会合并到本轮更新。

验证完成：109项native_ui测试通过；108项人工打法/策略集成测试及5个子测试通过。独立复核发现并修复无说明响应隐藏路线页、最小宿主高度下正文不可读两项问题；新增两次轮询、正文高度及控件边界回归。补充复盘卡片字体层级回归，防止旧控件统一样式覆盖新卡片字号。

并发“策略调整”任务已按用户要求扩充人工路线并安装至3d022abf…；本轮基于这个最新EXE打包，其manual_control成员逐字节保留，只改review/design两个展示模块并新增workspace/settings两页模块。其余1268个PYZ成员及14个非PYZ条目逐字节一致。包SHA256：4b451188a3083f43ac3372e1cd7e151ba1107d5b0952fe1b82956345afeb0b90。

隐藏助手25148等待当前机器人27204正常退出后原子安装；未停止或启动机器人。本轮真实离线预览已打开。实时状态：artifacts/ui-five-modules-20261116/deployment-status.json；安装后真实窗口仍待下次正常启动验收。
