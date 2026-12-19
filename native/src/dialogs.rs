use std::path::PathBuf;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Prompt {
    ImportKeys,
    ExportKeys,
    ExportReplays,
    Documents,
    Installation,
}

pub type Picker<'a> = dyn Fn(Prompt) -> Option<PathBuf> + 'a;

pub fn system(prompt: Prompt) -> Option<PathBuf> {
    let title = match prompt {
        Prompt::ImportKeys => {
            return rfd::FileDialog::new()
                .set_title("选择要导入的快捷键方案，同名文件不会被覆盖")
                .add_filter("星际争霸 II 快捷键", &["SC2Hotkeys"])
                .pick_file();
        }
        Prompt::ExportKeys => "导出至资料目录之外的文件夹",
        Prompt::ExportReplays => "将录像副本导出到资料目录以外",
        Prompt::Documents => "选择包含 Accounts 的 StarCraft II 文档目录",
        Prompt::Installation => "选择包含 StarCraft II.exe 的安装目录",
    };
    rfd::FileDialog::new().set_title(title).pick_folder()
}
