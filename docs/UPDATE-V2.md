# Windows x64 双通道更新

## 可信配置

仓库根的 `update-config.json` 是构建时信任源，版本为 1。它固定 GitHub 仓库 `Liang2248/Liang-SC-Manager`，并分别保存正式版与测试版的 32 字节 Ed25519 公钥（标准 Base64）。公钥会编入原生程序，不属于秘密；私钥只保存在开发者工作树之外和 GitHub Actions 加密 Secret 中，不进入仓库或安装包。

构建和验包会检查：配置文件无重复字段、仓库名合规、两条通道均存在、公钥格式正确，且两条通道不得共用公钥。`out/release-manifest.json` 仅记录公钥的 SHA-256，不复制私钥。

界面提供「正式版」和「测试版」：

|通道|更新清单位置|发布标签|验签公钥|
|---|---|---|---|
|正式版 `stable`|`releases/latest/download/latest.json`|`vX.Y.Z` 正式 Release|正式版专用公钥|
|测试版 `beta`|`releases/download/beta-channel/latest.json`|`beta-vX.Y.Z` 预发布|测试版专用公钥|

测试版的 `beta-channel` Release 是固定地址的清单指针，只保存最新测试版 `latest.json`。实际安装包、ZIP、校验文件和签名仍保存在相应 `beta-vX.Y.Z` 预发布中。两个通道不共用自己的签名信任域，也不依赖 GitHub 自动选择“最新版本”来区分测试版。

## 请求、确认与隔离

界面调用 `updateCheck`、`updateDownload`、`finish` 时显式传递 `channel`。原生层根据该名称选择固定公钥与固定清单地址；清单中的 `channel`、版本标签和安装包 URL 必须一致。把正式版清单交给测试版，或把测试版清单交给正式版，都会在验签、通道、URL 或摘要核对阶段失败。

三种调度方式保持不变：

|模式|调度与用户确认|
|---|---|
|仅手动检查|默认模式。只有点击检查才请求更新源；发现新版后仍需用户确认下载和安装。|
|每日检查，下载前询问|启动后延迟检查，成功检查后 24 小时内不会自动重复；下载前需确认。|
|自动下载，退出时询问安装|后台检查并下载，退出前确认安装；有待保存草稿或文件操作时先完成用户确认。|

切换通道会取消旧任务、清除候选与已下载状态，并把 `lastCheck` 清零，避免一条通道的成功检查压制另一条通道。检查进行中切换通道后，旧响应不能写入界面。检查失败不计入每日节流。

更新包只提示更高版本，不自动降级；Windows Installer 策略同样阻止降级。发布时应保持数字版本递增，例如先发布 `0.4.0` 正式版，再发布更高的 `0.4.1` 测试版，使正式版用户切换到测试版后能够自动升级；下一份正式版需使用更高的 `0.4.2`。若已安装的测试版高于当前正式版，切换通道会保留当前程序，并等待更高的正式版；确需回退时须先备份用户数据，再手动卸载并安装目标版本。

## 校验与文件安全

清单上限为 64 KiB。只接受本版 Windows x64 格式、已知字段和单份 MSI，拒绝未知字段、重复字段、非整数字节数和多余平台。Ed25519 签名覆盖移除 `signature` 后按键排序、无空白、保留中文原文的 UTF-8 JSON。签发器总会写入 `channel`；客户端为兼容早期正式版样本，缺失时只按正式版处理，因此它不能通过测试版校验。

安装包上限为 256 MiB，只接受与固定发布 URL 对应的 `LiangSCManager-X.Y.Z-x64.msi`，并核对文件长度与小写 SHA-256。版本必须为无前导零的三段十进制整数，且符合 MSI 的 0–255、0–255、0–65535 范围。

Windows WinHTTP 使用系统证书校验，禁用 Cookie、自动身份验证和自动重定向。逐跳只允许 HTTPS 的 `github.com`、`release-assets.githubusercontent.com` 和 `objects.githubusercontent.com`，单次请求超时 15 秒，下载超时 15 分钟。取消在建立请求或读取数据块之间生效。

`download` 在应用数据的 `updates` 目录中使用独占创建的 `.part` 临时文件，写完同步并复读核对长度和 SHA-256 后才替换正式缓存。失败或取消会清除本次临时文件。`launch` 在交给系统 `msiexec.exe /i <本地 MSI> /norestart` 前再次核对当前通道、签名、版本、文件长度和摘要。启动安装器不等于安装完成。

## 签发与离线回归

发布脚本 `python -m scripts.publish_windows --channel stable|beta --private-key <工作树外PEM> --notes-file <UTF-8说明>` 先验包，再核对私钥与对应通道公钥匹配。输出 `out/dist/latest.json`、MSI 的 `.sha256` 与 `.sig`；脚本本身不上传。上传由受保护的 GitHub Actions 发布工作流完成，具体步骤见[构建与发行](RELEASE.md)。

运行 `cargo test --release --locked --manifest-path native/Cargo.toml update::` 可核对离线回归。测试使用合成签名、内存网络和临时目录，不访问正式更新源、不使用生产私钥、不启动安装器，也不修改游戏资料。
