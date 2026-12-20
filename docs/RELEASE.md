# Windows x64 原生版构建与发布

## 本地构建

构建使用 `windres.exe` 编译窗口图标资源。将其所在目录加入 `PATH`，或用 `WINDRES` 环境变量指定可执行文件的完整路径。构建输出到 `out/dist`，本地清单位于 `out/release-manifest.json`。`out` 由 Git 忽略，按清单取用本次文件。

完整验包静态读取 MSI 数据库和内嵌 CAB，不运行安装器。核对安装状态时不要查询 `Win32_Product`，以免触发 Windows Installer 一致性检查。安装、升级、回滚和卸载须单独在获准的隔离环境验证。

在 Windows x64 的仓库根目录执行。需要 Python 3.12+ x64（建议 3.13）、Node.js 22 和 npm、Rust stable **x86_64-pc-windows-gnu**、MinGW-w64 x64 工具（含 `dlltool.exe`）。程序使用系统 Microsoft Edge WebView2 Runtime；可从 [Microsoft WebView2 下载页](https://developer.microsoft.com/microsoft-edge/webview2/) 获取 Evergreen 运行时。仅构建工具使用 Python 和 Node.js。

使用 rustup 时选择与 CI 相同的 GNU 主机版本，并把 MinGW 的 `mingw64\bin` 加入 PATH。首次安装前端依赖时允许 npm 读取锁定的包。Cargo 根据 `native/Cargo.lock` 解析依赖，生成 MSI 时如本地无缓存还需从 NuGet 下载校验过 SHA-256 的 WiX 3.14.1 工具包。

```powershell
rustup toolchain install stable-x86_64-pc-windows-gnu --profile minimal
$env:RUSTUP_TOOLCHAIN = 'stable-x86_64-pc-windows-gnu'
$env:CARGO_TARGET_DIR = Join-Path (Get-Location) 'out/target'
npm ci --prefix web --no-audit --no-fund
python -X utf8 scripts/package_windows.py --installer
python -X utf8 scripts/verify_windows.py
```

这台开发机若已经备好独立工具链，可在新的 PowerShell 窗口改用以下命令。`out` 目录不提交 Git，其他机器按上面的方法准备环境。离线构建要求已安装 `web/node_modules`、缓存 Cargo 依赖并备好 `out/wixsharp.wix.bin.3.14.1.zip`。

```powershell
$env:PATH = (Resolve-Path 'out/replay-lab/tools/bin').Path + ';' + (Resolve-Path 'out/binutils/mingw64/bin').Path + ';' + (Resolve-Path 'out/replay-lab/tools/lib/rustlib/x86_64-pc-windows-gnu/bin/self-contained').Path + ';' + $env:PATH
$env:CARGO_HOME = Join-Path (Get-Location) 'out/replay-lab/cargo-home'
$env:CARGO_TARGET_DIR = Join-Path (Get-Location) 'out/target'
$env:CARGO_NET_OFFLINE = 'true'
python -X utf8 scripts/package_windows.py --installer
python -X utf8 scripts/verify_windows.py
```

每条命令成功后再执行下一条。打包脚本先执行 `npm --prefix web run build`（TypeScript 严格检查和离线页面打包），再执行 `cargo build --release --locked --manifest-path native/Cargo.toml` 并读取 Cargo 的 JSON 输出。完整构建同时生成便携 ZIP 和当前用户 MSI，使用默认验包命令。省略 `--installer` 则仅生成便携 ZIP、四个原文件与清单，用 `python -X utf8 scripts/verify_windows.py --portable-only` 核验。两种模式分开校验，以免目录中的旧 MSI 混入本次构建。

- 版本从 `native/Cargo.toml` 的 `package.version` 读取，采用 MSI 三段十进制版本，范围 0–255、0–255、0–65535。升级版本后同步更新 Cargo 锁文件。
- `out/dist/LiangSCManager.exe` 是本次 Release 生成的 `liang-sc-manager.exe` 副本，内嵌 `web/dist/index.html`。GNU 版需在同目录保留 `WebView2Loader.dll`。DLL 来自本次 Cargo 运行报告的 `webview2-com-sys` 构建输出的 x64 目录，打包与验包都会核对其架构、类型和固定摘要。只复制 EXE 会导致加载失败。调整依赖时先核对锁文件、上游 DLL 和许可，再更新预期摘要。
- `out/dist/LiangSCManager-X.Y.Z-x64-portable.zip` 只打包本次暂存的 EXE、Loader、`LICENSE` 和 `THIRD_PARTY_NOTICES.md`。成员顺序和时间戳固定，解压时将四个文件保留在同一目录。`out/dist/LiangSCManager-X.Y.Z-x64.msi` 内嵌以上四个文件，按当前用户安装至 `%LOCALAPPDATA%\Programs\LiangSCManager`，并创建开始菜单快捷方式。工具不会自动安装 WebView2 运行时。首次安装会先检查当前用户或系统 32 位注册表视图中的 WebView2 Evergreen 版本；缺失或仅为 `0.0.0.0` 时提示预先安装 x64 独立运行时。维护和卸载不依赖该检测。该检查不能证明运行时文件完整。
- `out/release-manifest.json` 记录工具链、版本、目标、源码与页面摘要、更新通道配置摘要及每个发行文件的文件名、长度和 SHA-256。取用文件时只看本次清单，输出目录可能留有其他版本。清单用于发现过期或不一致的本地构建，不替代发布签名。

## 验证与自动化

`scripts/verify_windows.py` 对照同一源码树、已构建的前端页、环境中的通道配置和当前发行目录。除核对 ZIP 本身的摘要，还要核对四个成员的名称、长度和解压后的 SHA-256 是否与发行目录逐项一致。完整验包还会通过 Windows Installer **只读**打开 MSI 数据库，核对版本、架构、文件表、安装范围、运行时检测的注册表范围与执行顺序、HKCU 注册表项、开始菜单、升级标识、降级限制和事务顺序。从内嵌 CAB 提取四个已知文件到独立临时目录，逐个复核摘要和名称。整个验包流程不调用 `msiexec`，也不启动应用。

以下命令复核构建逻辑、更新协议和原生测试。`cryptography` 仅用于发布工具和对应测试。运行 Rust 测试前先构建前端；测试进程若需要 Loader，可按下列命令让系统从发行目录查找。普通 Windows CI 使用同样的 GNU 目标，只读源码并核验测试；标签发布工作流另行执行签发与上传。

```powershell
python -m pip install cryptography==46.0.3 ruff==0.12.0 playwright==1.60.0
python -X utf8 -m unittest scripts.test_native_release scripts.test_measure_resources -v
python -m ruff check scripts
python -X utf8 scripts/smoke_windows.py
python -X utf8 scripts/smoke_windows.py --portable
python -X utf8 -m unittest scripts.test_ui -v
$env:PATH = (Resolve-Path 'out/dist').Path + ';' + $env:PATH
$env:CARGO_ENCODED_RUSTFLAGS = python -c "from scripts.package_windows import cargo_env; print(cargo_env()['CARGO_ENCODED_RUSTFLAGS'])"
cargo test --release --locked --manifest-path native/Cargo.toml
```

打包脚本重映射工作区、用户主目录和 Cargo 缓存路径，并检查 EXE 未含本机构建目录。桌面自检使用本次 EXE 与临时双账号样本，校验游戏样本文件未改变。指定 `--documents` 时只对获准的资料目录做只读扫描。界面用例需要安装标准路径下的 Microsoft Edge；Playwright 使用独立无头实例、合成数据和离线页面，不连接用户的浏览器。自检和界面测试都不会调用游戏或安装器。可选执行 `python -X utf8 -m scripts.measure_windows` 重复测量合成启动和虚拟列表，口径见[性能记录](PERFORMANCE.md)。

可选进程树测量：在 Windows x64 的开发 Python 环境安装 `psutil==7.0.0`，运行 `python -X utf8 -m scripts.measure_resources`。仅对验包通过的离线版运行，使用合成资料和临时应用目录。同一 Windows 会话内只允许一份新版采样器运行；命名互斥体不拦截正常使用的管理器。`--quick` 只检查采样流程，不替代完整的 60 秒静置和 60 秒采样。`temporary_directory_removed` 为假表示系统仍可能占用临时文件，不要强制停止系统服务。开发依赖不打入发行包。

三个独立的压力场景均只使用合成数据，且不会写入游戏目录或调用本项目安装器。在仓库根目录执行：

- `python -X utf8 -m scripts.measure_index_restart`：以隔离应用数据运行普通离线 EXE。首轮在 2,000 个截断样本的第一个 400 条检查点后请求正常关闭，再使用同一临时目录重启，逐项比对中间结果和原件。依赖上述 psutil。
- `python -X utf8 -m scripts.measure_scan_ui`：使用独立离线 Edge 加载已验包的前端页，默认模拟 2,000 行解析，追加 `--rows 10000` 可复测万条库。每轮重扫 10 次，测量滚动、反复切页、切换详情与取消备注编辑。依赖与界面测试相同的 Playwright 和 Edge。不是原生 I/O 计时。
- `python -X utf8 -m scripts.measure_resources --soak-hours 2 --sample-interval 5 --window-seconds 600`：静置 60 秒后每 5 秒采样，按 10 分钟分段并将报告写到 `out/process-tree-*.json`。需要保持系统运行，不会自动改变休眠设置。需核对退出码、EXE 摘要、1,441 个采样点、12 个窗口及正常关闭。超过三倍采样间隔的中断会报错，该轮不能作为连续运行证据。此模式为隐藏窗口空闲长测，不含交互压力场景。

复核已有报告时，将文件名替换为本轮实际生成的文件名，保留显式采样参数：

```powershell
python -X utf8 -m scripts.measure_resources --soak-hours 2 --sample-interval 5 --window-seconds 600 --verify-report out/process-tree-YYYYMMDD-HHMMSS-PID.json
```

此命令只读核对当前离线包和已有报告，不启动桌面程序。它检查 EXE 摘要、采样时长、点数和间隔、连续窗口、关闭耗时和临时目录清理状态。长测也会在写出报告后自动核对；返回非零时，已有报告仅供诊断。复核不能代替核对原始进程退出码。

### 本机来源只读核验（可选）

默认桌面自检使用隔离的合成账号。仅当资料目录已获授权时，才给 `scripts/smoke_windows.py` 加 `--documents` 并指定包含 `Accounts` 的游戏文档目录。只读扫描个人方案与核对安装目录中的游戏预设是两项独立检查，不能用其中一项替代另一项。

下列 Rust 测试默认跳过。使用上文的 Rust 测试环境，仅在本机安装目录和个人资料获准只读核验后按需运行：

```powershell
cargo test --release --locked --manifest-path native/Cargo.toml --lib local_game_catalog_is_verified_and_cleared_after_switch -- --ignored --nocapture
cargo test --release --locked --manifest-path native/Cargo.toml --test workflows local_profiles_match_source_and_keep_secondary_order -- --ignored --nocapture
cargo test --release --locked --manifest-path native/Cargo.toml --test workflows installed_templates_create_edit_and_switch_in_synthetic_accounts -- --ignored
```

第一项核对游戏构建、七套预设、中文名称和全局键位，显示「离线参考」不能算读取成功。第二项只在内存中往返、编辑个人方案，核对副键顺序及原文件字节。第三项从本机读取预设，仅在临时合成账号里另存、设为默认、保存与撤销。只记录汇总，不提交个人文件、账号或路径。当前支持的构建与未解析项见[快捷键说明](KEYS-V2.md)，历次验证范围见[开发记录](STATUS.md)。

在两项工作流所需的读取都已获准时，可给下方跨卷命令的 `--test workflows` 追加 `-- --include-ignored`，一次运行全部 28 项工作流。该参数只用于这一测试目标；游戏资源目录的单元测试仍须单独运行。

## 跨卷复测（可选）

在已配置上述 Rust 测试环境的 PowerShell 中执行。默认测试在系统临时目录中创建相互独立的合成目录。若仓库的 `out` 与系统临时目录位于不同本地卷，可运行：

```powershell
$env:LIANG_TEST_OTHER_VOLUME = (Resolve-Path 'out').Path
try {
    cargo test --release --locked --manifest-path native/Cargo.toml --test workflows
    if ($LASTEXITCODE -ne 0) { throw '工作流测试失败' }
} finally {
    Remove-Item Env:LIANG_TEST_OTHER_VOLUME -ErrorAction SilentlyContinue
}
```

也可把变量设为另一卷上已存在、可写、非联接的本地测试目录绝对路径，勿指定真实游戏目录。默认有 6 项工作流使用分卷环境，显式启用本机预设核验后另有 1 项。它们只在该目录下新建的临时子目录中构造游戏资料，将应用数据和对外交换的文件留在系统临时目录。探针未收到 `ERROR_NOT_SAME_DEVICE` 时测试失败；不同卷不一定对应不同物理磁盘。另有目录联接回归需要系统临时目录支持 NTFS 联接并可使用 Windows PowerShell。

## 双通道签名与自动发布

### 信任配置与密钥

1. 构建统一读取仓库根 `update-config.json`。它包含固定仓库以及正式版、测试版各自的 Ed25519 标准 Base64 公钥。`package_windows.py` 和 `verify_windows.py` 会拒绝重复字段、缺通道、无效仓库、非法公钥或两通道共用公钥；`out/release-manifest.json` 记录仓库与两个公钥的 SHA-256。详细协议见[双通道更新](UPDATE-V2.md)。
2. 两条更新私钥必须分离，保存在开发者工作树之外，并仅以 GitHub Actions Secret 提供给标签发布环境。本仓库使用的 Secret 名是 `LIANG_UPDATE_STABLE_PRIVATE_KEY_PEM` 和 `LIANG_UPDATE_BETA_PRIVATE_KEY_PEM`。密钥不要写入脚本、环境文件、Issue、Release 说明或聊天记录；若疑似泄露，应同时更换对应公钥并发布一个更高版本。
3. 本机轮换密钥时可生成 PKCS#8 Ed25519 PEM，把新公钥写入 `update-config.json`，再更新对应 GitHub Secret。已发布客户端固定旧公钥，因此新公钥只对使用新配置构建的版本生效。轮换期间不要直接覆盖同一版本的既有清单。
4. Windows Authenticode 与更新清单 Ed25519 签名是两套独立机制。当前工作流仅执行更新清单签名，不执行 Authenticode 代码签名；若以后加入证书，必须在打包前签名 EXE、生成 MSI 清单前签名安装器，再重新验包和签发更新清单。

### 标签与版本

- 正式版标签为 `vX.Y.Z`，必须是普通 Release，附件包含 `latest.json`。其地址 `releases/latest/download/latest.json` 是正式版固定清单。
- 测试版标签为 `beta-vX.Y.Z`，是预发布 Release。标签发布工作流还会维护固定预发布 `beta-channel`，上传并覆盖其中的 `latest.json`，作为测试版固定清单。实际 MSI、ZIP、`.sha256` 和 `.sig` 位于对应的 `beta-vX.Y.Z` Release。
- 标签中的版本必须与 `native/Cargo.toml` 完全一致。发布页完整说明位于 `docs/releases/X.Y.Z.md`，应用内显示的简短纯文本摘要在 `docs/releases/X.Y.Z-update.txt`。版本只支持三段十进制数字。任何后续发布都必须使用更高数字版本，例如先发布 `v0.4.0` 正式版，再发布 `beta-v0.4.1` 测试版，下一份正式版使用 `v0.4.2`；客户端和 Windows Installer 都不会自动降级。
- `.github/workflows/release.yml` 只由上述标签触发。它在独立 GitHub 运行器上执行 Ruff、Python 发行与采样测试、前端构建、原生 Release 构建、普通 EXE 与独立 ZIP 的合成资料自检、离线界面测试、Rust 测试和完整 MSI/ZIP/CAB 静态验包；全部通过后才写临时私钥、签发清单并上传。

### 自动发布步骤

1. 更新版本号（`native/Cargo.toml`、`native/Cargo.lock`、`web/package.json`、`web/package-lock.json`），补齐发布页说明 `docs/releases/X.Y.Z.md` 与应用内摘要 `docs/releases/X.Y.Z-update.txt`，提交并推送 `main`。
2. 确认 `main` 的普通 Windows CI 已通过，且仓库 Secrets 中两条私钥均存在。按版本递增顺序推送与版本一致的标签，例如先推正式版 `v0.4.0`，再推测试版 `beta-v0.4.1`。标签必须指向已经推送的提交。
3. 工作流创建草稿 Release，上传 MSI、便携 ZIP、MSI 的校验与签名文件、`SHA256SUMS.txt`、`release-manifest.json` 以及 `latest.json`，随后发布正式版或预发布。测试版最后覆盖 `beta-channel` 中的 `latest.json`；在替换前旧清单继续可用，客户端不会看到未上传完成的安装包。
4. 在工作流日志中只检查步骤和汇总，不打印私钥。完成后下载 Release 的 MSI 或 ZIP，核对 SHA-256；随后分别请求正式版和测试版清单，确认 `channel`、`version`、`platforms.windows-x86_64.url` 与 Release 附件一致。客户端测试使用合成签名源，不依赖生产密钥。

### 本地签发复核

只有授权的维护者才在工作树外准备私钥并运行签发。脚本先核对完整构建和 MSI，再确认私钥与指定通道公钥匹配：

```powershell
python -X utf8 -m scripts.publish_windows --channel stable --private-key <工作树外PEM> --notes-file docs/releases/0.4.0-update.txt
```

输出为 `out/dist/latest.json`、`LiangSCManager-X.Y.Z-x64.msi.sha256` 与 `LiangSCManager-X.Y.Z-x64.msi.sig`。签名覆盖去掉 `signature`、按键排序且无多余空白的 UTF-8 JSON；`.sig` 与清单签名相同。脚本本身不上传任何文件，正式分发由上述标签工作流完成。

### 发布前实机复核

自动构建与合成自检不能替代真实安装升级。正式扩大分发前，应在可丢弃的独立 Windows 环境验证相邻版本的安装、升级、失败回滚、保留用户数据和卸载；勿在含真实游戏资料的机器上首次执行未经验证的安装器。原生版数据位于 `%LOCALAPPDATA%\LiangSCManager\Native`，先备份再测试。当前仓库工作流已静态核对 MSI 范围、升级顺序、快捷方式和内嵌 CAB，但开发机未运行安装器或真实游戏。
