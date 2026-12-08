# 换电脑后自动出牌恢复 Implementation Plan

> Execute inline under the user's request to follow the supplied troubleshooting steps.

**Goal:** 恢复本机微信麻将的启动、抓帧、策略服务和自动出牌链路。

**Architecture:** 共用微信容器枚举与筛选；TLS 按镜像大小及入口签名选择已验证版本；保留现有原生客户端，仅更新适配模块。

**Tech Stack:** Windows、Python 3.12、Frida 16.3.3、PyInstaller archive。

**Spec:** 用户粘贴的故障步骤；本机实测 RadiumWMPF 26318、NetworkService PID 56800，任务栏仍指向旧路径。

## Constraints and review focus

- 排除 WXWork、没有 flue.dll 的进程；等待真实 NetworkService，重连时重新枚举。
- 未知镜像或入口签名不一致时禁止使用旧地址。
- 策略解释器必须能导入 numpy；独立诊断环境使用原客户端 Python 3.12.13 DLL。
- 保留原生策略、人工接管、牌局状态和 UI 模块；修改前备份。
- 路径随项目迁移；桌面和已有任务栏入口统一启动 v2。

## Tasks

- [x] 添加能复现企业微信误选、缺少 numpy、启动时遗漏 PID、新镜像被拒绝的回归测试并观察失败。
- [x] 修复 ssl_capture 的进程枚举、筛选与 26318 TLS 配置；更新适配器版本记录。
- [x] 修复启动器及入口脚本的 Python 发现、numpy 检查、decoder PID 传递。
- [x] 运行相关测试，备份并更新客户端中的适配模块；核对其他归档成员未变。
- [x] 修复本机快捷方式，启动服务和客户端，检查健康响应与实时抓帧。
- [x] 记录实测结果，明确区分挂钩成功、收到牌局帧与自动出牌回传。

## 验证记录

- 默认启动入口使用 Codex 自带的 Python（已验证 numpy、SSL、服务启动）。`py312/` 为匹配 decoder.pyd 的独立诊断环境，不作为默认桌面启动解释器。
- 首次 20 秒诊断挂钩 2/2；游戏最小化且停在结算页，未收到牌局帧，未据此宣称出牌成功。
- 客户端 23:50:50：`TLS decoder ready (PID=56800, WMPF=26318, hooks=2/2)`。
- 恢复牌桌并开始练习局后，23:52:50 AI 建议打 1条，执行 `double_tap(1139,757)`；23:52:51 收到本家 P2 出 1条的协议回传。
- 桌面和现有任务栏快捷方式已读回：目标为当前可用 pythonw，参数指向 `D:\MAJIANG\破解\launch_robot_v2.py`。
- 客户端备份及逐模块核验清单：`backups/20261207-migration/client/manifest.json`。仅更新 `ssl_capture`、`wechat4_native_adapter`，1273 个其他模块及非 PYZ 归档成员保持原始压缩内容。
