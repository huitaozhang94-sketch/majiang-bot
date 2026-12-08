# 客户端动作映射静态调查（2026-11-13）

结论：本次实际使用的客户端可以用 `action_type="wait"` 表示无点击暂停。`noop` 经过相同路径。`pass` 和 `guo` 都映射到“过”按钮，不能作为暂停。返回 `hu` 可以使用客户端现成的 `btn_tang` 兜底坐标路径，无需把服务端动作伪装成 `tang`。

这里只读提取了 PyInstaller 归档代码对象、Nuitka 常量和机器码并反汇编，没有导入或执行机器人模块，没有启动、修改机器人或服务。结论针对下列二进制，不是已完成实机点击验证的声明。

| 文件 | SHA256 |
| --- | --- |
| `../解包/WeileMahjongBot/WeileMahjongBot.exe` | `5133a9d64c4e7aff71e94ba5d762c813fa18c0a617b0c202b2b370a261c23e6f` |
| `../解包/WeileMahjongBot/_internal/core.pyd` | `50713bfab1f949eee79943fe317942cfeaad7d2aaa5054cbd858ca38f12195e6` |

## wait 的四段链路

1. `comms.remote_decider.RemoteStateDecider._remote_decide` 的归档源行 598–601：读取 `data.get('action_type', '')`，只有空值返回 None；非空值直接 `Action(type=atype, tile=_parse_tile(data.get('tile_label')))`。源行 641 返回该对象。`Action` 所在原生 `core.interfaces.ai_engine` 是普通 dataclass，类型字段是字符串；没有动作枚举转换。
2. `RemoteStateDecider.decide` 源行 503–506：调用上述方法，结果非 None 即调用 `_net_ok()` 后直接返回。不检查动作是否属于菜单，不走本地 AI fallback。
3. `DefaultGameLoop._map_action_coords` 在 core.pyd 的 VA `0x1800eb5b0–0x1800ef51d`。`0x1800ecaaf` 检查动作白名单（常量 579），其中没有 wait/noop；`0x1800ecade` 的不包含分支跳 `0x1800ee1a1`，随后 `0x1800ee9b0` 只检查是否 gang。非 gang 分支 `0x1800ef506` 将原动作 r14 放入返回寄存器，经清理原样返回。因此不会生成 tap/discard。
4. `executors.window_executor.WindowExecutor.execute` 源行 236–250 仅 tap/double_tap/swipe/discard 会调用输入操作。未识别的类型走源行 253 `return True`，不点击、不报执行失败。

额外核对看门狗：`_WATCHDOG_ACTIONS` 常量 51 是 `('hu','zimo','peng','gang','chi','an_gang','tang')`。`0x1800bbe88` 对动作类型做成员判断，false 经 `0x1800bc07f` 跳 `0x1800c400d`，跳过重复动作重试/兜底分支并重置相关计数。wait/noop 不会触发该操作兜底。

证据：`client_dispatch_bytecode.txt` 第 5、425、437、663、784 行；`client_map_action_coords_native.txt` 第 1429、1443、3515、4284 行；`client_execute_dispatch_native.txt` 第 404、474、496、5992 行。

## hu / zimo / tang / pass / guo

- 映射字典（常量 580，原生 `0x1800ecae4`）包含 hu→btn_hu、zimo→btn_zimo、tang→btn_tang、pass→btn_guo、guo→btn_guo。
- 常规按钮查找没有命中后，`0x1800ed59f` 检查 `action.type in ('hu','zimo')`；成功则遍历视觉按钮，`0x1800ed702` 比较名称 `btn_tang`，命中在 `0x1800ed73b` 跳 `0x1800ed7f0` 提取按钮 bbox 并构造点击坐标。hu 与 zimo 共用这段，不存在仅允许 zimo 的限制。
- 实际日志 `../解包/WeileMahjongBot/logs/games/round_1_20261113_000604.log` 第 2469 行（00:07:42）记录服务端返回 Action(zimo)，第 2473 行记录 `mapped zimo → btn_tang(未纠正残留兜底)`，随后执行 tap。该实际记录验证 zimo 的兜底曾运行；hu 的同路径结论来自原生控制流，并非当局真实发生了 hu 点击。
- 00:07:27 第 1931 行实际映射 guo→btn_guo；对应服务端已返回 guo，并不能证明客户端会拒绝 hu。

## 边界和可复核方式

成功收到 wait 响应的链路可以无点击。**客户端自身的网络重试耗尽路径仍在 `RemoteStateDecider.decide` 源行 515–517 返回 `Action('pass')`**；服务端改成 wait 不能修改这条没有收到响应的路径。因此不能把本次服务端修复描述成“所有断网场景均保证不点击”。

`python diagnostics/dump_client_dispatch_bytecode.py` 仅使用 PyInstaller 归档读取器提取 code object，递归调用 dis，不执行客户端代码，重新生成带 SHA256 的 Python 字节码证据。原生证据保存于两个 `*_native.txt` 文件；常量辅助解析脚本 `inspect_client_mapping.py` 只支持所需常量类型，在不相关的后续常量 1092 停止，映射/看门狗所需的 51、579、580、583 等均在成功解析范围内并通过机器码引用核对。

最小后续离线验证可以用 mock HTTP 返回 `{ "action_type": "wait" }`，对输入设备接口设置“调用即失败”的 spy，并覆盖无按钮、仅 btn_guo、btn_tang+btn_guo 三种视觉结果；预期 remote 返回 wait、映射前后同对象、execute 返回 True、输入接口调用数 0。hu 用 btn_tang+btn_guo 应产生 btn_tang 中心的一次 tap。这需要执行经过审阅的客户端方法或重建的隔离测试 harness，本次只读调查未执行这些方法。
