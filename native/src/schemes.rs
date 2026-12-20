use crate::{
    dialogs::{Picker, Prompt},
    files::{self, Change},
    keys,
    library::{digest, label, read_small, valid_name, Answer, Library},
};
use serde_json::{json, Value};
use std::path::{Path, PathBuf};

fn scheme(library: &Library, account: &str, name: &str) -> Answer<PathBuf> {
    if !library.accounts.iter().any(|owner| owner["id"] == account) || !valid_name(account) {
        return Err("请选择现有账号。".into());
    }
    if !valid_name(name)
        || name.contains([';', '#', '=', '\''])
        || name.to_lowercase().ends_with(".sc2hotkeys")
    {
        return Err("方案名不能是路径或包含扩展名。".into());
    }
    let path = library
        .root
        .join("Accounts")
        .join(account)
        .join("Hotkeys")
        .join(format!("{name}.SC2Hotkeys"));
    files::local(&path, true)?;
    Ok(path)
}
fn destination(library: &Library, account: &str, name: &str) -> Answer<PathBuf> {
    if keys::is_builtin(name) {
        return Err("此名称为游戏预设保留，请换个名称。".into());
    }
    scheme(library, account, name)
}

fn read_profile(path: &Path) -> Answer<Vec<u8>> {
    let data = read_small(path, 2 * 1024 * 1024)?;
    if data.is_empty()
        || matches!(
            data.as_slice(),
            [0xef, 0xbb, 0xbf] | [0xff, 0xfe] | [0xfe, 0xff]
        )
    {
        return Err("此方案为空，无法判断原有布局。请从游戏重新导出。".into());
    }
    Ok(data)
}

fn source(library: &Library, args: &Value) -> Answer<(Vec<u8>, String)> {
    let name = label(args, "name");
    if name.is_empty() {
        return Ok((vec![], String::new()));
    }
    let path = scheme(library, &label(args, "account"), &name)?;
    let data = read_profile(&path)?;
    let hash = digest(&data);
    if args.get("hash").is_some() && label(args, "hash") != hash {
        return Err("方案在外部有改动，请先重新打开。".into());
    }
    Ok((data, hash))
}
pub fn view(library: &Library, args: &Value) -> Answer {
    let (mut data, hash) = source(library, args)?;
    let preset = label(args, "preset");
    if let Some(changes) = args.get("changes") {
        data = keys::edit(&data, &preset, changes)?;
    }
    let mut model = keys::view(&data, &preset)?;
    model["hash"] = json!(hash);
    Ok(model)
}
pub fn write(
    library: &Library,
    storage: &Path,
    action: &str,
    args: &Value,
    picker: &Picker<'_>,
) -> Answer {
    let account = label(args, "account");
    let name = label(args, "name");
    let operation = label(args, "operation");
    let target = label(args, "target");
    let create = |path, data| Change {
        path,
        data: Some(data),
        expected: None,
        restore: None,
        backup_only: false,
        external: false,
    };
    let apply = |title: &str, items: Vec<Change>, selected: &str| -> Answer {
        files::apply(&library.root, storage, title, items)?;
        Ok(json!({"name":selected}))
    };
    if operation == "import" && action == "keysAction" {
        let path = picker(Prompt::ImportKeys).ok_or("已取消导入。")?;
        if !path
            .extension()
            .is_some_and(|ext| ext.eq_ignore_ascii_case("sc2hotkeys"))
        {
            return Err("请选择 SC2Hotkeys 方案。".into());
        }
        let imported = path
            .file_stem()
            .and_then(|stem| stem.to_str())
            .ok_or("无法识别方案名称。")?;
        let data = read_profile(&path)?;
        keys::view(&data, "")?;
        return apply(
            "导入快捷键",
            vec![create(destination(library, &account, imported)?, data)],
            imported,
        );
    }
    if !name.is_empty() && !args["hash"].is_string() {
        return Err("请重新打开要修改的方案。".into());
    }
    let (data, hash) = source(library, args)?;
    if action == "keysSave" {
        let path = destination(library, &account, &target)?;
        let updated = keys::edit(&data, &label(args, "preset"), &args["changes"])?;
        keys::view(&updated, "")?;
        let mut change = create(path, updated);
        if !name.is_empty() && name == target {
            change.expected = Some(hash);
        }
        return apply("保存快捷键", vec![change], &target);
    }
    let config = library
        .root
        .join("Accounts")
        .join(&account)
        .join("Variables.txt");
    if operation == "default" {
        let profile = if name.is_empty() {
            keys::installed_profile(&label(args, "preset"))
                .ok_or("未读取到对应的本机游戏预设，请检查游戏安装目录。")?
        } else {
            if keys::is_builtin(&name) {
                return Err("方案文件与游戏预设同名，请先另存为新名称。".into());
            }
            keys::view(&data, "")?;
            &name
        };
        let path = scheme(library, &account, profile)?;
        let original = read_small(&config, 4194304)?;
        let current =
            keys::current(&original).ok_or("请先在游戏里选择一次自定义方案并正常退出。")?;
        if !library
            .accounts
            .iter()
            .any(|owner| owner["id"] == account && owner["current"] == current)
        {
            return Err("账号当前默认方案已变动，请刷新后重新选择。".into());
        }
        if keys::is_builtin(&current)
            && scheme(library, &account, &current)?
                .try_exists()
                .map_err(|_| "无法核对同名方案。")?
        {
            return Err("当前默认方案与游戏预设同名，请先在游戏内核对。".into());
        }
        let mut change = create(config, keys::make_default(&original, profile)?);
        change.expected = Some(digest(&original));
        if !name.is_empty() && files::hash(&path)? != hash {
            return Err("方案已经改变，请重新打开。".into());
        }
        return apply("设置账号默认快捷键", vec![change], profile);
    }
    let path = scheme(library, &account, &name)?;
    if operation == "export" {
        let folder = picker(Prompt::ExportKeys).ok_or("已取消导出。")?;
        files::local(&folder, false)?;
        if !folder.is_dir() {
            return Err("请选择本机文件夹。".into());
        }
        let mut change = create(folder.join(path.file_name().ok_or("文件名无效。")?), data);
        change.external = true;
        return apply("导出快捷键", vec![change], &name);
    }
    let mut changes = vec![];
    if matches!(operation.as_str(), "rename" | "copy" | "move") {
        let target_account = if operation == "rename" {
            account.clone()
        } else {
            label(args, "targetAccount")
        };
        changes.push(create(
            destination(library, &target_account, &target)?,
            data,
        ));
    }
    if matches!(operation.as_str(), "rename" | "delete" | "move") {
        for reference in [config, library.root.join("Variables.txt")] {
            files::local(&reference, true)?;
            if reference.try_exists().map_err(|_| "无法核对默认方案。")?
                && keys::current(&read_small(&reference, 4194304)?)
                    .is_some_and(|value| value.to_lowercase() == name.to_lowercase())
            {
                return Err("这是当前默认方案，请先切换至其他方案。".into());
            }
        }
        changes.push(Change {
            path,
            data: None,
            expected: Some(hash),
            restore: None,
            backup_only: false,
            external: false,
        });
    }
    let title = match operation.as_str() {
        "rename" => "重命名快捷键",
        "delete" => "删除快捷键",
        "copy" => "复制快捷键",
        "move" => "移动快捷键",
        _ => return Err("不支持的方案操作。".into()),
    };
    apply(title, changes, &target)
}
