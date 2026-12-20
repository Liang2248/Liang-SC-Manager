# Liang SC Manager

Windows x64 上的《星际争霸 II》本地资料管理器。使用 Rust、Tao/Wry 和系统 Microsoft Edge WebView2，内嵌简体中文界面。独立社区项目，与暴雪无隶属关系。项目代码采用 [MIT](LICENSE)。

**0.3.1 · Windows x64 本地离线验收版**。已只读核对匹配版本的游戏资源与玩家快捷键文件，编辑、写入和恢复使用隔离资料验证。游戏内生效、重登同步、录像播放、存档加载和实际安装升级仍待验证。

## 打开与选择账号

完整解压 `out/dist/LiangSCManager-0.3.1-x64-portable.zip`，运行 `LiangSCManager.exe`。请保留同目录的 `WebView2Loader.dll`、`LICENSE` 和 `THIRD_PARTY_NOTICES.md`。也可使用当前用户版 `LiangSCManager-0.3.1-x64.msi`。玩家无需安装 Python、Node.js 或 Rust。若缺少 WebView2，请安装 [微软 Evergreen 运行时](https://developer.microsoft.com/microsoft-edge/webview2/)。

拖动左上角标志或页头空白处移动窗口，双击可最大化或还原。右上角保留最小化、最大化和关闭按钮。关闭时若有未保存的键位修改，可返回编辑。

- 在「设置 → 资料位置」核对两个位置：游戏文档目录包含 `Accounts`，存放个人方案、录像和存档；游戏安装目录包含 `StarCraft II.exe`、`Versions` 和 `SC2Data`，用于读取游戏预设和核对录像打开方式。
- 左上角切换账号或角色。「设置 → 账号与角色」可按 `Ctrl+F` 搜索名称、区服或尾号，按区服或「只看有录像」筛选。当前账号置顶；展开账号查看角色，多账号和角色可翻页。昵称由近期录像中的角色编号匹配获得，改显示名仅影响本机，清空即恢复自动识别。

## 查看和编辑快捷键方案

1. 打开「快捷键」，核对左上角账号和顶部方案名。不同区服共用同一账号的方案。可直接打开已有方案，或点「导入」选择外部 `.SC2Hotkeys` 文件。
2. 选择分类和分组，再点要编辑的功能。右侧按文件顺序显示主键和副键。「查看文件绑定」可核对原始按键；「查看继承来源」可查看未单独设置的项目。方案名称只用于识别文件。
3. 「人类」「异虫」「星灵」按单位和建筑分组；「全局」包含镜头、编组、单位管理等；「更多」收纳通用指令、战役、合作任务与扩展。`Ctrl+F` 跨分类查找功能、单位或按键，可筛选自定义、待保存和可能冲突的项。
4. 点键帽编辑，使用「比较方案」查看差异。`Ctrl+Z` / `Ctrl+Y` 撤销或重做草稿。退出游戏和编辑器后按 `Ctrl+S` 预览保存，或用 `Ctrl+Shift+S` 另存为新方案。「…」可复制、移动、改名、导出或删除自定义文件。
5. 「从模板新建」提供七套布局。匹配游戏 `5.0.17.98370` 时可直接将本机游戏预设或已保存的自定义方案「设为默认」。若修改预设，先另存为自定义方案。未匹配游戏资源时显示「离线参考」，不能将参考布局直接设为默认；自定义文件仍可打开和编辑。

[七套游戏预设、默认方案保护与未解析项](docs/KEYS-V2.md)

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
