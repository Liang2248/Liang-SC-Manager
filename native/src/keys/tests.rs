use super::*;

fn command<'json>(data: &'json Value, id: &str) -> &'json Value {
    data["commands"]
        .as_array()
        .unwrap()
        .iter()
        .find(|row| row["id"] == id)
        .unwrap()
}

#[test]
fn presets_roundtrip_without_materializing_every_inherited_command() {
    let expected = [
        ("standard", "A", "F2"),
        ("standard-left", "K", "F5"),
        ("grid", "T", "F2"),
        ("grid-left", "BracketOpen", "F5"),
        ("classic", "A", "F2"),
    ];
    assert_eq!(presets().as_array().unwrap().len(), expected.len());
    for (preset, attack, army) in expected {
        let data = view(&[], preset).unwrap();
        assert_eq!(data["preset"], preset);
        let rows = data["commands"].as_array().unwrap();
        assert!(rows.len() > 1600);
        assert_eq!(
            rows.iter()
                .map(|row| row["id"].as_str().unwrap().to_ascii_lowercase())
                .collect::<HashSet<_>>()
                .len(),
            rows.len()
        );
        assert_eq!(command(&data, "Attack")["keys"], json!([attack]));
        assert_eq!(command(&data, "ArmySelect")["keys"], json!([army]));
        assert_eq!(
            command(&data, "TargetChoose")["keys"],
            json!(["LeftMouseButton"])
        );
        let copy = edit(&[], preset, &json!({})).unwrap();
        assert!(copy.len() < 150);
        assert_eq!(view(&copy, "").unwrap(), data);
    }
}

#[test]
fn grid_cell_overrides_only_change_commands_using_that_cell() {
    let initial = edit(
        b"",
        "grid",
        &json!({"CommandButton04":["Y","T"],"CommandButton14":["V"]}),
    )
    .unwrap();
    let model = view(&initial, "").unwrap();
    assert_eq!(command(&model, "Attack")["keys"], json!(["Y", "T"]));
    assert_eq!(command(&model, "Attack")["slot"], "CommandButton04");
    assert_eq!(command(&model, "Cancel")["keys"], json!(["V", "Escape"]));
    assert_eq!(command(&model, "Stop")["keys"], json!(["W"]));
    assert_eq!(
        command(&model, "TargetChoose")["keys"],
        json!(["LeftMouseButton"])
    );
    let adjusted = edit(&initial, "", &json!({"Attack":["A"]})).unwrap();
    let model = view(&adjusted, "").unwrap();
    assert_eq!(command(&model, "Attack")["keys"], json!(["A"]));
    assert_eq!(command(&model, "Attack")["base"], json!(["Y", "T"]));
    assert_eq!(
        view(&[], "standard-left").unwrap()["commands"]
            .as_array()
            .unwrap()
            .iter()
            .find(|row| row["id"] == "Cancel")
            .unwrap()["keys"],
        json!(["F12", "Escape"])
    );
}

#[test]
fn rapid_fire_preserves_the_mouse_and_all_26_secondary_keys_in_order() {
    let keys: Vec<_> = std::iter::once("LeftMouseButton".to_owned())
        .chain(
            "EABCDFGHIJKLMNOPQRSTUVWXYZ"
                .chars()
                .map(|letter| letter.to_string()),
        )
        .collect();
    let result = edit(&[], "standard", &json!({"TargetChoose":keys})).unwrap();
    let data = view(&result, "").unwrap();
    assert_eq!(command(&data, "TargetChoose")["keys"], json!(keys));
    assert_eq!(
        command(&data, "TargetChoose")["base"],
        json!(["LeftMouseButton"])
    );
    assert_eq!(command(&data, "TargetChoose")["custom"], true);
    assert_eq!(
        edit(&result, "", &json!({"TargetChoose":keys})).unwrap(),
        result
    );
}

#[test]
fn clear_and_inherit_are_distinct_and_only_change_the_requested_field() {
    let original = "\u{feff}[Settings]\r\n\r\n[Hotkeys]\r\n ArmySelect = F2,Alt   ; 注释\r\n[Commands]\r\nStop=\r\n[Unexpected]\r\nCustom=保持原样";
    let clear = edit(original.as_bytes(), "", &json!({"ArmySelect":[]})).unwrap();
    assert_eq!(clear, original.replace("F2,Alt", "").as_bytes());
    let data = view(&clear, "").unwrap();
    assert_eq!(command(&data, "ArmySelect")["keys"], json!([]));
    assert_eq!(command(&data, "ArmySelect")["custom"], true);
    let inherited = edit(&clear, "", &json!({"ArmySelect":null})).unwrap();
    let data = view(&inherited, "").unwrap();
    assert_eq!(command(&data, "ArmySelect")["keys"], json!(["F2"]));
    assert_eq!(command(&data, "ArmySelect")["custom"], false);
    assert!(String::from_utf8(inherited)
        .unwrap()
        .contains("; 注释\r\n[Commands]"));
}

#[test]
fn new_commands_land_in_the_correct_section_without_a_final_newline() {
    for old in [
        "[Hotkeys]",
        "[Commands]",
        "[Settings]\n\n[Hotkeys]\n[Commands]\nAttack=A",
    ] {
        let next = edit(
            old.as_bytes(),
            "",
            &json!({"TargetChoose":["LeftMouseButton", "Q"],"Marine/Barracks":["M"]}),
        )
        .unwrap();
        assert!(!next.ends_with(b"\n"));
        let view = view(&next, "").unwrap();
        assert_eq!(
            command(&view, "TargetChoose")["keys"],
            json!(["LeftMouseButton", "Q"])
        );
        assert_eq!(command(&view, "Marine/Barracks")["keys"], json!(["M"]));
    }
}

#[test]
fn unknown_map_commands_and_repeated_names_in_distinct_sections_remain_editable() {
    let input = b"[Hotkeys]\nAttack=LeftMouseButton\n[Commands]\nAttack=A\nSkill/CustomUnit=F2\n";
    let model = view(input, "").unwrap();
    assert_eq!(
        command(&model, "Hotkeys:Attack")["keys"],
        json!(["LeftMouseButton"])
    );
    assert_eq!(command(&model, "Skill/CustomUnit")["known"], false);
    let changed = edit(input, "", &json!({"Skill/CustomUnit":["F3"]})).unwrap();
    assert_eq!(
        changed,
        b"[Hotkeys]\nAttack=LeftMouseButton\n[Commands]\nAttack=A\nSkill/CustomUnit=F3\n"
    );
}

#[test]
fn invalid_or_ambiguous_changes_are_refused() {
    for bad in [
        "[Hotkeys]\nArmySelect=F1\nARMYSELECT=F2",
        "[Hotkeys]\n[Hotkeys]",
        "[Settings]\nSuffix=_UNKNOWN\n[Commands]",
        "no section\n[Commands]",
        "[Commands]\n\0",
    ] {
        assert!(edit(bad.as_bytes(), "", &json!({})).is_err());
    }
    for bad in [
        json!(["A", "a"]),
        json!(["A,B"]),
        json!(["Alt+Shift+F", "Shift+Alt+F"]),
        json!(["Alt++Q"]),
        json!(["Q\nAttack=X"]),
        json!("F2"),
    ] {
        assert!(edit(b"", "standard", &json!({"ArmySelect":bad})).is_err());
    }
    assert!(edit(b"[Hotkeys]", "grid", &json!({})).is_err());
    assert!(edit(b"[Hotkeys]", "", &json!({"Unknown":["A"]})).is_err());
}

#[test]
fn utf16_profiles_and_configs_keep_endianness_bom_extension_and_comments() {
    for little in [true, false] {
        let doc = Document {
            encoding: Encoding::Utf16(little),
            text: String::new(),
        };
        let file = "[Hotkeys]\r\nArmySelect=Alt\r\n[Commands]\n; 测试";
        let raw = doc.encode(file).unwrap();
        assert_eq!(edit(&raw, "", &json!({})).unwrap(), raw);
        assert_eq!(
            edit(&raw, "", &json!({"ArmySelect":["F2"]})).unwrap(),
            doc.encode(&file.replace("Alt", "F2")).unwrap()
        );
        let input = "位置=1\r\n HotkeyProfile = \"默认方案.Sc2Hotkeys\"  ; 保留\r\n未改=1";
        let config = doc.encode(input).unwrap();
        assert_eq!(current(&config).as_deref(), Some("默认方案"));
        assert_eq!(
            make_default(&config, "快速施法").unwrap(),
            doc.encode(&input.replace("默认方案", "快速施法")).unwrap()
        );
    }
}

#[test]
fn default_change_rejects_missing_duplicate_and_injected_values() {
    for invalid in [
        "",
        "name=x",
        "hotkeyprofile=",
        "hotkeyprofile=old\nHotkeyProfile=new",
        "hotkeyprofile=\"old",
        "hotkeyprofile=../x",
    ] {
        assert_eq!(current(invalid.as_bytes()), None);
        assert!(make_default(invalid.as_bytes(), "safe").is_err());
    }
    let raw = b"hotkeyprofile=old\n";
    assert_eq!(make_default(raw, "new").unwrap(), b"hotkeyprofile=new\n");
    for name in [
        "",
        " ",
        "unsafe\nx=1",
        "../dir",
        "foo;comment",
        "quoted\"",
        "foo.SC2Hotkeys",
    ] {
        assert!(make_default(raw, name).is_err());
    }
}
