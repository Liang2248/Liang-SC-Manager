use liang_sc_manager::{desktop::Desktop, dialogs::Prompt, keys};
use serde_json::{json, Value};
use std::fs;

fn setup() -> (tempfile::TempDir, Desktop) {
    let space = tempfile::tempdir().unwrap();
    let app = fixture(&space, &space);
    (space, app)
}

fn split_setup() -> (tempfile::TempDir, tempfile::TempDir, Desktop) {
    let local = tempfile::tempdir().unwrap();
    let game = match std::env::var_os("LIANG_TEST_OTHER_VOLUME") {
        Some(parent) => {
            let parent = std::path::PathBuf::from(parent);
            liang_sc_manager::files::local(&parent, false).unwrap();
            let game = tempfile::tempdir_in(parent).unwrap();
            let probe = game.path().join("probe.tmp");
            fs::write(&probe, b"volume check").unwrap();
            let result = fs::rename(&probe, local.path().join("probe.tmp"));
            assert_eq!(
                result
                    .expect_err("LIANG_TEST_OTHER_VOLUME must be on another volume")
                    .raw_os_error(),
                Some(windows_sys::Win32::Foundation::ERROR_NOT_SAME_DEVICE as i32)
            );
            game
        }
        None => tempfile::tempdir().unwrap(),
    };
    let app = fixture(&game, &local);
    (game, local, app)
}

fn fixture(space: &tempfile::TempDir, local: &tempfile::TempDir) -> Desktop {
    let root = space.path().join("测试资料 SC2");
    for account in ["11110001", "22220002"] {
        let user = root.join("Accounts").join(account);
        fs::create_dir_all(user.join("Hotkeys")).unwrap();
        fs::write(
            user.join("Variables.txt"),
            b"volume=17\r\nhotkeyprofile=Base\r\n",
        )
        .unwrap();
        fs::write(
            user.join("Hotkeys/Base.SC2Hotkeys"),
            b"[Settings]\r\n[Hotkeys]\r\nTargetChoose=LeftMouseButton,Q\r\n[Commands]\r\n",
        )
        .unwrap();
        let role = user.join("5-S2-1-1234");
        fs::create_dir_all(role.join("Banks/作者 A")).unwrap();
        fs::write(role.join("Banks/作者 A/Story.SC2Bank"), b"initial").unwrap();
        fs::create_dir_all(role.join("Replays/Multiplayer")).unwrap();
        fs::write(role.join("Replays/Multiplayer/训练.SC2Replay"), b"demo").unwrap();
    }
    Desktop::new(local.path().join("local"), Some(root), false).unwrap()
}

#[test]
fn scan_tracks_moved_install_and_preserves_documents_and_profile_boundaries() {
    let (space, mut app) = setup();
    let root = space.path().join("测试资料 SC2");
    let owner = root.join("Accounts/11110001");
    for profile in ["5-S2-1-7890", "2-S2-1-3333", "42-S2-1-4444"] {
        fs::create_dir_all(owner.join(profile)).unwrap();
    }
    for relative in [
        "Banks/Story.SC2Bank",
        "Accounts/11110001/5-S2-1-1234/Banks/Story.SC2Bank",
        "Accounts/11110001/5-S2-1-1234/Banks/backup/Story.SC2Bank",
        "Accounts/11110001/5-S2-1-1234/Saves/Story.SC2Save",
        "Accounts/11110001/5-S2-1-7890/Banks/作者 A/Story.SC2Bank",
    ] {
        let path = root.join(relative);
        fs::create_dir_all(path.parent().unwrap()).unwrap();
        fs::write(path, b"fixture").unwrap();
    }
    let data = app.dispatch("bootstrap", &json!({})).unwrap();
    assert_eq!(data["installed"], false);
    let profiles = data["profiles"].as_array().unwrap();
    assert_eq!(profiles.len(), 5);
    assert!(profiles
        .iter()
        .any(|row| row["region"] == "地区 42" && row["count"] == 0));
    assert!(profiles
        .iter()
        .any(|row| row["region"] == "欧服" && row["count"] == 0));
    let saves = data["saves"].as_array().unwrap();
    assert_eq!(saves.len(), 7);
    for (kind, count) in [
        ("地图进度", 3),
        ("本机共享", 1),
        ("游戏备份", 1),
        ("角色进度", 1),
        ("游戏存档", 1),
    ] {
        assert_eq!(
            saves.iter().filter(|row| row["kind"] == kind).count(),
            count
        );
    }
    let install = space.path().join("合成安装目录");
    fs::create_dir_all(install.join("Versions/Base1234")).unwrap();
    fs::create_dir_all(install.join("SC2Data")).unwrap();
    fs::write(install.join("StarCraft II.exe"), b"not executable").unwrap();
    let executable = install.join("Versions/Base1234/SC2_x64.exe");
    fs::write(&executable, b"not executable").unwrap();
    fs::write(
        root.join("ExecuteInfo.txt"),
        format!("executable = \"{}\"\r\n", executable.display()),
    )
    .unwrap();
    let detected = app.dispatch("snapshot", &json!({})).unwrap();
    assert_eq!(detected["installed"], true);
    assert_eq!(detected["install"], json!(install));
    let moved = space.path().join("新的位置");
    fs::rename(install, &moved).unwrap();
    assert_eq!(
        app.dispatch("snapshot", &json!({})).unwrap()["installed"],
        false
    );
    fs::write(
        root.join("ExecuteInfo.txt"),
        format!(
            "executable = {}\r\n",
            moved.join("StarCraft II.exe").display()
        ),
    )
    .unwrap();
    let next = app.dispatch("snapshot", &json!({})).unwrap();
    assert_eq!(next["installed"], true);
    assert_eq!(next["install"], json!(moved));
    assert_eq!(next["profiles"], data["profiles"]);
    let saves_by_id = |snapshot: &Value| {
        let mut entries = snapshot["saves"].as_array().unwrap().clone();
        entries.sort_by_key(|entry| entry["id"].as_str().unwrap().to_owned());
        entries
    };
    assert_eq!(saves_by_id(&next), saves_by_id(&data));
}

#[test]
fn scan_skips_junction_and_rechecks_bank_location_before_backup() {
    let (space, mut app) = setup();
    let folder = space
        .path()
        .join("测试资料 SC2/Accounts/11110001/5-S2-1-1234/Banks/作者 A");
    let outside = space.path().join("资料根以外");
    let before = app.dispatch("bootstrap", &json!({})).unwrap();
    let slot = before["saves"]
        .as_array()
        .unwrap()
        .iter()
        .find(|row| row["account"] == "11110001")
        .unwrap();
    let request = json!({"operation":"backup","confirmed":true,"ids":[slot["id"]]});
    fs::rename(&folder, &outside).unwrap();
    let status = std::process::Command::new("powershell.exe")
        .args(["-NoProfile", "-NonInteractive", "-Command",
            "$ErrorActionPreference='Stop'; New-Item -ItemType Junction -Path $env:LIANG_TEST_LINK -Target $env:LIANG_TEST_TARGET | Out-Null"])
        .env("LIANG_TEST_LINK", &folder)
        .env("LIANG_TEST_TARGET", &outside)
        .status().unwrap();
    assert!(status.success());
    assert_eq!(fs::read(folder.join("Story.SC2Bank")).unwrap(), b"initial");
    assert!(app.dispatch("fileAction", &request).is_err());
    assert_eq!(app.dispatch("history", &json!({})).unwrap(), json!([]));
    let skipped = app.dispatch("snapshot", &json!({})).unwrap();
    assert_eq!(skipped["skipped"], 1);
    assert_eq!(skipped["saves"].as_array().unwrap().len(), 1);
    assert_eq!(skipped["saves"][0]["account"], "22220002");
    fs::remove_dir(&folder).unwrap();
    assert_eq!(fs::read(outside.join("Story.SC2Bank")).unwrap(), b"initial");
    fs::rename(&outside, &folder).unwrap();
    let restored = app.dispatch("snapshot", &json!({})).unwrap();
    assert_eq!(restored["skipped"], 0);
    assert_eq!(restored["saves"].as_array().unwrap().len(), 2);
    app.dispatch("fileAction", &request).unwrap();
}

#[test]
fn scan_long_unicode_paths_respects_depth_limit_across_ten_rescans() {
    let (space, mut app) = setup();
    let mut folder = space
        .path()
        .join("测试资料 SC2/Accounts/11110001/5-S2-1-1234/Replays");
    while folder.components().count() < 64 {
        folder.push("录像 目录");
    }
    let deeper = folder.join("过深");
    fs::create_dir_all(&deeper).unwrap();
    let visible = folder.join("边界.SC2Replay");
    let hidden = deeper.join("不索引.SC2Replay");
    assert!(visible.to_str().unwrap().encode_utf16().count() > 260);
    fs::write(&visible, b"included").unwrap();
    fs::write(&hidden, b"excluded").unwrap();
    let check = |data: &Value| {
        assert_eq!(data["skipped"], 1);
        let rows = data["replays"].as_array().unwrap();
        assert_eq!(rows.len(), 3);
        assert!(!rows.iter().any(|row| row["name"] == "不索引.SC2Replay"));
        let row = rows
            .iter()
            .find(|row| row["name"] == "边界.SC2Replay")
            .unwrap();
        assert_eq!(row["account"], "11110001");
        assert_eq!(std::path::Path::new(row["path"].as_str().unwrap()), visible);
        row["id"].as_str().unwrap().to_owned()
    };
    let id = check(&app.dispatch("bootstrap", &json!({})).unwrap());
    for _ in 0..10 {
        assert_eq!(check(&app.dispatch("snapshot", &json!({})).unwrap()), id);
    }
    assert_eq!(fs::read(visible).unwrap(), b"included");
    assert_eq!(fs::read(hidden).unwrap(), b"excluded");
}

#[test]
fn copy_rename_move_delete_and_undo_hotkeys_across_accounts() {
    let (space, mut app) = setup();
    app.dispatch("bootstrap", &json!({})).unwrap();
    let accounts = space.path().join("测试资料 SC2/Accounts");
    let first = accounts.join("11110001/Hotkeys");
    let second = accounts.join("22220002/Hotkeys");
    let bytes = fs::read(first.join("Base.SC2Hotkeys")).unwrap();
    let mut request = json!({"account":"11110001","name":"Base","targetAccount":"22220002","target":"Base","operation":"copy","confirmed":true});
    request["hash"] = app.dispatch("keysView", &request).unwrap()["hash"].clone();
    assert!(app.dispatch("keysAction", &request).is_err());
    request["target"] = json!("快速施法 副本");
    app.dispatch("keysAction", &request).unwrap();
    let copy = second.join("快速施法 副本.SC2Hotkeys");
    assert_eq!(fs::read(&copy).unwrap(), bytes);
    request["account"] = json!("22220002");
    request["name"] = request["target"].clone();
    request["operation"] = json!("rename");
    request["target"] = json!("个人方案");
    app.dispatch("keysAction", &request).unwrap();
    assert!(!copy.exists());
    let renamed = second.join("个人方案.SC2Hotkeys");
    assert_eq!(fs::read(&renamed).unwrap(), bytes);
    request["targetAccount"] = json!("11110001");
    request["name"] = request["target"].clone();
    request["operation"] = json!("move");
    app.dispatch("keysAction", &request).unwrap();
    let moved = first.join("个人方案.SC2Hotkeys");
    assert!(!renamed.exists());
    assert_eq!(fs::read(&moved).unwrap(), bytes);
    request["account"] = json!("11110001");
    request["operation"] = json!("delete");
    app.dispatch("keysAction", &request).unwrap();
    assert!(!moved.exists());
    let history = app.dispatch("history", &json!({})).unwrap();
    assert_eq!(history.as_array().unwrap().len(), 4);
    undo_all(&mut app, &history[0]["id"]);
    assert_eq!(fs::read(&moved).unwrap(), bytes);
    undo_all(&mut app, &history[1]["id"]);
    assert!(!moved.exists());
    assert_eq!(fs::read(&renamed).unwrap(), bytes);
    undo_all(&mut app, &history[2]["id"]);
    assert!(!renamed.exists());
    assert_eq!(fs::read(&copy).unwrap(), bytes);
    undo_all(&mut app, &history[3]["id"]);
    assert!(!copy.exists());
    for folder in [first, second] {
        assert_eq!(fs::read(folder.join("Base.SC2Hotkeys")).unwrap(), bytes);
        assert_eq!(fs::read_dir(folder).unwrap().count(), 1);
    }
}

#[test]
fn template_to_account_default_and_undo_preserves_other_account() {
    let (space, mut app) = setup();
    let data = app.dispatch("bootstrap", &json!({})).unwrap();
    assert_eq!(data["profiles"].as_array().unwrap().len(), 2);
    let first = space
        .path()
        .join("测试资料 SC2/Accounts/11110001/Variables.txt");
    let second = space
        .path()
        .join("测试资料 SC2/Accounts/22220002/Variables.txt");
    let original = fs::read(&first).unwrap();
    let mut rapid = vec!["LeftMouseButton".to_string(), "E".to_string()];
    rapid.extend(
        ('A'..='Z')
            .filter(|key| *key != 'E')
            .map(|key| key.to_string()),
    );
    let mut args = json!({"account":"11110001","name":"","preset":"standard","target":"快速施法","changes":{"TargetChoose":rapid}});
    assert!(app.dispatch("keysSave", &args).is_err());
    args["confirmed"] = json!(true);
    app.dispatch("keysSave", &args).unwrap();
    assert!(app.dispatch("keysSave", &args).is_err());
    let request = json!({"account":"11110001","name":"快速施法","preset":""});
    let model = app.dispatch("keysView", &request).unwrap();
    let choose = model["commands"]
        .as_array()
        .unwrap()
        .iter()
        .find(|row| row["id"] == "TargetChoose")
        .unwrap();
    assert_eq!(choose["keys"], json!(rapid));
    let mut edit = json!({"account":"11110001","name":"快速施法","operation":"default","hash":model["hash"],"confirmed":true});
    app.dispatch("keysAction", &edit).unwrap();
    assert_eq!(
        keys::current(&fs::read(&first).unwrap()).as_deref(),
        Some("快速施法")
    );
    edit["operation"] = json!("delete");
    assert!(app.dispatch("keysAction", &edit).is_err());
    let history = app.dispatch("history", &json!({})).unwrap();
    let item = &history[0]["items"][0];
    assert_eq!(item["canRestore"], true);
    app.dispatch("restore",&json!({"confirmed":true,"id":history[0]["id"],"selection":[{"index":0,"current":item["current"]}]})).unwrap();
    assert_eq!(fs::read(first).unwrap(), original);
    assert_eq!(fs::read(second).unwrap(), original);
}

#[test]
fn bank_backup_and_intervening_progress_are_both_recoverable() {
    let (_space, mut app) = setup();
    let index = app.dispatch("bootstrap", &json!({})).unwrap();
    let file = &index["saves"][0];
    let path = file["path"].as_str().unwrap();
    let args = json!({"operation":"backup","ids":[file["id"]],"confirmed":true});
    app.dispatch("fileAction", &args).unwrap();
    fs::write(path, b"next").unwrap();
    for expected in [b"initial".as_slice(), b"next".as_slice()] {
        let records = app.dispatch("history", &json!({})).unwrap();
        let version = &records[0];
        let current = &version["items"][0]["current"];
        let mut choice = json!({"id":version["id"],"selection":[{"index":0,"current":current}]});
        assert!(app.dispatch("restore", &choice).is_err());
        choice["confirmed"] = Value::Bool(true);
        app.dispatch("restore", &choice).unwrap();
        assert_eq!(fs::read(path).unwrap(), expected);
    }
    assert_eq!(
        fs::read(index["saves"][1]["path"].as_str().unwrap()).unwrap(),
        b"initial"
    );
}

#[test]
fn separate_storage_bank_restore_requires_intact_backup_and_preserves_new_progress() {
    let (game, local, mut app) = split_setup();
    let root = game.path().join("测试资料 SC2");
    let storage = local.path().join("local");
    let data = app.dispatch("bootstrap", &json!({})).unwrap();
    let slot = &data["saves"][0];
    let path = std::path::Path::new(slot["path"].as_str().unwrap());
    let other = data["saves"][1]["path"].as_str().unwrap();
    let receipt = app
        .dispatch(
            "fileAction",
            &json!({"operation":"backup","confirmed":true,"ids":[slot["id"]]}),
        )
        .unwrap();
    let original = storage
        .join("backups")
        .join(receipt["id"].as_str().unwrap())
        .join(path.strip_prefix(&root).unwrap());
    assert_eq!(fs::read(&original).unwrap(), b"initial");
    fs::write(path, b"new progress").unwrap();
    drop(app);
    let mut app = Desktop::new(storage, Some(root), false).unwrap();
    app.dispatch("bootstrap", &json!({})).unwrap();
    let preview = app.dispatch("history", &json!({})).unwrap();
    let item = &preview[0]["items"][0];
    assert_eq!(item["canRestore"], true);
    let request = json!({"confirmed":true,"id":receipt["id"],"selection":[{"index":0,"current":item["current"]}]});
    let held = local.path().join("暂存备份");
    fs::rename(&original, &held).unwrap();
    assert!(app.dispatch("restore", &request).is_err());
    assert_eq!(fs::read(path).unwrap(), b"new progress");
    fs::write(&original, b"altered").unwrap();
    assert!(app.dispatch("restore", &request).is_err());
    let protected = app.dispatch("history", &json!({})).unwrap();
    assert_eq!(protected.as_array().unwrap().len(), 1);
    assert_eq!(protected[0]["items"][0]["canRestore"], false);
    assert_eq!(fs::read(path).unwrap(), b"new progress");
    fs::remove_file(&original).unwrap();
    fs::rename(&held, &original).unwrap();
    let restored = undo_all(&mut app, &receipt["id"]);
    assert_eq!(fs::read(path).unwrap(), b"initial");
    undo_all(&mut app, &restored["id"]);
    assert_eq!(fs::read(path).unwrap(), b"new progress");
    assert_eq!(fs::read(other).unwrap(), b"initial");
}

#[test]
fn replay_management_checks_content_and_persists_annotations() {
    let (_space, mut app) = setup();
    let index = app.dispatch("bootstrap", &json!({})).unwrap();
    let rows = &index["replays"];
    let first = rows[0]["id"].as_str().unwrap();
    let ids = json!({"ids":[first,rows[1]["id"]]});
    assert_eq!(
        app.dispatch("duplicates", &ids)
            .unwrap()
            .as_array()
            .unwrap()
            .len(),
        2
    );
    app.dispatch(
        "preferences",
        &json!({"changes":{"marks":{(first):{"star":true,"text":"收藏的训练"}}}}),
    )
    .unwrap();
    let mut change =
        json!({"operation":"rename","target":"../invalid","ids":[first],"confirmed":true});
    assert!(app.dispatch("fileAction", &change).is_err());
    change["target"] = json!("新名字");
    app.dispatch("fileAction", &change).unwrap();
    let updated = app
        .dispatch("resetCache", &json!({"confirmed":true}))
        .unwrap();
    let renamed = updated["replays"]
        .as_array()
        .unwrap()
        .iter()
        .find(|row| row["name"] == "新名字.SC2Replay")
        .unwrap();
    assert_eq!(
        updated["prefs"]["marks"][renamed["id"].as_str().unwrap()]["star"],
        true
    );
    assert!(app.dispatch("play", &json!({"id":renamed["id"]})).is_err());
}

#[test]
fn readonly_progress_is_not_offered_until_it_can_be_restored() {
    let (_space, mut app) = setup();
    let index = app.dispatch("bootstrap", &json!({})).unwrap();
    let save = &index["saves"][0];
    let path = save["path"].as_str().unwrap();
    app.dispatch(
        "fileAction",
        &json!({"operation":"backup","ids":[save["id"]],"confirmed":true}),
    )
    .unwrap();
    fs::write(path, b"later").unwrap();
    let original = fs::metadata(path).unwrap().permissions();
    let mut protected = original.clone();
    protected.set_readonly(true);
    fs::set_permissions(path, protected).unwrap();
    let history = app.dispatch("history", &json!({})).unwrap();
    fs::set_permissions(path, original).unwrap();
    let item = &history[0]["items"][0];
    assert_eq!(item["canRestore"], false);
    assert!(item["status"].as_str().unwrap().contains("只读"));
    assert_eq!(fs::read(path).unwrap(), b"later");
    undo_all(&mut app, &history[0]["id"]);
    assert_eq!(fs::read(path).unwrap(), b"initial");
}

fn undo_all(app: &mut Desktop, id: &Value) -> Value {
    let history = app.dispatch("history", &json!({})).unwrap();
    let record = history
        .as_array()
        .unwrap()
        .iter()
        .find(|item| &item["id"] == id)
        .unwrap();
    let selection: Vec<_> = record["items"]
        .as_array()
        .unwrap()
        .iter()
        .enumerate()
        .rev()
        .map(|(index, item)| {
            assert_eq!(item["canRestore"], true, "{}", item["status"]);
            json!({"index":index,"current":item["current"]})
        })
        .collect();
    app.dispatch(
        "restore",
        &json!({"id":id,"selection":selection,"confirmed":true}),
    )
    .unwrap()
}

#[test]
fn replay_moves_and_undo_follow_exact_file_not_equal_bytes_or_reused_path() {
    let (space, mut app) = setup();
    let data = app.dispatch("bootstrap", &json!({})).unwrap();
    let rows = data["replays"].as_array().unwrap();
    let ids: Vec<_> = rows.iter().map(|row| row["id"].as_str().unwrap()).collect();
    let mut marks = json!({});
    let mut links = json!({});
    for row in rows {
        let save = data["saves"]
            .as_array()
            .unwrap()
            .iter()
            .find(|item| item["account"] == row["account"])
            .unwrap();
        marks[row["id"].as_str().unwrap()] = json!({"star":true,"text":row["account"]});
        links[save["id"].as_str().unwrap()] =
            json!({"map":"训练","replayId":row["id"],"excluded":["另一张地图"]});
    }
    app.dispatch(
        "preferences",
        &json!({"changes":{"marks":marks,"links":links}}),
    )
    .unwrap();
    let moved = app
        .dispatch(
            "fileAction",
            &json!({"ids":ids,"operation":"move","target":"收藏夹","confirmed":true}),
        )
        .unwrap();
    drop(app);
    let mut app = Desktop::new(
        space.path().join("local"),
        Some(space.path().join("测试资料 SC2")),
        false,
    )
    .unwrap();
    let changed = app.dispatch("bootstrap", &json!({})).unwrap();
    let mut updated = changed["prefs"]["marks"].clone();
    for row in changed["replays"].as_array().unwrap() {
        let id = row["id"].as_str().unwrap();
        let save = data["saves"]
            .as_array()
            .unwrap()
            .iter()
            .find(|item| item["account"] == row["account"])
            .unwrap();
        assert_eq!(row["folder"], "收藏夹");
        assert_eq!(updated[id]["text"], row["account"]);
        assert_eq!(
            changed["prefs"]["links"][save["id"].as_str().unwrap()]["replayId"],
            id
        );
        updated[id]["text"] = json!(format!("编辑后 {}", row["account"]));
    }
    assert_eq!(updated.as_object().unwrap().len(), 2);
    app.dispatch("preferences", &json!({"changes":{"marks":updated}}))
        .unwrap();
    let reused = rows[0]["path"].as_str().unwrap();
    fs::write(reused, b"another replay").unwrap();
    let snapshot = app.dispatch("snapshot", &json!({})).unwrap();
    assert!(snapshot["prefs"]["marks"][ids[0]].is_null());
    fs::remove_file(reused).unwrap();
    let undone = undo_all(&mut app, &moved["id"]);
    let original = app
        .dispatch("resetCache", &json!({"confirmed":true}))
        .unwrap();
    assert_eq!(original["prefs"]["links"], links);
    assert_eq!(original["prefs"]["marks"].as_object().unwrap().len(), 2);
    for row in rows {
        assert_eq!(
            original["prefs"]["marks"][row["id"].as_str().unwrap()]["text"],
            format!("编辑后 {}", row["account"])
        );
    }
    undo_all(&mut app, &undone["id"]);
    let again = app.dispatch("snapshot", &json!({})).unwrap();
    assert_eq!(again["prefs"]["marks"], updated);
    assert_eq!(again["prefs"]["links"], changed["prefs"]["links"]);
}

#[test]
fn partial_replay_undo_does_not_transfer_notes_to_a_different_file() {
    for restore_original in [true, false] {
        let (_space, mut app) = setup();
        let index = app.dispatch("bootstrap", &json!({})).unwrap();
        let row = &index["replays"][0];
        let id = row["id"].as_str().unwrap();
        let original = row["path"].as_str().unwrap();
        let note = json!({"star":true,"text":"这局训练"});
        app.dispatch("preferences",&json!({"changes":{"marks":{(id):note},"links":{"manual":{"map":"训练","replayId":id}}}})).unwrap();
        let receipt = app
            .dispatch(
                "fileAction",
                &json!({"confirmed":true,"operation":"rename","target":"复盘","ids":[id]}),
            )
            .unwrap();
        let updated = app.dispatch("snapshot", &json!({})).unwrap();
        let renamed = updated["replays"]
            .as_array()
            .unwrap()
            .iter()
            .find(|item| item["name"] == "复盘.SC2Replay")
            .unwrap()["id"]
            .as_str()
            .unwrap();
        if !restore_original {
            fs::write(original, b"unrelated new file").unwrap();
        }
        let history = app.dispatch("history", &json!({})).unwrap();
        let items = history[0]["items"].as_array().unwrap();
        let selected_name = if restore_original {
            "训练.SC2Replay"
        } else {
            "复盘.SC2Replay"
        };
        let index = items
            .iter()
            .position(|item| item["path"].as_str().unwrap().ends_with(selected_name))
            .unwrap();
        assert_eq!(items[index]["canRestore"], true);
        let partial = app.dispatch("restore",&json!({"confirmed":true,"id":receipt["id"],"selection":[{"index":index,"current":items[index]["current"]}]})).unwrap();
        let result = app.dispatch("snapshot", &json!({})).unwrap();
        assert!(result["prefs"]["marks"][id].is_null());
        assert_ne!(result["prefs"]["links"]["manual"]["replayId"], id);
        if restore_original {
            assert_eq!(result["prefs"]["marks"][renamed], note);
            assert_eq!(result["prefs"]["links"]["manual"]["replayId"], renamed);
        } else {
            assert_eq!(fs::read(original).unwrap(), b"unrelated new file");
            assert!(result["prefs"]["marks"][renamed].is_null());
        }
        undo_all(&mut app, &partial["id"]);
        let restored = app.dispatch("snapshot", &json!({})).unwrap();
        assert_eq!(restored["prefs"]["marks"][renamed], note);
        assert_eq!(restored["prefs"]["links"]["manual"]["replayId"], renamed);
    }
}

#[test]
fn replay_old_rename_cannot_delete_a_new_occupant_with_identical_bytes() {
    let (space, mut app) = setup();
    let folder = space
        .path()
        .join("测试资料 SC2/Accounts/11110001/5-S2-1-1234/Replays/Multiplayer");
    fs::write(folder.join("另一局.SC2Replay"), b"demo").unwrap();
    let snapshot = app.dispatch("bootstrap", &json!({})).unwrap();
    let find_id = |snapshot: &Value, name: &str| {
        snapshot["replays"]
            .as_array()
            .unwrap()
            .iter()
            .find(|entry| entry["account"] == "11110001" && entry["name"] == name)
            .unwrap()["id"]
            .as_str()
            .unwrap()
            .to_owned()
    };
    let first = find_id(&snapshot, "训练.SC2Replay");
    let second = find_id(&snapshot, "另一局.SC2Replay");
    app.dispatch("preferences", &json!({"changes":{
        "marks":{(first.clone()):{"text":"第一场"},(second.clone()):{"text":"第二场"}},
        "links":{"save-first":{"map":"同地图","replayId":first},"save-second":{"map":"同地图","replayId":second}}
    }})).unwrap();
    let rename = |app: &mut Desktop, source: &str, target: &str| {
        app.dispatch(
            "fileAction",
            &json!({"operation":"rename","confirmed":true,"ids":[source],"target":target}),
        )
        .unwrap()
    };
    let oldest = rename(&mut app, &first, "复盘");
    let preview = app.dispatch("history", &json!({})).unwrap();
    let items = preview[0]["items"].as_array().unwrap();
    let stale: Vec<_> = items
        .iter()
        .enumerate()
        .map(|(index, item)| json!({"index":index,"current":item["current"]}))
        .collect();
    let target_index = items
        .iter()
        .position(|item| item["path"].as_str().unwrap().ends_with("复盘.SC2Replay"))
        .unwrap();
    assert_eq!(items[target_index]["canRestore"], true);
    let changed = app.dispatch("snapshot", &json!({})).unwrap();
    let shared = find_id(&changed, "复盘.SC2Replay");
    let later = rename(&mut app, &shared, "第一场终点");
    app.dispatch("snapshot", &json!({})).unwrap();
    let newest = rename(&mut app, &second, "复盘");
    drop(app);
    let mut reopened = Desktop::new(
        space.path().join("local"),
        Some(space.path().join("测试资料 SC2")),
        false,
    )
    .unwrap();
    let before = reopened.dispatch("bootstrap", &json!({})).unwrap();
    let request = json!({"confirmed":true,"id":oldest["id"],"selection":stale});
    let attempted = reopened.dispatch("restore", &request);
    assert!(
        attempted.is_err(),
        "old history must not remove a different replay with the same digest"
    );
    let history = reopened.dispatch("history", &json!({})).unwrap();
    let record = history
        .as_array()
        .unwrap()
        .iter()
        .find(|entry| entry["id"] == oldest["id"])
        .unwrap();
    assert_eq!(record["items"][target_index]["canRestore"], false);
    assert_eq!(history.as_array().unwrap().len(), 3);
    assert_eq!(fs::read(folder.join("复盘.SC2Replay")).unwrap(), b"demo");
    assert!(!folder.join("训练.SC2Replay").exists());
    let after = reopened.dispatch("snapshot", &json!({})).unwrap();
    assert_eq!(after["prefs"], before["prefs"]);
    assert_eq!(after["prefs"]["marks"][&shared]["text"], "第二场");
    assert_eq!(after["prefs"]["links"]["save-second"]["replayId"], shared);
    undo_all(&mut reopened, &newest["id"]);
    undo_all(&mut reopened, &later["id"]);
    undo_all(&mut reopened, &oldest["id"]);
    let final_state = reopened.dispatch("snapshot", &json!({})).unwrap();
    assert_eq!(final_state["prefs"]["marks"][&first]["text"], "第一场");
    assert_eq!(final_state["prefs"]["marks"][&second]["text"], "第二场");
    assert_eq!(
        final_state["prefs"]["links"]["save-first"]["replayId"],
        first
    );
    assert_eq!(
        final_state["prefs"]["links"]["save-second"]["replayId"],
        second
    );
}

#[test]
fn replay_old_rename_rejects_external_same_content_file_replacement() {
    let (_space, mut app) = setup();
    let data = app.dispatch("bootstrap", &json!({})).unwrap();
    let entry = &data["replays"][0];
    let original = std::path::Path::new(entry["path"].as_str().unwrap());
    let target = original.with_file_name("复盘.SC2Replay");
    let receipt = app
        .dispatch(
            "fileAction",
            &json!({"operation":"rename","confirmed":true,"ids":[entry["id"]],"target":"复盘"}),
        )
        .unwrap();
    let history = app.dispatch("history", &json!({})).unwrap();
    let items = history[0]["items"].as_array().unwrap();
    let index = items
        .iter()
        .position(|item| item["current"].is_string())
        .unwrap();
    let request = json!({"confirmed":true,"id":receipt["id"],"selection":[{"index":index,"current":items[index]["current"]}]});
    fs::rename(&target, original.with_file_name("移至别处.SC2Replay")).unwrap();
    fs::write(&target, b"demo").unwrap();
    assert!(
        app.dispatch("restore", &request).is_err(),
        "old restore must reject replaced file identity"
    );
    assert_eq!(fs::read(&target).unwrap(), b"demo");
    let history = app.dispatch("history", &json!({})).unwrap();
    assert_eq!(history[0]["items"][index]["canRestore"], false);
}

#[test]
fn replay_archive_earlier_receipt_recovers_latest_notes_after_repeated_removal() {
    let (space, mut app) = setup();
    let snapshot = app.dispatch("bootstrap", &json!({})).unwrap();
    let row = &snapshot["replays"][0];
    let id = row["id"].as_str().unwrap();
    let path = row["path"].as_str().unwrap();
    let links = json!({"save":{"map":"训练","replayId":id,"excluded":["其他地图"]}});
    let other_id = snapshot["replays"][1]["id"].as_str().unwrap();
    let latest =
        json!({(id):{"star":true,"text":"重新标注的训练"},(other_id):{"text":"另一个账号"}});
    let archive = json!({"operation":"archive","confirmed":true,"ids":[id]});
    app.dispatch(
        "preferences",
        &json!({"changes":{"marks":{(id):{"text":"初次标注"}},"links":links}}),
    )
    .unwrap();
    let first = app.dispatch("fileAction", &archive).unwrap();
    undo_all(&mut app, &first["id"]);
    app.dispatch("snapshot", &json!({})).unwrap();
    app.dispatch("preferences", &json!({"changes":{"marks":latest}}))
        .unwrap();
    let second = app.dispatch("fileAction", &archive).unwrap();
    assert_ne!(first["id"], second["id"]);
    drop(app);
    let mut reopened = Desktop::new(
        space.path().join("local"),
        Some(space.path().join("测试资料 SC2")),
        false,
    )
    .unwrap();
    reopened.dispatch("bootstrap", &json!({})).unwrap();
    let restored = undo_all(&mut reopened, &first["id"]);
    let result = reopened
        .dispatch("resetCache", &json!({"confirmed":true}))
        .unwrap();
    assert_eq!(fs::read(path).unwrap(), b"demo");
    assert_eq!(
        result["prefs"]["marks"], latest,
        "latest notes must follow the restored recording"
    );
    assert_eq!(result["prefs"]["links"], links);
    undo_all(&mut reopened, &restored["id"]);
    undo_all(&mut reopened, &second["id"]);
    let again = reopened.dispatch("snapshot", &json!({})).unwrap();
    assert_eq!(again["prefs"]["marks"], latest);
    assert_eq!(again["prefs"]["links"], links);
}

#[test]
fn replay_archive_distinguishes_different_recordings_at_the_same_path() {
    let (_space, mut app) = setup();
    let data = app.dispatch("bootstrap", &json!({})).unwrap();
    let row = &data["replays"][0];
    let id = row["id"].as_str().unwrap();
    let path = row["path"].as_str().unwrap();
    let archive = json!({"operation":"archive","confirmed":true,"ids":[id]});
    app.dispatch("preferences", &json!({"changes":{"marks":{(id):{"text":"旧场次"}},"links":{"save":{"map":"训练","replayId":id}}}})).unwrap();
    let first = app.dispatch("fileAction", &archive).unwrap();
    fs::write(path, b"next").unwrap();
    let other = app.dispatch("snapshot", &json!({})).unwrap();
    let mut marks = other["prefs"]["marks"].clone();
    assert!(marks[id].is_null());
    marks[id] = json!({"text":"新场次"});
    app.dispatch("preferences", &json!({"changes":{"marks":marks}}))
        .unwrap();
    let second = app.dispatch("fileAction", &archive).unwrap();
    let back = undo_all(&mut app, &first["id"]);
    let old = app.dispatch("snapshot", &json!({})).unwrap();
    assert_eq!(fs::read(path).unwrap(), b"demo");
    assert_eq!(old["prefs"]["marks"][id]["text"], "旧场次");
    assert_eq!(old["prefs"]["links"]["save"]["replayId"], id);
    undo_all(&mut app, &back["id"]);
    undo_all(&mut app, &second["id"]);
    let new = app.dispatch("snapshot", &json!({})).unwrap();
    assert_eq!(fs::read(path).unwrap(), b"next");
    assert_eq!(new["prefs"]["marks"][id]["text"], "新场次");
    assert_ne!(new["prefs"]["links"]["save"]["replayId"], id);
}

#[test]
fn replay_archive_keeps_separate_notes_for_identical_files_reusing_one_path() {
    let (space, mut app) = setup();
    let folder = space
        .path()
        .join("测试资料 SC2/Accounts/11110001/5-S2-1-1234/Replays/Multiplayer");
    fs::write(folder.join("第二局.SC2Replay"), b"demo").unwrap();
    let initial = app.dispatch("bootstrap", &json!({})).unwrap();
    let replay = |name: &str| {
        initial["replays"]
            .as_array()
            .unwrap()
            .iter()
            .find(|row| row["account"] == "11110001" && row["name"] == name)
            .unwrap()["id"]
            .as_str()
            .unwrap()
            .to_owned()
    };
    let first = replay("训练.SC2Replay");
    let second = replay("第二局.SC2Replay");
    let marks = json!({(first.clone()):{"text":"甲","star":true},(second.clone()):{"text":"乙"}});
    let links =
        json!({"slotA":{"map":"训练","replayId":first},"slotB":{"map":"训练","replayId":second}});
    app.dispatch(
        "preferences",
        &json!({"changes":{"marks":marks,"links":links}}),
    )
    .unwrap();
    let archive = json!({"operation":"archive","confirmed":true,"ids":[first]});
    let earlier = app.dispatch("fileAction", &archive).unwrap();
    app.dispatch("snapshot", &json!({})).unwrap();
    let renamed = app
        .dispatch(
            "fileAction",
            &json!({"operation":"rename","confirmed":true,"ids":[second],"target":"训练"}),
        )
        .unwrap();
    app.dispatch("snapshot", &json!({})).unwrap();
    let later = app.dispatch("fileAction", &archive).unwrap();
    drop(app);
    let mut app = Desktop::new(
        space.path().join("local"),
        Some(space.path().join("测试资料 SC2")),
        false,
    )
    .unwrap();
    app.dispatch("bootstrap", &json!({})).unwrap();
    let restored = undo_all(&mut app, &earlier["id"]);
    let state = app.dispatch("snapshot", &json!({})).unwrap();
    assert_eq!(state["prefs"]["marks"][&first], marks[&first]);
    assert_eq!(state["prefs"]["links"]["slotA"]["replayId"], first);
    assert_ne!(state["prefs"]["links"]["slotB"]["replayId"], first);
    undo_all(&mut app, &restored["id"]);
    undo_all(&mut app, &later["id"]);
    let state = app.dispatch("snapshot", &json!({})).unwrap();
    assert_eq!(state["prefs"]["marks"][&first], marks[&second]);
    assert_ne!(state["prefs"]["links"]["slotA"]["replayId"], first);
    assert_eq!(state["prefs"]["links"]["slotB"]["replayId"], first);
    undo_all(&mut app, &renamed["id"]);
    undo_all(&mut app, &earlier["id"]);
    let state = app.dispatch("snapshot", &json!({})).unwrap();
    assert_eq!(state["prefs"]["marks"], marks);
    assert_eq!(state["prefs"]["links"], links);
}

#[test]
fn replay_archive_supports_legacy_receipt_scoped_notes_and_links() {
    let (_space, mut app) = setup();
    let data = app.dispatch("bootstrap", &json!({})).unwrap();
    let id = data["replays"][0]["id"].as_str().unwrap();
    let receipt = app
        .dispatch(
            "fileAction",
            &json!({"operation":"archive","confirmed":true,"ids":[id]}),
        )
        .unwrap();
    let legacy = format!("removed:{}:{id}", receipt["id"].as_str().unwrap());
    app.dispatch("preferences",&json!({"changes":{"marks":{(legacy.clone()):{"star":true}},"links":{"save":{"map":"训练","replayId":legacy}}}})).unwrap();
    undo_all(&mut app, &receipt["id"]);
    let restored = app.dispatch("snapshot", &json!({})).unwrap();
    assert_eq!(restored["prefs"]["marks"], json!({(id):{"star":true}}));
    assert_eq!(restored["prefs"]["links"]["save"]["replayId"], id);
}

#[test]
fn archived_replay_annotations_return_only_on_restore() {
    let (_space, mut app) = setup();
    let data = app.dispatch("bootstrap", &json!({})).unwrap();
    let row = &data["replays"][0];
    let id = row["id"].as_str().unwrap();
    let marks = json!({(id):{"star":true,"text":"保留这份标记"}});
    let links = json!({"save":{"map":"训练","replayId":id}});
    app.dispatch(
        "preferences",
        &json!({"changes":{"marks":marks,"links":links}}),
    )
    .unwrap();
    let archived = app
        .dispatch(
            "fileAction",
            &json!({"ids":[id],"operation":"archive","confirmed":true}),
        )
        .unwrap();
    let after = app.dispatch("snapshot", &json!({})).unwrap();
    assert!(after["prefs"]["marks"][id].is_null());
    assert_ne!(after["prefs"]["links"]["save"]["replayId"], id);
    assert_eq!(after["prefs"]["links"]["save"]["map"], "训练");
    undo_all(&mut app, &archived["id"]);
    let restored = app.dispatch("snapshot", &json!({})).unwrap();
    assert_eq!(restored["prefs"]["marks"], marks);
    assert_eq!(restored["prefs"]["links"], links);
}

#[test]
fn selected_locations_persist_and_isolate_preferences_across_restarts() {
    let (space, mut app) = setup();
    let original = space.path().join("测试资料 SC2");
    let alternate = space.path().join("模拟重定向 资料");
    let storage = space.path().join("local");
    let install = space.path().join("临时模拟安装");
    fs::create_dir_all(alternate.join("Accounts/11110001/5-S2-1-1234")).unwrap();
    fs::create_dir_all(install.join("Versions")).unwrap();
    fs::create_dir_all(install.join("SC2Data")).unwrap();
    fs::write(install.join("StarCraft II.exe"), b"test fixture only").unwrap();
    app.dispatch("bootstrap", &json!({})).unwrap();
    let preferences = app
        .dispatch(
            "preferences",
            &json!({"changes":{"aliases":{"11110001":"原目录"},"updateChannel":"beta","lastCheck":0}}),
        )
        .unwrap();
    assert_eq!(preferences["updateChannel"], "beta");
    assert_eq!(preferences["lastCheck"], 0);
    assert!(app
        .dispatch(
            "preferences",
            &json!({"changes":{"updateChannel":"nightly"}}),
        )
        .is_err());
    app.dispatch(
        "preferences",
        &json!({"changes":{"aliases":{"11110001":"原目录"},"updateChannel":"stable"}}),
    )
    .unwrap();
    assert!(app
        .dispatch_with_picker("chooseRoot", &json!({"path":alternate}), &|_| None)
        .is_err());
    assert!(app
        .dispatch_with_picker("chooseRoot", &json!({}), &|_| Some(install.clone()))
        .is_err());
    assert!(!storage.join("location.json").exists());
    let picked = app
        .dispatch_with_picker("chooseRoot", &json!({"path":original}), &|prompt| {
            assert_eq!(prompt, Prompt::Documents);
            Some(alternate.clone())
        })
        .unwrap();
    assert_eq!(picked["root"], json!(alternate));
    assert_eq!(picked["accounts"].as_array().unwrap().len(), 1);
    assert!(picked["prefs"]["aliases"].is_null());
    assert!(app
        .dispatch_with_picker("chooseInstall", &json!({}), &|_| Some(original.clone()))
        .is_err());
    app.dispatch_with_picker("chooseInstall", &json!({}), &|prompt| {
        assert_eq!(prompt, Prompt::Installation);
        Some(install.clone())
    })
    .unwrap();
    app.dispatch(
        "preferences",
        &json!({"changes":{"aliases":{"11110001":"新目录"}}}),
    )
    .unwrap();
    drop(app);
    assert!(storage.join("location.json").is_file());
    let mut reopened = Desktop::new(storage, None, false).unwrap();
    let snapshot = reopened.dispatch("bootstrap", &json!({})).unwrap();
    assert_eq!(snapshot["root"], json!(alternate));
    assert_eq!(snapshot["install"], json!(install));
    assert_eq!(snapshot["installed"], true);
    assert_eq!(snapshot["accounts"][0]["label"], "新目录");
    let previous = reopened
        .dispatch_with_picker("chooseRoot", &json!({}), &|_| Some(original.clone()))
        .unwrap();
    assert_eq!(previous["prefs"]["aliases"]["11110001"], "原目录");
    assert_eq!(previous["installed"], false);
}

#[test]
fn hotkey_import_and_export_preserve_bytes_and_protect_existing_files() {
    let (space, local, mut app) = split_setup();
    app.dispatch("bootstrap", &json!({})).unwrap();
    let name = "自定 测试";
    let filename = format!("{name}.SC2Hotkeys");
    let external = local.path().join(&filename);
    let first = space
        .path()
        .join("测试资料 SC2/Accounts/11110001/Hotkeys")
        .join(&filename);
    let other = space
        .path()
        .join("测试资料 SC2/Accounts/22220002/Hotkeys")
        .join(&filename);
    let bytes =
        "\u{feff}[Settings]\r\n[Hotkeys]\r\nTargetChoose=LeftMouseButton,Q,E\r\n[Commands]\r\n"
            .as_bytes();
    fs::write(&external, bytes).unwrap();
    let mut args = json!({"account":"11110001","operation":"import","path":external});
    assert!(app
        .dispatch_with_picker("keysAction", &args, &|_| panic!("unconfirmed picker"))
        .is_err());
    args["confirmed"] = json!(true);
    assert!(app
        .dispatch_with_picker("keysAction", &args, &|_| None)
        .is_err());
    assert!(app
        .dispatch_with_picker("keysAction", &args, &|_| Some(
            external.with_extension("txt")
        ))
        .is_err());
    assert!(!first.exists());
    let choose = |prompt| {
        assert_eq!(prompt, Prompt::ImportKeys);
        Some(external.clone())
    };
    app.dispatch_with_picker("keysAction", &args, &choose)
        .unwrap();
    assert!(app
        .dispatch_with_picker("keysAction", &args, &choose)
        .is_err());
    assert_eq!(fs::read(&first).unwrap(), bytes);
    assert!(!other.exists());
    let imported = app.dispatch("history", &json!({})).unwrap()[0]["id"].clone();
    let destination = local.path().join("导出副本");
    fs::create_dir(&destination).unwrap();
    args["operation"] = json!("export");
    args["name"] = json!(name);
    args["hash"] = app.dispatch("keysView", &args).unwrap()["hash"].clone();
    assert!(app
        .dispatch_with_picker("keysAction", &args, &|_| None)
        .is_err());
    assert!(app
        .dispatch_with_picker("keysAction", &args, &|_| Some(
            other.parent().unwrap().to_owned()
        ))
        .is_err());
    assert!(!other.exists());
    let choose = |prompt| {
        assert_eq!(prompt, Prompt::ExportKeys);
        Some(destination.clone())
    };
    app.dispatch_with_picker("keysAction", &args, &choose)
        .unwrap();
    assert_eq!(fs::read(destination.join(&filename)).unwrap(), bytes);
    fs::write(destination.join(&filename), b"external copy").unwrap();
    assert!(app
        .dispatch_with_picker("keysAction", &args, &choose)
        .is_err());
    undo_all(&mut app, &imported);
    assert!(!first.exists());
    assert_eq!(fs::read(&external).unwrap(), bytes);
    assert_eq!(
        fs::read(destination.join(&filename)).unwrap(),
        b"external copy"
    );
}

#[test]
fn replay_batch_export_preflights_collisions_and_never_removes_sources() {
    let (space, local, mut app) = split_setup();
    let folder = local.path().join("导出文件夹");
    fs::create_dir(&folder).unwrap();
    let choose = |prompt| {
        assert_eq!(prompt, Prompt::ExportReplays);
        Some(folder.clone())
    };
    let ids = |data: &Value| {
        data["replays"]
            .as_array()
            .unwrap()
            .iter()
            .map(|item| item["id"].clone())
            .collect::<Vec<_>>()
    };
    let documents = space.path().join("测试资料 SC2");
    let second = documents.join("Accounts/22220002/5-S2-1-1234/Replays/Multiplayer/训练.SC2Replay");
    fs::write(&second, b"else").unwrap();
    let initial = app.dispatch("bootstrap", &json!({})).unwrap();
    let mut request = json!({"ids":ids(&initial),"operation":"export","confirmed":true});
    assert_eq!(app.dispatch("duplicates", &request).unwrap(), json!([]));
    assert!(app
        .dispatch_with_picker("fileAction", &request, &choose)
        .is_err());
    assert_eq!(fs::read_dir(&folder).unwrap().count(), 0);
    let renamed = second.with_file_name("训练 2.SC2Replay");
    fs::rename(&second, &renamed).unwrap();
    request["ids"] = json!(ids(&app.dispatch("snapshot", &json!({})).unwrap()));
    assert!(app
        .dispatch_with_picker("fileAction", &request, &|_| None)
        .is_err());
    fs::write(folder.join("训练 2.SC2Replay"), b"keep").unwrap();
    assert!(app
        .dispatch_with_picker("fileAction", &request, &choose)
        .is_err());
    assert_eq!(fs::read_dir(&folder).unwrap().count(), 1);
    assert_eq!(fs::read(folder.join("训练 2.SC2Replay")).unwrap(), b"keep");
    fs::remove_file(folder.join("训练 2.SC2Replay")).unwrap();
    app.dispatch_with_picker("fileAction", &request, &choose)
        .unwrap();
    assert_eq!(fs::read(folder.join("训练 2.SC2Replay")).unwrap(), b"else");
    assert_eq!(fs::read(folder.join("训练.SC2Replay")).unwrap(), b"demo");
    assert_eq!(fs::read(renamed).unwrap(), b"else");
    assert_eq!(
        fs::read(
            documents.join("Accounts/11110001/5-S2-1-1234/Replays/Multiplayer/训练.SC2Replay")
        )
        .unwrap(),
        b"demo"
    );
    let history = app.dispatch("history", &json!({})).unwrap();
    let entries = history[0]["items"].as_array().unwrap();
    assert_eq!(entries.len(), 2);
    assert!(entries.iter().all(|item| item["canRestore"] == false));
    assert!(!history.to_string().contains("导出文件夹"));
}

#[test]
fn separate_storage_replay_archive_and_restore_survive_restart() {
    let (game, local, mut app) = split_setup();
    let root = game.path().join("测试资料 SC2");
    let storage = local.path().join("local");
    let snapshot = app.dispatch("bootstrap", &json!({})).unwrap();
    let row = &snapshot["replays"][0];
    let id = row["id"].as_str().unwrap();
    let path = std::path::Path::new(row["path"].as_str().unwrap());
    let marks = json!({(id):{"star":true,"text":"跨盘归档"}});
    app.dispatch("preferences", &json!({"changes":{"marks":marks}}))
        .unwrap();
    let archived = app
        .dispatch(
            "fileAction",
            &json!({"operation":"archive","confirmed":true,"ids":[id]}),
        )
        .unwrap();
    let backup = storage
        .join("backups")
        .join(archived["id"].as_str().unwrap())
        .join(path.strip_prefix(&root).unwrap());
    assert!(!path.exists());
    assert_eq!(fs::read(&backup).unwrap(), b"demo");
    drop(app);
    let mut app = Desktop::new(storage, Some(root), false).unwrap();
    app.dispatch("bootstrap", &json!({})).unwrap();
    undo_all(&mut app, &archived["id"]);
    assert_eq!(fs::read(path).unwrap(), b"demo");
    assert_eq!(fs::read(backup).unwrap(), b"demo");
    assert_eq!(
        app.dispatch("snapshot", &json!({})).unwrap()["prefs"]["marks"],
        marks
    );
}

#[test]
fn checking_is_read_only_even_when_a_request_claims_confirmation() {
    let (space, _) = setup();
    let documents = space.path().join("测试资料 SC2");
    let mut check = Desktop::new(space.path().join("check"), Some(documents), true).unwrap();
    check.dispatch("bootstrap", &json!({})).unwrap();
    let request = json!({"confirmed":true,"manifest":{},"changes":{"theme":"dark"}});
    for action in [
        "keysSave",
        "keysAction",
        "restore",
        "fileAction",
        "preferences",
        "resetRoot",
        "play",
        "reveal",
        "finish",
    ] {
        assert_eq!(
            check.dispatch(action, &request).unwrap_err(),
            "只读检查模式。"
        );
    }
    assert!(check.dispatch("finish", &json!({})).is_ok());
}

#[test]
fn restore_builtin_reference_across_volumes_without_creating_a_shadow_file() {
    let (space, _local, mut app) = split_setup();
    let folder = space.path().join("测试资料 SC2/Accounts/11110001");
    let config = folder.join("Variables.txt");
    let initial = b"volume=17\r\nhotkeyprofile=\"2_GridLeftSide.SC2Hotkeys\" ; original\r\n";
    fs::write(&config, initial).unwrap();
    app.dispatch("bootstrap", &json!({})).unwrap();
    let fake = json!({"account":"11110001","operation":"default","name":"","preset":"classic","confirmed":true});
    assert!(app.dispatch("keysAction", &fake).is_err());
    let shadow = folder.join("Hotkeys/2_GridLeftSide.SC2Hotkeys");
    let create = json!({"account":"11110001","name":"","preset":"grid","target":"2_gridleftside","changes":{},"confirmed":true});
    assert!(app.dispatch("keysSave", &create).is_err());
    assert!(!shadow.exists());
    let mut choose =
        json!({"account":"11110001","operation":"default","name":"Base","confirmed":true});
    choose["hash"] = app.dispatch("keysView", &choose).unwrap()["hash"].clone();
    app.dispatch("keysAction", &choose).unwrap();
    assert_eq!(
        keys::current(&fs::read(&config).unwrap()).as_deref(),
        Some("Base")
    );
    fs::write(&shadow, b"[Settings]\n").unwrap();
    let log = app.dispatch("history", &json!({})).unwrap();
    assert_eq!(log[0]["items"][0]["canRestore"], false);
    fs::remove_file(&shadow).unwrap();
    undo_all(&mut app, &log[0]["id"]);
    assert_eq!(fs::read(&config).unwrap(), initial);
    assert!(!shadow.exists());
}

#[test]
fn every_template_survives_a_cross_volume_save_change_and_undo() {
    let (space, _local, mut app) = split_setup();
    let account = "11110001";
    let folder = space.path().join("测试资料 SC2/Accounts/11110001/Hotkeys");
    fs::write(folder.join("Empty.SC2Hotkeys"), b"").unwrap();
    let snapshot = app.dispatch("bootstrap", &json!({})).unwrap();
    assert!(app
        .dispatch("keysView", &json!({"account":account,"name":"Empty"}))
        .is_err());
    let presets = snapshot["presets"].as_array().unwrap();
    assert_eq!(presets.len(), 7);
    for item in presets {
        let id = &item["id"];
        let target = format!("自用 {}", id.as_str().unwrap());
        let path = folder.join(format!("{target}.SC2Hotkeys"));
        let create =
            json!({"account":account,"preset":id,"target":target,"changes":{},"confirmed":true});
        app.dispatch("keysSave", &create).unwrap();
        let before = fs::read(&path).unwrap();
        let mut edit = json!({"account":account,"name":target,"target":target,"confirmed":true});
        let model = app.dispatch("keysView", &edit).unwrap();
        assert_eq!(model["preset"], *id);
        edit["hash"] = model["hash"].clone();
        edit["changes"] =
            json!({"TargetChoose":["LeftMouseButton","E","A"],"Marine/Barracks":["Control+M"]});
        let preview = app.dispatch("keysView", &edit).unwrap();
        app.dispatch("keysSave", &edit).unwrap();
        let saved = app
            .dispatch("keysView", &json!({"account":account,"name":target}))
            .unwrap();
        assert_eq!(saved["preset"], *id);
        assert!(saved["commands"] == preview["commands"]);
        assert!(fs::read(&path).unwrap().starts_with(&before));
        let log = app.dispatch("history", &json!({})).unwrap();
        undo_all(&mut app, &log[0]["id"]);
        assert_eq!(fs::read(path).unwrap(), before);
    }
}

#[test]
#[ignore = "installed game read-only; synthetic accounts and storage only"]
fn installed_templates_create_edit_and_switch_in_synthetic_accounts() {
    use liang_sc_manager::library::{documents, find_game};
    let install = find_game(&documents()).expect("game unavailable");
    let (space, _local, mut app) = split_setup();
    let folder = space.path().join("测试资料 SC2/Accounts/11110001");
    let config = folder.join("Variables.txt");
    let original = fs::read(&config).unwrap();
    let snapshot = app
        .dispatch_with_picker("chooseInstall", &json!({}), &|prompt| {
            assert_eq!(prompt, Prompt::Installation);
            Some(install.clone())
        })
        .unwrap();
    let presets = snapshot["presets"].as_array().unwrap();
    assert_eq!(presets.len(), 7);
    for preset in presets {
        assert!(preset["source"] == "game");
        let id = preset["id"].as_str().unwrap();
        let name = format!("临时副本 {id}");
        let mut args = json!({"account":"11110001","name":"","preset":id,"target":name,"changes":{},"confirmed":true});
        app.dispatch("keysSave", &args).unwrap();
        let file = folder.join("Hotkeys").join(format!("{name}.SC2Hotkeys"));
        let unmodified = fs::read(&file).unwrap();
        assert!(unmodified == keys::edit(&[], id, &json!({})).unwrap());
        let mut edit = json!({"account":"11110001","name":name,"target":name,"confirmed":true});
        let opened = app.dispatch("keysView", &edit).unwrap();
        assert!(opened["source"] == "game" && opened["preset"] == id);
        edit["hash"] = opened["hash"].clone();
        edit["changes"] = json!({"TargetChoose":["LeftMouseButton","E","A","B"]});
        app.dispatch("keysSave", &edit).unwrap();
        let saved = app
            .dispatch("keysView", &json!({"account":"11110001","name":name}))
            .unwrap();
        assert!(saved["commands"]
            .as_array()
            .unwrap()
            .iter()
            .any(
                |row| row["id"] == "TargetChoose" && row["keys"] == edit["changes"]["TargetChoose"]
            ));
        args["operation"] = json!("default");
        let shadow = folder.join("Hotkeys").join(format!(
            "{}.SC2Hotkeys",
            preset["profile"].as_str().unwrap()
        ));
        fs::write(&shadow, &unmodified).unwrap();
        assert!(app.dispatch("keysAction", &args).is_err());
        assert_eq!(fs::read(&config).unwrap(), original);
        assert_eq!(fs::read(&shadow).unwrap(), unmodified);
        fs::remove_file(&shadow).unwrap();
        app.dispatch("keysAction", &args).unwrap();
        assert_eq!(
            keys::current(&fs::read(&config).unwrap()).as_deref(),
            preset["profile"].as_str()
        );
        let log = app.dispatch("history", &json!({})).unwrap();
        undo_all(&mut app, &log[0]["id"]);
        assert_eq!(fs::read(&config).unwrap(), original);
        app.dispatch("snapshot", &json!({})).unwrap();
    }
    let offline = app.dispatch("resetInstall", &json!({})).unwrap();
    assert!(offline["presets"]
        .as_array()
        .unwrap()
        .iter()
        .all(|preset| preset["source"] == "reference"));
    assert!(app.dispatch("keysAction", &json!({"account":"11110001","operation":"default","name":"","preset":"classic","confirmed":true})).is_err());
    assert_eq!(fs::read(&config).unwrap(), original);
}

#[test]
#[ignore = "read-only installed client and local profiles; all edits remain in memory"]
fn local_profiles_match_source_and_keep_secondary_order() {
    use liang_sc_manager::library::{documents, read_small};
    let storage = tempfile::tempdir().unwrap();
    let root = documents();
    let mut app = Desktop::new(storage.path().join("audit"), Some(root.clone()), true).unwrap();
    let data = app.dispatch("bootstrap", &json!({})).unwrap();
    assert!(data["presets"]
        .as_array()
        .unwrap()
        .iter()
        .all(|item| item["source"] == "game"));
    let mut checked = 0;
    let mut alphabet = 0;
    for owner in data["accounts"].as_array().unwrap() {
        let account = owner["id"].as_str().unwrap();
        for scheme in owner["schemes"].as_array().unwrap() {
            let name = scheme["name"].as_str().unwrap();
            let path = root
                .join("Accounts")
                .join(account)
                .join("Hotkeys")
                .join(format!("{name}.SC2Hotkeys"));
            let bytes = read_small(&path, 2 * 1024 * 1024).unwrap();
            let args = json!({"name":name,"account":account});
            let model = app.dispatch("keysView", &args).unwrap();
            assert!(model["source"] == "game");
            assert!(keys::edit(&bytes, "", &json!({})).unwrap() == bytes);
            let row = model["commands"]
                .as_array()
                .unwrap()
                .iter()
                .find(|row| row["id"] == "TargetChoose")
                .unwrap();
            assert!(
                row["section"] == "Hotkeys"
                    && row["group"] == "单位管理"
                    && row["name"] == "选择技能或AI目标"
            );
            if let Ok(text) = std::str::from_utf8(&bytes) {
                let mut hotkeys = false;
                for line in text.trim_start_matches('\u{feff}').lines().map(str::trim) {
                    if line.starts_with('[') {
                        hotkeys = line.eq_ignore_ascii_case("[Hotkeys]");
                    }
                    if !hotkeys {
                        continue;
                    }
                    let Some(value) = line.strip_prefix("TargetChoose=") else {
                        continue;
                    };
                    let ordered: Vec<_> = value
                        .split(',')
                        .map(str::trim)
                        .filter(|key| !key.is_empty())
                        .collect();
                    assert!(row["custom"] == true && row["keys"] == json!(ordered));
                    if ordered.len() == 27
                        && ordered[0] == "LeftMouseButton"
                        && ('A'..='Z')
                            .all(|letter| ordered[1..].contains(&letter.to_string().as_str()))
                    {
                        alphabet += 1;
                    }
                }
            }
            let change = json!({"TargetChoose":["LeftMouseButton","Shift+Q"]});
            let edited = keys::edit(&bytes, "", &change).unwrap();
            let next = keys::view(&edited, "").unwrap();
            assert!(next["commands"]
                .as_array()
                .unwrap()
                .iter()
                .any(|row| row["id"] == "TargetChoose" && row["keys"] == change["TargetChoose"]));
            assert!(read_small(&path, 2 * 1024 * 1024).unwrap() == bytes);
            checked += 1;
        }
    }
    println!("read-only profile round trips: {checked}; ordered alphabet profiles: {alphabet}");
    assert!(checked > 0);
}

#[test]
fn scheme_names_do_not_change_commands_or_secondary_key_order() {
    let (space, mut app) = setup();
    let folder = space.path().join("测试资料 SC2/Accounts/11110001/Hotkeys");
    let names = ["快速施法", "普通方案"];
    let army = "F2,Q,W,E,R,T,Y,U,I,O,P,A,S,D,F,G,H,J,K,L,Z,X,C,V,B,N,M";
    let original = format!(
        "[Settings]\r\n[Hotkeys]\r\nTargetChoose=MiddleMouseButton,Z,B\r\nArmySelect={army}\r\n[Commands]\r\n"
    );
    for name in names {
        fs::write(folder.join(format!("{name}.SC2Hotkeys")), &original).unwrap();
    }
    app.dispatch("bootstrap", &json!({})).unwrap();
    for name in names {
        let request = json!({"account":"11110001","name":name});
        let model = app.dispatch("keysView", &request).unwrap();
        let commands = model["commands"].as_array().unwrap();
        let keys = |id: &str| &commands.iter().find(|row| row["id"] == id).unwrap()["keys"];
        assert_eq!(
            keys("TargetChoose"),
            &json!(["MiddleMouseButton", "Z", "B"])
        );
        assert_eq!(
            keys("ArmySelect"),
            &json!(army.split(',').collect::<Vec<_>>())
        );
        let edit = json!({
            "name":name,"target":name,"account":"11110001","hash":model["hash"],
            "confirmed":true,"changes":{"TargetChoose":["MiddleMouseButton","Z","W"]}
        });
        app.dispatch("keysSave", &edit).unwrap();
        assert_eq!(
            fs::read_to_string(folder.join(format!("{name}.SC2Hotkeys"))).unwrap(),
            original.replace("Button,Z,B", "Button,Z,W")
        );
    }
}

#[test]
fn existing_hotkeys_reject_stale_edits_then_roundtrip_the_approved_change() {
    let (space, mut app) = setup();
    app.dispatch("bootstrap", &json!({})).unwrap();
    let path = space
        .path()
        .join("测试资料 SC2/Accounts/11110001/Hotkeys/Base.SC2Hotkeys");
    let mut edit = json!({"name":"Base","account":"11110001","target":"Base","confirmed":true});
    let original = app.dispatch("keysView", &edit).unwrap();
    edit["hash"] = original["hash"].clone();
    edit["changes"] = json!({"TargetChoose":["LeftMouseButton","Control+Shift+Q","E"]});
    let external = "[Settings]\r\n[Hotkeys]\r\nTargetChoose=LeftMouseButton,F\r\n[Commands]\r\n";
    fs::write(&path, external).unwrap();
    assert!(app.dispatch("keysSave", &edit).is_err());
    assert_eq!(fs::read_to_string(&path).unwrap(), external);
    let fresh = app
        .dispatch("keysView", &json!({"account":"11110001","name":"Base"}))
        .unwrap();
    edit["hash"] = fresh["hash"].clone();
    app.dispatch("keysSave", &edit).unwrap();
    assert_eq!(
        fs::read_to_string(&path).unwrap(),
        external.replace("Button,F", "Button,Control+Shift+Q,E")
    );
    let log = app.dispatch("history", &json!({})).unwrap();
    app.dispatch("restore", &json!({"confirmed":true,"id":log[0]["id"],"selection":[{"index":0,"current":log[0]["items"][0]["current"]}]})).unwrap();
    assert_eq!(fs::read_to_string(path).unwrap(), external);
}
