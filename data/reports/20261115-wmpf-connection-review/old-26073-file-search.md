# 26073运行库只读查找

历史记录中的 `C:\Users\EDY\AppData\Roaming\Tencent\xwechat\xplugin\Plugins\RadiumWMPF\26073\extracted\runtime\flue.dll` 当前不存在。历史记录只保留当时文件SHA256 `57717d08d0d80e52926a3d3dbbffe9ae46fbe40f19fc82befc4e14b06ff80ebe` 和版本信息，不能代替文件本身。

按文件名只读查找了用户 AppData 的 Roaming\Tencent、Local，用户 Downloads，`D:\EDY_桌面\MAJIANG`，`C:\Program Files (x86)\Tencent` 和D盘可访问位置；没有发现26073的flue.dll或可信旧文件。D盘搜索有不可访问位置，未检查压缩包内部，因此不能断言整台电脑绝不存在旧副本。其他搜索范围也受文件系统权限约束。

当前 xwechat 的 RadiumWMPF 目录检出26134运行库，其版本2.5.8.26134、长度238198312字节、SHA256 `852ace3fc1d2d865ac99f3b87bf83c28595a5076577ce498801a9eab2b74fe48`，Authenticode签名状态有效。另见旧WeChat插件14185/14315和Androws分支，它们不是26073。

因没有找到可读取的26073二进制，不能进行对应静态代码匹配、验证候选函数或推导新偏移。本检查未更改配置、注入或重启任何程序，也未下载二进制。
