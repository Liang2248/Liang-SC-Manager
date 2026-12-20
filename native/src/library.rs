use crate::{files, keys, replay};
use chrono::{DateTime, Local};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    collections::HashMap,
    fs,
    io::{Read, Write},
    path::{Path, PathBuf},
    time::UNIX_EPOCH,
};
pub type Answer<T = Value> = Result<T, String>;

pub fn label(data: &Value, key: &str) -> String {
    data[key].as_str().unwrap_or_default().to_string()
}
pub fn digest(bytes: &[u8]) -> String {
    format!("{:x}", Sha256::digest(bytes))
}
pub(crate) fn entry_id(path: &Path) -> String {
    digest(
        path.to_string_lossy()
            .replace('/', "\\")
            .to_lowercase()
            .as_bytes(),
    )
}
pub fn read_small(path: &Path, limit: u64) -> Answer<Vec<u8>> {
    files::local(path, false)?;
    let file = fs::File::open(path).map_err(|_| "无法打开文件，请检查权限并重新扫描。")?;
    let mut bytes = Vec::new();
    file.take(limit + 1)
        .read_to_end(&mut bytes)
        .map_err(|_| "读取文件失败。")?;
    if bytes.len() as u64 > limit {
        return Err("文件过大，请分批处理。".into());
    }
    Ok(bytes)
}
pub fn json_read(path: &Path) -> Answer {
    files::local(path, true)?;
    if !path.try_exists().map_err(|_| "无法查看资料文件。")? {
        return Ok(json!({}));
    }
    serde_json::from_slice::<Value>(&read_small(path, 128 * 1024 * 1024)?)
        .ok()
        .filter(Value::is_object)
        .ok_or_else(|| "本地资料文件损坏，请先备份再检查。".into())
}
pub fn persist(path: &Path, data: &Value) -> Answer<()> {
    files::local(path, true)?;
    let tmp = path.with_extension(format!("{}.tmp", std::process::id()));
    files::local(&tmp, true)?;
    let mut stream = fs::OpenOptions::new()
        .create_new(true)
        .write(true)
        .open(&tmp)
        .map_err(|_| "无法创建本地临时文件。")?;
    let result = (|| -> std::io::Result<()> {
        let bytes = serde_json::to_vec(data)?;
        stream.write_all(&bytes)?;
        stream.sync_all()?;
        drop(stream);
        fs::rename(&tmp, path)
    })();
    if result.is_err() {
        let _ = fs::remove_file(tmp);
    }
    result.map_err(|_| "保存本地数据失败，请检查可用空间。".into())
}
#[cfg(windows)]
pub fn documents() -> PathBuf {
    use std::{ffi::OsString, os::windows::ffi::OsStringExt};
    use windows_sys::Win32::{
        System::Com::CoTaskMemFree,
        UI::Shell::{FOLDERID_Documents, SHGetKnownFolderPath},
    };
    let mut raw = std::ptr::null_mut();
    unsafe {
        if SHGetKnownFolderPath(&FOLDERID_Documents, 0x4000, std::ptr::null_mut(), &mut raw) >= 0
            && !raw.is_null()
        {
            let length = (0..32768)
                .find(|offset| *raw.add(*offset) == 0)
                .unwrap_or(0);
            let root = PathBuf::from(OsString::from_wide(std::slice::from_raw_parts(raw, length)));
            CoTaskMemFree(raw.cast());
            if root.is_absolute() {
                return root.join("StarCraft II");
            }
        }
    }
    PathBuf::from(std::env::var_os("USERPROFILE").unwrap_or_default())
        .join("Documents")
        .join("StarCraft II")
}
pub fn installed(root: &Path) -> bool {
    ["StarCraft II.exe", "Versions", "SC2Data"]
        .iter()
        .all(|name| {
            let path = root.join(name);
            files::local(&path, false).is_ok()
                && if name.ends_with(".exe") {
                    path.is_file()
                } else {
                    path.is_dir()
                }
        })
}
pub fn find_game(root: &Path) -> Option<PathBuf> {
    let bytes = read_small(&root.join("ExecuteInfo.txt"), 65536).ok()?;
    let (text, _, _) = encoding_rs::UTF_8.decode(&bytes);
    let executable = PathBuf::from(
        text.lines()
            .find_map(|line| {
                line.split_once('=')
                    .filter(|(name, _)| name.trim().eq_ignore_ascii_case("executable"))
            })
            .map(|(_, value)| value.trim_end_matches('\0').trim().trim_matches('"'))?,
    );
    files::local(&executable, false).ok()?;
    executable
        .ancestors()
        .skip(1)
        .take(5)
        .find(|parent| installed(parent))
        .map(Path::to_owned)
}
pub fn valid_name(name: &str) -> bool {
    !name.is_empty()
        && name.len() < 220
        && !name.ends_with('.')
        && name.trim() == name
        && !name.contains(['/', '\\', ':', '*', '?', '"', '<', '>', '|', '\0'])
        && !name.chars().any(char::is_control)
        && Path::new(name).file_name().and_then(|part| part.to_str()) == Some(name)
}
fn profile_region(name: &str) -> Option<String> {
    let parts: Vec<_> = name.split('-').collect();
    if parts.len() != 4
        || !parts[1].eq_ignore_ascii_case("S2")
        || [parts[0], parts[2], parts[3]]
            .iter()
            .any(|part| part.is_empty() || !part.bytes().all(|byte| byte.is_ascii_digit()))
    {
        return None;
    }
    Some(match parts[0] {
        "1" => "美服".into(),
        "2" => "欧服".into(),
        "3" => "亚服".into(),
        "5" => "国服".into(),
        code => format!("地区 {code}"),
    })
}
fn tail(name: &str) -> String {
    name.chars()
        .rev()
        .take(4)
        .collect::<String>()
        .chars()
        .rev()
        .collect()
}
fn name(path: &Path) -> String {
    path.file_name()
        .unwrap_or_default()
        .to_string_lossy()
        .into_owned()
}
fn stamp(path: &Path) -> Answer<(u64, u128, String)> {
    let meta = fs::symlink_metadata(path).map_err(|_| "资料已不可用，请重新扫描。")?;
    let time = meta.modified().map_err(|_| "无法确定文件日期。")?;
    Ok((
        meta.len(),
        time.duration_since(UNIX_EPOCH)
            .unwrap_or_default()
            .as_nanos(),
        DateTime::<Local>::from(time)
            .format("%Y-%m-%d %H:%M")
            .to_string(),
    ))
}
#[derive(Clone)]
pub struct Entry {
    pub path: PathBuf,
    pub id: String,
    pub account: String,
    pub profile: String,
    pub kind: String,
    pub size: u64,
    pub stamp: u128,
    pub date: String,
    pub replay: bool,
}
impl Entry {
    pub fn verify(&self) -> Answer<()> {
        files::local(&self.path, false)?;
        let (size, time, _) = stamp(&self.path)?;
        if self.size != size || self.stamp != time {
            return Err("资料已变化，请刷新后再操作。".into());
        }
        Ok(())
    }
    pub fn cache_id(&self) -> String {
        format!("{}:{}:{}", self.id, self.stamp, self.size)
    }
    fn info(&self) -> Value {
        json!({"id":self.id,"name":name(&self.path),"profile":self.profile,"account":self.account,"kind":self.kind,"size":self.size,"date":self.date,"path":self.path,"folder":self.path.parent().map(name)})
    }
}
#[derive(Default)]
pub struct Library {
    pub root: PathBuf,
    pub entries: HashMap<String, Entry>,
    pub accounts: Vec<Value>,
    pub skipped: usize,
    pub profiles: Vec<Value>,
    pub cache: Value,
}
impl Library {
    fn children(&mut self, folder: &Path) -> Vec<PathBuf> {
        if files::local(folder, true).is_err() {
            self.skipped += 1;
            return vec![];
        }
        let listing = match fs::read_dir(folder) {
            Ok(listing) => listing,
            Err(error) => {
                if error.kind() != std::io::ErrorKind::NotFound {
                    self.skipped += 1
                }
                return vec![];
            }
        };
        let mut result = vec![];
        for item in listing {
            let Ok(item) = item else {
                self.skipped += 1;
                continue;
            };
            use std::os::windows::fs::MetadataExt;
            if item.file_name().to_str().is_some()
                && item
                    .path()
                    .symlink_metadata()
                    .is_ok_and(|meta| files::attributes(meta.file_attributes()).is_ok())
            {
                result.push(item.path())
            } else {
                self.skipped += 1
            }
        }
        result.sort();
        result
    }
    fn collect(&mut self, start: PathBuf, account: &str, profile: &str, ext: &str) {
        let mut pending = vec![start.clone()];
        while let Some(folder) = pending.pop() {
            if folder.components().count() > 64 {
                self.skipped += 1;
                continue;
            }
            for path in self.children(&folder) {
                if path.is_dir() {
                    pending.push(path);
                    continue;
                }
                if !path
                    .extension()
                    .is_some_and(|suffix| suffix.eq_ignore_ascii_case(ext))
                {
                    continue;
                }
                let Ok((size, time, date)) = stamp(&path) else {
                    self.skipped += 1;
                    continue;
                };
                let relative = folder
                    .strip_prefix(&start)
                    .unwrap_or(&folder)
                    .to_string_lossy()
                    .to_lowercase();
                let is_replay = ext == "sc2replay";
                let kind = if is_replay {
                    if relative.contains("campaign") {
                        "战役"
                    } else if relative.contains("multiplayer") {
                        "多人对局"
                    } else {
                        "其他录像"
                    }
                } else if ext == "sc2save" {
                    "游戏存档"
                } else if account.is_empty() {
                    "本机共享"
                } else if relative.contains("backup") {
                    "游戏备份"
                } else if relative.is_empty() {
                    "角色进度"
                } else {
                    "地图进度"
                };
                let id = entry_id(&path);
                self.entries.insert(
                    id.clone(),
                    Entry {
                        path,
                        id,
                        account: account.into(),
                        profile: profile.into(),
                        kind: kind.into(),
                        date,
                        size,
                        stamp: time,
                        replay: is_replay,
                    },
                );
            }
        }
    }
    pub fn scan(root: PathBuf, cache: Value, prefs: &Value) -> Self {
        let mut library = Self {
            root: root.clone(),
            cache,
            ..Default::default()
        };
        for folder in library.children(&root.join("Accounts")) {
            if !folder.is_dir() {
                continue;
            }
            let account = name(&folder);
            let mut profiles = vec![];
            for profile in library.children(&folder) {
                let identifier = name(&profile);
                let Some(region) = profile_region(&identifier) else {
                    continue;
                };
                if !profile.is_dir() {
                    continue;
                }
                for (sub, ext) in [
                    ("Replays", "sc2replay"),
                    ("Banks", "sc2bank"),
                    ("Saves", "sc2save"),
                ] {
                    library.collect(profile.join(sub), &account, &identifier, ext)
                }
                let mut records: Vec<_> = library
                    .entries
                    .values()
                    .filter(|entry| {
                        entry.account == account && entry.profile == identifier && entry.replay
                    })
                    .collect();
                records.sort_by_key(|entry| std::cmp::Reverse(entry.stamp));
                let mut player = String::new();
                for entry in records.iter().take(6) {
                    let cache_key = entry.cache_id();
                    let summary = if let Some(summary) = library.cache.get(&cache_key) {
                        summary.clone()
                    } else {
                        replay::summary(&entry.path).unwrap_or_default()
                    };
                    if !summary.is_null() {
                        library.cache[&cache_key] = summary.clone()
                    }
                    if let Some(found) = summary["players"]
                        .as_array()
                        .and_then(|rows| rows.iter().find(|row| row["profile"] == identifier))
                    {
                        player = label(found, "name");
                        if !player.is_empty() {
                            break;
                        }
                    }
                }
                let alias_key = format!("{account}/{identifier}");
                let display = prefs["aliases"][&alias_key]
                    .as_str()
                    .filter(|alias| !alias.is_empty())
                    .map(str::to_owned)
                    .unwrap_or_else(|| {
                        if !player.is_empty() {
                            player.clone()
                        } else {
                            format!("{region}角色 ···{}", tail(&identifier))
                        }
                    });
                profiles.push(json!({"id":identifier,"account":account,"region":region,"label":display,"player":player,"count":records.len(),"last":records.first().map(|entry|entry.date.as_str()).unwrap_or_default(),"tail":tail(&identifier)}));
            }
            profiles.sort_by(|left, right| right["last"].as_str().cmp(&left["last"].as_str()));
            let schemes: Vec<_> = library
                .children(&folder.join("Hotkeys"))
                .iter()
                .filter(|path| {
                    path.is_file()
                        && path
                            .extension()
                            .is_some_and(|ext| ext.eq_ignore_ascii_case("SC2Hotkeys"))
                })
                .map(|path| json!({"name":path.file_stem().unwrap_or_default().to_string_lossy()}))
                .collect();
            let current = read_small(&folder.join("Variables.txt"), 4 * 1024 * 1024)
                .ok()
                .and_then(|bytes| keys::current(&bytes))
                .unwrap_or_default();
            let display = prefs["aliases"][&account]
                .as_str()
                .filter(|alias| !alias.is_empty())
                .map(str::to_owned)
                .or_else(|| profiles.first().map(|profile| label(profile, "label")))
                .unwrap_or_else(|| format!("本地账号 ···{}", tail(&account)));
            library.accounts.push(json!({"id":account,"label":display,"tail":tail(&account),"schemes":schemes,"current":current,"last":profiles.first().map(|profile|label(profile,"last")).unwrap_or_default()}));
            library.profiles.extend(profiles);
        }
        library
            .accounts
            .sort_by(|left, right| right["last"].as_str().cmp(&left["last"].as_str()));
        library.collect(root.join("Banks"), "", "", "sc2bank");
        library
    }
    pub fn get(&self, id: &str) -> Answer<&Entry> {
        self.entries
            .get(id)
            .ok_or_else(|| "未找到这份资料，请重新扫描。".into())
    }
    pub fn snapshot(&self, prefs: &Value) -> Value {
        let mut all: Vec<_> = self.entries.values().collect();
        all.sort_by_key(|entry| std::cmp::Reverse(entry.stamp));
        let mut replays = vec![];
        let mut saves = vec![];
        for entry in all {
            let mut row = entry.info();
            if entry.replay {
                row["summary"] = self.cache[entry.cache_id()].clone();
                replays.push(row)
            } else {
                saves.push(row)
            }
        }
        let install = prefs["install"]
            .as_str()
            .map(PathBuf::from)
            .or_else(|| find_game(&self.root));
        let available = install.as_deref().is_some_and(installed);
        let presets = keys::presets_for(install.as_deref().filter(|_| available));
        json!({"accounts":self.accounts,"profiles":self.profiles,"root":self.root,"presets":presets,"replays":replays,"saves":saves,"install":install,"installed":available,"skipped":self.skipped,"prefs":prefs,"version":env!("CARGO_PKG_VERSION"),"updates":crate::update::configured()})
    }
    pub fn batch(&mut self, ids: &[Value]) -> Answer {
        if ids.len() > 32 {
            return Err("本次解析数量过多。".into());
        }
        let mut results = json!({});
        for token in ids {
            let id = token.as_str().ok_or("缺少录像标识。")?;
            let entry = self.get(id)?;
            if !entry.replay {
                return Err("请先选择录像。".into());
            }
            let cache_id = entry.cache_id();
            let summary = entry
                .verify()
                .and_then(|_| replay::read(&entry.path))
                .unwrap_or_else(|message| json!({"error":message,"events_checked":true}));
            results[id] = summary.clone();
            self.cache[cache_id] = summary;
        }
        Ok(results)
    }
}
