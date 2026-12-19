use super::*;
use std::cell::RefCell;
use tempfile::{tempdir, TempDir};

type Hook = Box<dyn FnMut(&str, usize) -> Checked<()>>;
thread_local! {
    static INJECT: RefCell<Option<Hook>> = const {RefCell::new(None)};
}

pub(super) fn fault(phase: &str, index: usize) -> Checked<()> {
    INJECT.with(|slot| match slot.borrow_mut().as_mut() {
        Some(callback) => callback(phase, index),
        None => Ok(()),
    })
}

fn interrupt(phase: &'static str, position: usize) {
    INJECT.with(|slot| {
        *slot.borrow_mut() = Some(Box::new(move |point, index| {
            if point == phase && position == index {
                Err(format!("测试中断：{phase}"))
            } else {
                Ok(())
            }
        }))
    });
}

fn reset() {
    INJECT.with(|slot| *slot.borrow_mut() = None);
}

struct Fixture {
    _folder: TempDir,
    root: PathBuf,
    storage: PathBuf,
    replay: PathBuf,
    bank: PathBuf,
    account: PathBuf,
}

fn write(path: &Path, data: &[u8]) {
    fs::create_dir_all(path.parent().unwrap()).unwrap();
    fs::write(path, data).unwrap();
}

fn setup() -> Fixture {
    reset();
    let folder = tempdir().unwrap();
    let root = folder.path().join("合成 资料");
    let storage = folder.path().join("应用 数据");
    let account = root.join("Accounts/10001");
    let profile = account.join("2-S2-3-0001");
    let replay = profile.join("Replays/Multiplayer/练习.SC2Replay");
    let bank = profile.join("Banks/甲组/进度.SC2Bank");
    write(&replay, b"replay-v1");
    write(&bank, b"progress-v1");
    Fixture {
        _folder: folder,
        root,
        storage,
        replay,
        bank,
        account,
    }
}

fn change(path: &Path, data: Option<&[u8]>) -> Change {
    Change {
        path: path.to_owned(),
        expected: hash(path).ok(),
        restore: None,
        data: data.map(|bytes| bytes.to_vec()),
        backup_only: false,
        external: false,
    }
}

fn snapshot(path: &Path) -> Change {
    Change {
        backup_only: true,
        ..change(path, None)
    }
}

impl Fixture {
    fn run(&self, changes: Vec<Change>) -> Checked<String> {
        let result = apply(&self.root, &self.storage, "隔离测试", changes)?;
        Ok(result["id"].as_str().unwrap().to_string())
    }
    fn records(&self) -> Value {
        history(&self.root, &self.storage).unwrap()
    }
    fn undo(&self, id: &str, index: usize, path: &Path) -> Checked<Value> {
        restore(
            &self.root,
            &self.storage,
            id,
            &json!([{"index":index,"current":preview_token(&current(path, false)?)}]),
        )
    }
    fn original(&self, id: &str, path: &Path) -> PathBuf {
        self.storage
            .join("backups")
            .join(id)
            .join(path.strip_prefix(&self.root).unwrap())
    }
}

#[test]
fn hash_and_guard_local_paths() {
    let case = setup();
    write(&case.bank, b"abc");
    assert_eq!(
        hash(&case.bank).unwrap(),
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    );
    for unsafe_path in [
        r"relative\slot",
        r"C:relative",
        r"\\server\share\a",
        r"\\?\C:\unsafe",
        r"\\.\C:\unsafe",
    ] {
        assert!(local(Path::new(unsafe_path), true).is_err());
    }
    for unsafe_path in [
        "..",
        "missing/../a",
        "missing/CON.txt",
        "prn ",
        "AUX.sc2bank",
        "COM1.data",
        "LPT².txt",
        "a.",
        "a:b",
        "a?b",
        "a|b",
        "a*",
        "a\0b",
    ] {
        assert!(
            local(&case.root.join(unsafe_path), true).is_err(),
            "{unsafe_path}"
        );
    }
    assert!(local(&case.root.join("不存在"), true).is_ok());
    assert!(local(&case.root.join("不存在"), false).is_err());
    for flags in [
        FILE_ATTRIBUTE_REPARSE_POINT,
        FILE_ATTRIBUTE_OFFLINE,
        FILE_ATTRIBUTE_RECALL_ON_OPEN,
        FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS,
    ] {
        assert!(attributes(flags).is_err());
    }
    assert!(is_game("SC2_x64.exe") && is_game("Sc2Editor.EXE") && !is_game("LiangSCManager.exe"));
}

#[test]
fn backup_restore_preserves_later_progress_and_relationships() {
    let case = setup();
    let id = case.run(vec![snapshot(&case.bank)]).unwrap();
    let original = case.original(&id, &case.bank);
    assert_eq!(fs::read(&original).unwrap(), b"progress-v1");
    let records = case.records();
    assert_eq!(records[0]["state"], "completed");
    assert_eq!(records[0]["items"][0]["canRestore"], false);
    assert_eq!(
        records[0]["items"][0]["path"],
        "Accounts/10001/2-S2-3-0001/Banks/甲组/进度.SC2Bank"
    );
    assert!(!records.to_string().contains("合成 资料"));
    write(&case.bank, b"progress-v2");
    let records = case.records();
    assert_eq!(records[0]["items"][0]["canRestore"], true);
    let stale = records[0]["items"][0]["current"].clone();
    write(&case.bank, b"progress-v3");
    assert!(restore(
        &case.root,
        &case.storage,
        &id,
        &json!([{"index":0,"current":stale}])
    )
    .is_err());
    assert_eq!(fs::read(&case.bank).unwrap(), b"progress-v3");
    let next = case.undo(&id, 0, &case.bank).unwrap();
    let next_id = next["id"].as_str().unwrap();
    assert_eq!(fs::read(&case.bank).unwrap(), b"progress-v1");
    assert_eq!(
        fs::read(case.original(next_id, &case.bank)).unwrap(),
        b"progress-v3"
    );
    case.undo(next_id, 0, &case.bank).unwrap();
    assert_eq!(fs::read(&case.bank).unwrap(), b"progress-v3");
}

#[test]
fn unconfirmed_empty_or_duplicate_selection_cannot_write() {
    let case = setup();
    let id = case.run(vec![change(&case.replay, None)]).unwrap();
    assert!(!case.replay.exists());
    for invalid in [
        json!(null),
        json!([]),
        json!([{"index":0}]),
        json!([{"index":1,"current":null}]),
        json!([{"index":-1,"current":null}]),
        json!([{"index":0,"current":false}]),
        json!([{"index":0,"current":"bad"}]),
        json!([{"index":0,"current":null},{"index":0,"current":null}]),
    ] {
        assert!(restore(&case.root, &case.storage, &id, &invalid).is_err());
        assert!(!case.replay.exists());
    }
    assert!(case.undo("../bad", 0, &case.replay).is_err());
    case.undo(&id, 0, &case.replay).unwrap();
    assert_eq!(fs::read(&case.replay).unwrap(), b"replay-v1");
}

#[test]
fn preflight_and_backup_failures_preserve_all_sources() {
    for (phase, index) in [("game", 0), ("space", 0), ("backup", 0), ("backup", 1)] {
        let case = setup();
        interrupt(phase, index);
        let failed = case.run(vec![
            change(&case.replay, Some(b"new")),
            change(&case.bank, Some(b"changed")),
        ]);
        reset();
        assert!(failed.unwrap_err().contains(phase));
        assert_eq!(fs::read(&case.replay).unwrap(), b"replay-v1");
        assert_eq!(fs::read(&case.bank).unwrap(), b"progress-v1");
        let records = case.records();
        if phase == "backup" {
            assert_eq!(records[0]["state"], "backing_up");
            assert!(records[0]["items"]
                .as_array()
                .unwrap()
                .iter()
                .all(|item| item["canRestore"] == false));
        } else {
            assert_eq!(records, json!([]));
        }
    }
}

#[test]
fn interrupted_move_commits_copy_before_source_and_recovers_by_content() {
    for phase in ["after_commit", "after_journal"] {
        let case = setup();
        let target = case.replay.with_file_name("已改名.SC2Replay");
        interrupt(phase, 0);
        assert!(case
            .run(vec![
                change(&case.replay, None),
                change(&target, Some(b"replay-v1"))
            ])
            .is_err());
        reset();
        assert_eq!(fs::read(&case.replay).unwrap(), fs::read(&target).unwrap());
        let records = case.records();
        assert_eq!(records[0]["state"], "applying");
        assert_eq!(records[0]["items"][0]["canRestore"], true);
        assert_eq!(records[0]["items"][1]["canRestore"], false);
        case.undo(records[0]["id"].as_str().unwrap(), 0, &target)
            .unwrap();
        assert!(!target.exists());
        assert_eq!(fs::read(&case.replay).unwrap(), b"replay-v1");
    }
}

#[test]
fn new_copy_changed_before_source_removal_keeps_source() {
    let case = setup();
    let destination = case.replay.with_file_name("target.SC2Replay");
    let replaced = destination.clone();
    INJECT.with(|slot| {
        *slot.borrow_mut() = Some(Box::new(move |phase, index| {
            if phase == "before_commit" && index == 1 {
                write(&replaced, b"outside");
            }
            Ok(())
        }))
    });
    assert!(case
        .run(vec![
            change(&case.replay, None),
            change(&destination, Some(b"replay-v1"))
        ])
        .is_err());
    reset();
    assert_eq!(fs::read(&case.replay).unwrap(), b"replay-v1");
    assert_eq!(fs::read(&destination).unwrap(), b"outside");
    assert_eq!(case.records()[0]["items"][0]["canRestore"], false);
}

#[test]
fn move_preserves_source_when_copy_is_replaced_with_equal_bytes() {
    let case = setup();
    let target = case.replay.with_file_name("copy.SC2Replay");
    let replaced = target.clone();
    INJECT.with(|slot| {
        *slot.borrow_mut() = Some(Box::new(move |phase, index| {
            if phase == "before_commit" && index == 1 {
                fs::rename(&replaced, replaced.with_file_name("other.SC2Replay")).unwrap();
                write(&replaced, b"replay-v1");
            }
            Ok(())
        }))
    });
    let result = case.run(vec![
        change(&case.replay, None),
        change(&target, Some(b"replay-v1")),
    ]);
    reset();
    assert!(result.is_err());
    assert_eq!(fs::read(&case.replay).unwrap(), b"replay-v1");
    assert_eq!(fs::read(&target).unwrap(), b"replay-v1");
    assert_eq!(case.records()[0]["items"][0]["canRestore"], false);
}

#[test]
fn validated_copy_stays_pinned_until_source_removal() {
    let case = setup();
    let target = case.replay.with_file_name("copy.SC2Replay");
    let replacing = target.clone();
    let elsewhere = target.with_file_name("elsewhere.SC2Replay");
    let attempted = std::rc::Rc::new(std::cell::Cell::new(false));
    let invoked = attempted.clone();
    let mut checks = 0;
    INJECT.with(|slot| {
        *slot.borrow_mut() = Some(Box::new(move |phase, _| {
            if phase == "game" {
                checks += 1;
                if checks == 3 {
                    invoked.set(true);
                    if fs::rename(&replacing, &elsewhere).is_ok() {
                        write(&replacing, b"replay-v1");
                    }
                }
            }
            Ok(())
        }));
    });
    let result = case.run(vec![
        change(&case.replay, None),
        change(&target, Some(b"replay-v1")),
    ]);
    reset();
    assert!(attempted.get());
    assert!(!target.with_file_name("elsewhere.SC2Replay").exists());
    let id = result.unwrap();
    assert!(!case.replay.exists());
    assert_eq!(fs::read(&target).unwrap(), b"replay-v1");
    case.undo(&id, 0, &target).unwrap();
    case.undo(&id, 1, &case.replay).unwrap();
}

#[test]
fn pending_identity_before_rename_does_not_authorize_a_later_copy() {
    let case = setup();
    let target = case.replay.with_file_name("pending.SC2Replay");
    interrupt("after_identity", 0);
    let result = case.run(vec![change(&target, Some(b"replay-v1"))]);
    reset();
    assert!(result.unwrap_err().contains("after_identity"));
    assert!(!target.exists());
    write(&target, b"replay-v1");
    let journal = case.records();
    assert_eq!(journal[0]["state"], "applying");
    assert_eq!(journal[0]["items"][0]["canRestore"], false);
    assert!(case
        .undo(journal[0]["id"].as_str().unwrap(), 0, &target)
        .is_err());
    assert_eq!(fs::read(&target).unwrap(), b"replay-v1");
}

#[test]
fn preview_and_pending_restore_reject_equal_content_replacements() {
    let case = setup();
    let id = case.run(vec![snapshot(&case.bank)]).unwrap();
    write(&case.bank, b"progress-v2");
    let select = || json!([{"index":0,"current":case.records()[0]["items"][0]["current"]}]);
    let stale = select();
    fs::rename(&case.bank, case.bank.with_file_name("second.SC2Bank")).unwrap();
    write(&case.bank, b"progress-v2");
    assert!(restore(&case.root, &case.storage, &id, &stale).is_err());
    let planned = restore_plan(&case.root, &case.storage, &id, &select()).unwrap();
    fs::rename(&case.bank, case.bank.with_file_name("third.SC2Bank")).unwrap();
    write(&case.bank, b"progress-v2");
    assert!(case.run(planned).is_err());
    assert_eq!(fs::read(&case.bank).unwrap(), b"progress-v2");
    assert_eq!(case.records().as_array().unwrap().len(), 1);
    case.undo(&id, 0, &case.bank).unwrap();
    assert_eq!(fs::read(&case.bank).unwrap(), b"progress-v1");
}

#[test]
fn legacy_journal_can_recreate_missing_files_but_not_destroy_current_ones() {
    let case = setup();
    let target = case.replay.with_file_name("renamed.SC2Replay");
    let id = case
        .run(vec![
            change(&case.replay, None),
            change(&target, Some(b"replay-v1")),
        ])
        .unwrap();
    let manifest_path = journal(&case.storage, &id, "json");
    let state_path = journal(&case.storage, &id, "state");
    let mut manifest: Value = serde_json::from_slice(&fs::read(&manifest_path).unwrap()).unwrap();
    let mut state: Value = serde_json::from_slice(&fs::read(&state_path).unwrap()).unwrap();
    state.as_object_mut().unwrap().remove("written");
    write(&state_path, &serde_json::to_vec(&state).unwrap());
    assert_eq!(case.records()[0]["state"], "corrupt");
    assert!(case.undo(&id, 0, &target).is_err());
    manifest["version"] = json!(2);
    for item in manifest["items"].as_array_mut().unwrap() {
        item.as_object_mut().unwrap().remove("before_id");
        item.as_object_mut().unwrap().remove("restored_from");
    }
    let serialized = serde_json::to_vec(&manifest).unwrap();
    state["manifest"] = json!(digest(&serialized));
    write(&manifest_path, &serialized);
    write(&state_path, &serde_json::to_vec(&state).unwrap());
    let history = case.records();
    assert_eq!(history[0]["items"][0]["canRestore"], false);
    assert_eq!(history[0]["items"][1]["canRestore"], true);
    assert!(case.undo(&id, 0, &target).is_err());
    case.undo(&id, 1, &case.replay).unwrap();
    assert_eq!(fs::read(&case.replay).unwrap(), b"replay-v1");
    assert_eq!(fs::read(&target).unwrap(), b"replay-v1");
}

#[test]
fn interrupted_replacement_recovers_but_later_edit_is_protected() {
    let case = setup();
    interrupt("after_commit", 0);
    assert!(case
        .run(vec![change(&case.bank, Some(b"replacement"))])
        .is_err());
    reset();
    let records = case.records();
    let id = records[0]["id"].as_str().unwrap();
    assert_eq!(records[0]["items"][0]["canRestore"], true);
    assert_eq!(load(&case.storage, id).unwrap().1.applied, 0);
    write(&case.bank, b"external");
    assert_eq!(case.records()[0]["items"][0]["canRestore"], false);
    assert!(case.undo(id, 0, &case.bank).is_err());
    assert_eq!(fs::read(&case.bank).unwrap(), b"external");
    write(&case.bank, b"replacement");
    case.undo(id, 0, &case.bank).unwrap();
    assert_eq!(fs::read(&case.bank).unwrap(), b"progress-v1");
}

#[test]
fn stale_preview_and_external_new_only_are_enforced() {
    let case = setup();
    let target = case._folder.path().join("导出/导出.SC2Replay");
    let stale = change(&case.bank, None);
    write(&case.bank, b"changed");
    assert!(case.run(vec![stale]).is_err());
    assert!(case.run(vec![change(&target, Some(b"new"))]).is_err());
    for invalid in [
        case.root.join("export.SC2Replay"),
        case.storage.join("file.SC2Replay"),
        target.with_extension("exe"),
    ] {
        assert!(case
            .run(vec![Change {
                external: true,
                ..change(&invalid, Some(b"new"))
            }])
            .is_err());
        assert!(!invalid.exists());
    }
    let export = Change {
        external: true,
        ..change(&target, Some(b"new"))
    };
    assert!(case.run(vec![export.clone(), export.clone()]).is_err());
    interrupt("game", 0);
    let id = case.run(vec![export.clone()]).unwrap();
    reset();
    assert_eq!(case.records()[0]["items"][0]["path"], "导出.SC2Replay");
    assert_eq!(case.records()[0]["items"][0]["canRestore"], false);
    assert!(case.undo(&id, 0, &target).is_err());
    assert!(case.run(vec![export]).is_err());
    assert!(case
        .run(vec![Change {
            external: true,
            ..change(&target, Some(b"different"))
        }])
        .is_err());
    assert_eq!(fs::read(&target).unwrap(), b"new");
}

#[test]
fn locked_targets_hardlinks_and_overlapping_storage_fail_closed() {
    let case = setup();
    let deletion = change(&case.replay, None);
    let locked = OpenOptions::new()
        .read(true)
        .share_mode(0)
        .open(&case.replay)
        .unwrap();
    assert!(case.run(vec![deletion.clone()]).is_err());
    drop(locked);
    let linked = case._folder.path().join("hardlink");
    fs::hard_link(&case.replay, &linked).unwrap();
    assert!(hash(&case.replay).is_err());
    assert!(case.run(vec![deletion]).is_err());
    assert_eq!(fs::read(linked).unwrap(), b"replay-v1");
    assert!(apply(
        &case.root,
        &case.root.join("data"),
        "test",
        vec![change(&case.bank, None)]
    )
    .is_err());
    assert!(!case.root.join("data").exists());
    let guard = OpenOptions::new()
        .read(true)
        .share_mode(0)
        .open(case.storage.join("transaction.lock"))
        .unwrap();
    assert!(case.run(vec![change(&case.bank, None)]).is_err());
    drop(guard);
    assert_eq!(fs::read(&case.bank).unwrap(), b"progress-v1");
}

#[test]
fn restore_rejects_wrong_root_changed_backup_and_corrupt_manifest() {
    let case = setup();
    let id = case.run(vec![change(&case.bank, Some(b"next"))]).unwrap();
    let other = case._folder.path().join("other");
    fs::create_dir(&other).unwrap();
    assert_eq!(
        history(&other, &case.storage).unwrap()[0]["items"][0]["canRestore"],
        false
    );
    assert!(restore(
        &other,
        &case.storage,
        &id,
        &json!([{"index":0,"current":null}])
    )
    .is_err());
    let original = case.original(&id, &case.bank);
    write(&original, b"tampered-v1");
    assert_eq!(case.records()[0]["items"][0]["canRestore"], false);
    assert!(case.undo(&id, 0, &case.bank).is_err());
    write(&journal(&case.storage, &id, "json"), b"{}");
    assert_eq!(case.records()[0]["state"], "corrupt");
    assert!(case.undo(&id, 0, &case.bank).is_err());
    assert_eq!(fs::read(&case.bank).unwrap(), b"next");
}

#[test]
fn only_single_account_profile_field_can_change_and_undo() {
    let case = setup();
    let config = case.account.join("Variables.txt");
    let profile_a = case.account.join("Hotkeys/A.SC2Hotkeys");
    let profile_b = case.account.join("Hotkeys/B.SC2Hotkeys");
    let initial = b"video=1\r\nhotkeyprofile = \"A.SC2Hotkeys\" ; note\r\n";
    write(&config, initial);
    write(&profile_a, b"[Hotkeys]\r\nAttack=A\r\n");
    write(&profile_b, b"[Hotkeys]\r\nAttack=B\r\n");
    let switched = crate::keys::make_default(initial, "B").unwrap();
    let invalid = String::from_utf8(switched.clone())
        .unwrap()
        .replace("video=1", "video=2");
    assert!(case
        .run(vec![change(&config, Some(invalid.as_bytes()))])
        .is_err());
    assert!(case
        .run(vec![change(
            &case.root.join("Variables.txt"),
            Some(&switched)
        )])
        .is_err());
    assert!(case.run(vec![change(&config, None)]).is_err());
    assert!(case.run(vec![change(&profile_a, None)]).is_err());
    assert!(case
        .run(vec![
            change(&config, Some(&switched)),
            change(&case.bank, None)
        ])
        .is_err());
    assert_eq!(fs::read(&config).unwrap(), initial);
    let id = case.run(vec![change(&config, Some(&switched))]).unwrap();
    assert_eq!(fs::read(&config).unwrap(), switched);
    assert!(case.run(vec![change(&profile_b, None)]).is_err());
    case.undo(&id, 0, &config).unwrap();
    assert_eq!(fs::read(config).unwrap(), initial);
}

#[test]
fn creating_and_moving_hotkeys_across_accounts_never_overwrites_existing_files() {
    let case = setup();
    let first = case.account.join("Hotkeys/第一.SC2Hotkeys");
    let second = case.root.join("Accounts/10002/Hotkeys/第一.SC2Hotkeys");
    let bytes = b"[Hotkeys]\nAttack=Q,W\nStop=\n";
    assert!(case.run(vec![change(&second, Some(bytes))]).is_err());
    fs::create_dir_all(case.root.join("Accounts/10002")).unwrap();
    case.run(vec![change(&first, Some(bytes))]).unwrap();
    let id = case
        .run(vec![change(&first, None), change(&second, Some(bytes))])
        .unwrap();
    assert!(!first.exists());
    assert_eq!(fs::read(&second).unwrap(), bytes);
    let selection = json!([{"index":0,"current":case.records()[0]["items"][0]["current"]},{"index":1,"current":null}]);
    restore(&case.root, &case.storage, &id, &selection).unwrap();
    assert_eq!(fs::read(first).unwrap(), bytes);
    assert!(!second.exists());
}

#[test]
fn only_recognized_game_sections_can_be_written() {
    let case = setup();
    for name in [
        "Accounts/10001/file.SC2Hotkeys",
        "Accounts/10001/Hotkeys/sub/test.SC2Hotkeys",
        "Accounts/10001/2-S2-3-0001/Banks/replay.SC2Replay",
        "Accounts/10001/not-a-profile/Replays/x.SC2Replay",
        "Accounts/10001/2-S2-3-0001/Saves/slot.exe",
        "Accounts/10001/Variables.txt",
        "Variables.txt",
        "Banks/prn.SC2Bank",
    ] {
        let path = case.root.join(name);
        assert!(
            case.run(vec![change(&path, Some(b"invalid"))]).is_err(),
            "{name}"
        );
        assert!(!path.exists());
    }
    for name in [
        "Accounts/10001/2-S2-3-0001/Saves/test.SC2Save",
        "Banks/root.SC2Bank",
    ] {
        let path = case.root.join(name);
        write(&path, b"original");
        let id = case.run(vec![snapshot(&path)]).unwrap();
        fs::remove_file(&path).unwrap();
        case.undo(&id, 0, &path).unwrap();
        assert_eq!(fs::read(path).unwrap(), b"original");
    }
}
