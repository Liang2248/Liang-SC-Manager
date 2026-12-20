use serde_json::{json, Value};
use std::collections::{BTreeMap, HashMap, HashSet};

#[path = "keys/catalog.rs"]
mod catalog;
#[path = "keys/game.rs"]
mod game;
#[path = "keys/units.rs"]
mod units;

#[cfg(test)]
#[path = "keys/tests.rs"]
mod tests;

const MAX_BYTES: usize = 2 * 1024 * 1024;
const MAX_FIELDS: usize = 10_000;
const DEFAULT_KEY: &str = "hotkeyprofile";

#[derive(Clone, Copy)]
enum Encoding {
    Utf8,
    Utf8Bom,
    Utf16(bool),
}

struct Document {
    text: String,
    encoding: Encoding,
}

impl Document {
    fn read(bytes: &[u8]) -> Result<Self, String> {
        if bytes.len() > MAX_BYTES {
            return Err("文件超过 2 MiB，无法编辑。".into());
        }
        let (encoding, data) = match bytes {
            [0xef, 0xbb, 0xbf, rest @ ..] => (Encoding::Utf8Bom, rest),
            [0xff, 0xfe, rest @ ..] => (Encoding::Utf16(true), rest),
            [0xfe, 0xff, rest @ ..] => (Encoding::Utf16(false), rest),
            _ => (Encoding::Utf8, bytes),
        };
        let invalid = "文件编码无法识别，请先在游戏中另存为新方案。";
        let text = if let Encoding::Utf16(little) = encoding {
            if data.len() % 2 != 0 {
                return Err(invalid.into());
            }
            let words = data.chunks_exact(2).map(|pair| {
                let bytes = [pair[0], pair[1]];
                if little {
                    u16::from_le_bytes(bytes)
                } else {
                    u16::from_be_bytes(bytes)
                }
            });
            String::from_utf16(&words.collect::<Vec<_>>()).map_err(|_| invalid)?
        } else {
            std::str::from_utf8(data).map_err(|_| invalid)?.to_owned()
        };
        if text.contains('\0')
            || text.split_inclusive('\n').any(|line| {
                line.trim_end_matches('\n')
                    .strip_suffix('\r')
                    .unwrap_or(line)
                    .contains('\r')
            })
        {
            return Err("文件包含二进制数据或异常换行。".into());
        }
        Ok(Self { text, encoding })
    }

    fn encode(&self, text: &str) -> Result<Vec<u8>, String> {
        let mut out = Vec::with_capacity(text.len());
        if let Encoding::Utf16(little) = self.encoding {
            for unit in std::iter::once(0xfeff).chain(text.encode_utf16()) {
                out.extend(if little {
                    unit.to_le_bytes()
                } else {
                    unit.to_be_bytes()
                });
            }
        } else {
            if matches!(self.encoding, Encoding::Utf8Bom) {
                out.extend_from_slice(b"\xef\xbb\xbf");
            }
            out.extend_from_slice(text.as_bytes());
        }
        if out.len() > MAX_BYTES {
            return Err("保存后文件会超过 2 MiB。".into());
        }
        Ok(out)
    }
}

fn comment_start(text: &str) -> usize {
    text.char_indices()
        .find(|(position, symbol)| {
            *symbol == ';'
                || ((*symbol == '#' || text[*position..].starts_with("//"))
                    && (*position == 0 || text[..*position].ends_with(char::is_whitespace)))
        })
        .map_or(text.len(), |(pos, _)| pos)
}

struct Field<'source> {
    key: &'source str,
    value: &'source str,
    prefix: &'source str,
    suffix: &'source str,
}

fn field(line: &str) -> Option<Field<'_>> {
    let (key, rest) = line.split_once('=')?;
    let content = &rest[..comment_start(rest)];
    let value = content.trim();
    let left = if value.is_empty() {
        0
    } else {
        content.len() - content.trim_start().len()
    };
    let prefix = &line[..key.len() + 1 + left];
    let suffix = &rest[left + value.len()..];
    Some(Field {
        key: key.trim(),
        value,
        prefix,
        suffix,
    })
}

fn valid_profile(name: &str) -> bool {
    !name.is_empty()
        && name.trim() == name
        && !name.ends_with('.')
        && !name
            .chars()
            .any(|symbol| symbol.is_control() || "\\/:*?\"<>|';#=".contains(symbol))
        && !name.to_ascii_lowercase().ends_with(".sc2hotkeys")
}

fn default_name(text: &str) -> Option<(usize, &str)> {
    let mut account = None;
    let mut position = 0;
    for line in text.split_inclusive('\n') {
        if let Some(record) = field(line) {
            if record.key.eq_ignore_ascii_case(DEFAULT_KEY) {
                if account.is_some() {
                    return None;
                }
                let mut name = record.value;
                let mut start = position + record.prefix.len();
                for quote in ['\'', '"'] {
                    if let Some(rest) = name.strip_prefix(quote) {
                        name = rest.strip_suffix(quote)?;
                        start += 1;
                        break;
                    }
                }
                if name.to_ascii_lowercase().ends_with(".sc2hotkeys") {
                    name = &name[..name.len() - ".SC2Hotkeys".len()];
                }
                if !valid_profile(name) {
                    return None;
                }
                account = Some((start, name));
            }
        }
        position += line.len();
    }
    account
}

pub fn current(bytes: &[u8]) -> Option<String> {
    let doc = Document::read(bytes).ok()?;
    default_name(&doc.text).map(|(_, name)| name.to_owned())
}

pub fn make_default(bytes: &[u8], name: &str) -> Result<Vec<u8>, String> {
    if !valid_profile(name) {
        return Err("请使用不含路径、扩展名和注释符的方案名。".into());
    }
    let doc = Document::read(bytes)?;
    let (start, old) = default_name(&doc.text)
        .ok_or("账户配置里没有唯一有效的默认方案，请先在游戏中选择方案，再正常退出。")?;
    let mut next = doc.text.clone();
    next.replace_range(start..start + old.len(), name);
    if default_name(&next) != Some((start, name)) {
        return Err("不能安全地写入该方案名。".into());
    }
    doc.encode(&next)
}

#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash)]
enum Section {
    Settings,
    Hotkeys,
    Commands,
    Other,
}

impl Section {
    fn from_title(name: &str) -> Section {
        match name.to_ascii_lowercase().as_str() {
            "settings" => Self::Settings,
            "hotkeys" => Self::Hotkeys,
            "commands" => Self::Commands,
            _ => Self::Other,
        }
    }

    fn title(self) -> &'static str {
        match self {
            Self::Hotkeys => "Hotkeys",
            Self::Commands => "Commands",
            Self::Settings => "Settings",
            Self::Other => "",
        }
    }
}

struct Profile<'source> {
    lines: Vec<&'source str>,
    tabs: HashMap<Section, usize>,
    overrides: BTreeMap<(Section, String), (usize, Field<'source>)>,
    layout: catalog::Layout,
}

impl<'source> Profile<'source> {
    fn parse(text: &'source str, preset: &str) -> Result<Self, String> {
        let mut tabs = HashMap::new();
        let mut overrides = BTreeMap::new();
        let mut section = Section::Other;
        let mut in_section = false;
        let mut suffix = None;
        let mut grid = None;
        let lines: Vec<&str> = text.split_inclusive('\n').collect();
        for (index, line) in lines.iter().enumerate() {
            let raw = line.trim();
            if raw.is_empty() || raw.starts_with([';', '#']) || raw.starts_with("//") {
                continue;
            }
            if raw.starts_with('[') {
                let title = raw[..comment_start(raw)]
                    .trim_end()
                    .strip_prefix('[')
                    .and_then(|name| name.strip_suffix(']'))
                    .map(str::trim)
                    .filter(|name| !name.is_empty() && !name.contains(['[', ']']))
                    .ok_or("方案的节标题不完整，请在游戏中核对文件。")?;
                section = Section::from_title(title);
                in_section = true;
                if section != Section::Other && tabs.insert(section, index + 1).is_some() {
                    return Err(format!("多个同名区域 [{title}]，无法判断覆盖顺序。"));
                }
                continue;
            }
            if !in_section {
                return Err(format!("第 {} 行不属于任何方案区域。", index + 1));
            }
            if section == Section::Other {
                continue;
            }
            let record = field(line)
                .filter(|record| !record.key.is_empty())
                .ok_or_else(|| format!("第 {} 行不是有效的键位记录。", index + 1))?;
            let key = record.key.to_ascii_lowercase();
            if section == Section::Settings {
                if key == "suffix" && suffix.replace(record.value).is_some() {
                    return Err("文件包含重复的布局设置。".into());
                }
                if key == "grid" {
                    if grid.is_some() || !matches!(record.value, "0" | "1") {
                        return Err("文件的 Grid 选项重复或无效。".into());
                    }
                    grid = Some(record.value == "1");
                }
                continue;
            }
            if key == "ignorehotkeyconflicts" {
                continue;
            }
            if key.contains(':') || key.chars().any(char::is_control) {
                return Err(format!("第 {} 行的命令名无法判定。", index + 1));
            }
            if overrides.insert((section, key), (index, record)).is_some() {
                return Err(format!(
                    "第 {} 行出现重复命令，无法判断覆盖顺序。",
                    index + 1
                ));
            }
            if overrides.len() > MAX_FIELDS {
                return Err("方案包含过多命令，无法编辑。".into());
            }
            tabs.insert(section, index + 1);
        }
        if !text.is_empty()
            && !tabs.contains_key(&Section::Settings)
            && !tabs.contains_key(&Section::Hotkeys)
            && !tabs.contains_key(&Section::Commands)
        {
            return Err("找不到快捷键或单位命令区域，请核实文件。".into());
        }
        let layout = catalog::layout(text.is_empty(), preset, suffix.unwrap_or(""))?;
        if grid.is_some_and(|enabled| enabled != layout.grid()) {
            return Err("方案的 Grid 选项与排列后缀不一致，请在游戏中核对。".into());
        }
        Ok(Self {
            lines,
            tabs,
            overrides,
            layout,
        })
    }
}

pub fn presets_for(install: Option<&std::path::Path>) -> Value {
    game::refresh(install);
    presets()
}

pub(crate) fn is_builtin(name: &str) -> bool {
    catalog::LAYOUTS
        .iter()
        .any(|layout| layout.profile.eq_ignore_ascii_case(name))
}

pub(crate) fn installed_profile(id: &str) -> Option<&'static str> {
    let layout = catalog::LAYOUTS.iter().find(|layout| layout.id == id)?;
    let client = game::current()?;
    client.template(*layout)?;
    Some(layout.profile)
}

pub fn presets() -> Value {
    let client = game::current();
    Value::Array(
        catalog::LAYOUTS
            .iter()
            .map(|layout| {
                json!({
                    "id":layout.id, "name":client.as_ref().map_or(layout.name, |client| client.name(*layout)), "description":layout.description,
                    "source": if client.is_some() { "game" } else { "reference" },
                    "build":client.as_ref().map(|_|game::VERSION),
                    "profile": layout.profile
                })
            })
            .collect(),
    )
}

fn split_keys(text: &str) -> Vec<&str> {
    text.split(',')
        .map(str::trim)
        .filter(|key| !key.is_empty())
        .collect()
}

fn extras(profile: &Profile<'_>) -> Vec<(String, Section, String)> {
    let known = catalog::entries();
    let mut result = Vec::new();
    for ((section, key), (_, record)) in &profile.overrides {
        if known
            .iter()
            .any(|entry| entry.section == *section && entry.id.eq_ignore_ascii_case(key))
        {
            continue;
        }
        let duplicate = known.iter().any(|entry| entry.id.eq_ignore_ascii_case(key))
            || profile.overrides.contains_key(&(
                if *section == Section::Hotkeys {
                    Section::Commands
                } else {
                    Section::Hotkeys
                },
                key.clone(),
            ));
        let id = if duplicate {
            format!("{}:{}", section.title(), record.key)
        } else {
            record.key.to_owned()
        };
        result.push((id, *section, record.key.to_owned()));
    }
    result
}

pub fn view(bytes: &[u8], preset: &str) -> Result<Value, String> {
    let client = game::current();
    let doc = if bytes.is_empty() {
        let layout = catalog::layout(true, preset, "")?;
        let source = client
            .as_ref()
            .and_then(|client| client.template(layout))
            .unwrap_or_default();
        Document::read(source.as_bytes())?
    } else {
        Document::read(bytes)?
    };
    let profile = Profile::parse(&doc.text, preset)?;
    let mut commands = Vec::with_capacity(catalog::entries().len() + profile.overrides.len());
    let mut slots = HashMap::new();
    if profile.layout.grid() {
        for cell in catalog::entries()
            .iter()
            .filter(|entry| entry.group == "网格按键" && !entry.id.starts_with("CommandButtonAlt"))
        {
            let key = cell.binding(profile.layout);
            let installed = client
                .as_ref()
                .and_then(|game| game.binding(profile.layout, &cell.id, true));
            let changed = profile
                .overrides
                .get(&(Section::Hotkeys, cell.id.to_ascii_lowercase()));
            slots.insert(
                key,
                (
                    cell.id.as_str(),
                    changed.map(|(_, record)| record.value).or(installed),
                ),
            );
        }
    }
    for item in catalog::entries() {
        let custom = profile
            .overrides
            .get(&(item.section, item.id.to_ascii_lowercase()));
        if item.group == "网格按键" && !profile.layout.grid() && custom.is_none() {
            continue;
        }
        let global = item.section == Section::Hotkeys;
        let use_grid = !global && profile.layout.grid();
        let direct = client
            .as_ref()
            .filter(|_| !use_grid)
            .and_then(|game| game.binding(profile.layout, &item.id, global));
        let reference = item.binding(profile.layout);
        let inherited = direct.unwrap_or(reference);
        let unresolved = direct.is_none()
            && (matches!(profile.layout.id, "us" | "us-left")
                || reference == "?"
                || (client.is_some() && !use_grid));
        let mut base = if unresolved {
            Vec::new()
        } else {
            split_keys(inherited)
        };
        let mut slot = None;
        if item.section == Section::Commands {
            if let Some((id, changed)) = base.first().and_then(|key| slots.get(key)) {
                slot = Some(*id);
                if let Some(binding) = changed {
                    let mut effective = split_keys(binding);
                    for key in base.iter().skip(1) {
                        if !effective.contains(key) {
                            effective.push(key);
                        }
                    }
                    base = effective;
                }
            }
        }
        let keys = custom.map_or_else(|| base.clone(), |(_, record)| split_keys(record.value));
        let labels = client
            .as_ref()
            .filter(|_| global)
            .and_then(|game| game.labels.get(&item.id));
        let name = labels.map_or(item.name, |(name, _)| name.as_str());
        let group = if item.group == "网格按键" {
            item.group
        } else {
            labels.map_or(item.group, |(_, group)| group.as_str())
        };
        let mut row = json!({"id":item.id, "name":name, "group":group,
            "section":item.section.title(), "keys":keys, "base":base, "custom":custom.is_some(), "known":true, "slot":slot});
        if unresolved {
            row["unresolved"] = json!(true);
        }
        if use_grid {
            row["reference"] = json!(true);
        }
        if !global {
            if let Some((unit, kind)) = units::classify(&item.id) {
                row["unit"] = json!(unit);
                row["kind"] = json!(kind);
            }
        }
        commands.push(row);
    }
    for (id, section, key) in extras(&profile) {
        let (_, record) = &profile.overrides[&(section, key.to_ascii_lowercase())];
        commands.push(json!({"id":id, "name":catalog::extra_name(&key), "group":"地图与扩展",
            "section":section.title(), "keys":split_keys(record.value), "base":[], "custom":true, "known":false}));
    }
    let source = if client.is_some() {
        "game"
    } else {
        "reference"
    };
    let origin = if client.is_some() {
        format!("本机游戏 {} · {}", game::VERSION, profile.layout.profile)
    } else {
        "离线参考 · 未匹配本机游戏资源".to_owned()
    };
    Ok(
        json!({"preset":profile.layout.id,"commands":commands,"source":source,"build":client.as_ref().map(|_|game::VERSION),"origin":origin}),
    )
}

fn join_keys(value: &Value) -> Result<String, String> {
    let list = value.as_array().ok_or("按键修改需要一个有序列表。")?;
    let mut keys = Vec::new();
    let mut seen = HashSet::new();
    for item in list {
        let key = item.as_str().ok_or("按键名称必须是文字。")?;
        if key.len() > 80
            || key.split('+').any(|part| {
                part.is_empty()
                    || !part
                        .bytes()
                        .all(|byte| byte.is_ascii_alphanumeric() || byte == b'_')
            })
        {
            return Err("按键名无效，请逐个录入主键和副键。".into());
        }
        let mut components: Vec<_> = key.split('+').map(str::to_ascii_lowercase).collect();
        components.pop();
        if components.len() > 3
            || components
                .iter()
                .any(|name| !matches!(name.as_str(), "control" | "shift" | "alt"))
        {
            return Err("组合键请使用 Control、Shift 或 Alt。".into());
        }
        components.sort();
        if components.windows(2).any(|pair| pair[0] == pair[1]) {
            return Err("组合键里有重复的修饰键。".into());
        }
        let primary = key
            .rsplit('+')
            .next()
            .unwrap_or_default()
            .to_ascii_lowercase();
        if !seen.insert((components, primary)) {
            return Err("请移除重复的主键或副键。".into());
        }
        keys.push(key);
    }
    let joined = keys.join(",");
    if joined.len() > 1024 {
        return Err("单个命令的按键列表过长。".into());
    }
    Ok(joined)
}

pub fn edit(bytes: &[u8], preset: &str, changes: &Value) -> Result<Vec<u8>, String> {
    let doc = Document::read(bytes)?;
    let template;
    let source = if doc.text.is_empty() {
        let layout = catalog::layout(true, preset, "")?;
        template = game::current()
            .and_then(|game| game.template(layout).map(str::to_owned))
            .unwrap_or_else(|| layout.template());
        template.as_str()
    } else {
        &doc.text
    };
    let profile = Profile::parse(source, preset)?;
    let changes = changes.as_object().ok_or("没有收到可处理的键位修改。")?;
    let extra = extras(&profile);
    let mut lines: Vec<_> = profile.lines.iter().map(|line| line.to_string()).collect();
    let mut additions: BTreeMap<Section, Vec<String>> = BTreeMap::new();
    let ending = if source.contains("\r\n") {
        "\r\n"
    } else {
        "\n"
    };
    for (id, value) in changes {
        let (section, key) =
            if let Some(entry) = catalog::entries().iter().find(|entry| entry.id == *id) {
                (entry.section, entry.id.as_str())
            } else if let Some((_, section, key)) = extra.iter().find(|(name, _, _)| name == id) {
                (*section, key.as_str())
            } else {
                return Err("此命令不在已知键位表或原方案中，请重新打开。".into());
            };
        let original = profile.overrides.get(&(section, key.to_ascii_lowercase()));
        if value.is_null() {
            if let Some((index, record)) = original {
                let suffix = record.suffix.trim_start_matches([' ', '\t']);
                lines[*index] = if suffix.trim().is_empty() {
                    String::new()
                } else {
                    suffix.to_owned()
                };
            }
            continue;
        }
        let next = join_keys(value)?;
        if let Some((index, record)) = original {
            if split_keys(&next) != split_keys(record.value) {
                let space = if !next.is_empty()
                    && (record.suffix.starts_with('#') || record.suffix.starts_with("//"))
                {
                    " "
                } else {
                    ""
                };
                lines[*index] = format!("{}{next}{space}{}", record.prefix, record.suffix);
            }
        } else {
            additions
                .entry(section)
                .or_default()
                .push(format!("{key}={next}"));
        }
    }
    let mut insertions = BTreeMap::<usize, Vec<String>>::new();
    for (section, mut entries) in additions {
        let position = profile.tabs.get(&section).copied().unwrap_or(lines.len());
        if !profile.tabs.contains_key(&section) {
            entries.insert(0, format!("[{}]", section.title()));
        }
        if profile.tabs.contains_key(&section) {
            entries.extend(insertions.remove(&position).unwrap_or_default());
            insertions.insert(position, entries);
        } else {
            insertions.entry(position).or_default().extend(entries);
        }
    }
    for (position, entries) in insertions.into_iter().rev() {
        let preceding = lines[..position].iter().rev().find(|line| !line.is_empty());
        let start = if preceding.is_some_and(|line| !line.ends_with('\n')) {
            ending
        } else {
            ""
        };
        let end = if position < lines.len() || source.ends_with('\n') {
            ending
        } else {
            ""
        };
        lines.insert(position, format!("{start}{}{end}", entries.join(ending)));
    }
    let mut next = lines.concat();
    if !source.ends_with('\n') && next.ends_with('\n') {
        next.truncate(next.len() - if next.ends_with("\r\n") { 2 } else { 1 });
    }
    Profile::parse(&next, preset)?;
    doc.encode(&next)
}
