# Liang SC Manager

星际争霸 II 的 Windows x64 本地资料管理器。社区项目，与暴雪无隶属关系。界面使用简体中文，默认通过系统文档目录查找游戏资料。目标平台为 Windows 11 x64。

## 使用

打开 out/dist/LiangSCManager.exe，或使用同目录的 x64 MSI 按当前用户安装。程序包含 Python 与 Qt。首次打开会先扫描文件，随后按当前列表的优先级补充对局摘要。设置中可单独指定包含 Accounts 的游戏文档目录和包含 StarCraft II.exe、Versions、SC2Data 的安装目录。切换文档根时会清空旧视图并重新定位。

- 录像。顶部选择账号或档案，按地图、玩家、文件名、备注或日期搜索。详情中可以收藏、写备注、查找存档、定位文件或确认用游戏打开。目录类型和文件修改时间分别注明。按 Ctrl 或 Shift 多选后从「整理与导出」批量操作。重复项按文件内容标记。
- 快捷键。先选择一个账号，再导入、比较、复制或编辑方案。草稿支持空赋值、多键和移除覆盖。确认前查看差异。「游戏默认方案」提供 A/B 核对，完成重登核对后可预览账号配置更改。详见 [快捷键与恢复](docs/HOTKEYS.md)。
- 存档。通过录像中的 Bank 名称查找同档案下的候选分组。出现同名文件时，根据分组、修改时间和来源录像选择确认或排除。也可以浏览同档案文件后手动关联。普通存档单独展示。选中存档后可按项或整组备份。
- 恢复。先退出游戏及编辑器，在「设置 → 备份与恢复记录」选择操作，核对当前版本和历史版本，勾选需要恢复的项目，再确认。中断后先检查记录。恢复过程中会先备份当前进度。

Ctrl+F 搜索，F5 重扫，Enter 打开选中项详情，Esc 返回窄窗列表。设置中可切换主题、设置本机别名、重建解析缓存和查看更新通道。

## 数据与隐私

扫描、解析与备份均在本机进行。应用数据写入当前用户的 %LOCALAPPDATA%\LiangSCManager，包含 userdata.sqlite、cache.sqlite、operations 和 backups。清空解析缓存保留用户设置、备注、收藏、手动关联及恢复记录。备份目录包含游戏原始文件，分享问题报告前请遮挡路径、玩家名和账号。应用业务联网仅用于已配置的发布源和签名更新。当前本地构建默认离线。启动游戏后由游戏客户端管理其网络请求。

## 开发与构建

使用 Python 3.13 x64。以下命令在仓库根目录的 PowerShell 中执行。构建脚本在 out/pack-env 建立独立环境，首次构建需要获取依赖与 WiX 工具。

    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt pytest ruff
    .\.venv\Scripts\python.exe main.py
    .\.venv\Scripts\python.exe -X utf8 -m pytest -q
    .\.venv\Scripts\python.exe -m ruff check main.py manager scripts tests
    python scripts/package_windows.py --installer

可通过 main.py --documents "D:\测试样本\StarCraft II" 指定本次使用的本地资料。测试用例使用临时目录。执行 python -X utf8 scripts/check_library.py --limit 37 会读取当前 Windows 用户的本地游戏文档并按目录抽样，只输出聚合统计。可加 --documents 指定测试目录。

构建后运行 python -X utf8 scripts/verify_windows.py 可核对清单及 MSI 内容。运行 python -X utf8 scripts/smoke_windows.py --documents "D:\测试样本\StarCraft II" 可用临时应用数据检查打包版，样本目录需包含可解析的录像。合成检索基准使用 python -X utf8 scripts/bench_desktop.py。

[开发记录](docs/STATUS.md) · [录像兼容说明](docs/REPLAY.md) · [性能记录](docs/PERFORMANCE.md) · [版本说明](docs/RELEASE-NOTES.md) · [发布流程](docs/RELEASE.md) · [许可证](LICENSE) · [第三方声明](THIRD_PARTY_NOTICES.md)
