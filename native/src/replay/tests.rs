use super::*;

fn vint(value: u64) -> Vec<u8> {
    let mut code = value << 1;
    let mut bytes = Vec::new();
    while code >= 128 {
        bytes.push((code as u8 & 0x7f) | 0x80);
        code >>= 7;
    }
    bytes.push(code as u8);
    bytes
}

fn record(fields: &[(u64, Vec<u8>)]) -> Vec<u8> {
    let mut bytes = vec![5];
    bytes.extend(vint(fields.len() as u64));
    for (key, value) in fields {
        bytes.extend(vint(*key));
        bytes.extend(value);
    }
    bytes
}

fn blob(text: &str) -> Vec<u8> {
    let mut bytes = vec![2];
    bytes.extend(vint(text.len() as u64));
    bytes.extend(text.as_bytes());
    bytes
}

fn integer(value: u64) -> Vec<u8> {
    let mut bytes = vec![9];
    bytes.extend(vint(value));
    bytes
}

fn bank(code: u8, name: &str) -> Vec<u8> {
    let size = name.len() as u8;
    let mut data = vec![0, 1, code | ((size / 8) << 4), size % 8];
    data.extend(name.as_bytes());
    data
}

#[test]
fn profile_accounts_for_region_realm_and_distinct_toon_id() {
    let toon = record(&[
        (0, integer(2)),
        (1, vec![7, 0, 0, b'S', b'2']),
        (2, integer(3)),
        (3, integer(17)),
        (4, integer(831)),
    ]);
    let fields = record(&[
        (0, blob("&lt;测试战队&gt;<sp/>训练员")),
        (1, toon),
        (2, blob("异虫")),
        (5, integer(1)),
        (8, integer(1)),
    ]);
    let record = tagged::decode(&fields).unwrap();
    let data = player(&record);
    assert_eq!(data["name"], "训练员");
    assert_eq!(data["clan"], "测试战队");
    assert_eq!(data["profile"], "2-S2-3-831");
    assert_eq!(data["team"], "2");
    assert_eq!(data["race"], "虫族");
    assert_eq!(data["result"], "胜利");
}

#[test]
fn unknowns_are_not_inferred_or_used_as_real_people() {
    let toon = record(&[
        (0, integer(2)),
        (1, vec![7, 0, 0, 0, 0]),
        (2, integer(1)),
        (4, integer(20)),
    ]);
    let empty = record(&[(1, toon)]);
    let data = player(&tagged::decode(&empty).unwrap());
    assert_eq!(data["name"], "未知玩家");
    assert!(data["profile"].is_null());
    assert_eq!(data["result"], "未知");
    assert_eq!(data["team"], "未知");
    assert_eq!(data["race"], "未知");
}

#[test]
fn duplicate_malformed_and_oversized_fields_fail() {
    let invalid = [
        record(&[(1, integer(1)), (1, integer(2))]),
        vec![5, 2, 0, 2, 3],
        vec![5, 2, 0, 9, 128],
        vec![5, 2, 0, 6],
        vec![4, 1].repeat(48),
        vec![5, 2, 0, 0, 0xff, 0xff, 0x09],
        vec![9, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255],
    ];
    for raw in invalid {
        assert!(tagged::decode(&raw).is_err());
    }
}

#[test]
fn bank_events_use_version_fields_and_reject_path_like_values() {
    let mut payload = vec![0, 0xe0, 4, 0, 0, 0, 0];
    for name in [
        "Progress",
        "progress",
        "进度一",
        "../不要读取",
        "c:无效",
        " ",
    ] {
        payload.extend(bank(9, name));
    }
    payload.extend([4, 0, 0]);
    payload.extend(bank(9, "Later"));
    let (names, status) = banks::names(&payload, 98370).unwrap();
    assert_eq!(names, vec!["Progress", "进度一"]);
    assert_eq!(status, "");
    assert_eq!(
        banks::names(&bank(7, "OldData"), 22612).unwrap().0,
        ["OldData"]
    );
    assert!(banks::names(&[0, 1, 9, 6, 31], 95740).is_err());
    assert!(banks::names(&payload, 111111).is_err());
}

#[test]
fn duration_prefers_game_metadata_and_tolerates_missing_fields() {
    assert_eq!(duration(Some(101.2), Some(2240), Some(4), 95740), Some(101));
    assert_eq!(duration(None, Some(2240), Some(4), 95740), Some(100));
    assert_eq!(duration(None, Some(1600), Some(2), 18000), Some(100));
    assert_eq!(duration(Some(-2.0), Some(350), Some(10), 95740), None);
    assert_eq!(local_date(0), None);
    #[cfg(windows)]
    assert_eq!(local_date(133_444_736_000_000_000).unwrap().len(), 19);
}

#[test]
fn reject_redirected_or_ambiguous_replay_paths() {
    assert!(read(Path::new("memo.SC2Replay")).is_err());
    assert!(read(Path::new(r"C:\data\..\memo.SC2Replay")).is_err());
    assert!(read(Path::new(r"\\remote\share\memo.SC2Replay")).is_err());
    assert!(read(Path::new(r"C:\data\memo.SC2Bank")).is_err());
}

#[test]
fn truncated_or_unreasonable_replay_headers_are_rejected() {
    let mut bad = vec![0; 2048];
    bad[..4].copy_from_slice(b"MPQ\x1b");
    bad[8..12].copy_from_slice(&512u32.to_le_bytes());
    bad[12..16].copy_from_slice(&1024u32.to_le_bytes());
    bad[512..516].copy_from_slice(b"MPQ\x1a");
    for length in [0, 4, 15, 16, 512, 2048] {
        assert!(parse(&bad[..length], true).is_err());
    }
    bad[12..16].copy_from_slice(&32u32.to_le_bytes());
    bad[536..540].copy_from_slice(&u32::MAX.to_le_bytes());
    assert!(parse(&bad, true).is_err());
}

#[test]
#[ignore = "requires a local, read-only replay fixture directory"]
fn local_replay_audit() {
    let root = std::env::var_os("LIANG_REPLAY_FIXTURES").expect("set a local Accounts directory");
    let mut pending = vec![std::path::PathBuf::from(root)];
    let mut counters = [0usize; 10];
    let mut observed = std::collections::HashSet::new();
    let mut issues = std::collections::BTreeMap::new();
    let quick = std::env::var_os("LIANG_REPLAY_FAST").is_some();
    let start = std::time::Instant::now();
    while let Some(dir) = pending.pop() {
        let info = fs::symlink_metadata(&dir).unwrap();
        if check_entry(&info).is_err() {
            continue;
        }
        for entry in fs::read_dir(dir).unwrap().flatten() {
            let path = entry.path();
            let info = fs::symlink_metadata(&path).unwrap();
            if check_entry(&info).is_err() {
                continue;
            }
            if info.is_dir() {
                pending.push(path);
                continue;
            }
            if !path
                .extension()
                .is_some_and(|ext| ext.eq_ignore_ascii_case("SC2Replay"))
            {
                continue;
            }
            counters[0] += 1;
            let result = if quick { summary(&path) } else { read(&path) };
            let summary = match result {
                Ok(data) => data,
                Err(message) => {
                    *issues.entry(message).or_insert(0usize) += 1;
                    continue;
                }
            };
            let roster = summary["players"].as_array().unwrap();
            let banks = summary["banks"].as_array().unwrap();
            let role = path
                .ancestors()
                .find(|part| {
                    part.file_name()
                        .is_some_and(|name| name.eq_ignore_ascii_case("Replays"))
                })
                .and_then(Path::parent);
            let matches = role.is_some_and(|dir| {
                roster
                    .iter()
                    .any(|row| row["profile"].as_str().is_some_and(|id| dir.ends_with(id)))
            });
            if matches {
                observed.insert(role.unwrap().to_owned());
            }
            for (index, known) in [
                summary["map"].is_string(),
                summary["date"].is_string(),
                !roster.is_empty(),
                summary["duration"].is_number(),
                !banks.is_empty(),
                matches,
                roster.iter().any(|entry| entry["result"] != "未知"),
                roster.iter().any(|entry| entry["team"] != "未知"),
                roster.iter().any(|entry| entry["race"] != "未知"),
            ]
            .into_iter()
            .enumerate()
            {
                counters[index + 1] += usize::from(known);
            }
            if let Some(message) = summary["bank_status"]
                .as_str()
                .filter(|message| !message.is_empty())
            {
                *issues.entry(message.to_string()).or_insert(0usize) += 1;
            }
        }
    }
    eprintln!("count, map, date, players, duration, banks, owner, results, teams, races: {counters:?}; matched profiles: {}; warnings: {issues:?}; elapsed: {:?}", observed.len(), start.elapsed());
    assert!(counters[0] > 0);
    assert!(counters[1] > 0);
}
