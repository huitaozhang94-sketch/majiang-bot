# 四川麻将RL仓库源码核查（2026-11-13）

结论：这两个仓库目前都不能直接替换本地血战到底策略。daydream分支有可研究的规则、特征及PPO代码，但实际是血流成河流程，且动作编码、信息可见性和评测入口存在明确适配问题；AI-Mahjong尚未提供实质麻将决策实现。没有发现可直接下载使用的麻将策略权重。

只读审查固定提交：

- daydream-wjh/sichuan-mahjong-rl：`2b44d9fee01e60ee004674e91f8213c005124b72`。
- zengyangjie/AI-Mahjong：`ffa86fb6257bfa0040a7771708f62849fb37ae01`。

树、Release元数据及文本源文件保存在research/vendor-reviews各同名目录；树均truncated=false，两个仓库均无Release。没有下载权重、导入或运行外部代码，也未反序列化模型。外部Python文本全部改为`.py.txt`，避免本地pytest误收集；source_manifest.json保留源路径和SHA256。

## daydream-wjh/sichuan-mahjong-rl

### 规则不是“血战到底”，也不能概括成“一胡就终止”

`mah_player.py`明确标注血流成河，保存already_hu_cards；自摸后保留玩家继续轮转，允许再次胡、已胡后的受限杠；牌墙耗尽才统一收尾。因而此前若把它称为上饶单胡终止框架直接套四川，表述不准确：这个分支确已重写终止流程，但目标是血流，不是胡后退出的血战。[玩家状态定义](https://github.com/daydream-wjh/sichuan-mahjong-rl/blob/2b44d9fee01e60ee004674e91f8213c005124b72/mah_player.py#L55-L59)、[胡后继续轮转](https://github.com/daydream-wjh/sichuan-mahjong-rl/blob/2b44d9fee01e60ee004674e91f8213c005124b72/mahjong.py#L720-L747)、[牌墙空结算](https://github.com/daydream-wjh/sichuan-mahjong-rl/blob/2b44d9fee01e60ee004674e91f8213c005124b72/mahjong.py#L1041-L1138)。

代码包括换三张、定缺、碰杠、点炮/自摸、查花猪/查大叫/退税等，但不能据此宣称与当前房间计分完全一致。自摸固定向另外三家收分，胡者仍参与；血战需要跳过已胡者、随活跃人数结算，终止通常取第三家胡或牌墙耗尽。该分支奖励中间为0，终局为分数的带符号平方根，非法弃牌−16并立即done；它优化的是该环境收益变换，并非本地净游戏币期望。源码另将最高分者标win，不能把其win率当胡率。[奖励与非法动作](https://github.com/daydream-wjh/sichuan-mahjong-rl/blob/2b44d9fee01e60ee004674e91f8213c005124b72/mahjong.py#L1215-L1287)。

### 动作与特征存在实际不兼容

Gym声明27离散动作，但step把0–26直接交给内部十进制牌值接口；内部合法牌是1–9、11–19、21–29。故0/10/20可直接成为非法牌，27/28/29不能被该动作空间输出；源码里正确的action_set转换行被注释。README称动作“已对齐”不能作为代码证据。[Gym声明与透传](https://github.com/daydream-wjh/sichuan-mahjong-rl/blob/2b44d9fee01e60ee004674e91f8213c005124b72/mahEnv.py#L37-L77)、[十进制牌映射](https://github.com/daydream-wjh/sichuan-mahjong-rl/blob/2b44d9fee01e60ee004674e91f8213c005124b72/mah_tool/tool2.py)。

27动作仅负责弃牌，换牌、定缺、碰杠胡是另外的规则/专家调用，不是一个覆盖全部动作的RL策略。花色顺序也与本地不同：分支为万、条、筒，本地为万、筒、条。必须显式转换，不能按数字原样接入。部分专家接口是私网HTTP，本次没有访问它们。[操作与换牌分支](https://github.com/daydream-wjh/sichuan-mahjong-rl/blob/2b44d9fee01e60ee004674e91f8213c005124b72/mah_player.py#L248-L395)、[服务接口](https://github.com/daydream-wjh/sichuan-mahjong-rl/blob/2b44d9fee01e60ee004674e91f8213c005124b72/mah_tool/url_recommend.py)。

训练wrapper及本地PPO推理都设置global_state=True，且默认dropout_prob=0；特征编码明确加入四家手牌和有序牌墙。直接拿它训练出的策略给当前仅公开信息的输入，会发生信息缺失/分布错配，不能把隐藏特征补零后宣称同等强度。应以公开信息训练、固定通道契约并单独验证。[隐藏特征实现](https://github.com/daydream-wjh/sichuan-mahjong-rl/blob/2b44d9fee01e60ee004674e91f8213c005124b72/mah_tool/feature_extract_v10.py#L2888-L2927)、[推理配置](https://github.com/daydream-wjh/sichuan-mahjong-rl/blob/2b44d9fee01e60ee004674e91f8213c005124b72/mah_player.py#L209-L227)。

### 权重、评测、依赖和许可证

完整树未出现公开策略模型文件/对应saveModel目录，PPO加载路径指向未提交的存档；Release为空。训练采用stable_baselines PPO2和TensorFlow旧接口，并不是现成ONNX/PyTorch策略。环境声明852通道，ResNet18训练脚本日志仍标488，加载模型名又写848，不能仅凭同为ResNet就判断兼容。[加载路径](https://github.com/daydream-wjh/sichuan-mahjong-rl/blob/2b44d9fee01e60ee004674e91f8213c005124b72/mah_player.py#L66-L72)、[训练脚本](https://github.com/daydream-wjh/sichuan-mahjong-rl/blob/2b44d9fee01e60ee004674e91f8213c005124b72/sbln_learning/training_files/train_with_raw/train_ppo2_with_resnet18.py)、[Release](https://github.com/daydream-wjh/sichuan-mahjong-rl/releases)。

评测脚本不是可复现的强度证明：导入不存在的resnetPolicy/self_policy模块，加载作者机器绝对路径；TestMahjong仅构造player0/1，而继承reset访问player2/3，静态控制流已存在缺项。另模型名ppo在当前recommend_card2未匹配专门分支，会落随机回退。库内历史训练曲线不能替代相同规则、隐藏信息关闭、四人完整对局、净分与置信区间评测。[评测入口](https://github.com/daydream-wjh/sichuan-mahjong-rl/blob/2b44d9fee01e60ee004674e91f8213c005124b72/test_/model_winRate.py#L7-L25)、[测试环境](https://github.com/daydream-wjh/sichuan-mahjong-rl/blob/2b44d9fee01e60ee004674e91f8213c005124b72/test_/test_env.py#L19-L29)。

根LICENSE为Apache-2.0；后续若复用源码应保留相应许可/来源说明，并另核对第三方模块。此次未复制进生产。[LICENSE](https://github.com/daydream-wjh/sichuan-mahjong-rl/blob/2b44d9fee01e60ee004674e91f8213c005124b72/LICENSE)。

## zengyangjie/AI-Mahjong

虽然仓库介绍提到四川麻将、专家策略、强化学习，但完整树和下载文本显示main.py、main/match.py、README.md、setup.py、根LICENSE均为0字节。主要有效内容是截图、标注工具和YOLO演示；未发现麻将规则环境、奖励、动作策略、训练器或麻将对战评测。不能因为仓库标题就判断已有可用算法。[main.py](https://github.com/zengyangjie/AI-Mahjong/blob/ffa86fb6257bfa0040a7771708f62849fb37ae01/main.py)、[match.py](https://github.com/zengyangjie/AI-Mahjong/blob/ffa86fb6257bfa0040a7771708f62849fb37ae01/main/match.py)。

树中唯一模型文件是test/yolov5s.pt（14,808,437字节）；演示调用torch.hub的通用YOLOv5s检测接口。它不是麻将动作策略权重，且本次没有读取其内部内容，不能证明其具体训练类别。Release为空。[GPU视觉演示](https://github.com/zengyangjie/AI-Mahjong/blob/ffa86fb6257bfa0040a7771708f62849fb37ae01/test/yolo_demo_gpu.py#L12-L27)、[权重路径](https://github.com/zengyangjie/AI-Mahjong/blob/ffa86fb6257bfa0040a7771708f62849fb37ae01/test/yolov5s.pt)、[Release](https://github.com/zengyangjie/AI-Mahjong/releases)。

根LICENSE为空，不能认定整仓库已有明确开源授权；内嵌labelImg自己的许可证也不能自动覆盖作者其余代码。此处只报告文件事实，不把GitHub页面出现License链接当许可文本。[根LICENSE](https://github.com/zengyangjie/AI-Mahjong/blob/ffa86fb6257bfa0040a7771708f62849fb37ae01/LICENSE)。

## 适配清单与采用建议

|事项|daydream分支所需工作|AI-Mahjong|
|---|---|---|
|血战规则|胡后退出、动态活跃人数、第三胡终局、一炮多响与查叫/退税细节逐项对齐|无规则实现可直接适配|
|动作|修0–26到牌值映射，交换筒/条顺序，增加合法mask，分清弃牌与操作决策|无动作策略|
|可见信息|去掉暗手/有序牌墙输入，以公开信息重新训练或做师生蒸馏并验证|仅视觉原型|
|收益目标|明确优化最终净分或排名；与平方根奖励区分；采用本房间分数上限|无训练目标|
|推理部署|重建依赖、确认通道、获取/重训合法权重并建立固定输入输出协议|视觉权重不能替代策略|
|验证|独立规则测试、固定种子成对换座、对多个基线比净分/尾部损失并报告置信区间|缺基线和对战评测|

建议把第一个作为“规则/专家代码与训练结构的研究参考”，不要承诺拿权重直接变强；第二个暂不作为策略候选。两者均不支持“已找到现成高胜率血战模型”的结论。后续优先筛选本身提供完整血战规则与可复现实验的仓库，先旁路影子评估，再决定是否接入。
