# 独立 Win loader 只读复核

冻结 loader SHA256：`731a04be43be1fe740f741ad7f4229e976df65f06d67d76eb9183101cf46f71b`。

结论：本次未发现阻塞冻结离线训练适配器使用的问题。复核未训练模型、未读取验证或最终测试数据、未修改 loader、collector、共享源码或标签。

- 定向验证：13 项测试和 16 个子用例通过，进程 exit 0。
- 实际严格加载：32 个源游戏、90 根（60 接炮、30 自摸）；180 主分支、2905 次转换检查、8 条逆序审计分支。逆序分支不增加世界数。
- 覆盖：24 个公共杠根、2 个 last-kong 根、63 个已有账目根；实际抢杠根为 0。
- 源计划身份、原始 case/hand/group/seat/step/offer1、公共哈希、路径和文件 SHA、成对世界指纹均匹配。
- 训练目标保留完整 accept 续局净分，以当前公开报价作为下界；terminal 绝对标签及 decline-minus-accept 差值均重算。accept 强制 hu=1、dealin=0。
- 根后事件标签由冻结 collector 的事件/账目起始索引切片产生；原有账目及响应队列仅保留上下文。未来首次弃牌、next offer、repetitions 均不进入 returned case。
- 多 job 的共同执行合同与各 job 的计划指纹、原 manifest lineage 分别保留。缺失、不完整或 errors 非空的 job 整体拒绝。

边界：90 个真实包的完整 accept 净分均恰等于报价；额外 +3 收入和抢杠只由临时夹具覆盖。每根只有一个实际世界，不能解释为公共条件 EV。续策有时间预算，本复核没有证明严格的时间无关轨迹复现，也未重放隐藏世界。

可复现命令：

```powershell
& 'C:\Users\EDY\AppData\Local\Programs\Python\Python312\python.exe' -m pytest -q -p no:cacheprovider diagnostics/20261114-sim-win-labels/win_loader_checks.py
```

实际包加载入口：`load_many([smoke4/manifest.json, remaining28/manifest.json], expected_kernel_source=public_win_search.source_fingerprint())`。完整计数及边界见同目录 `independent-loader-review-v1.json`。

