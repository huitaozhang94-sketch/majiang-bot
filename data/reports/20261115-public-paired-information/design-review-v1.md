# 公开条件成对标签小试：只读设计审查

结论：**未发现设计层阻塞，可进入既定纯fixture与源码验收。** 此结论不是对尚未审查的collector/checker代码或真实分支的认证。

审查对象：计划SHA `e94ebb26f7d4dac56330ff91566b0a87f588f1e2e55ca0aebe2583335108234e`；`training/real_case_curriculum.py` SHA `8fbc262b14221f62bf54199c37076c1c2b153ae53feb93e84272427b52866e73`。同时静读52源中的`environment.py`、`runner.py`、`srv/decider.py`及公共provenance接口。未调用采样器、Env、native、模型或任何新分支；未读6251开发或其他留出数据。

## 实现必须保持的有限边界

1. **先锁根，后筛候选。** firstroot资格只由公开阶段／菜单／历史决定；先封存前8个结构合格来源，再运行teacher候选门控。失败根保留拒绝状态并占原名额，不换同来源后帧、不拿第9来源补齐。source parity只是覆盖意图，不保证最终4+4或恰好512分支。baseline为原`baseline_shadow`，不能按PPO实际chosen、正优势或结果改选。

2. **碰来源不能由旧converter补猜。** `C.sample_root`要求每个明碰有明确`from_who`，并从该座历史中扣去被碰走的一张。冻结`runner.py`及risk canonical对列表碰填`None`，不能直接把该结果当完整sampler输入。必须从本局公开prefix中每次peng的pending_source/牌/接收者恢复，核当前meld序列及`history − claimed == river`；缺来源或不一致即拒绝。no-winner与普通本家摸牌保证其他座处于稳定13等效，此时已证非缺门弃牌才能用作当前清缺硬约束。

3. **候选排序仅限保存公开表。** native的forced表pressure已round到5位、risk到3位；`decision_candidates`来自`top_group`，并非无条件保证覆盖全部合法牌。可按这些已保存数值及固定tie规则选候选，不可称原始精确风险最优。若声称“全legal最小shanten”，必须额外证明公开表完整覆盖；否则只称保存候选表中的同最小shanten。必需字段和baseline条目缺失按计划拒绝，不能为通过而重算native或扩大候选。

4. **同seed不替代同world证据。** 同一规则内两臂必须同完整父状态／wall／allocation；clear8/16之间核物理world指纹相同、规则指纹不同。完整env指纹包含rules时不应要求跨规则相同。普通draw的last_draw_tile/player、drawn资格、非开局状态要显式恢复，dealer保持unknown；不得把7452世界seed派生的庄家混进公开root。no-winner/no-quad/no-prefix-payment条件使清空历史scores/ledger/kong-refund账本有明确范围。

5. **标签是完整suffix净分。** 首动作两臂各强制一次、均来自原完整合法菜单；此后全native/BH、cold4/freshW，有胡必收。净分包含对手自摸支出、未来杠与终局罚款／退款，本家先胡也要走到全桌终局。Hu/everfire用0/1而非次数，多响只记一次。报告每根每clear的16个配对差，不能把512枝当512独立局面，或把同world的两cap当32个独立样本。

## 标签能说明什么

`sample_conditioned_unknown`是满足公开物理库存及已验证清缺事实的条件复制牌先验；它不匹配对手策略、所有“此前没胡”的负证据或实际暗手分布。因此结果是该先验和冻结续策下的`Q_native(alt)−Q_native(base)`估计，16world离散度不覆盖后验模型偏差。

no-winner、本家首Hu机会前及全suffix收胡，合理避开了本次过胡历史锁；不能推广到任意根或承诺三过胡规则普遍等价。零起点结果不是原手历史总分，也不是实房公共EV；teacher表与限时native仍带来源和墙钟范围。成对数据不满足旧PPO行为轨迹合同，不能送入`P.update`。

本阶段只判断标签是否有动作区分与可重复信息；全零、负差、候选拒绝、半样本翻号和失败均保留，不自动拟合／部署。[原始研究资料范围说明](primary-research-notes-v1.md)提供方法背景，不替代本项目实证。
