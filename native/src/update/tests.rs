use super::*;
use ed25519_dalek::{Signer, SigningKey};
use serde_json::json;
use sha2::{Digest, Sha256};
use std::io::Cursor;

const PACKAGE: &[u8] = b"synthetic offline test installer";

fn fixture() -> (Channel, Value) {
    let channel = Channel::new(
        ReleaseChannel::Stable,
        "Example/Release",
        "0EqyMnQrtKs6E2i9RhXk5tAiSrcaAWuvhSCjMsl3hzc=",
    )
    .unwrap();
    let value: Value = serde_json::from_str(r#"{"channel":"stable","notes":"测试一\n测试二","platforms":{"windows-x86_64":{"sha256":"23c5779c2d58022fc12a59e11620bfac8259f0ff9978e2aa499b52c327190483","size":32,"url":"https://github.com/Example/Release/releases/download/v1.2.3/LiangSCManager-1.2.3-x64.msi"}},"pub_date":"2026-12-19T12:00:00+00:00","signature":"OPRS7nRCMeabtb4qMg4TQOwG01cr2fOTKkSVSUWcttrseXAh+9JaRg3awIQG/SDD3v4qsfm0ZxCFUV/zIx43Dw==","version":"1.2.3"}"#).unwrap();
    (channel, value)
}

fn signed(version: &str, revise: impl FnOnce(&mut Value)) -> (Channel, Value) {
    signed_for(ReleaseChannel::Stable, version, revise)
}

fn signed_for(
    kind: ReleaseChannel,
    version: &str,
    revise: impl FnOnce(&mut Value),
) -> (Channel, Value) {
    let seed = match kind {
        ReleaseChannel::Stable => [23u8; 32],
        ReleaseChannel::Beta => [19u8; 32],
    };
    let key = SigningKey::from_bytes(&seed);
    let channel = Channel::new(
        kind,
        "Example/Release",
        &STANDARD.encode(key.verifying_key().to_bytes()),
    )
    .unwrap();
    let tag = match kind {
        ReleaseChannel::Stable => format!("v{version}"),
        ReleaseChannel::Beta => format!("beta-v{version}"),
    };
    let mut value = json!({
        "notes":"测试更新", "version":version, "channel":kind.name(),
        "platforms":{"windows-x86_64": {
            "url":format!("{}/download/{tag}/{}",channel.base,package_name(version)),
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
fn legacy_stable_manifest_without_channel_remains_supported() {
    let stable = Channel::new(
        ReleaseChannel::Stable,
        "Example/Release",
        "2nsuRUu2UpEc6QSxdGz1bU+ZU017PtidEVlxYZhfpkQ=",
    )
    .unwrap();
    let beta = Channel::new(
        ReleaseChannel::Beta,
        "Example/Release",
        "2nsuRUu2UpEc6QSxdGz1bU+ZU017PtidEVlxYZhfpkQ=",
    )
    .unwrap();
    let legacy = r#"{"version":"1.2.3","notes":"测试一\n测试二","pub_date":"2026-12-19T12:00:00+00:00","platforms":{"windows-x86_64":{"url":"https://github.com/Example/Release/releases/download/v1.2.3/LiangSCManager-1.2.3-x64.msi","size":32,"sha256":"23c5779c2d58022fc12a59e11620bfac8259f0ff9978e2aa499b52c327190483"}},"signature":"cAaFN8ri5Upuq9/NcJitIQ0UNAc8pNpHXVfXQmxZtRUUblztx1ryAopmA+291QTMouVv+N56C9l0Ijb0RJJWDA=="}"#;
    let (manifest, _) = stable.parse(legacy.as_bytes()).unwrap();
    assert_eq!(manifest.channel, ReleaseChannel::Stable);
    assert!(beta.parse(legacy.as_bytes()).is_err());
}

#[test]
fn python_signed_beta_manifest_uses_the_beta_feed_and_key() {
    let beta = Channel::new(
        ReleaseChannel::Beta,
        "Example/Release",
        "Zs1gi5KLiOUODv6qM/rxxDzv4HKUsLh+n+CrpqPPdjM=",
    )
    .unwrap();
    let raw = r#"{"channel":"beta","notes":"测试版","platforms":{"windows-x86_64":{"sha256":"23c5779c2d58022fc12a59e11620bfac8259f0ff9978e2aa499b52c327190483","size":32,"url":"https://github.com/Example/Release/releases/download/beta-v1.2.3/LiangSCManager-1.2.3-x64.msi"}},"signature":"V/hTxlXCljVUdXt4kgdFaEPp5Z9UiMNSQvgW6Na4zIZkC6tHpgsIJvsQPpNUGOjzF6Shjw6ACq8kcbd9dUb1Cg==","version":"1.2.3"}"#;
    let payload = beta
        .check(|url| {
            assert_eq!(
                url,
                "https://github.com/Example/Release/releases/download/beta-channel/latest.json"
            );
            Ok(Cursor::new(raw.as_bytes()))
        })
        .unwrap();
    assert_eq!(payload["channel"], "beta");
    let (manifest, _) = beta.parse(raw.as_bytes()).unwrap();
    assert_eq!(manifest.channel, ReleaseChannel::Beta);
}

#[test]
fn trusted_channels_are_validated_independently() {
    assert!(configured());
    assert!(configured_for("stable"));
    assert!(configured_for("beta"));
    assert_eq!(check("other").unwrap_err(), "更新通道无效，请重新选择。");
    let stable = Channel::configured(ReleaseChannel::Stable).unwrap();
    let beta = Channel::configured(ReleaseChannel::Beta).unwrap();
    assert_ne!(stable.key.to_bytes(), beta.key.to_bytes());

    let key = "2nsuRUu2UpEc6QSxdGz1bU+ZU017PtidEVlxYZhfpkQ=";
    let only_beta = format!(
        r#"{{"schema":1,"repository":"Example/Release","channels":{{"beta":{{"public_key":"{key}"}}}}}}"#
    );
    assert!(Channel::from_config(ReleaseChannel::Stable, &only_beta).is_err());
    assert!(Channel::from_config(ReleaseChannel::Beta, &only_beta).is_ok());
    for config in [
        "{}".to_string(),
        r#"{"schema":2,"repository":"Example/Release","channels":{}}"#.to_string(),
        format!(
            r#"{{"schema":1,"repository":"Example/Release","channels":{{"stable":{{"public_key":"{key}"}},"extra":true}}}}"#
        ),
        format!(
            r#"{{"schema":1,"repository":"bad/repo/name","channels":{{"stable":{{"public_key":"{key}"}}}}}}"#
        ),
    ] {
        assert!(Channel::from_config(ReleaseChannel::Stable, &config).is_err());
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
        assert!(Channel::new(ReleaseChannel::Stable, name, key).is_err());
    }
    assert!(Channel::new(
        ReleaseChannel::Stable,
        "Example/Release",
        &STANDARD.encode([0u8; 32])
    )
    .is_err());
}

#[test]
fn stable_and_beta_use_separate_feeds_tags_and_signature_domains() {
    let stable = Channel::new(
        ReleaseChannel::Stable,
        "Example/Release",
        "2nsuRUu2UpEc6QSxdGz1bU+ZU017PtidEVlxYZhfpkQ=",
    )
    .unwrap();
    let beta_key = &STANDARD.encode([19u8; 32]);
    let beta = Channel::new(ReleaseChannel::Beta, "Example/Release", beta_key).unwrap();
    assert!(stable
        .check(|url| {
            assert_eq!(
                url,
                "https://github.com/Example/Release/releases/latest/download/latest.json"
            );
            Ok(Cursor::new(&b"{}"[..]))
        })
        .is_err());
    assert!(beta
        .check(|url| {
            assert_eq!(
                url,
                "https://github.com/Example/Release/releases/download/beta-channel/latest.json"
            );
            Ok(Cursor::new(&b"{}"[..]))
        })
        .is_err());

    let (actual_beta, raw) = signed_for(ReleaseChannel::Beta, "255.255.65535", |_| {});
    assert_eq!(raw["channel"], "beta");
    assert!(raw["platforms"]["windows-x86_64"]["url"]
        .as_str()
        .unwrap()
        .contains("/download/beta-v255.255.65535/"));
    assert!(actual_beta
        .parse(&serde_json::to_vec(&raw).unwrap())
        .is_ok());
    assert!(stable.parse(&serde_json::to_vec(&raw).unwrap()).is_err());

    let (actual_stable, raw) = signed_for(ReleaseChannel::Stable, "255.255.65535", |_| {});
    assert_eq!(raw["channel"], "stable");
    assert!(actual_stable
        .parse(&serde_json::to_vec(&raw).unwrap())
        .is_ok());
    assert!(beta.parse(&serde_json::to_vec(&raw).unwrap()).is_err());
    let mut mismatched = raw.clone();
    mismatched["channel"] = "beta".into();
    assert!(actual_stable
        .parse(&serde_json::to_vec(&mismatched).unwrap())
        .is_err());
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
