use base64::{engine::general_purpose::STANDARD, Engine};
use ed25519_dalek::{Signature, VerifyingKey};
use serde::Deserialize;
use serde_json::Value;
use std::fs::{self, File, OpenOptions};
use std::io::{Read, Write};
use std::path::{Component, Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::time::{Duration, Instant};

#[path = "update/http.rs"]
mod http;

const TRUSTED_CONFIG: &str = include_str!("../../update-config.json");
const MAX_METADATA: usize = 65536;
const MAX_INSTALLER: u64 = 256 * 1024 * 1024;
const OFFLINE: &str = "此版本未配置可用的更新验签信息。";
const INVALID: &str = "版本清单或签名校验失败。";
const BAD_INSTALLER: &str = "安装包大小或摘要不符，请重新下载。";
const PATH_ERROR: &str = "更新目录不是可用的本机文件夹，请检查位置和权限。";
const CANCELLED: &str = "已取消下载。";
static NEXT: AtomicU64 = AtomicU64::new(0);

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Manifest {
    version: String,
    notes: String,
    #[serde(default)]
    channel: ReleaseChannel,
    #[serde(rename = "pub_date")]
    _published: Option<String>,
    platforms: Platforms,
    signature: String,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Platforms {
    #[serde(rename = "windows-x86_64")]
    windows: Artifact,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Artifact {
    url: String,
    size: u64,
    sha256: String,
}

#[derive(Clone, Copy, Debug, Default, Deserialize, Eq, PartialEq, serde::Serialize)]
#[serde(rename_all = "lowercase")]
pub enum ReleaseChannel {
    #[default]
    Stable,
    Beta,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct TrustedConfig {
    schema: u8,
    repository: String,
    channels: TrustedChannels,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct TrustedChannels {
    stable: Option<TrustedChannel>,
    beta: Option<TrustedChannel>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct TrustedChannel {
    public_key: String,
}

impl ReleaseChannel {
    pub fn from_name(value: &str) -> Result<Self, String> {
        match value {
            "stable" => Ok(Self::Stable),
            "beta" => Ok(Self::Beta),
            _ => Err("更新通道无效，请重新选择。".into()),
        }
    }

    #[cfg(test)]
    const fn name(self) -> &'static str {
        match self {
            Self::Stable => "stable",
            Self::Beta => "beta",
        }
    }
}

struct Channel {
    kind: ReleaseChannel,
    base: String,
    key: VerifyingKey,
}

fn version(text: &str) -> Result<[u16; 3], String> {
    let mut parts = text.split('.');
    let mut values = [0; 3];
    for (part, limit) in values.iter_mut().zip([255, 255, u16::MAX]) {
        let next = parts.next().ok_or(INVALID)?;
        if next.len() > 5
            || (next.starts_with('0') && next.len() != 1)
            || !next.bytes().all(|byte| byte.is_ascii_digit())
        {
            return Err(INVALID.into());
        }
        *part = next.parse().map_err(|_| INVALID)?;
        if *part > limit {
            return Err(INVALID.into());
        }
    }
    if parts.next().is_some() {
        return Err(INVALID.into());
    }
    Ok(values)
}

fn package_name(version: &str) -> String {
    format!("LiangSCManager-{version}-x64.msi")
}

impl Channel {
    fn configured(kind: ReleaseChannel) -> Result<Self, String> {
        Self::from_config(kind, TRUSTED_CONFIG)
    }

    fn from_config(kind: ReleaseChannel, raw: &str) -> Result<Self, String> {
        let config: TrustedConfig = serde_json::from_str(raw).map_err(|_| OFFLINE)?;
        if config.schema != 1 {
            return Err(OFFLINE.into());
        }
        let key = match kind {
            ReleaseChannel::Stable => config.channels.stable.as_ref(),
            ReleaseChannel::Beta => config.channels.beta.as_ref(),
        };
        Self::new(kind, &config.repository, &key.ok_or(OFFLINE)?.public_key)
    }

    fn new(kind: ReleaseChannel, repository: &str, key: &str) -> Result<Self, String> {
        let (owner, name) = repository.split_once('/').ok_or(OFFLINE)?;
        if owner.is_empty()
            || owner.len() > 39
            || owner.starts_with('-')
            || !owner
                .bytes()
                .all(|byte| byte.is_ascii_alphanumeric() || byte == b'-')
            || name.is_empty()
            || name.len() > 100
            || name.starts_with(['.', '-'])
            || !name
                .bytes()
                .all(|byte| byte.is_ascii_alphanumeric() || b"_.-".contains(&byte))
        {
            return Err(OFFLINE.into());
        }
        let bytes: [u8; 32] = STANDARD
            .decode(key)
            .map_err(|_| OFFLINE)?
            .try_into()
            .map_err(|_| OFFLINE)?;
        let key = VerifyingKey::from_bytes(&bytes).map_err(|_| OFFLINE)?;
        if key.is_weak() {
            return Err(OFFLINE.into());
        }
        Ok(Self {
            kind,
            base: format!("https://github.com/{repository}/releases"),
            key,
        })
    }

    fn parse(&self, raw: &[u8]) -> Result<(Manifest, Value), String> {
        if raw.len() > MAX_METADATA {
            return Err("版本清单超出大小限制。".into());
        }
        let manifest: Manifest = serde_json::from_slice(raw).map_err(|_| INVALID)?;
        let mut payload: Value = serde_json::from_slice(raw).map_err(|_| INVALID)?;
        let encoded = payload
            .as_object_mut()
            .ok_or(INVALID)?
            .remove("signature")
            .ok_or(INVALID)?;
        let signature = STANDARD.decode(&manifest.signature).map_err(|_| INVALID)?;
        let signature = Signature::from_slice(&signature).map_err(|_| INVALID)?;
        payload.sort_all_objects();
        let canonical = serde_json::to_vec(&payload).map_err(|_| INVALID)?;
        self.key
            .verify_strict(&canonical, &signature)
            .map_err(|_| INVALID)?;
        payload["signature"] = encoded;
        let release = &manifest.version;
        version(release)?;
        let artifact = &manifest.platforms.windows;
        let tag = match self.kind {
            ReleaseChannel::Stable => format!("v{release}"),
            ReleaseChannel::Beta => format!("beta-v{release}"),
        };
        let url = format!("{}/download/{tag}/{}", self.base, package_name(release));
        if manifest.channel != self.kind
            || artifact.url != url
            || manifest.notes.chars().count() > 4096
            || !(1..=MAX_INSTALLER).contains(&artifact.size)
            || artifact.sha256.len() != 64
            || !artifact
                .sha256
                .bytes()
                .all(|byte| byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte))
        {
            return Err(INVALID.into());
        }
        Ok((manifest, payload))
    }

    fn check<R: Read>(
        &self,
        fetch: impl FnOnce(&str) -> Result<R, String>,
    ) -> Result<Value, String> {
        let feed = match self.kind {
            ReleaseChannel::Stable => "latest/download/latest.json",
            ReleaseChannel::Beta => "download/beta-channel/latest.json",
        };
        let url = format!("{}/{}", self.base, feed);
        let mut raw = Vec::new();
        fetch(&url)?
            .take(MAX_METADATA as u64 + 1)
            .read_to_end(&mut raw)
            .map_err(|_| "无法读取版本清单，请检查网络。")?;
        let (manifest, payload) = self.parse(&raw)?;
        if version(&manifest.version)? > version(env!("CARGO_PKG_VERSION"))? {
            Ok(payload)
        } else {
            Ok(Value::Null)
        }
    }

    fn next_release(&self, value: &Value) -> Result<Manifest, String> {
        let raw = serde_json::to_vec(value).map_err(|_| INVALID)?;
        let (manifest, _) = self.parse(&raw)?;
        if version(&manifest.version)? <= version(env!("CARGO_PKG_VERSION"))? {
            return Err("此版本不高于当前版本，无需安装。".into());
        }
        Ok(manifest)
    }
}

fn local(path: &Path, directory: bool) -> Result<(), String> {
    let meta = fs::symlink_metadata(path).map_err(|_| PATH_ERROR)?;
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        if meta.file_attributes() & (0x400 | 0x1000 | 0x40000 | 0x400000) != 0 {
            return Err(PATH_ERROR.into());
        }
    }
    if meta.is_symlink() || (directory && !meta.is_dir()) || (!directory && !meta.is_file()) {
        return Err(PATH_ERROR.into());
    }
    Ok(())
}

fn directory(storage: &Path, create: bool) -> Result<PathBuf, String> {
    if !storage.is_absolute()
        || storage
            .components()
            .any(|part| part == Component::ParentDir)
    {
        return Err(PATH_ERROR.into());
    }
    #[cfg(windows)]
    {
        use std::path::Prefix;
        use windows_sys::Win32::Storage::FileSystem::GetDriveTypeW;
        let Some(Component::Prefix(prefix)) = storage.components().next() else {
            return Err(PATH_ERROR.into());
        };
        let (Prefix::Disk(drive) | Prefix::VerbatimDisk(drive)) = prefix.kind() else {
            return Err(PATH_ERROR.into());
        };
        let root = [drive as u16, 58, 92, 0];
        if !matches!(unsafe { GetDriveTypeW(root.as_ptr()) }, 2 | 3 | 6) {
            return Err(PATH_ERROR.into());
        }
    }
    let updates = storage.join("updates");
    for part in updates.ancestors().collect::<Vec<_>>().into_iter().rev() {
        if create
            && fs::symlink_metadata(part)
                .is_err_and(|error| error.kind() == std::io::ErrorKind::NotFound)
        {
            fs::create_dir(part).map_err(|_| PATH_ERROR)?;
        }
        local(part, true)?;
    }
    Ok(updates)
}

struct Staged(PathBuf);

impl Drop for Staged {
    fn drop(&mut self) {
        let _ = fs::remove_file(&self.0);
    }
}

fn staged_file(folder: &Path) -> Result<(Staged, File), String> {
    for _ in 0..100 {
        let unique = NEXT.fetch_add(1, Ordering::Relaxed);
        let temp = folder.join(format!("installer-{}-{unique}.part", std::process::id()));
        let mut options = OpenOptions::new();
        options.write(true).create_new(true);
        #[cfg(windows)]
        {
            use std::os::windows::fs::OpenOptionsExt;
            options.share_mode(0);
        }
        match options.open(&temp) {
            Ok(file) => return Ok((Staged(temp), file)),
            Err(error) if error.kind() == std::io::ErrorKind::AlreadyExists => continue,
            Err(_) => return Err(PATH_ERROR.into()),
        }
    }
    Err(PATH_ERROR.into())
}

fn running(cancel: &AtomicBool, start: Instant) -> Result<(), String> {
    if cancel.load(Ordering::Acquire) {
        return Err(CANCELLED.into());
    }
    if start.elapsed() > Duration::from_secs(900) {
        return Err("下载超时，请重试。".into());
    }
    Ok(())
}

fn verify(path: &Path, artifact: &Artifact) -> Result<File, String> {
    use sha2::{Digest, Sha256};
    local(path, false)?;
    let mut options = OpenOptions::new();
    options.read(true);
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        options.share_mode(1).custom_flags(0x0020_0000);
    }
    let mut file = options.open(path).map_err(|_| BAD_INSTALLER)?;
    if file.metadata().map_err(|_| BAD_INSTALLER)?.len() != artifact.size {
        return Err(BAD_INSTALLER.into());
    }
    let mut digest = Sha256::new();
    let copied = std::io::copy(&mut file, &mut digest).map_err(|_| BAD_INSTALLER)?;
    if copied != artifact.size || format!("{:x}", digest.finalize()) != artifact.sha256 {
        return Err(BAD_INSTALLER.into());
    }
    Ok(file)
}

fn download_with<R: Read>(
    channel: &Channel,
    storage: &Path,
    value: &Value,
    cancel: &AtomicBool,
    fetch: impl FnOnce(&str) -> Result<R, String>,
) -> Result<(), String> {
    let started = Instant::now();
    running(cancel, started)?;
    let release = channel.next_release(value)?;
    let artifact = &release.platforms.windows;
    let dir = directory(storage, true)?;
    let path = dir.join(package_name(&release.version));
    if fs::symlink_metadata(&path).is_ok() {
        local(&path, false)?;
        if verify(&path, artifact).is_ok() {
            return running(cancel, started);
        }
    }
    let (temp, file) = staged_file(&dir)?;
    {
        let mut output = file;
        running(cancel, started)?;
        let mut reader = fetch(&artifact.url)?;
        let mut total = 0u64;
        let mut buffer = [0; 64 * 1024];
        loop {
            running(cancel, started)?;
            let count = reader
                .read(&mut buffer)
                .map_err(|_| "网络中断，请重试下载。")?;
            if count == 0 {
                break;
            }
            total += count as u64;
            if total > artifact.size {
                return Err(BAD_INSTALLER.into());
            }
            output
                .write_all(&buffer[..count])
                .map_err(|_| "保存安装包失败，请检查磁盘空间。")?;
        }
        if total != artifact.size {
            return Err(BAD_INSTALLER.into());
        }
        output.sync_all().map_err(|_| PATH_ERROR)?;
    }
    running(cancel, started)?;
    verify(&temp.0, artifact)?;
    directory(storage, false)?;
    running(cancel, started)?;
    commit(&temp.0, &path)?;
    Ok(())
}

#[cfg(windows)]
fn commit(source: &Path, destination: &Path) -> Result<(), String> {
    use std::os::windows::ffi::OsStrExt;
    use windows_sys::Win32::Storage::FileSystem::{
        MoveFileExW, MOVEFILE_REPLACE_EXISTING, MOVEFILE_WRITE_THROUGH,
    };
    let wide = |path: &Path| {
        path.as_os_str()
            .encode_wide()
            .chain([0])
            .collect::<Vec<_>>()
    };
    let source = wide(source);
    let destination = wide(destination);
    let result = unsafe {
        MoveFileExW(
            source.as_ptr(),
            destination.as_ptr(),
            MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH,
        )
    };
    if result == 0 {
        return Err("无法保存更新，安装包可能被占用。".into());
    }
    Ok(())
}

#[cfg(not(windows))]
fn commit(source: &Path, destination: &Path) -> Result<(), String> {
    fs::rename(source, destination).map_err(|_| "无法保存更新，安装包可能被占用。".into())
}

fn launch_with(
    channel: &Channel,
    storage: &Path,
    value: &Value,
    install: impl FnOnce(&Path) -> Result<(), String>,
) -> Result<(), String> {
    let release = channel.next_release(value)?;
    let path = directory(storage, false)?.join(package_name(&release.version));
    let _guard = verify(&path, &release.platforms.windows)?;
    install(&path)
}

#[cfg(windows)]
fn install(path: &Path) -> Result<(), String> {
    use std::os::windows::ffi::OsStringExt;
    #[link(name = "kernel32")]
    extern "system" {
        fn GetSystemDirectoryW(buffer: *mut u16, size: u32) -> u32;
    }
    let mut buffer = [0u16; 1024];
    let length = unsafe { GetSystemDirectoryW(buffer.as_mut_ptr(), buffer.len() as u32) } as usize;
    if length == 0 || length >= buffer.len() {
        return Err("无法定位 Windows 安装服务。".into());
    }
    let system = std::ffi::OsString::from_wide(&buffer[..length]);
    std::process::Command::new(PathBuf::from(system).join("msiexec.exe"))
        .arg("/i")
        .arg(path)
        .arg("/norestart")
        .spawn()
        .map(|_| ())
        .map_err(|_| "无法启动 Windows 安装程序，请稍后重试。".into())
}

#[cfg(not(windows))]
fn install(_: &Path) -> Result<(), String> {
    Err("仅支持 Windows x64 安装。".into())
}

pub fn configured() -> bool {
    resolve_channel(ReleaseChannel::Stable).is_ok() || resolve_channel(ReleaseChannel::Beta).is_ok()
}

pub fn configured_for(channel: &str) -> bool {
    ReleaseChannel::from_name(channel)
        .and_then(resolve_channel)
        .is_ok()
}

fn resolve_channel(channel: ReleaseChannel) -> Result<Channel, String> {
    Channel::configured(channel)
}

pub fn check(channel: &str) -> Result<Value, String> {
    resolve_channel(ReleaseChannel::from_name(channel)?)?.check(http::fetch)
}

pub fn download(
    storage: &Path,
    channel: &str,
    manifest: &Value,
    cancel: &AtomicBool,
) -> Result<(), String> {
    download_with(
        &resolve_channel(ReleaseChannel::from_name(channel)?)?,
        storage,
        manifest,
        cancel,
        http::fetch,
    )
}

pub fn launch(storage: &Path, channel: &str, manifest: &Value) -> Result<(), String> {
    launch_with(
        &resolve_channel(ReleaseChannel::from_name(channel)?)?,
        storage,
        manifest,
        install,
    )
}

#[cfg(test)]
#[path = "update/tests.rs"]
mod tests;
