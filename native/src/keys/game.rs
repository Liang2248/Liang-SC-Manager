use super::catalog::{Layout, LAYOUTS};
use crate::{files, library::read_small};
use flate2::read::ZlibDecoder;
use sha2::{Digest, Sha256};
use std::{
    cell::RefCell,
    collections::{BTreeMap, HashMap, HashSet},
    fs::{self, File},
    io::{Read, Seek, SeekFrom},
    path::{Path, PathBuf},
    rc::Rc,
};

pub(super) const VERSION: &str = "5.0.17.98370";
const BUILD: &str = "bb10ee62e9cf3678dfa74233d5657757";
struct Manifest(&'static str, &'static str, usize);
const XML: usize = 7;
const LABELS: std::ops::Range<usize> = 8..10;
const KEYS: std::ops::Range<usize> = 10..12;
#[rustfmt::skip]
const RESOURCES: &[Manifest] = &[
    Manifest("aa31fc84d12e868c9f39c551d50fd6ce", "4befd1a8b155365786ecd5ab8eb44ba3ead5e1ff0a3ce2d149d50dabebc6b2c2", 12),
    Manifest("2ab3d2357d6c24a4867ec78897d10dbd", "05624a5281b43b48190062ad8bb735d9e8d05e3749df3d385178e44f12698c32", 25),
    Manifest("f6d0804a7842c92b50bdbfd490e862c7", "f5efb59ebf63c6fbc419e82263d4f6153f36dc1ba4705ddb1b18c5cbb944f549", 33),
    Manifest("646f6cd70a3a824372aea2786146b9af", "520c3b768c24f3a1dcdf2322e09e47e3a983106eadedeafec3284b8da45b5d43", 33),
    Manifest("cfa02f04e363c0497b45407207099e84", "347de7e8e897d01f7c17a98326cd221672715dca1d082984ace4cea8c99bb4be", 46),
    Manifest("20257be28e1c80ffd29a3d71ddab17f0", "d9ea7bc4d56400c54305abf65668d021acf1cb6eb7ad6fd954581e30a70f54ee", 25),
    Manifest("fe0b4667ac94d1969055ecabad5dd7e8", "86e1896767408541b53a936fe83e87143decdceb56c85f9c3f55fc9107e42742", 26),
    Manifest("76968b46da5811e9b8a54b8f57f8cf16", "de365200838f42bceba4a070a0ea8cb83e3a7849501f7f101ad0edad4a1a73ea", 73009),
    Manifest("e5b39f513f971754a33b0ed3526cacd5", "00cd1408ac299f96b7062a21addd70dc546ce0680f0783f32c9255acef35f752", 535830),
    Manifest("0cdd783b09c86efd957c6503a333bd16", "d32ca6d5028ebe1617f94b01c976d80eb65d7a4a60c95ec591ec1c1f92d85c25", 825506),
    Manifest("46cc6edba0a72aa3388c1c3b176651ff", "f81d6e1815891ecce3f44ec48dbc72370ca581ef7ada384d65182939b9a9212e", 42062),
    Manifest("58bcf3ade5ef791b3654c3c610b86118", "d402f07d244771559a351b6cd666a09f1d6b8f37be385fc4db70c58da22c4c0d", 75764),
    Manifest("2986df92531f911679a802b1f908e1d6", "915ff87c415c1b5fb4325ec5226b0efb3452c2bc989345b31de8565f40056dc1", 34218),
    Manifest("011e3656e2e36a6535bc02035b15010d", "47e76ffbfc358b46acdfac16332401ff86c054ff65cf6cdbfdfced6f302ceee0", 80155),
    Manifest("bfdc63ee614a02aeee124c640ec9c30f", "bc6982d2b2b2ce61e131f13aeb97807c9d708cd94aa48d1b1c79fb4795c5a824", 23916),
    Manifest("0af41c435be2627cbad8259177624290", "b4b088051a2cc28ef25e6013c51def402f69822b48285e9b087df52199ccc8b2", 210335),
    Manifest("c702d51f052f918c64ba5d7fbb6c9298", "4ceba9a3fe87eb5edb811f2fd8e083c42d043bd88d902e07736e445cf5d459ef", 31101),
    Manifest("6eeb3f996becbd31ff93a0586f99e31b", "9f46bb84777cc1cd3bdbca5be7391b73a58aa32c9a8143ec6cac6cb349f246f1", 10653),
    Manifest("388ea4585572f8665e3dcb927cb53a07", "14780af114cc68cea14be5b50ffa5c3b6ae30bfb40de1ea60334c541289eafbb", 10416),
    Manifest("7fb1d0a8d51088e80e62cf412c8e4e56", "e373e62c88c513ba1d109f380d513b4cfe8c29118a4feda61c4b4d550500d6c1", 29098),
    Manifest("5a0c549aca78df58188db312b227a334", "e490096484b3b1463ac6796a2a8986f2ef36033db4b592e92f7c531736d1ad22", 13155),
    Manifest("9aa6c0a241ac745f0a2a9612ea4e0b1c", "1b20ca1ee6ca881bb9bf8c88cc3bd488891d8a77a433c853fe80dddd87db762d", 13537),
    Manifest("d4516c2315e0ebfb2c1c684ca2fa4562", "afe6f087816e8a669cd7123fd2486c8663c329657c683f9f7332feb6ecb5049f", 21024),
    Manifest("1f711c655961bbdda76cd8fc48bd038b", "d568e147f8935e9c5df2370963714a70d936fd05179d793a95bc55e7b482d05f", 12890),
    Manifest("05a5aa2daced2a7a2bfb745c03c59555", "8157976b54c2556d808bc46777c3b8cdc1be2ea2736c804f470a80817f7e08b5", 18043),
    Manifest("0279174c8c9f8c085fd9b3906b4e0227", "fe924c7b0ca6ae6cc756aabc229a2fb90b8ca7bc7ebad46334afcfdfc22a628c", 4086),
    Manifest("51be05b6bc2b9fbd424e340dc902476f", "2b3083ed0ec5c3993d7eabfa23d203940e4d53fe0bdbed3b66e798e333e7eb7b", 1963),
    Manifest("02f1049d80080a697d70cdfd7798e3ed", "05998438b06e8ce4b2e83a159c5dfedfae4940d39760505a83f4e21358713b12", 2696),
];

fn matches_build(text: &str) -> Option<()> {
    let mut lines = text.trim_start_matches('\u{feff}').lines();
    let headers: Vec<_> = lines
        .next()?
        .split('|')
        .map(|key| key.split('!').next().unwrap_or_default())
        .collect();
    let column = |name| headers.iter().position(|value| *value == name);
    let (active, version, build) = (column("Active")?, column("Version")?, column("Build Key")?);
    let mut candidates = lines
        .map(|row| row.split('|').collect::<Vec<_>>())
        .filter(|fields| fields.get(active) == Some(&"1"));
    let row = candidates.next()?;
    (candidates.next().is_none() && *row.get(version)? == VERSION && *row.get(build)? == BUILD)
        .then_some(())
}

pub(super) fn build(root: &Path) -> Option<String> {
    let marker = read_small(&root.join(".build.info"), 65536).ok()?;
    let text = std::str::from_utf8(&marker)
        .ok()?
        .trim_start_matches('\u{feff}');
    matches_build(text)?;
    Some(VERSION.to_owned())
}

fn index_files(folder: &Path) -> Option<BTreeMap<u8, PathBuf>> {
    files::local(folder, false).ok()?;
    let mut files = BTreeMap::<u8, PathBuf>::new();
    for (count, entry) in fs::read_dir(folder).ok()?.enumerate() {
        if count >= 4096 {
            return None;
        }
        let entry = entry.ok()?;
        let Some(name) = entry.file_name().to_str().map(str::to_lowercase) else {
            continue;
        };
        let Some(stem) = name.strip_suffix(".idx") else {
            continue;
        };
        if stem.len() != 10 || !stem.bytes().all(|byte| byte.is_ascii_hexdigit()) {
            continue;
        }
        let bucket = u8::from_str_radix(&stem[..2], 16).ok()?;
        if bucket >= 16 {
            continue;
        }
        let path = entry.path();
        let selected = files.entry(bucket).or_default();
        if path > *selected {
            *selected = path;
        }
    }
    Some(files)
}

#[derive(Clone, Copy)]
struct Location {
    archive: u16,
    offset: u64,
    length: usize,
}

fn little(bytes: &[u8]) -> Option<usize> {
    Some(u32::from_le_bytes(bytes.try_into().ok()?) as usize)
}
fn big(bytes: &[u8]) -> Option<usize> {
    Some(u32::from_be_bytes(bytes.try_into().ok()?) as usize)
}

fn find_records(
    index: &[u8],
    bucket: u8,
    wanted: &HashSet<[u8; 9]>,
    locations: &mut HashMap<[u8; 9], Location>,
) -> Option<()> {
    if index.get(8..16)? != [7, 0, bucket, 0, 4, 5, 9, 30] {
        return None;
    }
    let size = little(index.get(32..36)?)?;
    if size % 18 != 0 {
        return None;
    }
    for entry in index.get(40..40 + size)?.chunks_exact(18) {
        let key: [u8; 9] = entry[..9].try_into().ok()?;
        if !wanted.contains(&key) {
            continue;
        }
        let address = entry[9..14]
            .iter()
            .fold(0_u64, |position, &byte| (position << 8) | u64::from(byte));
        let location = Location {
            archive: (address >> 30) as u16,
            offset: address & ((1 << 30) - 1),
            length: little(&entry[14..18])?,
        };
        if locations.insert(key, location).is_some() {
            return None;
        }
    }
    Some(())
}

fn decode(record: &[u8], expected: usize) -> Option<Vec<u8>> {
    if expected > 1024 * 1024 || record.get(..4)? != b"BLTE" || record.get(8) != Some(&0x0f) {
        return None;
    }
    let count = big(&[0, *record.get(9)?, *record.get(10)?, *record.get(11)?])?;
    let header = big(record.get(4..8)?)?;
    if !(1..=32).contains(&count) || header != 12 + count * 24 {
        return None;
    }
    let mut payload = record.get(header..)?;
    let mut output = Vec::with_capacity(expected);
    for block in record[12..header].chunks_exact(24) {
        let stored = big(&block[..4])?;
        let size = big(&block[4..8])?;
        if size > expected - output.len() {
            return None;
        }
        let next = output.len() + size;
        let (kind, data) = payload.get(..stored)?.split_first()?;
        payload = &payload[stored..];
        match kind {
            b'N' if data.len() == size => output.extend_from_slice(data),
            b'Z' => {
                ZlibDecoder::new(data)
                    .take(size as u64 + 1)
                    .read_to_end(&mut output)
                    .ok()?;
            }
            _ => return None,
        }
        if output.len() != next {
            return None;
        }
    }
    (payload.is_empty() && output.len() == expected).then_some(output)
}

struct Storage {
    folder: PathBuf,
    locations: HashMap<[u8; 9], Location>,
    keys: Vec<[u8; 16]>,
}

impl Storage {
    fn open(root: &Path) -> Option<Self> {
        build(root)?;
        let folder = root.join("SC2Data").join("data");
        let mut keys = Vec::new();
        let mut wanted = HashSet::new();
        for asset in RESOURCES {
            let mut key = [0; 16];
            for (position, byte) in key.iter_mut().enumerate() {
                *byte =
                    u8::from_str_radix(asset.0.get(position * 2..position * 2 + 2)?, 16).ok()?;
            }
            wanted.insert(key[..9].try_into().ok()?);
            keys.push(key);
        }
        let mut locations = HashMap::new();
        for (bucket, path) in index_files(&folder)? {
            let index = read_small(&path, 2 * 1024 * 1024).ok()?;
            find_records(&index, bucket, &wanted, &mut locations)?;
        }
        Some(Self {
            folder,
            locations,
            keys,
        })
    }

    fn text(&self, index: usize) -> Option<String> {
        let manifest = RESOURCES.get(index)?;
        let key = self.keys.get(index)?;
        let location = self.locations.get(&key[..9])?;
        if !(43..=1024 * 1024).contains(&location.length) {
            return None;
        }
        let path = self.folder.join(format!("data.{:03}", location.archive));
        files::local(&path, false).ok()?;
        let mut file = File::open(path).ok()?;
        file.seek(SeekFrom::Start(location.offset)).ok()?;
        let mut record = vec![0; location.length];
        file.read_exact(&mut record).ok()?;
        if !record[..16].iter().rev().eq(key.iter()) || little(&record[16..20])? != location.length
        {
            return None;
        }
        let bytes = decode(&record[30..], manifest.2)?;
        if format!("{:x}", Sha256::digest(&bytes)) != manifest.1 {
            return None;
        }
        String::from_utf8(bytes).ok()
    }
}

#[derive(Default)]
pub(super) struct Game {
    templates: HashMap<&'static str, String>,
    names: HashMap<String, String>,
    pub labels: HashMap<String, (String, String)>,
    bindings: HashMap<String, String>,
    ambiguous: HashSet<String>,
}

fn records(text: &str) -> impl Iterator<Item = (&str, &str)> {
    text.trim_start_matches('\u{feff}')
        .lines()
        .filter_map(|line| line.split_once('='))
}

fn attr<'text>(tag: &'text str, key: &str) -> Option<&'text str> {
    tag.split_once(key)?
        .1
        .split_once('"')
        .map(|(value, _)| value)
}

impl Game {
    fn load(root: &Path) -> Option<Self> {
        let storage = Storage::open(root)?;
        let mut game = Self::default();
        for (position, layout) in LAYOUTS.iter().enumerate() {
            let text = storage.text(position)?;
            super::Profile::parse(&text, layout.id).ok()?;
            game.templates.insert(layout.id, text);
        }
        let mut labels = HashMap::new();
        for index in LABELS {
            let Some(contents) = storage.text(index) else {
                continue;
            };
            for (key, value) in records(&contents) {
                if let Some(name) = key.strip_prefix("UI/HotkeyProfile/") {
                    game.names.insert(name.to_owned(), value.to_owned());
                }
                if key.starts_with("Hotkey/Category/") || key.starts_with("UI/Hotkey/Name/") {
                    labels.insert(key.to_owned(), value.to_owned());
                }
            }
        }
        let xml = storage.text(XML)?;
        for line in xml
            .lines()
            .map(str::trim)
            .filter(|line| line.starts_with("<HotkeyInfoArray "))
        {
            let (Some(id), Some(name), Some(group)) = (
                attr(line, "index=\""),
                attr(line, "Name=\""),
                attr(line, "Category=\""),
            ) else {
                continue;
            };
            if let (Some(name), Some(group)) = (labels.get(name), labels.get(group)) {
                game.labels
                    .insert(id.to_owned(), (name.to_owned(), group.to_owned()));
            }
        }
        for index in KEYS.start..RESOURCES.len() {
            let Some(contents) = storage.text(index) else {
                if index < KEYS.end {
                    return None;
                }
                continue;
            };
            for (key, value) in records(&contents) {
                if !key.starts_with("Button/Hotkey/")
                    && !(index < KEYS.end && key.starts_with("UI/Hotkey/"))
                {
                    continue;
                }
                let value = value
                    .rsplit_once("///")
                    .map_or(value, |(_, token)| token)
                    .trim();
                if !value.is_ascii() {
                    game.ambiguous.insert(key.to_owned());
                    continue;
                }
                if key.starts_with("UI/Hotkey/") {
                    game.bindings.insert(key.to_owned(), value.to_owned());
                } else if let Some(existing) = game.bindings.get(key) {
                    if existing != value {
                        game.ambiguous.insert(key.to_owned());
                    }
                } else {
                    game.bindings.insert(key.to_owned(), value.to_owned());
                }
            }
        }
        Some(game)
    }

    pub fn name(&self, layout: Layout) -> &str {
        self.names
            .get(layout.profile)
            .map_or(layout.name, String::as_str)
    }

    pub fn template(&self, layout: Layout) -> Option<&str> {
        self.templates.get(layout.id).map(String::as_str)
    }

    pub fn binding(&self, layout: Layout, id: &str, global: bool) -> Option<&str> {
        let stem = if global {
            format!("UI/Hotkey/{id}")
        } else {
            format!("Button/Hotkey/{}", id.split('/').next()?)
        };
        let preferred = format!("{stem}{}", layout.suffix);
        let key = if self.bindings.contains_key(&preferred) {
            &preferred
        } else {
            &stem
        };
        if self.ambiguous.contains(key) {
            return None;
        }
        self.bindings.get(key).map(String::as_str)
    }
}

thread_local! { static ACTIVE: RefCell<Option<(PathBuf,Rc<Game>)>> = const { RefCell::new(None) }; }

pub(super) fn refresh(root: Option<&Path>) {
    ACTIVE.with(|slot| {
        let mut state = slot.borrow_mut();
        let Some(root) = root.filter(|root| build(root).is_some()) else {
            *state = None;
            return;
        };
        if state.as_ref().is_some_and(|(path, _)| path == root) {
            return;
        }
        *state = Game::load(root).map(|game| (root.to_owned(), Rc::new(game)));
    });
}

pub(super) fn current() -> Option<Rc<Game>> {
    ACTIVE.with(|slot| slot.borrow().as_ref().map(|(_, game)| Rc::clone(game)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn archive_reader_checks_length_and_chunk_types() {
        let mut bytes = b"BLTE\0\0\0\x24\x0f\0\0\x01\0\0\0\x04\0\0\0\x03".to_vec();
        bytes.resize(36, 0);
        bytes.extend_from_slice(b"Nabc");
        assert_eq!(decode(&bytes, 3).as_deref(), Some(&b"abc"[..]));
        for end in 0..bytes.len() {
            assert!(decode(&bytes[..end], 3).is_none());
        }
        assert!(decode(&bytes, 2).is_none());
        assert!(decode(&bytes, 4).is_none());
        bytes[36] = b'E';
        assert!(decode(&bytes, 3).is_none());
        bytes[36] = b'Z';
        assert!(decode(&bytes, 3).is_none());
    }

    #[test]
    fn active_game_build_must_be_unique_and_supported() {
        let header = "Version!STRING:0|Build Key!HEX:16|Active!DEC:1\n";
        let valid = format!("{VERSION}|{BUILD}|1\n");
        assert!(matches_build(&format!("{header}{valid}")).is_some());
        assert!(matches_build(&format!("{header}{valid}{valid}")).is_none());
        assert!(matches_build(&format!("{header}{VERSION}|{BUILD}|0")).is_none());
        assert!(matches_build(&format!("{header}0.0|{BUILD}|1")).is_none());
        assert!(matches_build(&format!("{header}{VERSION}|wrong|1")).is_none());
    }
}
