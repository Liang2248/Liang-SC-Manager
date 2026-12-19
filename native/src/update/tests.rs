use super::*;
use ed25519_dalek::{Signer, SigningKey};
use serde_json::json;
use sha2::{Digest, Sha256};
use std::io::Cursor;

const PACKAGE: &[u8] = b"synthetic offline test installer";

fn fixture() -> (Channel, Value) {
    let channel = Channel::new(
        "Example/Release",
        "2nsuRUu2UpEc6QSxdGz1bU+ZU017PtidEVlxYZhfpkQ=",
    )
    .unwrap();
    let value: Value = serde_json::from_str(r#"{"version":"1.2.3","notes":"测试一\n测试二","pub_date":"2026-12-19T12:00:00+00:00","platforms":{"windows-x86_64":{"url":"https://github.com/Example/Release/releases/download/v1.2.3/LiangSCManager-1.2.3-x64.msi","size":32,"sha256":"23c5779c2d58022fc12a59e11620bfac8259f0ff9978e2aa499b52c327190483"}},"signature":"cAaFN8ri5Upuq9/NcJitIQ0UNAc8pNpHXVfXQmxZtRUUblztx1ryAopmA+291QTMouVv+N56C9l0Ijb0RJJWDA=="}"#).unwrap();
    (channel, value)
}

fn signed(version: &str, revise: impl FnOnce(&mut Value)) -> (Channel, Value) {
    let key = SigningKey::from_bytes(&[17u8; 32]);
    let channel = Channel::new(
        "Example/Release",
        &STANDARD.encode(key.verifying_key().to_bytes()),
    )
    .unwrap();
    let mut value = json!({
        "notes":"测试更新", "version":version,
        "platforms":{"windows-x86_64": {
            "url":format!("{}/download/v{version}/{}",channel.base,package_name(version)),
            "size":PACKAGE.len(),"sha256":format!("{:x}", Sha256::digest(PACKAGE))
        }}
    });
    revise(&mut value);
    value.sort_all_objects();
    value["signature"] = STANDARD
        .encode(key.sign(&serde_json::to_vec(&value).unwrap()).to_bytes())
        .into();
    (channel, value)
}

#[test]
fn python_signed_manifest_round_trips_through_json() {
    let (channel, raw) = fixture();
    let from_server = channel
        .check(|url| {
            assert_eq!(
                url,
                "https://github.com/Example/Release/releases/latest/download/latest.json"
            );
            Ok(Cursor::new(serde_json::to_vec_pretty(&raw).unwrap()))
        })
        .unwrap();
    if version(env!("CARGO_PKG_VERSION")).unwrap() < [1, 2, 3] {
        assert_eq!(raw, from_server);
    }
    let (release, roundtrip) = channel.parse(&serde_json::to_vec(&raw).unwrap()).unwrap();
    assert_eq!(roundtrip, raw);
    assert_eq!(release.notes, "测试一\n测试二");
}

#[test]
fn offline_when_channel_configuration_missing_or_invalid() {
    if REPOSITORY.is_none() || PUBLIC_KEY.is_none() {
        assert!(!configured());
        assert_eq!(check().unwrap_err(), OFFLINE);
    }
    for name in [
        "",
        "name",
        "a/../x",
        "invalid#name/project",
        "a/.b",
        "a/b#c",
        "a/b/",
    ] {
        assert!(Channel::new(name, "2nsuRUu2UpEc6QSxdGz1bU+ZU017PtidEVlxYZhfpkQ=").is_err());
    }
    assert!(Channel::new("Example/Release", &STANDARD.encode([0u8; 32])).is_err());
}

#[test]
fn rejects_unverified_or_ambiguous_metadata() {
    let (channel, raw) = fixture();
    let encoded = raw.to_string();
    for key in ["notes", "signature", "windows-x86_64", "size"] {
        let pattern = format!("\"{key}\":");
        let duplicate = encoded.replacen(&pattern, &format!("{pattern}0,{pattern}"), 1);
        assert!(channel.parse(duplicate.as_bytes()).is_err());
    }
    let mut forged = raw.clone();
    forged["notes"] = "已更改".into();
    assert!(channel.next_release(&forged).is_err());
    assert!(channel.parse(&vec![b' '; MAX_METADATA + 1]).is_err());
    assert!(channel.parse(b"{}").is_err());
    let (other, _) = signed("1.2.3", |_| {});
    assert!(other.parse(encoded.as_bytes()).is_err());
}

#[test]
fn even_signed_packages_require_exact_platform_url_size_and_digest() {
    for (field, value) in [("url",json!("https://example.org/install.msi")), ("url",json!("https://github.com/Example/Release/releases/download/v1.2.4/LiangSCManager-1.2.3-x64.msi")), ("size",json!(0)), ("size",json!(true)), ("size",json!(MAX_INSTALLER + 1)), ("sha256",json!("A".repeat(64)))] {
        let (channel, raw) = signed("1.2.3", |item| item["platforms"]["windows-x86_64"][field] = value);
        assert!(channel.parse(&serde_json::to_vec(&raw).unwrap()).is_err());
    }
    let (channel, raw) = signed("1.2.3", |item| item["notes"] = "字".repeat(4097).into());
    assert!(channel.parse(&serde_json::to_vec(&raw).unwrap()).is_err());
}

#[test]
fn checks_do_not_offer_downgrades_or_same_version() {
    assert!(version("0.2.10").unwrap() > version("0.2.9").unwrap());
    for invalid in [
        "01.0.0",
        "1.2",
        "1.2.3.4",
        "255.255.65536",
        "256.0.0",
        "0.256.0",
        "1.0.1-pre",
        "+1.0.1",
        "1..1",
    ] {
        assert!(version(invalid).is_err());
    }
    for old in ["0.0.0", env!("CARGO_PKG_VERSION")] {
        let (channel, raw) = signed(old, |_| {});
        assert!(channel
            .check(|_| Ok(Cursor::new(raw.to_string())))
            .unwrap()
            .is_null());
        assert!(channel.next_release(&raw).is_err());
    }
}

#[test]
fn download_cancelled_before_network_is_inert() {
    let (channel, release) = fixture();
    let root = tempfile::tempdir().unwrap();
    let result = download_with(
        &channel,
        root.path(),
        &release,
        &AtomicBool::new(true),
        |_| -> Result<&[u8], String> { panic!("不应请求网络") },
    );
    assert_eq!(result.unwrap_err(), CANCELLED);
    assert_eq!(fs::read_dir(root.path()).unwrap().count(), 0);
}

#[test]
fn interrupted_or_bad_download_leaves_no_partial_file() {
    let (channel, release) = signed("255.255.65535", |_| {});
    let root = tempfile::tempdir().unwrap();
    let flag = AtomicBool::new(false);
    for data in [
        PACKAGE[..3].to_vec(),
        vec![b'!'; PACKAGE.len()],
        vec![b'?'; PACKAGE.len() + 1],
    ] {
        assert!(
            download_with(&channel, root.path(), &release, &flag, |_| Ok(Cursor::new(
                data
            )))
            .is_err()
        );
        assert_eq!(
            fs::read_dir(root.path().join("updates")).unwrap().count(),
            0
        );
    }
    let result = download_with(&channel, root.path(), &release, &flag, |_| {
        flag.store(true, Ordering::Release);
        Ok(PACKAGE)
    });
    assert_eq!(result.unwrap_err(), CANCELLED);
    assert_eq!(
        fs::read_dir(root.path().join("updates")).unwrap().count(),
        0
    );
}

#[test]
fn download_and_launch_recheck_signed_manifest_and_local_installer() {
    let (channel, mut metadata) = signed("255.255.65535", |_| {});
    let root = tempfile::tempdir().unwrap();
    let flag = AtomicBool::new(false);
    download_with(&channel, root.path(), &metadata, &flag, |url| {
        assert_eq!(url, metadata["platforms"]["windows-x86_64"]["url"]);
        Ok(PACKAGE)
    })
    .unwrap();
    download_with(
        &channel,
        root.path(),
        &metadata,
        &flag,
        |_| -> Result<&[u8], String> { panic!("已验证的本地安装包不应重复下载") },
    )
    .unwrap();
    let mut called = false;
    launch_with(&channel, root.path(), &metadata, |path| {
        assert_eq!(fs::read(path).unwrap(), PACKAGE);
        called = true;
        Ok(())
    })
    .unwrap();
    assert!(called);
    let path = root
        .path()
        .join("updates")
        .join(package_name("255.255.65535"));
    fs::write(&path, vec![b'!'; PACKAGE.len()]).unwrap();
    assert!(launch_with(&channel, root.path(), &metadata, |_| panic!(
        "禁止启动被更改的安装包"
    ))
    .is_err());
    fs::write(&path, PACKAGE).unwrap();
    metadata["version"] = "1.0.1".into();
    assert!(launch_with(&channel, root.path(), &metadata, |_| panic!(
        "禁止启动伪造版本"
    ))
    .is_err());
    assert!(download_with(
        &channel,
        root.path(),
        &metadata,
        &flag,
        |_| -> Result<&[u8], String> { panic!("禁止下载伪造版本") }
    )
    .is_err());
}
