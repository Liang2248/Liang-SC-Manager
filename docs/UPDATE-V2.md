# Windows x64 原生更新组件

## 配置与调用

本地 Git 构建默认离线。发布者在编译原生程序时同时提供 LIANG_UPDATE_REPOSITORY（owner/repository）和 LIANG_UPDATE_PUBLIC_KEY_B64（32 字节 Ed25519 原始公钥的标准 Base64）。仓库、密钥格式不合规时 configured() 为 false，check()、download() 和 launch() 都在联网或写文件之前返回错误。不要把私钥、测试密钥或任何访问令牌写进这些变量。

手选或重置游戏文档目录时取消正在进行的更新、清空待安装状态，忽略旧请求的延迟响应。检查失败后按小时重试，成功后 24 小时内不再自动检查。

界面和调度层负责三种模式：

|模式|调度与用户确认|
|---|---|
|仅手动检查|仅在用户点击时调用 check；发现新版本后经用户允许下载、安装。|
|自动检查，确认后安装|后台定期 check，用户接受后调用 download，退出前再确认。|
|自动下载，退出时询问安装|后台定期 check，发现新版自动 download；允许取消和暂缓。仅在游戏文件操作结束且未保存草稿处理完毕后调用 launch。|

check() 在没有更新时返回 JSON null，有更新时返回包含 version、notes、platforms、signature 和可选 pub_date 的原始签名对象。定时检查的时间戳只应在成功处理清单后写入。后台使用独立取消标记；操作失败或用户取消不应触发安装。UI 以纯文本展示发行说明，回传完整对象，不要自行组合 URL。

download(storage, &manifest, &cancel) 的 storage 为应用数据根目录。下载写入该目录下的 updates 子文件夹，临时文件为独占创建的 .part，写完同步、复读并核对 SHA-256 后才改名。正常失败和取消会清除本次临时文件，不影响已有可用安装包。launch(storage, &manifest) 再次核对签名、版本、文件长度与摘要后，通过 Windows 系统目录的 msiexec.exe /i <本地 MSI> /norestart 启动安装。启动成功不等于安装完成。

## 协议

- 清单固定为 https://github.com/<owner>/<repo>/releases/latest/download/latest.json，签名的目标链接必须准确匹配同一仓库 releases/download/vX.Y.Z/LiangSCManager-X.Y.Z-x64.msi。
- Windows WinHTTP 使用系统证书校验，禁用 Cookie、自动身份验证和自动重定向。逐跳校验 HTTPS 目标，仅允许 github.com、release-assets.githubusercontent.com 和 objects.githubusercontent.com。单次网络超时 15 秒，下载超时 15 分钟，取消在请求或读块之间生效。
- 清单上限 64 KiB；只接受本版 Windows x64 发布格式，不接收未识别的字段、重复键或非整数字节数。Ed25519 签名覆盖移除 signature 后按键排序、无空白、保留中文原文的 UTF-8 JSON。安装包上限 256 MiB，三段版本号遵守 MSI 范围，低版本、同版本都不会触发安装。

## 离线回归

运行 cargo test --manifest-path native/Cargo.toml update::。测试用旧版 Python 验签器接受的公开样本、独立进程内合成签名、内存响应及临时文件模拟发布源；不访问正式更新源，不启动安装器，不修改游戏资料。正式签发与双版本实机升级另需确认。
