独立 postflight checker 已固定，准备期间只读冻结策略源码和 toy fixture，没有打开 active320 的结果、journal 或 summary。未修改预提交、driver、RPC、worker、旧 smoke、native 或52共享源，也没有运行游戏。

`formal_postflight.py` SHA256：`83454d02d50c3935b0dd214f0920780c55e9604884df143fab2192ed9884fb96`。规则和依赖哈希已预先写入 `postflight-checker-contract-v1.json`；8项 synthetic-only 检查通过。

完成后核验完整320文件／角色／规则／源指纹，journal文件SHA和逐行公共SHA、合法菜单及actor边界；由action／payment／hu／terminal事件独立核对公开运行分数、零和账本和曾胡／点炮，重新计算全部320主指标及三套32seed簇CI。每步108张物理守恒仍来自已冻结环境当时的运行断言；公开 postflight 不尝试重建暗手牌墙，报告明确该限制。

因果审计比较同seed、同clear、同hero基线。首个实际动作差异前，公共观察和执行动作必须逐步一致；首差必须出在hero，当前动作不同于oldshadow且oldshadow等于同public基线动作。此前公共状态分歧、对手首改、oldshadow不匹配、等轨迹却终局不同均标记timed-policy／前缀噪声。相同执行轨迹下的oldshadow分歧也保留；零shadow改动作却轨迹／终局不同单列。首次合法hero改动后的正常分支演化不当作新的前缀错误。任何噪声都不删除、替换或重新加权seed，原始全部主指标保持不变；不输出有利子集强度。

等待root确认320终局后，由root执行：

```powershell
& 'C:/Users/EDY/AppData/Local/Programs/Python/Python312/python.exe' -B diagnostics/20261114-observed-rules-policy/formal_postflight.py --validate --output diagnostics/20261114-observed-rules-policy/formal-clear8-16-2001300-v1
```

程序要求summary已完整生成、无failed-experiment、320结果和320 journals齐全，输出新文件 `postflight-validation-v1.json`，不覆盖原始summary，也不重新调用策略／环境。该命令本轮没有执行。
