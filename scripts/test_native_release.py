"""Offline checks for the native distribution. Fixtures never execute an EXE or MSI."""

import base64
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
from unittest import TestCase, mock, skipUnless
import zipfile

from . import package_windows as packaging, publish_windows, verify_windows as verify


def image(*, dll=False, machine=0x8664, subsystem=2):
    content = bytearray(158)
    content[:2] = b"MZ"
    struct.pack_into("<I", content, 60, 64)
    struct.pack_into("<4sH", content, 64, b"PE\0\0", machine)
    struct.pack_into("<HH", content, 86, 0x2000 if dll else 0, 0x20B)
    struct.pack_into("<H", content, 156, subsystem)
    return bytes(content)


def uncompressed_cabinet(items):
    files = bytearray()
    content = bytearray()
    for name, data in items:
        files += struct.pack("<IIHHHH", len(data), len(content), 0, 0x5821, 0, 32) + name.encode("ascii") + b"\0"
        content += data
    offset = 44 + len(files)
    header = struct.pack("<4sIIIIIBBHHHHH", b"MSCF", 0, offset + 8 + len(content), 0, 44, 0,
                         3, 1, 1, len(items), 0, 0, 0)
    return header + struct.pack("<IHH", offset, 1, 0) + files + struct.pack("<IHH", 0, len(content), len(content)) + content


class ReleaseTools(TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="liang-release-tests-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.output = self.root / "out"
        self.dist = self.output / "dist"
        self.dist.mkdir(parents=True)
        for module in (packaging, verify):
            changes = mock.patch.multiple(module, ROOT=self.root, OUT=self.output, DIST=self.dist)
            changes.start()
            self.addCleanup(changes.stop)
        for item in ("native/src/main.rs", "native/src/lib.rs", "native/src/keys/global.tsv", "web/src/main.tsx",
                     "web/src/ui.css", "web/bundle.mjs", "web/package-lock.json", "web/package.json", "web/tsconfig.json",
                     "native/build.rs", "native/assets/liang-manager.rc", "native/assets/liang-manager.ico",
                     "scripts/package_windows.py", "scripts/installer.wxs", "LICENSE", "THIRD_PARTY_NOTICES.md"):
            self.write(item, item.encode())
        self.update_config = self.write("update-config.json", json.dumps({
            "schema": 1,
            "repository": "Example/Release",
            "channels": {
                "stable": {"public_key": base64.b64encode(bytes(range(32))).decode()},
                "beta": {"public_key": base64.b64encode(bytes(range(1, 33))).decode()},
            },
        }).encode())
        self.write("native/Cargo.toml", b'[package]\nname="liang-sc-manager"\nversion="1.2.3"\n')
        self.write("native/Cargo.lock", b'[[package]]\nname="webview2-com-sys"\nversion="0.38.2"\n')
        self.exe = self.write("out/target/release/liang-sc-manager.exe", image())
        self.loader = self.write("out/target/release/build/webview2-com-sys/hash/out/x64/WebView2Loader.dll", image(dll=True))
        self.msi = self.dist / "LiangSCManager-1.2.3-x64.msi"
        self.portable = self.dist / "LiangSCManager-1.2.3-x64-portable.zip"
        self.messages = [
            {"reason": "build-script-executed", "out_dir": str(self.root / "unrelated"), "package_id": "registry#other@1.2.3"},
            {"reason": "build-script-executed", "out_dir": str(self.loader.parents[1]),
             "package_id": "registry+https://github.com/rust-lang/crates.io-index#webview2-com-sys@0.38.2"},
            {"reason": "compiler-artifact", "target": {"name": "liang-sc-manager", "kind": ["bin"]},
             "executable": str(self.exe)},
        ]
        pinned = mock.patch.object(packaging, "LOADER_SHA256", hashlib.sha256(image(dll=True)).hexdigest())
        pinned.start()
        self.addCleanup(pinned.stop)

    def write(self, item, data):
        path = self.root / item
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def build(self, during_msi=None, *, installer=True):
        def fake_build(stage, version):
            self.assertEqual(version, "1.2.3")
            self.assertEqual({path.name for path in stage.iterdir()}, set(verify.PAYLOAD.values()))
            if during_msi:
                during_msi()
            target = stage / self.msi.name
            target.write_bytes(b"fixture")
            return target

        def fake_run(command, *args, capture=False):
            if command == "rustc":
                return "rustc 1.100.1\nhost: x86_64-pc-windows-gnu\n"
            if command == "npm.cmd":
                self.write("web/dist/index.html", b"offline fixture")
                return None
            self.assertEqual(command, "cargo")
            self.assertTrue((self.root / "web/dist/index.html").is_file())
            self.assertIn("--locked", args)
            return "\n".join(map(json.dumps, self.messages))

        with (mock.patch.object(packaging, "build_msi", fake_build), mock.patch.object(packaging, "run", fake_run),
              mock.patch("builtins.print")):
            packaging.build(installer=installer)

    def test_version_is_from_cargo_and_restricted_to_msi(self):
        self.assertEqual(packaging.version_of(self.root), "1.2.3")
        self.assertEqual(packaging.package_name("255.255.65535"), "LiangSCManager-255.255.65535-x64.msi")
        for value in (None, "1.2", "1.0.0-dev", "01.2.3", "1.2.３", "256.1.0", "1.256.0", "1.2.65536"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                packaging.package_name(value)

    def test_rejects_alternate_loader_or_multiple_outputs(self):
        for change in ("stale", "duplicate", "wrong-binary"):
            with self.subTest(change=change), self.assertRaises(SystemExit):
                messages = [entry.copy() for entry in self.messages]
                if change == "stale":
                    messages[1]["package_id"] = "registry#webview2-com-sys@0.1.1"
                elif change == "duplicate":
                    messages.append({**messages[1], "out_dir": str(self.root / "other")})
                else:
                    messages[2]["executable"] = str(self.root / "bin/old.exe")
                packaging.cargo_files(map(json.dumps, messages), self.root)
        self.loader.write_bytes(image(dll=True) + b"corrupt")
        with self.assertRaises(SystemExit):
            self.build()
        self.assertFalse(self.msi.exists())

    def test_rejects_wrong_subsystem_architecture_and_kind(self):
        for data in (image(dll=True), image(subsystem=3), image(machine=0x14C), image(machine=0xAA64), b"MZ"):
            self.exe.write_bytes(data)
            with self.assertRaises(SystemExit):
                self.build()
        self.assertFalse(self.msi.exists())

    def test_complete_distribution_and_rejects_stale_source_or_payload(self):
        self.build()
        self.write("docs/STATUS.md", b"updated after build")
        self.assertEqual(verify.check_manifest(), self.msi)
        for relative in ("web/src/ui.css", "web/package-lock.json", "native/Cargo.lock", "native/src/keys/global.tsv",
                         "native/assets/liang-manager.ico", "native/build.rs", "scripts/installer.wxs",
                         "THIRD_PARTY_NOTICES.md", "web/dist/index.html", self.msi, self.portable,
                         *(self.dist / name for name in verify.PAYLOAD.values())):
            path = self.root / relative
            old = path.read_bytes()
            path.write_bytes(bytes([old[0] ^ 1]) + old[1:])
            with self.subTest(path=relative), self.assertRaises(SystemExit):
                verify.check_manifest()
            path.write_bytes(old)
        self.write("native/src/new.rs", b"new module")
        with self.assertRaises(SystemExit):
            verify.check_manifest()

    def test_portable_only_then_same_version_rebuild_replaces_archive(self):
        self.build(installer=False)
        self.assertFalse(self.msi.exists())
        self.assertTrue(self.portable.is_file())
        report = self.output / "release-manifest.json"
        first = self.portable.read_bytes()
        artifacts = json.loads(report.read_text(encoding="utf-8"))["artifacts"]
        self.assertIn(packaging.fingerprint(self.portable), artifacts)
        self.assertEqual(len(artifacts), 5)
        self.assertEqual(verify.check_manifest(portable_only=True), self.portable)
        with self.assertRaises(SystemExit):
            verify.check_manifest()
        self.build()
        self.assertEqual(self.portable.read_bytes(), first)
        with self.assertRaises(SystemExit):
            verify.check_manifest(portable_only=True)
        self.write("THIRD_PARTY_NOTICES.md", b"new notices for the same version")
        self.build()
        self.assertNotEqual(self.portable.read_bytes(), first)
        with zipfile.ZipFile(self.portable) as bundle:
            self.assertCountEqual(bundle.namelist(), verify.PAYLOAD.values())
            for name in verify.PAYLOAD.values():
                self.assertEqual(bundle.read(name), (self.dist / name).read_bytes())
        self.assertEqual(verify.check_manifest(), self.msi)

    def test_portable_rejects_wrong_members_even_with_updated_archive_digest(self):
        self.build()
        report = self.output / "release-manifest.json"
        manifest = json.loads(report.read_text(encoding="utf-8"))
        items = [(name, (self.dist / name).read_bytes()) for name in verify.PAYLOAD.values()]
        replaced = items[:-1] + [(items[-1][0], b"x" * len(items[-1][1]))]
        for variant in (items[:-1], items + [("extra.txt", b"unused")], replaced):
            with self.subTest(names=[name for name, _ in variant]):
                with zipfile.ZipFile(self.portable, "w", zipfile.ZIP_DEFLATED) as bundle:
                    for name, content in variant:
                        bundle.writestr(name, content)
                for entry in manifest["artifacts"]:
                    if entry["name"] == self.portable.name:
                        entry.update(packaging.fingerprint(self.portable))
                report.write_text(json.dumps(manifest), encoding="utf-8")
                with self.assertRaisesRegex(SystemExit, "ZIP"):
                    verify.check_manifest()

    def test_source_change_aborts_publication(self):
        self.build()
        original = (self.output / "release-manifest.json").read_bytes()
        old_archive = self.portable.read_bytes()
        self.msi.write_bytes(b"keep the previous distribution")
        with self.assertRaises(SystemExit):
            self.build(lambda: self.write("web/src/main.tsx", b"changed"))
        self.assertEqual(self.msi.read_bytes(), b"keep the previous distribution")
        self.assertEqual(self.portable.read_bytes(), old_archive)
        self.assertEqual((self.output / "release-manifest.json").read_bytes(), original)

    def test_rejects_ambiguous_manifest_or_different_build_channel(self):
        self.build()
        manifest = self.output / "release-manifest.json"
        text = manifest.read_text(encoding="utf-8")
        manifest.write_text('{"schema":2,' + text[1:], encoding="utf-8")
        with self.assertRaises(ValueError):
            verify.check_manifest()
        manifest.write_text(text, encoding="utf-8")
        changed = json.loads(self.update_config.read_text(encoding="utf-8"))
        changed["channels"]["beta"]["public_key"] = base64.b64encode(bytes([9]) * 32).decode()
        self.update_config.write_text(json.dumps(changed), encoding="utf-8")
        with self.assertRaises(SystemExit):
            verify.check_manifest()

    def test_stable_and_beta_manifests_are_channel_and_signature_bound(self):
        key = publish_windows.Ed25519PrivateKey.from_private_bytes(bytes([17]) * 32)
        public = key.public_key()
        self.msi.write_bytes(b"synthetic offline test installer")
        with mock.patch.object(publish_windows, "datetime") as clock:
            clock.now.return_value.isoformat.return_value = "2026-12-19T12:00:00+00:00"
            stable = publish_windows.signed_manifest(
                "Example/Release", "1.2.3", self.msi, key, "测试一\n测试二", public, "stable")
            beta = publish_windows.signed_manifest(
                "Example/Release", "1.2.3", self.msi, key, "测试版说明", public, "beta")
        for result, channel, tag in ((stable, "stable", "v1.2.3"), (beta, "beta", "beta-v1.2.3")):
            signature = base64.b64decode(result.pop("signature"))
            public.verify(signature, publish_windows.canonical(result))
            self.assertEqual(result["channel"], channel)
            self.assertIn(f"/download/{tag}/", result["platforms"]["windows-x86_64"]["url"])
        for bad in ("", "nightly", None):
            with self.assertRaises(ValueError):
                publish_windows.signed_manifest(
                    "Example/Release", "1.2.3", self.msi, key, "说明", public, bad)

    def test_update_config_rejects_duplicate_channels_keys_and_shared_keys(self):
        base = json.loads(self.update_config.read_text(encoding="utf-8"))
        variants = [
            '{"schema":1,"schema":1,"repository":"Example/Release","channels":{}}',
            json.dumps({**base, "schema": 2}),
            json.dumps({**base, "repository": "bad/repo/name"}),
            json.dumps({**base, "channels": {"stable": base["channels"]["stable"]}}),
            json.dumps({**base, "channels": {
                "stable": base["channels"]["stable"], "beta": base["channels"]["stable"]}}),
        ]
        for text in variants:
            with self.subTest(text=text[:80]):
                self.update_config.write_text(text, encoding="utf-8")
                with self.assertRaises(SystemExit):
                    packaging.channel_settings()

    def test_publish_rejects_wrong_filename_and_invalid_notes_before_signing(self):
        key = mock.Mock()
        for label, version in ((" ", "1.2.3"), ("new release", "0.0.1"), ("x" * 4097, "1.2.3")):
            with self.assertRaises(ValueError):
                publish_windows.signed_manifest("example/repo", version, self.msi, key, label, None)
        key.sign.assert_not_called()

    @skipUnless(sys.platform == "win32", "requires SetupAPI")
    def test_windows_setupapi_checks_cabinet_files_without_installer(self):
        self.build()
        items = [(key, (self.dist / name).read_bytes()) for key, name in verify.PAYLOAD.items()]
        for variant in (items, items[:-1], items + [("other", b"unlisted")], items + items[:1],
                        items[:-1] + [(items[-1][0], b"x" * len(items[-1][1]))]):
            with self.subTest(items=len(variant)), tempfile.TemporaryDirectory(dir=self.root) as folder:
                cab = Path(folder) / "payload.cab"
                cab.write_bytes(uncompressed_cabinet(variant))
                if variant == items:
                    verify.check_cabinet(cab)
                else:
                    with self.assertRaises(SystemExit):
                        verify.check_cabinet(cab)
