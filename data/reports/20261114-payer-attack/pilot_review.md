Development pilot 已准备，未生成真实预提交、未运行任何game。`payer_development_pilot.py` 固定16seed78100..78115、clear8、baseline+4relative heroes共80局，workers2、每game新spawn；所有策略都来自current2bef，未加载旧策略，也未构造RPC子进程。只复用冻结RPC文件的纯public schema验证函数，其SHA已绑定。

双方所有座位均为native默认BH2/.5/8、use_rl=False。actor只接收公开body、合法动作和纯函数依赖；不接收env/seed/墙/其他暗手。candidate hero先调用未缩放baseline shadow，再临时应用冻结α1 scalar；每次finally恢复，其他座位不接管。baseline已选HU/ZIMO直接保留，无学得Hu/Guo模块。未知room模式维持原值；已知模式且0付款人固定输出0，此边界有toy检查。

精确H context贯穿game，W每次policy调用新建50k/10k env=True；与formal逐request H context的封装跨度差异明确记录，过程memo仍保留。candidate hero多一次baseline shadow调用，其缓存／墙钟影响也是预声明执行profile的一部分。结果只作development方向检查，不作严格因果或最终holdout证明。

合同绑定完整52源／snapshot2bef、sidecar helper db2a115f…、native源码81222a…、pure-schema be60d91f…、规则FP027f9405…，launch及每game前后核对。current禁pyc读写并记录模块路径。每步合法／108／零和／账本断言；保存逐actor公开journal、terminal net/hu/ron-fire及events/ledger，group以sourcegame seed划分。无拟合、无部署；一次失败使整批无有效summary，不替换seed。

统计是16个seed整簇，同绝对hero的baseline对照，分别给all-four、每relative seat及6/8/8/7加权结果、baseline/candidate/delta的区间和退化标记。net单位原始分数，另列×29期望单位，不能叫历史盈利。没有把80个arm当80个独立样本。

验证：4项pilot toy检查GREEN，3项scalar检查GREEN。只读52源／80排程合同核对通过；只读扫描28个已知曝光／计划／reservation元数据，无78100..78115重叠。后续prepare和run仍会重查。当前输出目录 `development-clear8-78100-v1` 不存在。

代码SHA：`e19cd6005a7dcc53e0041a06f5761aae08ccf1721a14dc6497916c57610b69fc`。只读候选policy FP：`fb6a2becb016fdf748d85fcd7a8293bc9ad290d739fc2f3e1edde377a09aebbc`；正式预提交由root审查后生成，当前没有reservation。

供root审查后、正式320终局且无CPU竞争时执行（此处未执行）：

```powershell
$env:OMP_NUM_THREADS='1'; $env:OPENBLAS_NUM_THREADS='1'; $env:MKL_NUM_THREADS='1'; $env:PYTHONUTF8='1'
& 'C:/Users/EDY/AppData/Local/Programs/Python/Python312/python.exe' -B -u diagnostics/20261114-payer-attack/payer_development_pilot.py --prepare-only
& 'C:/Users/EDY/AppData/Local/Programs/Python/Python312/python.exe' -B -u diagnostics/20261114-payer-attack/payer_development_pilot.py --run-precommitted
```

run还检查formal320的完成summary文件存在且无failed-experiment，仅检查完成条件，不读取其净分／胜负作调参。独占launch-lock拒重复启动；无通用seed／规则／worker参数可事后修改配置。
