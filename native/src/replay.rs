use serde_json::{json, Value};
use std::fs::{self, Metadata, OpenOptions};
use std::io::Read;
use std::path::Path;

#[path = "replay/archive.rs"]
mod archive;
#[path = "replay/banks.rs"]
mod banks;
#[path = "replay/tagged.rs"]
mod tagged;
use tagged::Field;

const MIB: usize = 1024 * 1024;
const MAX_FILE: usize = 128 * MIB;
type Parsed<T> = Result<T, &'static str>;

fn check_entry(info: &Metadata) -> Parsed<()> {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        if info.file_attributes() & (0x400 | 0x1000 | 0x40000 | 0x400000) != 0 {
            return Err("已跳过链接或未下载的云端录像");
        }
    }
    if info.is_symlink() {
        return Err("已跳过链接录像");
    }
    Ok(())
}

#[cfg(windows)]
fn local_drive(path: &Path) -> bool {
    use std::path::{Component, Prefix};
    #[link(name = "kernel32")]
    extern "system" {
        fn GetDriveTypeW(root: *const u16) -> u32;
    }
    let Some(Component::Prefix(prefix)) = path.components().next() else {
        return false;
    };
    let (Prefix::Disk(drive) | Prefix::VerbatimDisk(drive)) = prefix.kind() else {
        return false;
    };
    let root = [drive as u16, 58, 92, 0];
    matches!(unsafe { GetDriveTypeW(root.as_ptr()) }, 2 | 3 | 6)
}

fn read_local(path: &Path, events: bool) -> Parsed<Value> {
    if !path.is_absolute()
        || path
            .components()
            .any(|piece| piece == std::path::Component::ParentDir)
        || !path
            .extension()
            .is_some_and(|ext| ext.eq_ignore_ascii_case("SC2Replay"))
    {
        return Err("请选择本机的 SC2Replay 文件");
    }
    #[cfg(windows)]
    if !local_drive(path) {
        return Err("请使用本机磁盘上的录像");
    }
    let chain: Vec<_> = path.ancestors().collect();
    for portion in chain.into_iter().rev() {
        check_entry(&fs::symlink_metadata(portion).map_err(|_| "录像已移动或无法访问")?)?;
    }
    let mut options = OpenOptions::new();
    options.read(true);
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        options.share_mode(1).custom_flags(0x0020_0000);
    }
    let file = options.open(path).map_err(|_| "录像正在写入或无法打开")?;
    let info = file.metadata().map_err(|_| "无法读取录像大小")?;
    check_entry(&info)?;
    if !info.is_file() || info.len() > MAX_FILE as u64 {
        return Err("录像不是普通文件或超过 128 MiB");
    }
    let mut bytes = vec![0; info.len() as usize];
    (&file)
        .read_exact(&mut bytes)
        .map_err(|_| "录像内容不完整")?;
    let summary = parse(&bytes, events)?;
    let after = fs::symlink_metadata(path).map_err(|_| "录像已移动")?;
    check_entry(&after)?;
    if info.len() != after.len() || info.modified().ok() != after.modified().ok() {
        return Err("录像已更改，请重新扫描");
    }
    Ok(summary)
}

pub fn read(path: &Path) -> Result<Value, String> {
    read_local(path, true).map_err(str::to_owned)
}

pub fn summary(path: &Path) -> Result<Value, String> {
    read_local(path, false).map_err(str::to_owned)
}

fn parse(bytes: &[u8], events: bool) -> Parsed<Value> {
    let (header, package) = archive::open(bytes)?;
    let version = header.get(1);
    let build = version
        .get(4)
        .number()
        .filter(|num| (1..=u32::MAX as i64).contains(num))
        .ok_or("录像版本缺失")?;
    let protocol = version.get(5).number().unwrap_or(build);
    let label = match (
        version.get(1).number(),
        version.get(2).number(),
        version.get(3).number(),
    ) {
        (Some(major @ 1..=99), Some(minor @ 0..=999), Some(patch @ 0..=999)) => {
            format!("{major}.{minor}.{patch}.{build}")
        }
        _ => format!("构建 {build}"),
    };
    let primary = package.member("replay.details", 4 * MIB).ok().flatten();
    let fallback;
    let details = if let Some(record) = primary.as_deref().and_then(|raw| tagged::decode(raw).ok())
    {
        record
    } else {
        fallback = package
            .member("replay.details.backup", 4 * MIB)?
            .ok_or("缺失或损坏的录像详情")?;
        tagged::decode(&fallback)?
    };
    let roster = details.get(0).array();
    if roster.len() > 128 {
        return Err("录像玩家列表超过上限");
    }
    let players: Vec<Value> = roster
        .iter()
        .filter(|row| row.get(7).number().unwrap_or(0) == 0)
        .map(player)
        .collect();
    let date = details.get(5).number().and_then(local_date);
    let raw_seconds = package
        .member("replay.gamemetadata.json", MIB)
        .ok()
        .flatten()
        .and_then(|member| {
            #[derive(serde::Deserialize)]
            struct Timing {
                #[serde(rename = "Duration")]
                seconds: f64,
            }
            serde_json::from_slice::<Timing>(&member)
                .ok()
                .map(|data| data.seconds)
        });
    let duration = duration(
        raw_seconds,
        header.get(3).number(),
        details.get(12).number(),
        build,
    );
    let (names, status) = if events {
        match package.member("replay.game.events", 32 * MIB) {
            Ok(Some(data)) => {
                banks::names(&data, protocol).unwrap_or_else(|message| (Vec::new(), message))
            }
            Ok(None) => (Vec::new(), "本局没有游戏事件"),
            Err(message) => (Vec::new(), message),
        }
    } else {
        (Vec::new(), "")
    };
    Ok(json!({
        "map": details.get(1).text(), "date": date, "duration": duration,
        "build": label, "players": players, "banks": names, "bank_status": status,
        "events_checked": events,
    }))
}

fn duration(
    seconds: Option<f64>,
    loops: Option<i64>,
    speed: Option<i64>,
    build: i64,
) -> Option<u64> {
    if let Some(value) = seconds.filter(|value| (1.0..=604800.0).contains(value)) {
        return Some(value as u64);
    }
    let rates = if build >= 34784 {
        [4.48, 8.96, 13.44, 17.92, 22.4]
    } else {
        [9.6, 12.8, 16.0, 19.2, 22.4]
    };
    let computed = (loops? as f64 / rates.get(speed? as usize)?).round() as u64;
    (1..=604800).contains(&computed).then_some(computed)
}

fn race(label: &str) -> &str {
    match label {
        "人类" | "人類" | "Terran" | "Terraner" | "Terranie" | "Terrano" | "Терран" | "테란" => {
            "人族"
        }
        "异虫" | "蟲族" | "Zerg" | "Zergi" | "Зерг" | "저그" => "虫族",
        "神族" | "Protoss" | "Protosi" | "Протосс" | "프로토스" => "星灵",
        "" => "未知",
        other => other,
    }
}

fn profile(toon: &Field<'_>) -> Option<String> {
    let region = toon.get(0).number()?;
    let realm = toon.get(2).number()?;
    let account = toon.get(4).number()?;
    if !(1..=255).contains(&region) || !(1..=u32::MAX as i64).contains(&realm) || account <= 0 {
        return None;
    }
    if !matches!(toon.get(1), Field::Bytes(b"\x00\x00S2" | b"S2\x00\x00")) {
        return None;
    }
    Some(format!("{region}-S2-{realm}-{account}"))
}

fn player(record: &Field<'_>) -> Value {
    let full = record.get(0).text().unwrap_or_default();
    let (clan, name) = full.rsplit_once("<sp/>").unwrap_or(("", &full));
    let clan = clan
        .strip_prefix("&lt;")
        .and_then(|text| text.strip_suffix("&gt;"))
        .unwrap_or(clan);
    let name = if name.trim().is_empty() {
        "未知玩家"
    } else {
        name.trim()
    };
    let team = match record.get(5).number() {
        Some(number @ 0..=127) => (number + 1).to_string(),
        _ => "未知".to_owned(),
    };
    let result = match record.get(8).number() {
        Some(1) => "胜利",
        Some(2) => "失败",
        _ => "未知",
    };
    json!({"name": name, "clan": clan.trim(), "team": team,
           "race": race(&record.get(2).text().unwrap_or_default()), "result": result,
           "profile": profile(record.get(1))})
}

#[cfg(windows)]
fn local_date(stamp: i64) -> Option<String> {
    if !(126_227_520_000_000_000..=157_469_184_000_000_000).contains(&stamp) {
        return None;
    }
    #[link(name = "kernel32")]
    extern "system" {
        fn FileTimeToSystemTime(file: *const i64, system: *mut u16) -> i32;
        fn SystemTimeToTzSpecificLocalTime(
            zone: *const std::ffi::c_void,
            utc: *const u16,
            local: *mut u16,
        ) -> i32;
    }
    let mut utc = [0u16; 8];
    let mut local = [0u16; 8];
    unsafe {
        if FileTimeToSystemTime(&stamp, utc.as_mut_ptr()) == 0
            || SystemTimeToTzSpecificLocalTime(std::ptr::null(), utc.as_ptr(), local.as_mut_ptr())
                == 0
        {
            return None;
        }
    }
    Some(format!(
        "{:04}-{:02}-{:02} {:02}:{:02}:{:02}",
        local[0], local[1], local[3], local[4], local[5], local[6]
    ))
}

#[cfg(not(windows))]
fn local_date(_: i64) -> Option<String> {
    None
}

#[cfg(test)]
#[path = "replay/tests.rs"]
mod tests;
