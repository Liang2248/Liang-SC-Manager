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
