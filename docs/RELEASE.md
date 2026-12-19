# Windows x64 构建与发布

## 生成本机测试包

构建前后会计算相同一组输入的 SHA-256，包括入口、manager 下的 Python 模块、依赖锁、构建脚本、WiX 定义、许可证和第三方声明。构建期间输入发生变化时停止写入新清单。`out/release-manifest.json` 的 `source_sha256` 记录相对文件名和文件内容的组合摘要；旧清单没有该字段，或本地输入与摘要不一致时，验包会中止。请在最终代码目录重新运行 `python -X utf8 scripts/package_windows.py --installer`，随后运行 `python -X utf8 scripts/verify_windows.py`。构建后仅修改开发记录无需重打包。此摘要用于发现过期构建，不替代发布者签名。

在仓库根目录使用 Windows x64 的 Python 3.13。`python scripts/package_windows.py --installer` 创建 `out/pack-env`，安装 `requirements-lock.txt`，导入主窗口检查依赖，然后构建窗口版和 MSI。只需 EXE 时省略 `--installer`，需要诊断输出时改用 `--console`。构建端从 PyPI 获取依赖，MSI 构建还会从 NuGet 获取 WiX 3.14.1 工具归档并校验固定 SHA-256。安装包在 `out/dist/`，文件长度和摘要在 `out/release-manifest.json`。

PyInstaller 随应用提供 Python、Qt 和本地录像协议资源。MSI 使用 Windows Installer 服务，按当前用户写入 `%LOCALAPPDATA%\Programs\LiangSCManager` 和开始菜单。用户资料保存在另一个路径 `%LOCALAPPDATA%\LiangSCManager`。升级通过 MajorUpgrade 运行，旧版移除安排在 InstallInitialize 之后，使 Windows Installer 可在安装事务失败时回滚。需要人工降级时，先关闭程序并备份用户资料，再卸载新版、安装已核验的旧版，核对数据格式与备份兼容性。

## 更新通道

当前 `manager/updates_core.py` 的仓库和公钥留空，客户端保持离线。发行时将 `REPOSITORY` 设为确认的 `owner/repository`，`PUBLIC_KEY_B64` 设为 Ed25519 原始 32 字节公钥的 Base64，递增三段数字 `VERSION` 并重新构建。默认仅手动检查，用户可以改为每天检查后确认，或自动下载并在安全退出时启动安装。

客户端只请求固定 GitHub Releases 最新清单和指定版本附件。HTTPS 跳转限定在 `github.com`、`release-assets.githubusercontent.com`、`objects.githubusercontent.com`。清单限制 64 KiB，签名覆盖去掉 `signature` 后按键排序的紧凑 UTF-8 JSON。清单绑定安装包精确 URL、版本、长度与 SHA-256。下载文件上限 256 MiB，15 秒网络超时，暂存文件经复核后改名。关闭窗口先确认编辑和文件操作，再复核 MSI 摘要并交给系统安装器。

## 离线验证更新策略

执行 `python -X utf8 -m pytest -q tests/test_release.py tests/test_desktop.py`。测试用进程内临时密钥和合成安装包生成清单，通过真实后台线程和 Qt 回调逐一验证三种更新策略。网络响应和安装器使用替身，不访问发布源，不执行安装包。Qt 离屏窗口测试覆盖首次检查前退出、取消退出、保存时备份失败、保存完成后请求安装以及重新打开后撤销操作。

- 只有成功验签且处理完清单才更新检查时间，包括没有新版本的情况。自动模式启动约 5 秒后检查一次到期状态，之后每小时复核；一次成功检查后的 24 小时内不自动重复请求。手动检查不受此限制。
- 断网、取消和已过期的异步回调不刷新时间。若已到期，下次定时复核可重试。下载失败可直接点击“重试下载”，无需再查清单。自动下载后选择“稍后安装”可取消本次退出时安装。
- 完成本地构建后运行 `python -X utf8 scripts/verify_windows.py`。脚本将清单中的版本、架构、文件名、大小与 SHA-256 和本地构建比对，再核对 EXE 的 AMD64 窗口版标记。它只读检查 MSI 数据库的版本、安装范围、注册表、快捷方式、升级标识、版本范围、事务顺序和卸载清理范围。
- 上述核验通过后，脚本用 `msiexec /a /qn /norestart` 管理解压至 `out` 下新建的独立空目录，逐项比对 EXE、LICENSE 和 THIRD_PARTY_NOTICES.md，最后复核临时目录位置与标识再清理。CI 仅上传当前版本核验通过的 MSI，不会将目录里保留的其他版本一起上传。只对本项目可信的本地构建运行；这些检查不能代替实际安装、升级、回滚和卸载。

## 发布和升级演练

1. 在独立测试仓库和测试密钥下先演练两个相邻版本。用普通 Windows 11 x64 账户检查离线安装、开始菜单、卸载、失败回滚和用户数据保留。核对错误签名、下载中断、稍后安装与未保存编辑。自动回归执行 `python -m pytest tests/test_release.py -q`。
2. 确认产品标识、版权和第三方声明。正式 Ed25519 私钥保存在受保护的工作树外，单独离线备份。Windows Authenticode 证书用于系统发布者身份，当前本地包尚未包含该签名。若采用 Authenticode，先完成最终文件的代码签名，再生成更新元数据。
3. 在受保护的发行环境执行 `python -m scripts.publish_windows --private-key <工作树外的独立测试或发行 PEM> --notes <版本说明>`。脚本使用已固定的公钥复核签名，输出 `latest.json`、`.msi.sha256` 和 `.msi.sig`。附属签名字段对应包含安装包摘要的清单。
4. 核对 `vX.Y.Z` 标签、`LiangSCManager-X.Y.Z-x64.msi` 与附件摘要。作者确认后将 MSI、清单和附属文件上传至相应 GitHub Release。静态入口为 `https://github.com/<owner>/<repo>/releases/latest/download/latest.json`。保留上一版安装包和备份恢复说明。
