use chrono::Local;
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::collections::{HashMap, HashSet};
use std::fs::{self, File, OpenOptions};
use std::io::{self, Read, Write};
use std::os::windows::ffi::OsStrExt;
use std::os::windows::fs::{MetadataExt, OpenOptionsExt};
use std::os::windows::io::{AsRawHandle, FromRawHandle, OwnedHandle};
use std::path::{Component, Path, PathBuf, Prefix};
use std::ptr::null_mut;
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{SystemTime, UNIX_EPOCH};
use windows_sys::Win32::Foundation::{ERROR_NO_MORE_FILES, GENERIC_READ, INVALID_HANDLE_VALUE};
use windows_sys::Win32::Storage::FileSystem::*;
use windows_sys::Win32::System::Diagnostics::ToolHelp::*;

const MAX_CHANGES: usize = 2000;
const MIB: u64 = 1024 * 1024;
const MAX_BYTES: u64 = 512 * MIB;
const MAX_MANIFEST: u64 = 32 * MIB;
const NOT_LOCAL: &str = "请选择本机磁盘上的有效绝对路径。";
const INVALID: &str = "操作记录无效或已损坏。";
const STALE: &str = "文件已变化或同名文件已存在，请刷新后重新预览。";
const OUTSIDE: &str = "目标不在当前资料允许的目录或文件类型中。";
const BACKUP_ERROR: &str = "原件备份缺失或校验不符，已停止恢复。";
const READ_ONLY: &str = "文件为只读，已停止写入。";
const UNSAFE: &str = "无法处理链接、重解析点或云端占位文件，请先保留普通本地副本。";
type Checked<T> = Result<T, String>;

#[derive(Clone, Debug)]
pub struct Change {
    pub path: PathBuf,
    pub data: Option<Vec<u8>>,
    pub expected: Option<String>,
    pub(crate) restore: Option<RestoreGuard>,
    pub backup_only: bool,
    pub external: bool,
}

fn file_error(error: io::Error) -> String {
    match error.kind() {
        io::ErrorKind::AlreadyExists => STALE.into(),
        io::ErrorKind::NotFound => "找不到文件或目录，请刷新后重试。".into(),
        io::ErrorKind::PermissionDenied => "没有文件访问权限或文件正被占用。".into(),
        io::ErrorKind::StorageFull => "本地磁盘剩余空间不足。".into(),
        _ => format!("文件操作失败：{error}"),
    }
}

fn digest(data: &[u8]) -> String {
    format!("{:x}", Sha256::digest(data))
}

fn valid_hex(text: &str, count: usize) -> bool {
    text.len() == count
        && text
            .bytes()
            .all(|byte| byte.is_ascii_hexdigit() && !byte.is_ascii_uppercase())
}

fn identifier() -> String {
    static COUNT: AtomicU64 = AtomicU64::new(0);
    let ticks = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    format!(
        "{:016x}{:08x}{:08x}",
        ticks as u64,
        std::process::id(),
        COUNT.fetch_add(1, Ordering::Relaxed) as u32
    )
}

fn wide(path: &Path) -> Vec<u16> {
    path.as_os_str().encode_wide().chain(Some(0)).collect()
}

fn valid_name(name: &str) -> bool {
    if name.is_empty()
        || name.ends_with([' ', '.'])
        || name
            .chars()
            .any(|ch| ch < ' ' || "<>:\"/\\|?*".contains(ch))
    {
        return false;
    }
    let stem = name
        .split('.')
        .next()
        .unwrap_or_default()
        .trim_end()
        .to_ascii_uppercase();
    if matches!(
        stem.as_str(),
        "AUX" | "CON" | "PRN" | "NUL" | "CONIN$" | "CONOUT$"
    ) {
        return false;
    }
    !stem
        .strip_prefix("COM")
        .or_else(|| stem.strip_prefix("LPT"))
        .is_some_and(|end| end.chars().count() == 1 && "123456789¹²³".contains(end))
}

pub(crate) fn attributes(flags: u32) -> Checked<()> {
    let blocked = FILE_ATTRIBUTE_REPARSE_POINT
        | FILE_ATTRIBUTE_OFFLINE
        | FILE_ATTRIBUTE_RECALL_ON_OPEN
        | FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS;
    if flags & blocked != 0 {
        return Err(UNSAFE.into());
    }
    Ok(())
}

fn pin_directory(path: &Path) -> Checked<File> {
    let dir = OpenOptions::new()
        .access_mode(FILE_READ_ATTRIBUTES)
        .share_mode(FILE_SHARE_READ | FILE_SHARE_WRITE)
        .custom_flags(FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT)
        .open(path)
        .map_err(file_error)?;
    let info = dir.metadata().map_err(file_error)?;
    attributes(info.file_attributes())?;
    if !info.is_dir() {
        return Err(NOT_LOCAL.into());
    }
    Ok(dir)
}

fn check_local(path: &Path, allow_missing: bool, pin: bool) -> Checked<Vec<File>> {
    let mut parts = path.components();
    if !matches!(parts.next(), Some(Component::Prefix(prefix)) if matches!(prefix.kind(), Prefix::Disk(_)))
        || parts.next() != Some(Component::RootDir)
    {
        return Err(NOT_LOCAL.into());
    }
    let raw = path.to_str().ok_or(NOT_LOCAL)?;
    if raw
        .get(3..)
        .ok_or(NOT_LOCAL)?
        .split(['/', '\\'])
        .any(|name| !name.is_empty() && !valid_name(name))
    {
        return Err(NOT_LOCAL.into());
    }
    let drive = PathBuf::from(format!("{}\\", &raw[..2]));
    if !matches!(unsafe { GetDriveTypeW(wide(&drive).as_ptr()) }, 2 | 3 | 6) {
        return Err(NOT_LOCAL.into());
    }
    let mut held = Vec::new();
    let mut current = drive;
    for component in parts {
        let Component::Normal(name) = component else {
            return Err(NOT_LOCAL.into());
        };
        current.push(name);
        let meta = match current.symlink_metadata() {
            Ok(meta) => meta,
            Err(error) if allow_missing && error.kind() == io::ErrorKind::NotFound => break,
            Err(error) => return Err(file_error(error)),
        };
        attributes(meta.file_attributes())?;
        if current != path && !meta.is_dir() {
            return Err(NOT_LOCAL.into());
        }
        if pin && meta.is_dir() {
            held.push(pin_directory(&current)?);
        }
    }
    Ok(held)
}

pub fn local(path: &Path, allow_missing: bool) -> Checked<()> {
    check_local(path, allow_missing, false).map(drop)
}

fn create_dir(path: &Path) -> Checked<Vec<File>> {
    let mut held = check_local(path, true, true)?;
    let mut missing = Vec::new();
    for parent in path.ancestors() {
        if parent.try_exists().map_err(file_error)? {
            break;
        }
        missing.push(parent);
    }
    for parent in missing.into_iter().rev() {
        fs::create_dir(parent).map_err(file_error)?;
        held.push(pin_directory(parent)?);
    }
    if !path.is_dir() {
        return Err(NOT_LOCAL.into());
    }
    Ok(held)
}

fn canonical(path: &Path) -> Checked<PathBuf> {
    local(path, true)?;
    for parent in path.ancestors() {
        if parent.try_exists().map_err(file_error)? {
            let mut full = parent.canonicalize().map_err(file_error)?;
            if parent != path {
                full.push(path.strip_prefix(parent).map_err(|_| NOT_LOCAL)?);
            }
            return Ok(PathBuf::from(
                full.to_str().ok_or(NOT_LOCAL)?.to_uppercase(),
            ));
        }
    }
    Err(NOT_LOCAL.into())
}

fn is_game(name: &str) -> bool {
    matches!(
        name.to_ascii_lowercase().as_str(),
        "sc2.exe"
            | "sc2_x64.exe"
            | "starcraft ii.exe"
            | "sc2switcher.exe"
            | "sc2switcher_x64.exe"
            | "sc2editor.exe"
            | "sc2editor_x64.exe"
    )
}

pub fn game_closed() -> Checked<()> {
    let snapshot = unsafe { CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0) };
    if snapshot.is_null() || snapshot == INVALID_HANDLE_VALUE {
        return Err("无法确认游戏已退出。".into());
    }
    let _handle = unsafe { OwnedHandle::from_raw_handle(snapshot) };
    let mut process: PROCESSENTRY32W = unsafe { std::mem::zeroed() };
    process.dwSize = std::mem::size_of::<PROCESSENTRY32W>() as u32;
    if unsafe { Process32FirstW(snapshot, &mut process) } == 0 {
        return Err("无法读取进程列表。".into());
    }
    loop {
        let length = process
            .szExeFile
            .iter()
            .position(|value| *value == 0)
            .unwrap_or(process.szExeFile.len());
        if is_game(&String::from_utf16_lossy(&process.szExeFile[..length])) {
            return Err("请先正常退出游戏和地图编辑器，再重新预览。".into());
        }
        if unsafe { Process32NextW(snapshot, &mut process) } == 0 {
            if io::Error::last_os_error().raw_os_error() == Some(ERROR_NO_MORE_FILES as i32) {
                return Ok(());
            }
            return Err("进程列表读取中断，无法确认游戏已退出。".into());
        }
    }
}

#[derive(PartialEq, Eq, Debug, Clone)]
struct Stamp {
    volume: u32,
    index: u64,
    created: u64,
    modified: u64,
    size: u64,
}

#[derive(Debug, Clone)]
pub(crate) struct RestoreGuard {
    preview: Option<Stamp>,
    source: Option<String>,
}

impl Stamp {
    fn file_key(&self, root: &str, relative: &str, sum: &str) -> Checked<String> {
        if self.index == 0 {
            return Err("无法核实本地文件标识，已停止操作。".into());
        }
        Ok(digest(
            format!(
                "{root}\0{}\0{sum}\0{}:{}",
                relative.to_uppercase(),
                self.volume,
                self.index
            )
            .as_bytes(),
        ))
    }
}

type Observed = Option<(Stamp, String)>;

fn preview_token(observed: &Observed) -> Option<String> {
    observed.as_ref().map(|(stamp, sum)| {
        digest(
            format!(
                "{sum}:{}:{}:{}:{}:{}",
                stamp.volume, stamp.index, stamp.created, stamp.modified, stamp.size
            )
            .as_bytes(),
        )
    })
}

fn stamp(file: &File) -> Checked<Stamp> {
    let mut info = BY_HANDLE_FILE_INFORMATION::default();
    if unsafe { GetFileInformationByHandle(file.as_raw_handle(), &mut info) } == 0 {
        return Err(file_error(io::Error::last_os_error()));
    }
    attributes(info.dwFileAttributes)?;
    if info.nNumberOfLinks != 1 || info.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY != 0 {
        return Err(UNSAFE.into());
    }
    let combine = |high: u32, low: u32| ((high as u64) << 32) | low as u64;
    Ok(Stamp {
        volume: info.dwVolumeSerialNumber,
        index: combine(info.nFileIndexHigh, info.nFileIndexLow),
        created: combine(
            info.ftCreationTime.dwHighDateTime,
            info.ftCreationTime.dwLowDateTime,
        ),
        modified: combine(
            info.ftLastWriteTime.dwHighDateTime,
            info.ftLastWriteTime.dwLowDateTime,
        ),
        size: combine(info.nFileSizeHigh, info.nFileSizeLow),
    })
}

fn open_read(path: &Path, mutable: bool) -> Checked<File> {
    local(path, false)?;
    let access = if mutable {
        GENERIC_READ | DELETE
    } else {
        GENERIC_READ
    };
    let sharing = if mutable { 0 } else { FILE_SHARE_READ };
    let file = OpenOptions::new()
        .access_mode(access)
        .share_mode(sharing)
        .custom_flags(FILE_FLAG_OPEN_REPARSE_POINT)
        .open(path)
        .map_err(file_error)?;
    if mutable
        && file
            .metadata()
            .map_err(file_error)?
            .permissions()
            .readonly()
    {
        return Err(READ_ONLY.into());
    }
    stamp(&file)?;
    Ok(file)
}

fn fingerprint(file: &mut File) -> Checked<(Stamp, String)> {
    let before = stamp(file)?;
    let mut hasher = Sha256::new();
    let mut buffer = vec![0; 128 * 1024];
    loop {
        let count = file.read(&mut buffer).map_err(file_error)?;
        if count == 0 {
            break;
        }
        hasher.update(&buffer[..count]);
    }
    if stamp(file)? != before {
        return Err(STALE.into());
    }
    Ok((before, format!("{:x}", hasher.finalize())))
}

pub fn hash(path: &Path) -> Checked<String> {
    Ok(fingerprint(&mut open_read(path, false)?)?.1)
}

fn current(path: &Path, mutable: bool) -> Checked<Observed> {
    local(path, true)?;
    if !path.try_exists().map_err(file_error)? {
        return Ok(None);
    }
    fingerprint(&mut open_read(path, mutable)?).map(Some)
}

fn read_bytes(path: &Path, limit: u64) -> Checked<Vec<u8>> {
    let mut file = open_read(path, false)?;
    let before = stamp(&file)?;
    if before.size > limit {
        return Err("文件过大，无法安全读取。".into());
    }
    let mut bytes = Vec::new();
    bytes
        .try_reserve_exact(before.size as usize)
        .map_err(|_| "可用内存不足。")?;
    (&mut file)
        .take(before.size + 1)
        .read_to_end(&mut bytes)
        .map_err(file_error)?;
    if bytes.len() as u64 != before.size || stamp(&file)? != before {
        return Err(STALE.into());
    }
    Ok(bytes)
}

fn valid_profile(value: &str) -> bool {
    let parts: Vec<_> = value.split('-').collect();
    parts.len() == 4
        && parts[1].eq_ignore_ascii_case("S2")
        && [0, 2, 3].iter().all(|index| {
            !parts[*index].is_empty() && parts[*index].bytes().all(|byte| byte.is_ascii_digit())
        })
}

fn allowed(root: &Path, relative: &Path) -> Checked<bool> {
    let parts: Vec<_> = relative
        .iter()
        .map(|name| name.to_str().ok_or(OUTSIDE))
        .collect::<Result<_, _>>()?;
    if parts.iter().any(|part| !valid_name(part)) {
        return Err(OUTSIDE.into());
    }
    let ext = relative
        .extension()
        .and_then(|value| value.to_str())
        .unwrap_or_default()
        .to_ascii_lowercase();
    match parts.as_slice() {
        [dir, _, ..] if dir.eq_ignore_ascii_case("banks") && ext == "sc2bank" => Ok(false),
        [dir, account, rest @ ..] if dir.eq_ignore_ascii_case("accounts") => {
            let folder = root.join(dir).join(account);
            local(&folder, false)?;
            if !folder.is_dir() {
                return Err(OUTSIDE.into());
            }
            match rest {
                [name] if name.eq_ignore_ascii_case("Variables.txt") => Ok(true),
                [name, _] if name.eq_ignore_ascii_case("Hotkeys") && ext == "sc2hotkeys" => {
                    Ok(false)
                }
                [profile, section, _, ..]
                    if valid_profile(profile)
                        && matches!(
                            (section.to_ascii_lowercase().as_str(), ext.as_str()),
                            ("banks", "sc2bank") | ("replays", "sc2replay") | ("saves", "sc2save")
                        ) =>
                {
                    let profile_dir = folder.join(profile);
                    local(&profile_dir, false)?;
                    if !profile_dir.is_dir() {
                        return Err(OUTSIDE.into());
                    }
                    Ok(false)
                }
                _ => Err(OUTSIDE.into()),
            }
        }
        _ => Err(OUTSIDE.into()),
    }
}

fn check_switch(path: &Path, before: &[u8], after: &[u8], restoring: bool) -> Checked<String> {
    let name = crate::keys::current(after).ok_or("无法识别唯一的默认方案字段。")?;
    if !valid_name(&name) || crate::keys::make_default(before, &name)? != after {
        return Err("仅允许修改账号的 hotkeyprofile 值。".into());
    }
    let target = path
        .parent()
        .ok_or(OUTSIDE)?
        .join("Hotkeys")
        .join(format!("{name}.SC2Hotkeys"));
    if crate::keys::is_builtin(&name) {
        local(&target, true)?;
        if target.try_exists().map_err(file_error)? {
            return Err("账号下有与游戏预设同名的文件，请先核对。".into());
        }
        if !restoring
            && !crate::keys::presets().as_array().is_some_and(|presets| {
                presets
                    .iter()
                    .any(|preset| preset["source"] == "game" && preset["profile"] == name)
            })
        {
            return Err("未能核实游戏预设，请检查安装目录。".into());
        }
        return Ok(digest(name.as_bytes()));
    }
    let scheme = read_bytes(&target, 2 * MIB)?;
    if scheme.is_empty() {
        return Err("目标快捷键方案为空。".into());
    }
    Ok(digest(&scheme))
}

fn guard_remove(path: &Path, root: &Path) -> Checked<()> {
    if !path
        .extension()
        .is_some_and(|ext| ext.eq_ignore_ascii_case("sc2hotkeys"))
    {
        return Ok(());
    }
    let account = path.parent().and_then(Path::parent).ok_or(OUTSIDE)?;
    for folder in [account, root] {
        let config = folder.join("Variables.txt");
        local(&config, true)?;
        if !config.try_exists().map_err(file_error)? {
            continue;
        }
        let data = read_bytes(&config, 2 * MIB)?;
        if let Some(name) = crate::keys::current(&data) {
            if Some(name.to_uppercase())
                == path
                    .file_stem()
                    .and_then(|value| value.to_str())
                    .map(str::to_uppercase)
            {
                return Err("此快捷键方案仍被配置引用，不能移除。".into());
            }
        } else if data
            .iter()
            .copied()
            .filter(|byte| *byte != 0)
            .map(|byte| byte.to_ascii_lowercase())
            .collect::<Vec<_>>()
            .windows(b"hotkeyprofile".len())
            .any(|part| part == b"hotkeyprofile")
        {
            return Err("配置中的默认方案引用有歧义，请先核对。".into());
        }
    }
    Ok(())
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Item {
    path: String,
    before: Option<String>,
    after: Option<String>,
    #[serde(default)]
    before_id: Option<String>,
    #[serde(default)]
    restored_from: Option<String>,
    size: u64,
    backup_only: bool,
    external: bool,
    switch: bool,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Record {
    version: u8,
    id: String,
    title: String,
    date: String,
    root: String,
    items: Vec<Item>,
}

#[derive(Serialize, Deserialize, PartialEq, Eq, Debug, Clone, Copy)]
#[serde(rename_all = "snake_case")]
enum Phase {
    BackingUp,
    Applying,
    Completed,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Progress {
    manifest: String,
    state: Phase,
    backed_up: usize,
    applied: usize,
    #[serde(default)]
    written: Vec<Option<String>>,
}

struct Plan {
    change: Change,
    before: Option<Stamp>,
    after: Option<String>,
    scheme: Option<String>,
}

fn recheck(root: &Path, plan: &Plan) -> Checked<()> {
    let change = &plan.change;
    if !change.external {
        let config = allowed(root, change.path.strip_prefix(root).map_err(|_| OUTSIDE)?)?;
        if config != plan.scheme.is_some() {
            return Err(OUTSIDE.into());
        }
        if let Some(expected) = &plan.scheme {
            let original = read_bytes(&change.path, 2 * MIB)?;
            let replacement = change.data.as_deref().ok_or(OUTSIDE)?;
            if check_switch(
                &change.path,
                &original,
                replacement,
                change.restore.is_some(),
            )? != *expected
            {
                return Err("目标方案已更改，请重新预览。".into());
            }
        }
        if !change.backup_only && change.data.is_none() {
            guard_remove(&change.path, root)?;
        }
    }
    let (identity, content) = current(&change.path, !change.backup_only)?.unzip();
    if content != change.expected || identity != plan.before {
        return Err(STALE.into());
    }
    Ok(())
}

fn prepare(root: &Path, storage: &Path, changes: Vec<Change>) -> Checked<Vec<Plan>> {
    let count = changes.len();
    if !(1..=MAX_CHANGES).contains(&count) {
        return Err("每次请选择 1 至 2000 个文件。".into());
    }
    let game = canonical(root)?;
    let private = canonical(storage)?;
    let mut seen = HashSet::new();
    let mut plans = Vec::new();
    for change in changes {
        let path = &change.path;
        let key = canonical(path)?;
        if key.starts_with(&private) || !seen.insert(key.clone()) {
            return Err("重复目标或目标位于应用数据目录。".into());
        }
        if change
            .expected
            .as_deref()
            .is_some_and(|sum| !valid_hex(sum, 64))
            || (change.backup_only && (change.expected.is_none() || change.data.is_some()))
            || (change.data.is_none() && change.expected.is_none())
        {
            return Err("请核对原件与变更内容。".into());
        }
        let config = if change.external {
            let suffix = path
                .extension()
                .and_then(|ext| ext.to_str())
                .unwrap_or_default()
                .to_ascii_lowercase();
            if key.starts_with(&game)
                || change.expected.is_some()
                || change.data.is_none()
                || !matches!(
                    suffix.as_str(),
                    "sc2replay" | "sc2bank" | "sc2save" | "sc2hotkeys"
                )
            {
                return Err("导出仅可在游戏资料和应用目录外新建同类型文件。".into());
            }
            false
        } else {
            if !key.starts_with(&game) {
                return Err(OUTSIDE.into());
            }
            allowed(root, path.strip_prefix(root).map_err(|_| OUTSIDE)?)?
        };
        let (before, content) = current(path, !change.backup_only)?.unzip();
        if content != change.expected
            || change
                .restore
                .as_ref()
                .is_some_and(|guard| guard.preview != before)
        {
            return Err(STALE.into());
        }
        if before.as_ref().is_some_and(|item| item.size > MAX_BYTES)
            || change
                .data
                .as_ref()
                .is_some_and(|data| data.len() as u64 > MAX_BYTES)
        {
            return Err("单个操作文件不得超过 512 MiB。".into());
        }
        let scheme = if config {
            if count != 1 || change.expected.is_none() || change.backup_only {
                return Err("默认方案切换需要单独执行。".into());
            }
            let data = change.data.as_deref().ok_or("不允许删除账号配置。")?;
            let old = read_bytes(path, 2 * MIB)?;
            if Some(digest(&old)) != content {
                return Err(STALE.into());
            }
            Some(check_switch(path, &old, data, change.restore.is_some())?)
        } else {
            None
        };
        if !change.backup_only && change.data.is_none() {
            guard_remove(path, root)?;
        }
        let after = if change.backup_only {
            content.clone()
        } else {
            change.data.as_deref().map(digest)
        };
        if !change.backup_only && content == after {
            continue;
        }
        plans.push(Plan {
            change,
            before,
            after,
            scheme,
        });
    }
    if plans.is_empty() {
        return Err("文件内容一致，无需更改。".into());
    }
    plans.sort_by_key(|plan| plan.after.is_none());
    Ok(plans)
}

fn free_space(storage: &Path, plans: &[Plan]) -> Checked<()> {
    let mut drives = HashMap::<PathBuf, u64>::new();
    let mut charge = |path: &Path, size: u64| -> Checked<()> {
        let drive = path
            .ancestors()
            .last()
            .ok_or(NOT_LOCAL)?
            .to_string_lossy()
            .to_ascii_uppercase();
        *drives.entry(PathBuf::from(drive)).or_insert(MIB) += size + 8192;
        Ok(())
    };
    for plan in plans {
        charge(
            storage,
            plan.before.as_ref().map_or(0, |stamp| stamp.size)
                + 2 * plan.change.path.as_os_str().len() as u64,
        )?;
        if let Some(data) = &plan.change.data {
            charge(&plan.change.path, data.len() as u64)?;
        }
    }
    for (drive, needed) in drives {
        let mut available = 0;
        if unsafe {
            GetDiskFreeSpaceExW(
                wide(&drive).as_ptr(),
                &mut available,
                null_mut(),
                null_mut(),
            )
        } == 0
        {
            return Err("无法核实本机磁盘可用空间。".into());
        }
        if available < needed {
            return Err("本机磁盘空间不足，未执行操作。".into());
        }
    }
    Ok(())
}

fn atomic(
    path: &Path,
    data: &[u8],
    replace: bool,
    validate: impl FnOnce(&Stamp) -> Checked<()>,
) -> Checked<()> {
    let parent = path.parent().ok_or(NOT_LOCAL)?;
    let _pins = create_dir(parent)?;
    let temp = parent.join(format!(".liang-{}.tmp", identifier()));
    let mut file = OpenOptions::new()
        .write(true)
        .create_new(true)
        .share_mode(0)
        .open(&temp)
        .map_err(file_error)?;
    let result = (|| {
        file.write_all(data).map_err(file_error)?;
        file.sync_all().map_err(file_error)?;
        drop(file);
        let mut staged_handle = open_read(&temp, false)?;
        let (staged, sum) = fingerprint(&mut staged_handle)?;
        if sum != digest(data) {
            return Err("临时文件校验失败。".into());
        }
        local(path, true)?;
        let folder = parent.canonicalize().map_err(file_error)?;
        let source = wide(&folder.join(temp.file_name().ok_or(NOT_LOCAL)?));
        let target = wide(&folder.join(path.file_name().ok_or(NOT_LOCAL)?));
        let flags = MOVEFILE_WRITE_THROUGH
            | if replace {
                MOVEFILE_REPLACE_EXISTING
            } else {
                0
            };
        validate(&staged)?;
        drop(staged_handle);
        if unsafe { MoveFileExW(source.as_ptr(), target.as_ptr(), flags) } == 0 {
            return Err(file_error(io::Error::last_os_error()));
        }
        Ok(())
    })();
    if result.is_err() {
        let _ = fs::remove_file(temp);
    }
    result
}

fn backup(plan: &Plan, target: &Path) -> Checked<()> {
    if let Some(expected) = &plan.change.expected {
        let _pins = create_dir(target.parent().ok_or(NOT_LOCAL)?)?;
        let mut source = open_read(&plan.change.path, false)?;
        if Some(stamp(&source)?) != plan.before {
            return Err(STALE.into());
        }
        let mut output = OpenOptions::new()
            .write(true)
            .create_new(true)
            .share_mode(0)
            .open(target)
            .map_err(file_error)?;
        io::copy(&mut source, &mut output).map_err(file_error)?;
        output.sync_all().map_err(file_error)?;
        drop(output);
        if hash(target)? != *expected {
            return Err(BACKUP_ERROR.into());
        }
    }
    Ok(())
}

fn journal(storage: &Path, id: &str, extension: &str) -> PathBuf {
    storage.join("operations").join(format!("{id}.{extension}"))
}

fn root_id(root: &Path) -> Checked<String> {
    Ok(digest(
        canonical(root)?.to_str().ok_or(NOT_LOCAL)?.as_bytes(),
    ))
}

fn start(root: &Path, storage: &Path, title: &str, plans: &[Plan]) -> Checked<(Record, Progress)> {
    let mut items = Vec::with_capacity(plans.len());
    let scope = root_id(root)?;
    for plan in plans {
        let change = &plan.change;
        let relative = if change.external {
            Path::new(change.path.file_name().ok_or(NOT_LOCAL)?)
        } else {
            change.path.strip_prefix(root).map_err(|_| OUTSIDE)?
        };
        let path = relative.to_str().ok_or(NOT_LOCAL)?.replace('\\', "/");
        let before_id = plan
            .before
            .as_ref()
            .zip(change.expected.as_deref())
            .map(|(identity, sum)| identity.file_key(&scope, &path, sum))
            .transpose()?;
        items.push(Item {
            path,
            before_id,
            restored_from: change
                .restore
                .as_ref()
                .and_then(|guard| guard.source.clone()),
            before: change.expected.clone(),
            after: plan.after.clone(),
            size: plan.before.as_ref().map_or(0, |stamp| stamp.size),
            backup_only: change.backup_only,
            external: change.external,
            switch: plan.scheme.is_some(),
        });
    }
    let record = Record {
        version: 3,
        id: identifier(),
        title: title.to_owned(),
        date: Local::now().format("%Y-%m-%d %H:%M:%S%.3f").to_string(),
        root: scope,
        items,
    };
    let manifest = serde_json::to_vec(&record).map_err(|_| INVALID)?;
    if manifest.len() as u64 > MAX_MANIFEST {
        return Err("操作清单过大，请分批执行。".into());
    }
    let progress = Progress {
        manifest: digest(&manifest),
        state: Phase::BackingUp,
        backed_up: 0,
        applied: 0,
        written: vec![None; plans.len()],
    };
    atomic(
        &journal(storage, &record.id, "json"),
        &manifest,
        false,
        |_| Ok(()),
    )?;
    save_progress(storage, &record.id, &progress, false)?;
    Ok((record, progress))
}

fn save_progress(storage: &Path, id: &str, progress: &Progress, replace: bool) -> Checked<()> {
    atomic(
        &journal(storage, id, "state"),
        &serde_json::to_vec(progress).map_err(|_| INVALID)?,
        replace,
        |_| Ok(()),
    )
}

fn check_game_before_write() -> Checked<()> {
    #[cfg(test)]
    {
        tests::fault("game", 0)
    }
    #[cfg(not(test))]
    {
        game_closed()
    }
}

fn execute(root: &Path, storage: &Path, title: &str, plans: Vec<Plan>) -> Checked<Record> {
    if plans
        .iter()
        .any(|plan| !plan.change.external && !plan.change.backup_only)
    {
        check_game_before_write()?;
    }
    #[cfg(test)]
    tests::fault("space", 0)?;
    free_space(storage, &plans)?;
    let (record, mut progress) = start(root, storage, title, &plans)?;
    let backup_dir = storage.join("backups").join(&record.id);
    for (index, (plan, item)) in plans.iter().zip(&record.items).enumerate() {
        #[cfg(test)]
        tests::fault("backup", index)?;
        backup(plan, &backup_dir.join(&item.path))?;
        progress.backed_up = index + 1;
        save_progress(storage, &record.id, &progress, true)?;
    }
    for plan in &plans {
        recheck(root, plan)?;
    }
    progress.state = Phase::Applying;
    save_progress(storage, &record.id, &progress, true)?;
    let mut copies = HashMap::<&str, Vec<(&Path, Stamp)>>::new();
    for (index, plan) in plans.iter().enumerate() {
        let change = &plan.change;
        if !change.backup_only {
            #[cfg(test)]
            tests::fault("before_commit", index)?;
            let validate = || {
                if !change.external {
                    check_game_before_write()?;
                }
                recheck(root, plan)
            };
            if let Some(data) = &change.data {
                atomic(&change.path, data, change.expected.is_some(), |staged| {
                    if !change.external {
                        let item = &record.items[index];
                        progress.written[index] = Some(staged.file_key(
                            &record.root,
                            &item.path,
                            item.after.as_deref().ok_or(INVALID)?,
                        )?);
                        save_progress(storage, &record.id, &progress, true)?;
                        #[cfg(test)]
                        tests::fault("after_identity", index)?;
                    }
                    validate()
                })?;
            } else {
                let _pins = check_local(&change.path, false, true)?;
                let old = change.expected.as_deref().ok_or(STALE)?;
                let mut pinned_copies = Vec::new();
                if let Some(targets) = copies.get(old) {
                    for (target, copied) in targets {
                        pinned_copies.extend(check_local(target, false, true)?);
                        let mut copy = open_read(target, false)?;
                        let (identity, sum) = fingerprint(&mut copy)?;
                        if &identity != copied || sum != old {
                            return Err("副本已变化，已保留源文件。".into());
                        }
                        pinned_copies.push(copy);
                    }
                }
                validate()?;
                let mut handle = open_read(&change.path, true)?;
                let (identity, actual) = fingerprint(&mut handle)?;
                if Some(identity) != plan.before || actual != old {
                    return Err(STALE.into());
                }
                let info = FILE_DISPOSITION_INFO { DeleteFile: true };
                if unsafe {
                    SetFileInformationByHandle(
                        handle.as_raw_handle(),
                        FileDispositionInfo,
                        std::ptr::from_ref(&info).cast(),
                        std::mem::size_of::<FILE_DISPOSITION_INFO>() as u32,
                    )
                } == 0
                {
                    return Err(file_error(io::Error::last_os_error()));
                }
            }
            #[cfg(test)]
            tests::fault("after_commit", index)?;
            let (identity, content) = current(&change.path, false)?.unzip();
            if content != plan.after {
                return Err("提交后回读校验失败。".into());
            }
            if let (Some(sum), Some(identity)) = (&plan.after, identity) {
                if !change.external
                    && Some(identity.file_key(&record.root, &record.items[index].path, sum)?)
                        != progress.written[index]
                {
                    return Err("提交后文件身份变化，已停止后续操作。".into());
                }
                copies
                    .entry(sum)
                    .or_default()
                    .push((&change.path, identity));
            }
        }
        progress.applied = index + 1;
        save_progress(storage, &record.id, &progress, true)?;
        #[cfg(test)]
        tests::fault("after_journal", index)?;
    }
    progress.state = Phase::Completed;
    save_progress(storage, &record.id, &progress, true)?;
    Ok(record)
}

fn separate(root: &Path, storage: &Path) -> Checked<()> {
    local(root, false)?;
    if !root.is_dir() || root.parent().is_none() {
        return Err(OUTSIDE.into());
    }
    let game = canonical(root)?;
    let data = canonical(storage)?;
    if data.starts_with(&game) || game.starts_with(&data) {
        return Err("应用数据目录必须与游戏资料目录分开。".into());
    }
    Ok(())
}

impl Record {
    fn receipt(&self) -> Value {
        json!({"id":self.id,"title":self.title,"date":self.date,"state":"completed","count":self.items.len()})
    }
}

pub fn apply(root: &Path, storage: &Path, title: &str, changes: Vec<Change>) -> Checked<Value> {
    Ok(apply_record(root, storage, title, changes)?.receipt())
}

pub(crate) fn apply_with_origins(
    root: &Path,
    storage: &Path,
    title: &str,
    changes: Vec<Change>,
) -> Checked<(Value, HashMap<PathBuf, String>)> {
    let catalog = Catalog::read(storage)?;
    let record = apply_record(root, storage, title, changes)?;
    let mut origins = HashMap::new();
    for item in &record.items {
        let identity = if item.after.is_none() {
            &item.before_id
        } else {
            &item.restored_from
        };
        if let Some(key) = identity {
            let original = catalog.ancestry(key).last().unwrap_or(key);
            origins.insert(root.join(&item.path), original.to_owned());
        }
    }
    Ok((record.receipt(), origins))
}

fn apply_record(root: &Path, storage: &Path, title: &str, changes: Vec<Change>) -> Checked<Record> {
    if title.trim().is_empty() || title.len() > 512 || title.chars().any(char::is_control) {
        return Err("请提供有效操作说明。".into());
    }
    separate(root, storage)?;
    let _root_pin = check_local(root, false, true)?;
    let _storage_pin = create_dir(storage)?;
    let lock = storage.join("transaction.lock");
    local(&lock, true)?;
    let guard = OpenOptions::new()
        .read(true)
        .write(true)
        .create(true)
        .truncate(false)
        .share_mode(0)
        .custom_flags(FILE_FLAG_OPEN_REPARSE_POINT)
        .open(&lock)
        .map_err(|_| "另一项操作正在进行，或应用目录不可写。")?;
    stamp(&guard)?;
    let plans = prepare(root, storage, changes)?;
    execute(root, storage, title, plans)
        .map_err(|error| format!("{error} 已停止后续步骤，请在恢复记录中核对已提交的文件。"))
}

fn load(storage: &Path, id: &str) -> Checked<(Record, Progress)> {
    if !valid_hex(id, 32) {
        return Err(INVALID.into());
    }
    let manifest = read_bytes(&journal(storage, id, "json"), MAX_MANIFEST)?;
    let record: Record = serde_json::from_slice(&manifest).map_err(|_| INVALID)?;
    let progress: Progress = serde_json::from_slice(&read_bytes(
        &journal(storage, id, "state"),
        4096 + 68 * MAX_CHANGES as u64,
    )?)
    .map_err(|_| INVALID)?;
    let count = record.items.len();
    if record.id != id
        || !matches!(record.version, 2 | 3)
        || (record.version == 2 && !progress.written.is_empty())
        || (record.version == 3 && progress.written.len() != count)
        || record.title.trim().is_empty()
        || record.title.len() > 512
        || record.date.len() > 64
        || !valid_hex(&record.root, 64)
        || !(1..=MAX_CHANGES).contains(&count)
        || progress.manifest != digest(&manifest)
        || progress.backed_up > count
        || progress.applied > count
        || (progress.state == Phase::BackingUp && progress.applied != 0)
        || (progress.state != Phase::BackingUp && progress.backed_up != count)
        || (progress.state == Phase::Completed && progress.applied != count)
    {
        return Err(INVALID.into());
    }
    let mut seen = HashSet::new();
    for (index, item) in record.items.iter().enumerate() {
        let written = progress.written.get(index).and_then(Option::as_deref);
        let writes_file = item.after.is_some() && !item.external && !item.backup_only;
        if (record.version == 2 && (item.before_id.is_some() || item.restored_from.is_some()))
            || (record.version == 3 && item.before_id.is_some() != item.before.is_some())
            || item
                .before_id
                .as_deref()
                .is_some_and(|key| !valid_hex(key, 64))
            || item
                .restored_from
                .as_deref()
                .is_some_and(|key| !writes_file || !valid_hex(key, 64))
            || written.is_some_and(|key| {
                !writes_file
                    || !valid_hex(key, 64)
                    || progress.state == Phase::BackingUp
                    || index > progress.applied
            })
            || (record.version == 3 && writes_file && index < progress.applied && written.is_none())
        {
            return Err(INVALID.into());
        }
        if !item.path.split('/').all(valid_name)
            || item.size > MAX_BYTES
            || item
                .before
                .as_deref()
                .is_some_and(|sum| !valid_hex(sum, 64))
            || item.after.as_deref().is_some_and(|sum| !valid_hex(sum, 64))
            || (item.before.is_none() && (item.size != 0 || item.after.is_none()))
            || (item.external && (item.path.contains('/') || item.before.is_some() || item.switch))
            || (item.backup_only != (item.before == item.after))
            || (item.switch
                && (count != 1
                    || item.before.is_none()
                    || item.after.is_none()
                    || item.backup_only))
            || (!item.external && !seen.insert(item.path.to_uppercase()))
        {
            return Err(INVALID.into());
        }
    }
    Ok((record, progress))
}

#[derive(Default)]
struct Catalog {
    records: HashMap<String, Checked<(Record, Progress)>>,
    origins: HashMap<String, String>,
}

impl Catalog {
    fn read(storage: &Path) -> Checked<Self> {
        let mut result = Self::default();
        let dir = storage.join("operations");
        local(&dir, true)?;
        if !dir.try_exists().map_err(file_error)? {
            return Ok(result);
        }
        for file in fs::read_dir(dir).map_err(file_error)? {
            let path = file.map_err(file_error)?.path();
            if path.extension().is_none_or(|ext| ext != "json") {
                continue;
            }
            let Some(id) = path
                .file_stem()
                .and_then(|name| name.to_str())
                .filter(|id| valid_hex(id, 32))
            else {
                continue;
            };
            let operation = load(storage, id);
            if let Ok((record, progress)) = &operation {
                for (item, written) in record.items.iter().zip(&progress.written) {
                    if let (Some(key), Some(source)) = (written, &item.restored_from) {
                        result.origins.insert(key.clone(), source.clone());
                    }
                }
            }
            result.records.insert(id.to_owned(), operation);
        }
        Ok(result)
    }

    fn ancestry<'a>(&'a self, key: &'a str) -> impl Iterator<Item = &'a str> {
        std::iter::successors(Some(key), |current| {
            self.origins.get(*current).map(String::as_str)
        })
        .take(self.origins.len() + 1)
    }
}

fn inspect(
    root: &Path,
    storage: &Path,
    catalog: &Catalog,
    record: &Record,
    progress: &Progress,
    index: usize,
) -> Checked<(&'static str, bool, Observed)> {
    let item = record.items.get(index).ok_or(INVALID)?;
    if item.external {
        return Ok((
            if index < progress.applied {
                "外部导出已完成"
            } else {
                "请核对导出目录"
            },
            false,
            None,
        ));
    }
    if progress.state == Phase::BackingUp {
        return Ok(("备份阶段中断，原件未提交", false, None));
    }
    let relative = Path::new(&item.path);
    let path = root.join(relative);
    local(&path, true)?;
    if allowed(root, relative)? != item.switch {
        return Err(INVALID.into());
    }
    let observed = current(&path, false)?;
    let actual = observed.as_ref().map(|(_, sum)| sum);
    if actual == item.before.as_ref() {
        return Ok((
            if item.backup_only {
                "与备份一致"
            } else {
                "已恢复或未提交"
            },
            false,
            observed,
        ));
    }
    if index > progress.applied || (!item.backup_only && actual != item.after.as_ref()) {
        return Ok(("存在外部改动，已保护", false, observed));
    }
    if let Some((identity, sum)) = &observed {
        if record.version == 2 {
            return Ok(("旧记录没有文件身份，已保护现有文件", false, observed));
        }
        if !item.backup_only {
            let key = identity.file_key(&record.root, &item.path, sum)?;
            if !progress.written[index]
                .as_deref()
                .is_some_and(|written| catalog.ancestry(&key).any(|ancestor| ancestor == written))
            {
                return Ok(("无法确认是原操作的文件，已保护", false, observed));
            }
        }
    }
    if actual.is_some()
        && fs::symlink_metadata(&path)
            .map_err(file_error)?
            .permissions()
            .readonly()
    {
        return Ok((READ_ONLY, false, observed));
    }
    if let Some(expected) = &item.before {
        let backup = storage.join("backups").join(&record.id).join(relative);
        let (identity, content) = current(&backup, false)
            .map_err(|_| BACKUP_ERROR)?
            .ok_or(BACKUP_ERROR)?;
        if identity.size != item.size || content != *expected {
            return Err(BACKUP_ERROR.into());
        }
        if item.switch {
            check_switch(
                &path,
                &read_bytes(&path, 2 * MIB)?,
                &read_bytes(&backup, 2 * MIB)?,
                true,
            )?;
        }
    } else {
        guard_remove(&path, root)?;
    }
    let status = if item.backup_only && actual.is_some() {
        "当前进度不同，恢复前会先备份"
    } else if actual.is_none() {
        "可恢复缺失文件"
    } else {
        "已提交，可撤销"
    };
    Ok((status, true, observed))
}

pub fn history(root: &Path, storage: &Path) -> Checked<Value> {
    let catalog = Catalog::read(storage)?;
    let scope = root_id(root).ok();
    let mut records = Vec::new();
    for (id, operation) in &catalog.records {
        let Ok((record, progress)) = operation else {
            records.push(
                json!({"id":id,"title":"无法读取的记录","date":"","state":"corrupt","items":[]}),
            );
            continue;
        };
        let mut items = Vec::with_capacity(record.items.len());
        for (index, item) in record.items.iter().enumerate() {
            let info = if scope.as_ref() != Some(&record.root) {
                Err("请切回原资料目录。".to_string())
            } else {
                inspect(root, storage, &catalog, record, progress, index)
            };
            let (status, can_restore, actual) = match info {
                Ok((status, allowed, observed)) => {
                    (status.to_owned(), allowed, preview_token(&observed))
                }
                Err(error) => (error, false, None),
            };
            items.push(json!({"path":item.path,"status":status,"canRestore":can_restore,"current":actual,"size":item.size,"backupOnly":item.backup_only}));
        }
        records.push(json!({"id":id,"title":record.title,"date":record.date,"state":progress.state,"items":items}));
    }
    records.sort_by(|left, right| right["id"].as_str().cmp(&left["id"].as_str()));
    Ok(Value::Array(records))
}

pub fn restore(root: &Path, storage: &Path, id: &str, selection: &Value) -> Checked<Value> {
    let changes = restore_plan(root, storage, id, selection)?;
    apply(root, storage, "恢复所选版本", changes)
}

pub(crate) fn restore_plan(
    root: &Path,
    storage: &Path,
    id: &str,
    selection: &Value,
) -> Checked<Vec<Change>> {
    separate(root, storage)?;
    let catalog = Catalog::read(storage)?;
    let (record, progress) = catalog
        .records
        .get(id)
        .and_then(|result| result.as_ref().ok())
        .ok_or(INVALID)?;
    if record.root != root_id(root)? {
        return Err("请切回原资料目录。".into());
    }
    let entries = selection.as_array().ok_or(INVALID)?;
    if entries.is_empty() || entries.len() > record.items.len() {
        return Err("请选择要恢复的文件。".into());
    }
    let mut seen = HashSet::new();
    let mut changes = Vec::new();
    let mut bytes = 0;
    for entry in entries {
        let index = entry
            .get("index")
            .and_then(Value::as_u64)
            .and_then(|value| usize::try_from(value).ok())
            .ok_or(INVALID)?;
        let preview = match entry.get("current") {
            Some(Value::String(value)) if valid_hex(value, 64) => Some(value.clone()),
            Some(Value::Null) => None,
            _ => return Err(INVALID.into()),
        };
        if !seen.insert(index) {
            return Err("请勿重复选择同一文件。".into());
        }
        let item = record.items.get(index).ok_or(INVALID)?;
        let (status, allowed, observed) =
            inspect(root, storage, &catalog, record, progress, index)?;
        if !allowed {
            return Err(format!("请刷新后重新选择。{status}"));
        }
        if preview_token(&observed) != preview {
            return Err(STALE.into());
        }
        let (identity, expected) = observed.unzip();
        let data = if let Some(original) = &item.before {
            bytes += item.size;
            if bytes > MAX_BYTES {
                return Err("恢复内容合计超过 512 MiB，请分批操作。".into());
            }
            let backup = storage.join("backups").join(id).join(&item.path);
            let data = read_bytes(&backup, item.size)?;
            if data.len() as u64 != item.size || digest(&data) != *original {
                return Err(BACKUP_ERROR.into());
            }
            Some(data)
        } else {
            None
        };
        changes.push(Change {
            path: root.join(&item.path),
            expected,
            restore: Some(RestoreGuard {
                preview: identity,
                source: item.before_id.clone(),
            }),
            data,
            backup_only: false,
            external: false,
        });
    }
    Ok(changes)
}

#[cfg(test)]
#[path = "files/tests.rs"]
mod tests;
