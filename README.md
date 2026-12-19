# Liang SC Manager

Windows x64 上的《星际争霸 II》本地资料管理器。使用 Rust、Tao/Wry 和系统 Microsoft Edge WebView2，内嵌简体中文界面。独立社区项目，与暴雪无隶属关系。项目代码采用 [MIT](LICENSE)。

当前提供本地验收版。已在隔离资料中验证写入和恢复；真实游戏中的默认按键、录像播放和存档加载，以及实际安装升级仍待验证。

## 打开与选择账号

完整解压 `out/dist/LiangSCManager-0.2.0-x64-portable.zip`，运行 `LiangSCManager.exe`。请保留同目录的 `WebView2Loader.dll`、`LICENSE` 和 `THIRD_PARTY_NOTICES.md`。也可以使用当前用户版 `LiangSCManager-0.2.0-x64.msi`。玩家无需安装 Python、Node.js 或 Rust。若缺少 WebView2，请安装 [微软 Evergreen 运行时](https://developer.microsoft.com/microsoft-edge/webview2/)。

- 程序从 Windows 文档目录查找 `StarCraft II`。若位置不对，在「设置 → 资料位置」选择包含 `Accounts` 的游戏文档目录。游戏安装目录需包含 `StarCraft II.exe`、`Versions` 和 `SC2Data`，仅浏览资料不要求安装游戏。
- 左上角切换账号。录像和存档还可以按地区、角色筛选。游戏昵称来自近期录像中与当前角色编号精确匹配的玩家，不是战网账号名。「设置 → 账号与角色」可分别改显示名，清空即恢复自动识别。不修改游戏昵称或目录名。

## 建一套快速施法方案

1. 「快捷键 → 从模板新建」可打开标准、左手标准、网格、左手网格和经典排列。也可以直接打开本机方案。快捷键按账号管理，同账号的不同地区共用。
2. 搜索「快速施法」，选中「选择目标」。点击主键或任一副键可单独录入或移除。点击「补全 A–Z」可保留鼠标左键，将所有缺少的字母添加为副键。
3. 按 `Ctrl+S` 查看差异。模板须另存为自定义方案；已有方案可原位保存，或按 `Ctrl+Shift+S` 另存。右侧「…」可复制、移动、改名、导出和删除。`Ctrl+Z` / `Ctrl+Y` 撤销和重做草稿。
4. 退出游戏和编辑器，选中已保存的方案，点「设为默认」。只修改该账号已有且唯一可识别的 `hotkeyprofile` 字段。若无法确认该字段，先在游戏中选一次自定义方案并正常退出，再按 `F5`。当前默认方案须先切换才能改名、移动或删除。云同步和实际按键效果需进游戏核对。

[模板来源、网格限制与文件格式](docs/KEYS-V2.md)

## 录像、存档与恢复

- **录像库**：按 `Ctrl+F` 搜索地图、玩家、文件名或备注。选择录像查看时长、版本、队伍、种族和胜负。可收藏、写备注、按内容查重、移入子目录、导出或移除并保留备份。仅在你确认且 Windows 关联指向已识别的游戏程序时才启动播放。版本不兼容时可用文件夹图标定位原件。
- **地图存档**：从录像详情找同一账号、同一角色的进度，或直接按地图和存档名搜索。确认归属前核对时间、目录及来源录像。同名不会自动合并；无法确认时可排除候选或给存档起名。文件夹图标直接定位原件。「备份这份存档」只保留当前版本，不回写进度。自动推荐仅包含分组地图进度。手动确认绑定具体录像，来源缺失时可重新选择。
- **备份与恢复**：退出游戏和编辑器，选择记录，勾选文件，预览并确认。恢复备份的存档前会保留现有进度。若普通修改后原件又被外部改写，管理器会阻止直接覆盖。中断时先查看日志，勿批量删除副本。撤销录像移动时，同时勾选旧、新位置两项，收藏、备注和来源才会一并回到原位。

[录像支持范围](docs/REPLAY-V2.md) · [恢复与中断处理](docs/RECOVERY-V2.md)

## 本地数据与联网

数据位于 `%LOCALAPPDATA%\LiangSCManager\Native`。`location.json` 保存文档位置，`profile-*.json` 按资料目录保存偏好、别名、收藏、备注与地图确认；`index.json` 是可重建的录像缓存；`operations` 与 `backups` 需一起保留。重建索引不删除偏好和备份。`WebView2` 存放运行时用户数据，`updates` 存放已下载的更新。0.1 版资料另行保留，不自动迁移。请勿公开真实录像、备份、昵称、账号、路径或配置文件。

应用业务联网仅用于[签名更新](docs/UPDATE-V2.md)。未配置正式仓库和验签公钥时为本地离线版，不主动检查。系统 WebView2 运行时与游戏客户端由其各自的更新机制管理。

## 构建与验证

在 Windows x64 上准备 GNU x64 Rust 工具链、MinGW-w64、Node.js、Python 3.12+ 和 WebView2。完整步骤见[构建与发行](docs/RELEASE.md)。

```powershell
npm ci --prefix web --no-audit --no-fund
python -X utf8 scripts/package_windows.py --installer
python -X utf8 scripts/verify_windows.py
python -X utf8 scripts/smoke_windows.py
python -X utf8 scripts/smoke_windows.py --portable
```

[开发记录](docs/STATUS.md) · [性能与体积](docs/PERFORMANCE.md) · [版本说明](docs/RELEASE-NOTES.md) · [第三方声明](THIRD_PARTY_NOTICES.md)
