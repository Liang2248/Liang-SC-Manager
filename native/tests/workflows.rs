use liang_sc_manager::{desktop::Desktop, keys};
use serde_json::{json, Value};
use std::fs;

fn setup() -> (tempfile::TempDir, Desktop) {
    let space = tempfile::tempdir().unwrap();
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
    let app = Desktop::new(space.path().join("local"), Some(root), false).unwrap();
    (space, app)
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
