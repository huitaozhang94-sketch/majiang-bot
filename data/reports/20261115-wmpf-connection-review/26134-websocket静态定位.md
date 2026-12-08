# 26134 WebSocket 静态定位：候选不可直接用于现有解码器

只读检查 `%APPDATA%\Tencent\xwechat\xplugin\Plugins\RadiumWMPF\26134\extracted\runtime\flue.dll`，SHA256 `852ace3fc1d2d865ac99f3b87bf83c28595a5076577ce498801a9eab2b74fe48`。使用 `pefile` 解析PE节和 `.pdata` 函数边界，查找相关ASCII日志字符串，并用 `.text` 内RIP相对LEA交叉引用和Capstone反汇编，不执行该库或读取进程内存。

`WebSocketChannel::OnDataFrame fin = ` 的RIP相对引用出现在RVA `0x2e38c3f`，其 `.pdata` 函数区间起点为 `0x2e38be0`。类似日志还能定位到 `SendDataFrame` 与 `OnReadable` 相关函数。这只说明代码引用了对应日志；没有确认它在本游戏连接中的角色或帧ABI。

`0x2e38be0` 入口分别保存参数 `edx`、`r8d`、`r9`；稍后将r9低32位存入队列记录字段 `[rax+8]`。这与Chromium公开的 [WebSocketChannelImpl::OnDataFrame](https://chromium.googlesource.com/chromium/src/+/a6d6dcf1f5c24bdf1e94949ac63d5aeb6d9d377b/third_party/blink/renderer/modules/websockets/websocket_channel_impl.cc) 的帧通知（fin、类型、长度，数据由管道读取）有相似性；腾讯实现未公开，这只是推断，不能视为该函数的已认证签名。

当前机器人 `decoder.pyd` 内的framev1脚本要求在指定函数参数中直接得到完整游戏帧指针，读取前两个16位字段为长度和wmsg。上述通知函数未证明提供此指针，也未证实与classical ABI相同；所以**不能把0x2e38be0写入现有版本偏移表**。下一步若能获得与现有受支持版本匹配的旧版运行库，可进行带函数语义和调用链验证的跨版本比较；也可寻找腾讯对应构建的可验证符号。不能把这次字符串唯一命中当作可用适配。

本次未注入、附加、停止进程或改配置；自动出牌仍未恢复。以上RVA仅用于本离线分析复核，不能用于运行时连接。
