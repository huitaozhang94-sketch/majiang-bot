# ebony72/Mahjong：血战规则与策略输入静态审计

日期2026-11-13；固定提交 `2d46ffa0ba84f486c336935d8f3e105f4e39e5a2`。仅读文本，没有执行仓库代码。本报告负责game_core、xzround、xzplayer、xzscore、strategyz；compare_ai/rollout由主任务另审。

结论：**比另外两个候选更贴近血战到底，可以作为规则与专家策略的候选基线；不能据此证明强度高于现有策略，也不能原样接入当前房间。**

|核查项|源码事实|适配影响|
|---|---|---|
|血战胡后退出|next_player跳过winners；胡/自摸/多响后检查第三家胡或牌墙空|核心轮转方向正确|
|定缺|开局选缺；人类出牌合法菜单优先缺门牌；策略也先处理缺门|需交换本地筒/条编码并逐状态比对|
|换三张|game_core发13张、庄家补1张后直接定缺→play，未见换三张阶段|当前有换三张的房间须补环境阶段及策略|
|完整收尾|空墙且不足3人胡调用update_finalScore，包含查大叫/花猪/退税|要核对具体地区规则和实际账目|
|已胡后收费|自摸只向未胡玩家收费，人数动态计算|符合血战方向；本地金额/钱包上限需另适配|
|基础牌型|对对2倍、金钩4倍、七对4倍、清一色4倍，根再乘2^n|番型表未覆盖所有本房间标签，不能等同本地算法|
|附加倍数|自摸/抢杠/杠上花/杠上炮分别乘2；天/地胡另设32倍路径|必须核对自摸加底/加番、根、叠加和特殊规则|
|封顶|已审计评分路径未见可配置最大番或封顶裁剪|不能声称与房间封顶/破产支付一致|

规则证据：[轮转与winners](https://github.com/ebony72/Mahjong/blob/2d46ffa0ba84f486c336935d8f3e105f4e39e5a2/xzround.py#L38-L46)、[自摸及第三胡终止](https://github.com/ebony72/Mahjong/blob/2d46ffa0ba84f486c336935d8f3e105f4e39e5a2/xzround.py#L336-L360)、[初始化直接定缺](https://github.com/ebony72/Mahjong/blob/2d46ffa0ba84f486c336935d8f3e105f4e39e5a2/webgame/game_core.py#L92-L133)、[收尾调用](https://github.com/ebony72/Mahjong/blob/2d46ffa0ba84f486c336935d8f3e105f4e39e5a2/webgame/game_core.py#L231-L237)、[牌型及结算源码](https://github.com/ebony72/Mahjong/blob/2d46ffa0ba84f486c336935d8f3e105f4e39e5a2/utils/xzscore.py)。

## 信息可见性边界

strategyz默认Oracle=False。弃牌函数仍读取所有对手hand计算真实花色分布GPhi，但仅Oracle=True才将它赋给决策用Phi；默认Phi来自guess_color_distribution。只凭静态读到hand就说默认策略作弊不准确；但严格公开信息接口仍应删除该多余暗手读取，防止开关误启，并通过同公开状态、不同暗手的动作不变测试验证。[开关](https://github.com/ebony72/Mahjong/blob/2d46ffa0ba84f486c336935d8f3e105f4e39e5a2/strategyz0614.py#L24-L27)、[真假花色分布及切换](https://github.com/ebony72/Mahjong/blob/2d46ffa0ba84f486c336935d8f3e105f4e39e5a2/strategyz0614.py#L676-L698)。

kgbase扣的是本家手牌、所有公开副露和牌河，没有扣对手暗手或读取真实墙序。game_core发送前端状态时，只有stage=over才附对手手牌。因此“游戏引擎对象包含全部手牌”和“正常决策使用隐藏牌”必须分开。此轮未全面递归审计所有调用依赖，不能宣称完成无泄漏证明。[kgbase源码](https://github.com/ebony72/Mahjong/blob/2d46ffa0ba84f486c336935d8f3e105f4e39e5a2/xzplayer.py)、[前端手牌披露条件](https://github.com/ebony72/Mahjong/blob/2d46ffa0ba84f486c336935d8f3e105f4e39e5a2/webgame/game_core.py#L562-L581)。

## 策略可借鉴范围

strategyz是专家启发式，不是已训练的神经网络。候选要点是定缺处理、公开未见库存、清一色机会、七对、弃牌、碰杠与是否接炮的统一决策入口。清色分支考虑主色持有量、剩余摸牌机会和有几家缺该色；可以作为本地清色路线的对照，而不是凭复杂度判断更强。[主弃牌逻辑](https://github.com/ebony72/Mahjong/blob/2d46ffa0ba84f486c336935d8f3e105f4e39e5a2/strategyz0614.py#L638-L735)。

game_core注释仍称advanced私有未公开，但本次固定提交树确实包含strategyz0614.py和hytreekong.py；应以实际树为准。ImportError时advanced不可用且初始化会退回initial，所以任何后续评测都须把实际加载策略名记录下来，不能只看请求配置。[加载与回退](https://github.com/ebony72/Mahjong/blob/2d46ffa0ba84f486c336935d8f3e105f4e39e5a2/webgame/game_core.py#L24-L33)。

根license.md提供MIT式许可文本（版权Sanjiang Li 2022）。若复用需要保留版权及许可；此轮仅保存审计文本，无生产复制。[许可证](https://github.com/ebony72/Mahjong/blob/2d46ffa0ba84f486c336935d8f3e105f4e39e5a2/license.md)。

## 采用顺序

1. 先把房间规则写成可核对的计分表，补换三张及编码、胡退出、封顶/实际支付约束。
2. 做公开信息策略适配层：移除暗手/牌墙读取，显式固定Oracle=False，策略加载失败不得静默换算法。
3. 在冻结真实局面上旁路比较动作、合法性、耗时，不操作游戏；重点保留用户今天的拆主色、定缺风险和杠/七对案例。
4. 借用其对战框架前先修主任务查到的随机种子、异常排除及截断统计问题，统计最终净分和尾部损失，不能仅报告胡率。

本报告没有实测运行或胜率结果；适合作为下一步离线候选，不构成立即替换线上策略的依据。
