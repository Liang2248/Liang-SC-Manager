use std::{env, path::PathBuf, process::Command};

fn main() {
    println!("cargo:rerun-if-changed=assets/liang-manager.rc");
    println!("cargo:rerun-if-changed=assets/liang-manager.ico");
    println!("cargo:rerun-if-env-changed=WINDRES");

    if env::var("CARGO_CFG_TARGET_OS").as_deref() != Ok("windows") {
        return;
    }

    let compiler = env::var_os("WINDRES").unwrap_or_else(|| "windres".into());
    let output = PathBuf::from(env::var_os("OUT_DIR").expect("Cargo provides an output directory"))
        .join("liang-manager-resource.o");
    let status = Command::new(compiler)
        .arg(if cfg!(windows) {
            "--preprocessor=more.com"
        } else {
            "--preprocessor=cat"
        })
        .args(["--input-format=rc", "--output-format=coff"])
        .arg("--output")
        .arg(&output)
        .arg("liang-manager.rc")
        .current_dir("assets")
        .status()
        .expect("install MinGW-w64 binutils and set WINDRES when it is not on PATH");
    assert!(
        status.success(),
        "cannot embed the Windows application icon"
    );
    println!(
        "cargo:rustc-link-arg-bin=liang-sc-manager={}",
        output.display()
    );
}
