use crate::{
    dialogs::{self, Picker, Prompt},
    files::{self, Change},
    library::{
        digest, documents, entry_id, find_game, installed, json_read, label, persist, read_small,
        valid_name, Answer, Library,
    },
    schemes, update,
};
use serde_json::{json, Value};
mod annotations;
use std::{
    collections::{HashMap, HashSet},
    fs,
    path::{Path, PathBuf},
    process::Command,
};

pub struct Desktop {
    pub storage: PathBuf,
    root: PathBuf,
    prefs: Value,
    library: Library,
    checking: bool,
    batches: usize,
}
fn preference_path(storage: &Path, root: &Path) -> PathBuf {
    storage.join(format!(
        "profile-{}.json",
        digest(root.to_string_lossy().to_lowercase().as_bytes())
    ))
}
fn confirm(args: &Value) -> Answer<()> {
    if args["confirmed"] != true {
        return Err("请先核对并确认操作。".into());
    }
    Ok(())
}
fn ids(args: &Value) -> Answer<&[Value]> {
    args["ids"]
        .as_array()
        .map(Vec::as_slice)
        .ok_or_else(|| "请选择文件。".into())
}
fn directory(picker: &Picker<'_>, prompt: Prompt) -> Answer<PathBuf> {
    let folder = picker(prompt).ok_or("已取消选择。")?;
    files::local(&folder, false)?;
    if !folder.is_dir() {
        return Err("请选择本机文件夹。".into());
    }
    Ok(folder)
}
fn play_game(path: &Path, install: &Path) -> Answer {
    use std::os::windows::ffi::OsStringExt;
    use windows_sys::Win32::UI::Shell::AssocQueryStringW;
    let extension: Vec<_> = ".SC2Replay\0".encode_utf16().collect();
    let verb: Vec<_> = "open\0".encode_utf16().collect();
    let mut command = vec![0u16; 32768];
    let mut size = command.len() as u32;
    let result = unsafe {
        AssocQueryStringW(
            0,
            2,
            extension.as_ptr(),
            verb.as_ptr(),
            command.as_mut_ptr(),
            &mut size,
        )
    };
    if result != 0 || !(2..=32768).contains(&size) {
        return Err("未找到录像打开方式，请定位文件并从游戏内打开。".into());
    }
    let binary = PathBuf::from(std::ffi::OsString::from_wide(&command[..size as usize - 1]));
    files::local(&binary, false)?;
    let name = binary
        .file_name()
        .unwrap_or_default()
        .to_string_lossy()
        .to_ascii_lowercase();
    if !installed(install)
        || !binary.starts_with(install)
        || !matches!(
            name.as_str(),
            "starcraft ii.exe"
                | "sc2.exe"
                | "sc2_x64.exe"
                | "sc2switcher.exe"
                | "sc2switcher_x64.exe"
        )
    {
        return Err("请在设置中核对安装位置和 Windows 录像关联，或定位文件后从游戏内打开。".into());
    }
    Command::new(binary)
        .arg(path)
        .spawn()
        .map_err(|_| "启动失败，请在游戏内查看录像。")?;
    Ok(Value::Null)
}
impl Desktop {
    pub fn new(storage: PathBuf, override_root: Option<PathBuf>, checking: bool) -> Answer<Self> {
        files::local(&storage, true)?;
        fs::create_dir_all(&storage).map_err(|_| "无法创建应用数据目录。")?;
        let settings = json_read(&storage.join("location.json"))?;
        let root = override_root
            .or_else(|| settings["root"].as_str().map(PathBuf::from))
            .unwrap_or_else(documents);
        let prefs = json_read(&preference_path(&storage, &root))?;
        let cache = json_read(&storage.join("index.json")).unwrap_or_else(|_| json!({}));
        Ok(Self {
            storage,
            root,
            prefs,
            library: Library {
                cache,
                ..Default::default()
            },
            checking,
            batches: 0,
        })
    }
    pub fn flush(&mut self) -> Answer<()> {
        if self.batches > 0 {
            persist(&self.storage.join("index.json"), &self.library.cache)?;
            self.batches = 0
        }
        Ok(())
    }
    fn refresh(&mut self) -> Answer {
        let cache = self.library.cache.take();
        self.library = Library::scan(self.root.clone(), cache, &self.prefs);
        let valid: HashSet<_> = self
            .library
            .entries
            .values()
            .filter(|entry| entry.replay)
            .map(|entry| entry.cache_id())
            .collect();
        if let Some(index) = self.library.cache.as_object_mut() {
            index.retain(|key, _| valid.contains(key));
        }
        let mut result = self.library.snapshot(&self.prefs);
        result["checking"] = json!(self.checking);
        Ok(result)
    }
    fn preference(&mut self, changes: &Value) -> Answer {
        let mut next = self.prefs.clone();
        for (name, value) in changes.as_object().ok_or("设置格式无效。")? {
            match name.as_str() {
                "marks" | "links" | "saveNames" | "aliases" | "scope" if value.is_object() => {}
                "theme" if matches!(value.as_str(), Some("light" | "dark" | "system")) => {}
                "updateMode" if value.as_u64().is_some_and(|number| number <= 2) => {}
                "updateChannel" if matches!(value.as_str(), Some("stable" | "beta")) => {}
                "lastCheck" if value.is_u64() => {}
                "motion" if value.is_boolean() => {}
                _ => return Err("无法识别这项设置。".into()),
            }
            next[name] = value.clone();
        }
        persist(&preference_path(&self.storage, &self.root), &next)?;
        self.prefs = next;
        Ok(self.prefs.clone())
    }
    fn operate(&mut self, args: &Value, picker: &Picker<'_>) -> Answer {
        confirm(args)?;
        let selection = ids(args)?;
        let operation = label(args, "operation");
        let target = label(args, "target");
        if selection.is_empty() || selection.len() > 2000 {
            return Err("每批请选择 1 至 2,000 份文件。".into());
        }
        if operation == "rename" && selection.len() != 1 {
            return Err("请单选一份录像。".into());
        }
        if matches!(operation.as_str(), "rename" | "move") && !valid_name(&target) {
            return Err("请填写单层有效名称。".into());
        }
        let title = match operation.as_str() {
            "rename" => "重命名录像",
            "move" => "整理录像到子目录",
            "archive" => "移除录像并保留备份",
            "export" => "导出录像副本",
            "backup" => "备份存档",
            _ => return Err("未知文件操作。".into()),
        };
        let destination = if operation == "export" {
            Some(directory(picker, Prompt::ExportReplays)?)
        } else {
            None
        };
        let mut changes = vec![];
        let mut used = 0u64;
        let mut moved = HashMap::new();
        for token in selection {
            let entry = self
                .library
                .get(token.as_str().ok_or("请选择有效文件。")?)?;
            if (operation == "backup") == entry.replay {
                return Err("操作与文件类型不符。".into());
            }
            entry.verify()?;
            let expected = files::hash(&entry.path)?;
            if operation != "archive" && operation != "backup" {
                let filename = entry.path.file_name().ok_or("文件名无效。")?;
                let parent = entry.path.parent().ok_or("目录无效。")?;
                let path = if let Some(folder) = &destination {
                    folder.join(filename)
                } else if operation == "rename" {
                    parent.join(format!(
                        "{}.SC2Replay",
                        target.trim_end_matches(".SC2Replay")
                    ))
                } else {
                    parent.join(&target).join(filename)
                };
                used = used.saturating_add(entry.size);
                if used > 512 * 1024 * 1024 {
                    return Err("每次最多整理 512 MiB 的录像，请分批选择。".into());
                }
                let data = read_small(&entry.path, entry.size)?;
                if digest(&data) != expected {
                    return Err("录像已变化，请重新扫描。".into());
                }
                if destination.is_none() {
                    moved.insert(entry.id.clone(), entry_id(&path));
                }
                changes.push(Change {
                    path,
                    data: Some(data),
                    expected: None,
                    restore: None,
                    backup_only: false,
                    external: destination.is_some(),
                });
            }
            if destination.is_none() {
                changes.push(Change {
                    path: entry.path.clone(),
                    data: None,
                    expected: Some(expected),
                    restore: None,
                    backup_only: operation == "backup",
                    external: false,
                });
            }
        }
        self.commit_files(title, changes, moved, None)
    }
    pub fn dispatch(&mut self, action: &str, args: &Value) -> Answer {
        self.dispatch_with_picker(action, args, &dialogs::system)
    }
    pub fn dispatch_with_picker(
        &mut self,
        action: &str,
        args: &Value,
        picker: &Picker<'_>,
    ) -> Answer {
        if self.checking
            && !matches!(
                action,
                "bootstrap" | "snapshot" | "batch" | "keysView" | "history" | "finish" | "uiReady"
            )
        {
            return Err("只读检查模式。".into());
        }
        let id = label(args, "id");
        match action {
            "uiReady" if self.checking => Ok(Value::Null),
            "bootstrap" | "snapshot" => self.refresh(),
            "batch" => {
                let result = self.library.batch(ids(args)?)?;
                self.batches += 1;
                if self.batches >= 25 || args["last"] == true {
                    self.flush()?
                }
                Ok(result)
            }
            "preferences" => self.preference(&args["changes"]),
            "keysView" => schemes::view(&self.library, args),
            "keysSave" | "keysAction" => {
                confirm(args)?;
                schemes::write(&self.library, &self.storage, action, args, picker)
            }
            "duplicates" => {
                let mut buckets: HashMap<u64, Vec<_>> = HashMap::new();
                let mut matches = HashSet::new();
                for token in ids(args)? {
                    let entry = self.library.get(token.as_str().ok_or("录像不存在。")?)?;
                    if entry.replay {
                        buckets.entry(entry.size).or_default().push(entry)
                    }
                }
                for group in buckets.values().filter(|group| group.len() > 1) {
                    let mut hashes = HashMap::new();
                    for entry in group {
                        entry.verify()?;
                        if let Some(previous) = hashes.insert(files::hash(&entry.path)?, &entry.id)
                        {
                            matches.insert(previous);
                            matches.insert(&entry.id);
                        }
                    }
                }
                Ok(json!(matches))
            }
            "fileAction" => self.operate(args, picker),
            "history" => files::history(&self.root, &self.storage),
            "restore" => {
                confirm(args)?;
                let changes =
                    files::restore_plan(&self.root, &self.storage, &id, &args["selection"])?;
                self.commit_files("恢复所选版本", changes, HashMap::new(), Some(&id))
            }
            "reveal" => {
                let entry = self.library.get(&id)?;
                entry.verify()?;
                let path =
                    PathBuf::from(std::env::var_os("SystemRoot").ok_or("无法定位系统目录。")?)
                        .join("explorer.exe");
                Command::new(path)
                    .arg("/select,")
                    .arg(&entry.path)
                    .spawn()
                    .map_err(|_| "无法打开资源管理器。")?;
                Ok(Value::Null)
            }
            "play" => {
                confirm(args)?;
                let entry = self.library.get(&id)?;
                if !entry.replay {
                    return Err("请选择录像。".into());
                }
                entry.verify()?;
                let install = self.prefs["install"]
                    .as_str()
                    .map(PathBuf::from)
                    .or_else(|| find_game(&self.root))
                    .ok_or("请先选择游戏安装目录。")?;
                play_game(&entry.path, &install)
            }
            "chooseRoot" | "resetRoot" => {
                let root = if action == "resetRoot" {
                    documents()
                } else {
                    let folder = directory(picker, Prompt::Documents)?;
                    files::local(&folder.join("Accounts"), false)?;
                    if !folder.join("Accounts").is_dir() {
                        return Err("请选择包含 Accounts 文件夹的目录。".into());
                    }
                    folder
                };
                let next = json_read(&preference_path(&self.storage, &root))?;
                let location = if action == "resetRoot" {
                    json!({})
                } else {
                    json!({"root":root})
                };
                persist(&self.storage.join("location.json"), &location)?;
                self.root = root;
                self.prefs = next;
                self.library.cache = json!({});
                self.refresh()
            }
            "chooseInstall" | "resetInstall" => {
                let mut prefs = self.prefs.clone();
                prefs["install"] = if action == "chooseInstall" {
                    let folder = directory(picker, Prompt::Installation)?;
                    if !installed(&folder) {
                        return Err("没有找到游戏程序、Versions 或 SC2Data。".into());
                    }
                    json!(folder)
                } else {
                    Value::Null
                };
                persist(&preference_path(&self.storage, &self.root), &prefs)?;
                self.prefs = prefs;
                self.refresh()
            }
            "resetCache" => {
                confirm(args)?;
                self.library.cache = json!({});
                self.batches = 1;
                self.flush()?;
                self.refresh()
            }
            "finish" => {
                if self.checking && args["manifest"].is_object() {
                    return Err("只读检查模式。".into());
                }
                self.flush()?;
                if args["manifest"].is_object() {
                    confirm(args)?;
                    let channel = args["channel"]
                        .as_str()
                        .ok_or("更新通道无效，请重新选择。")?;
                    update::launch(&self.storage, channel, &args["manifest"])?
                }
                Ok(Value::Null)
            }
            _ => Err("该操作不可用，请重新打开应用。".into()),
        }
    }
}
