"""Check the native release and read its MSI payload without launching an installer."""

import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
from pathlib import Path
import re
import stat
import sys
import tempfile
from xml.etree import ElementTree
import zipfile
import zlib

if __package__:
    from . import package_windows as packaging
else:
    import package_windows as packaging

ROOT = packaging.ROOT
OUT = ROOT / "out"
DIST = OUT / "dist"
UPGRADE_CODE = "17F37B4E-0CCF-49F2-A657-825634ABB2B3"
PAYLOAD = {
    "Executable": packaging.EXE_NAME,
    "WebViewLoader": packaging.LOADER_NAME,
    "License": "LICENSE",
    "Notices": "THIRD_PARTY_NOTICES.md",
}


def check_portable(archive):
    expected = set(PAYLOAD.values())
    try:
        with zipfile.ZipFile(archive) as bundle:
            members = bundle.infolist()
            if len(members) != len(expected) or set(bundle.namelist()) != expected:
                raise SystemExit("便携 ZIP 必须且只能包含四个指定文件，每个文件仅一份。")
            for member in members:
                target = DIST / member.filename
                if (member.orig_filename != member.filename or member.flag_bits & 1
                        or member.is_dir() or stat.S_ISLNK(member.external_attr >> 16)
                        or member.file_size != target.stat().st_size):
                    raise SystemExit(f"便携 ZIP 成员属性或长度异常：{member.filename}")
                with bundle.open(member) as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                if digest != packaging.sha256(target):
                    raise SystemExit(f"便携 ZIP 与本次构建内容不符：{member.filename}")
    except (OSError, ValueError, EOFError, RuntimeError, zipfile.BadZipFile, zlib.error) as error:
        raise SystemExit("无法读取或校验便携 ZIP。") from error


def check_manifest(*, portable_only=False):
    version = packaging.version_of(ROOT)
    installer = DIST / packaging.package_name(version)
    manifest = OUT / "release-manifest.json"
    if OUT.resolve(strict=True) != OUT or DIST.resolve(strict=True) != DIST or manifest.resolve(strict=True) != manifest:
        raise SystemExit("构建输出目录或清单已被重定向。")
    report = json.loads(manifest.read_text(encoding="utf-8"), object_pairs_hook=packaging.unique_object)
    if (not isinstance(report, dict) or report.get("schema") != 2 or report.get("version") != version
            or report.get("architecture") != "windows-x86_64" or report.get("target") != packaging.TARGET):
        raise SystemExit("构建清单与当前原生版本或目标架构不符。")
    channel = packaging.channel_settings()
    if report.get("channel") != channel or report.get("updater_enabled") is not bool(channel):
        raise SystemExit("更新仓库或公钥与构建时不符。")
    if report.get("source_sha256") != packaging.source_sha256(ROOT):
        raise SystemExit("构建清单缺少源码摘要或与当前构建输入不符，请重新构建。")
    if report.get("web_sha256") != packaging.sha256(ROOT / "web/dist/index.html"):
        raise SystemExit("前端页面与构建时不符。")
    entries = report.get("artifacts")
    archive = DIST / packaging.portable_name(version)
    paths = [DIST / name for name in PAYLOAD.values()] + [archive]
    if not portable_only:
        paths.append(installer)
    if not isinstance(entries, list) or len(entries) != len(paths):
        raise SystemExit("请核对本次构建的便携 ZIP、四个发行文件及所选模式是否要求 MSI。")
    for path in paths:
        if packaging.fingerprint(path) not in entries:
            raise SystemExit(f"版本文件名、大小或 SHA-256 与构建清单不符：{path.name}")
    if any(packaging.sha256(DIST / name) != packaging.sha256(ROOT / name) for name in packaging.NOTICES):
        raise SystemExit("构建中的许可或第三方声明与源码不符。")
    if packaging.sha256(DIST / packaging.LOADER_NAME) != packaging.LOADER_SHA256:
        raise SystemExit("WebView2 Loader 不是已核验的 x64 版本。")
    if not portable_only and not 0 < installer.stat().st_size <= packaging.MAX_PACKAGE:
        raise SystemExit("安装包大小无效。")
    check_portable(archive)
    packaging.check_pe(DIST / packaging.EXE_NAME)
    packaging.check_pe(DIST / packaging.LOADER_NAME, dll=True)
    return archive if portable_only else installer


class CabinetItem(ctypes.Structure):
    _fields_ = [
        ("name", wintypes.LPCWSTR), ("size", wintypes.DWORD), ("error", wintypes.DWORD),
        ("date", wintypes.WORD), ("time", wintypes.WORD), ("attributes", wintypes.WORD),
        ("target", wintypes.WCHAR * 260),
    ]


class ExtractedFile(ctypes.Structure):
    _fields_ = [("target", wintypes.LPCWSTR), ("source", wintypes.LPCWSTR),
                ("error", wintypes.DWORD), ("flags", wintypes.DWORD)]


def check_cabinet(cabinet):
    notification = ctypes.WINFUNCTYPE(wintypes.UINT, ctypes.c_void_p, wintypes.UINT, ctypes.c_size_t, ctypes.c_size_t)
    iterate = ctypes.WinDLL("setupapi.dll", use_last_error=True).SetupIterateCabinetW
    iterate.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, notification, ctypes.c_void_p]
    iterate.restype = wintypes.BOOL
    remaining = PAYLOAD.copy()
    extracted = set()
    failures = []

    @notification
    def callback(context, event, first, second):
        try:
            if event == 16:
                return 0
            if event == 17:
                item = CabinetItem.from_address(first)
                name = remaining.pop(item.name)
                target = cabinet.parent / name
                if item.size != (DIST / name).stat().st_size or target.exists():
                    raise ValueError("CAB 成员长度异常或重复。")
                item.target = str(target)
                return 1
            if event == 19:
                result = ExtractedFile.from_address(first)
                if result.error:
                    raise OSError(result.error, "CAB 解压失败。")
                extracted.add(Path(result.target))
                return 0
            raise ValueError("安装包不应依赖其他分卷。")
        except Exception as error:
            failures.append(str(error))
            return 0 if event == 17 else 13

    if not iterate(str(cabinet), 0, callback, None) or failures or remaining:
        raise SystemExit("无法核验内嵌 CAB 或文件集合异常。")
    expected = {cabinet.parent / name for name in PAYLOAD.values()}
    if extracted != expected:
        raise SystemExit("CAB 实际输出的文件集合不符。")
    for path in expected:
        if packaging.fingerprint(path) != packaging.fingerprint(DIST / path.name):
            raise SystemExit(f"MSI 内嵌内容与发行目录不符：{path.name}")


def check_package(installer):
    version = packaging.version_of(ROOT)
    source = ElementTree.parse(ROOT / "scripts" / "installer.wxs").find(".//{*}Product")
    if source is None or source.get("UpgradeCode", "").upper() != UPGRADE_CODE:
        raise SystemExit("WiX 产品升级代码不符合当前发布约定。")

    windows_installer = ctypes.WinDLL("msi.dll")
    handle = wintypes.UINT
    pointer = ctypes.POINTER(handle)

    def api(name, *arguments):
        function = getattr(windows_installer, name)
        function.argtypes = arguments
        function.restype = handle
        return function

    open_database = api("MsiOpenDatabaseW", wintypes.LPCWSTR, wintypes.LPCWSTR, pointer)
    open_view = api("MsiDatabaseOpenViewW", handle, wintypes.LPCWSTR, pointer)
    execute = api("MsiViewExecute", handle, handle)
    fetch = api("MsiViewFetch", handle, pointer)
    get_string = api("MsiRecordGetStringW", handle, handle, wintypes.LPWSTR, pointer)
    read_stream = api("MsiRecordReadStream", handle, handle, ctypes.c_void_p, pointer)
    get_summary = api("MsiGetSummaryInformationW", handle, wintypes.LPCWSTR, handle, pointer)
    get_summary_property = windows_installer.MsiSummaryInfoGetPropertyW
    get_summary_property.argtypes = [handle, handle, pointer, ctypes.POINTER(ctypes.c_int),
                                     ctypes.POINTER(wintypes.FILETIME), wintypes.LPWSTR, pointer]
    get_summary_property.restype = handle
    close = api("MsiCloseHandle", handle)

    def verify(code):
        if code:
            raise SystemExit(f"Windows Installer 只读校验失败：{code}")

    database = handle()
    verify(open_database(str(installer), None, ctypes.byref(database)))

    def rows(table, *fields):
        def quote(value):
            return f"`{value}`"

        view = handle()
        query = "SELECT " + ",".join(quote(field) for field in fields) + " FROM " + quote(table)
        verify(open_view(database, query, ctypes.byref(view)))
        try:
            verify(execute(view, 0))
            results = []
            while True:
                record = handle()
                status = fetch(view, ctypes.byref(record))
                if status == 259:
                    break
                verify(status)
                try:
                    result = []
                    for field in range(1, len(fields) + 1):
                        length = handle(8192)
                        value = ctypes.create_unicode_buffer(length.value)
                        verify(get_string(record, field, value, ctypes.byref(length)))
                        result.append(value.value)
                    results.append(result)
                finally:
                    close(record)
            return results
        finally:
            close(view)

    def check_stream(name):
        if not re.fullmatch(r"#[A-Za-z0-9_.-]+[.]cab", name, flags=re.IGNORECASE):
            raise SystemExit("必须使用内嵌 CAB。")
        view = handle()
        query = f"SELECT `Data` FROM `_Streams` WHERE `Name`='{name[1:]}'"
        verify(open_view(database, query, ctypes.byref(view)))
        record = handle()
        try:
            verify(execute(view, 0))
            verify(fetch(view, ctypes.byref(record)))
            with tempfile.TemporaryDirectory(prefix="verify-cab-", dir=OUT) as directory:
                cabinet = Path(directory) / "payload.cab"
                buffer = ctypes.create_string_buffer(65536)
                with cabinet.open("xb") as stream:
                    while True:
                        count = handle(len(buffer))
                        verify(read_stream(record, 1, buffer, ctypes.byref(count)))
                        if not count.value:
                            break
                        stream.write(buffer.raw[:count.value])
                        if stream.tell() > packaging.MAX_PACKAGE:
                            raise SystemExit("内嵌 CAB 长度异常。")
                check_cabinet(cabinet)
        finally:
            if record.value:
                close(record)
            close(view)

    summary = handle()
    try:
        verify(get_summary(database, None, 0, ctypes.byref(summary)))
        data_type = handle()
        integer = ctypes.c_int()
        stamp = wintypes.FILETIME()
        length = handle(128)
        value = ctypes.create_unicode_buffer(length.value)
        verify(get_summary_property(summary, 7, ctypes.byref(data_type), ctypes.byref(integer),
                                    ctypes.byref(stamp), value, ctypes.byref(length)))
        if not value.value.startswith("x64;"):
            raise SystemExit(f"安装包目标架构不是 x64：{value.value}")

        properties = dict(rows("Property", "Property", "Value"))
        if (properties.get("ProductName") != source.get("Name") or properties.get("ProductVersion") != version
                or properties.get("ALLUSERS", "")):
            raise SystemExit("MSI 版本号或当前用户安装范围不符。")
        if properties.get("UpgradeCode", "").strip("{}").upper() != UPGRADE_CODE:
            raise SystemExit("MSI 升级标识不符合当前发布约定。")

        files = rows("File", "File", "FileName", "FileSize", "Component_")
        components = rows("Component", "Component", "Directory_", "Attributes", "KeyPath")
        component_attributes = {name: int(attributes) for name, directory, attributes, key_path in components}
        expected_files = {key: (name, (DIST / name).stat().st_size) for key, name in PAYLOAD.items()}
        actual_files = {key: (name.split("|")[-1], int(size)) for key, name, size, _ in files}
        if (actual_files != expected_files or len(files) != len(expected_files) or len(components) != 1
                or set(component_attributes) != {"DesktopApp"} or components[0][1] != "INSTALLDIR"):
            raise SystemExit("MSI 程序、WebView2 Loader、许可证或第三方声明的文件清单不符。")
        if any(component != "DesktopApp" for _, _, _, component in files):
            raise SystemExit("MSI 文件超出已核验的应用组件。")
        if not component_attributes["DesktopApp"] & 256:
            raise SystemExit("MSI 应用组件未声明 x64 架构。")
        registry = rows("Registry", "Root", "Key", "Name", "Value")
        if registry != [["1", r"Software\LiangSCManager\Installer", "Version", version]]:
            raise SystemExit("MSI 的注册表目标或版本不符合当前用户安装范围。")

        shortcuts = rows("Shortcut", "Directory_", "Target", "WkDir", "Icon_")
        if shortcuts != [["ProgramMenuFolder", "[#Executable]", "INSTALLDIR", "ApplicationIcon.ico"]]:
            raise SystemExit("开始菜单快捷方式不符合当前发布约定。")
        if rows("Icon", "Name") != [["ApplicationIcon.ico"]] or properties.get("ARPPRODUCTICON") != "ApplicationIcon.ico":
            raise SystemExit("MSI 开始菜单图标不符合当前发布约定。")
        directories = {key: (parent, name.split("|")[-1])
                       for key, parent, name in rows("Directory", "Directory", "Directory_Parent", "DefaultDir")}
        if directories.get("Applications") != ("LocalAppDataFolder", "Programs") or \
                directories.get("INSTALLDIR") != ("Applications", "LiangSCManager"):
            raise SystemExit("MSI 安装目录不在当前用户 LocalAppData 下。")

        upgrades = rows("Upgrade", "UpgradeCode", "VersionMin", "VersionMax", "Attributes", "ActionProperty")
        expected_ranges = {
            ("", version, "1", "WIX_UPGRADE_DETECTED"),
            (version, "", "2", "WIX_DOWNGRADE_DETECTED"),
        }
        if (len(upgrades) != len(expected_ranges)
                or any(code.strip("{}").upper() != UPGRADE_CODE for code, *_ in upgrades)
                or {tuple(fields) for _, *fields in upgrades} != expected_ranges):
            raise SystemExit("MSI 升级或降级检测范围不符。")
        conditions = {expression.strip(): hint for expression, hint in rows("LaunchCondition", "Condition", "Description")}
        if "NOT WIX_DOWNGRADE_DETECTED" not in conditions:
            raise SystemExit("MSI 缺少阻止降级的启动条件。")
        runtime = ('Installed OR (WEBVIEW2_MACHINE AND WEBVIEW2_MACHINE <> "0.0.0.0") '
                   'OR (WEBVIEW2_USER AND WEBVIEW2_USER <> "0.0.0.0")')
        if "Evergreen Standalone Installer (x64)" not in conditions.get(runtime, ""):
            raise SystemExit("MSI 缺少 WebView2 安装前检查或离线准备指引。")
        key = r"SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
        search = sorted(rows("AppSearch", "Property", "Signature_"))
        registry_search = sorted(rows("RegLocator", "Signature_", "Root", "Key", "Name", "Type"))
        if (search != [["WEBVIEW2_MACHINE", "WebViewMachine"], ["WEBVIEW2_USER", "WebViewUser"]]
                or registry_search != [["WebViewMachine", "2", key, "pv", "2"], ["WebViewUser", "1", key, "pv", "2"]]):
            raise SystemExit("MSI 的 WebView2 运行时搜索范围与预期不一致。")

        sequence = dict(rows("InstallExecuteSequence", "Action", "Sequence"))
        try:
            if not int(sequence["AppSearch"]) < int(sequence["LaunchConditions"]) < int(sequence["InstallInitialize"]):
                raise SystemExit("MSI 必须先检测运行时，再检查启动条件和开始安装。")
            timing = [int(sequence[action]) for action in
                      ("FindRelatedProducts", "InstallInitialize", "RemoveExistingProducts", "InstallFiles", "InstallFinalize")]
        except (KeyError, ValueError) as exc:
            raise SystemExit("MSI MajorUpgrade 事务顺序无效。") from exc
        if timing != sorted(set(timing)):
            raise SystemExit("MSI 必须在替换新版文件之前、事务开始之后移除旧版。")

        tables = {name for name, in rows("_Tables", "Name")}
        if ("RemoveFile" not in tables
                or rows("RemoveFile", "FileName", "DirProperty", "InstallMode") != [["", "INSTALLDIR", "2"]]):
            raise SystemExit("卸载清理范围超出当前用户应用目录。")
        if tables.intersection({"CustomAction", "RemoveRegistry", "ServiceInstall", "ServiceControl", "Environment"}):
            raise SystemExit("MSI 存在超出审阅范围的执行或系统改动表。")
        cabinets = rows("Media", "Cabinet")
        if len(cabinets) != 1:
            raise SystemExit("安装包应仅含一个内嵌 CAB。")
        check_stream(cabinets[0][0])
    finally:
        if summary.value:
            close(summary)
        close(database)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--portable-only", action="store_true", help="核验未构建 MSI 的便携版清单")
    args = parser.parse_args()
    if sys.platform != "win32" or sys.maxsize < 2**32:
        raise SystemExit("请在 Windows x64 上运行此核验。")
    if args.portable_only:
        archive = check_manifest(portable_only=True)
        print(f"核验通过：{archive.name}，便携 ZIP 与四个发行文件及清单一致。")
        return
    installer = check_manifest()
    check_package(installer)
    check_manifest()
    print(f"核验通过：{installer.name}，便携 ZIP、清单、架构、安装范围、升级规则及 CAB 内容均符合预期。未运行安装器。")


if __name__ == "__main__":
    main()
