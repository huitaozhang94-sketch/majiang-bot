# Native Panel Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 改善现有原生面板的信息阅读、操作层级和色彩。

**Architecture:** 新增纯展示模块 native_panel_design，复用已有 Tk 变量与原控件回调。在 manual UI 构建及轮询时装配与刷新，归档 builder 包含展示模块。

**Tech Stack:** Python 3.12、Tk/ttk、现有 PyInstaller builder，无新增依赖。

**Spec:** docs/superpowers/specs/2026-11-16-native-panel-design.md

## Global Constraints

- 不修改策略、网络、执行门禁或许可逻辑。
- 正文对比度至少 4.5:1；640×520、150% DPI 下主操作可见。
- 保留人工确认 token、设置 ACK 与原回调。

## Review Focus

- 当前等待与历史建议不能混为一个可执行操作。
- 长手牌、长说明、连接失败不能撑出窗外。
- 调小窗口后设置提示可换行，按钮可操作。
- 切换页签或滚动不移动固定确认区。
- EXE 新增纯展示模块必须入包且策略归档不变。

## Tasks

- [x] 1. 新增当前行动中文化与配色对比度测试，先运行确认失败。
- [x] 2. native_panel_design.py 实现 configure_theme、finish_panel、refresh_panel、decorate_text；在 native_manual_control.py 和 native_advice_extension.py 复用。
- [x] 3. 原设置行重新 grid 排布，保持按钮、变量、回调和父容器不变。复盘正文统一阅读样式。
- [x] 4. 运行 native_ui 测试、原归档回放和 150% DPI 布局验证；在离线预览实机检查五页签并保存截图。
- [x] 5. builder 打包展示模块，验证未改归档成员，记录构建与安装限制。

## Execution record

已捕获当前运行面板；非 Git 工作区，直接备份受影响源文件后执行。依据用户长期偏好直接检查、修改、验证，不增加设计审批回合。

2026-11-16 验证：93项测试通过；171条生命周期回放全部可显示；独立复核确认仅替换3个界面扩展、新增1个展示模块，其余1266个PYZ成员及14个CArchive条目完全一致。因当前安装版本含微信4适配和截图保留，新增 build_native_ui_update.py 以当前安装版本为基础，而非从原始EXE重建部署。

复核发现最小窗口展开摘要可能挤掉正文，已改成独立非模态阅读窗；新增真实Tk几何回归验证，复核通过。原生参数回调会将非选中按钮重绘为旧灰色，为轻微视觉差异，保留原回调。

当前进程PID12848仍运行。已启动隐藏安装助手PID3892，只持SYNCHRONIZE等待权限，不停止或启动机器人；正常退出后验证哈希并原子替换。状态见 artifacts/ui-redesign-20261116/deployment-status.json。安装后的真实客户端窗口仍待下次正常启动验收。
