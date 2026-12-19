"""Check the local release manifest and administratively extract the built MSI."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"
DIST = OUT / "dist"
EXE = DIST / "LiangSCManager.exe"
UPGRADE_CODE = "17F37B4E-0CCF-49F2-A657-825634ABB2B3"


def fingerprint(path):
    from scripts.package_windows import sha256

    if not path.is_file() or path.resolve(strict=True) != path:
        raise SystemExit(f"文件缺失或路径被重定向：{path}")
    return {"name": path.name, "size": path.stat().st_size, "sha256": sha256(path)}


def check_manifest():
    from manager.updates_core import VERSION, package_name, unique_object
    from scripts.package_windows import source_sha256

    installer = DIST / package_name(VERSION)
    report = json.loads((OUT / "release-manifest.json").read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    if report.get("version") != VERSION or report.get("architecture") != "windows-x86_64":
        raise SystemExit("构建清单与当前版本或目标架构不符。")
    if report.get("source_sha256") != source_sha256(ROOT):
        raise SystemExit("构建清单缺少源码摘要或与当前构建输入不符，请重新构建。")
    entries = report.get("artifacts")
    if not isinstance(entries, list) or len(entries) != 2:
        raise SystemExit("构建清单必须仅包含窗口版 EXE 和 MSI。")
    for path in (EXE, installer):
        if fingerprint(path) not in entries:
            raise SystemExit(f"版本文件名、大小或 SHA-256 与构建清单不符：{path.name}")
    return installer


def check_payload(stage, installer):
    expected = {path.name: fingerprint(path) for path in (EXE, ROOT / "LICENSE", ROOT / "THIRD_PARTY_NOTICES.md")}
    for directory, folders, files in stage.walk():
        for name in folders + files:
            path = directory / name
            if path.is_symlink() or path.is_junction() or path.resolve(strict=True) != path:
                raise SystemExit(f"解压目录存在重定向：{path}")
        for name in files:
            if directory == stage and name == installer.name:
                continue
            if name not in expected or fingerprint(directory / name) != expected.pop(name):
                raise SystemExit(f"MSI 文件内容、名称或数量不符：{name}")
    if expected:
        raise SystemExit(f"MSI 缺少文件：{', '.join(expected)}")


def check_package(installer):
    import ctypes
    import struct
    from ctypes import wintypes
    from manager.updates_core import VERSION

    with EXE.open("rb") as executable:
        if executable.read(2) != b"MZ":
            raise SystemExit("EXE 缺少 Windows 可执行文件标记。")
        executable.seek(0x3C)
        offset_bytes = executable.read(4)
        if len(offset_bytes) != 4:
            raise SystemExit("EXE 头部长度无效。")
        executable.seek(struct.unpack("<I", offset_bytes)[0])
        header = executable.read(94)
        if (len(header) != 94 or header[:4] != b"PE\0\0" or struct.unpack_from("<H", header, 4)[0] != 0x8664
                or struct.unpack_from("<H", header, 24)[0] != 0x20B or struct.unpack_from("<H", header, 92)[0] != 2):
            raise SystemExit("EXE 不是 AMD64 Windows 窗口版程序。")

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
        if (properties.get("ProductName") != source.get("Name") or properties.get("ProductVersion") != VERSION
                or properties.get("ALLUSERS", "")):
            raise SystemExit("MSI 版本号或当前用户安装范围不符。")
        if properties.get("UpgradeCode", "").strip("{}").upper() != UPGRADE_CODE:
            raise SystemExit("MSI 升级标识不符合当前发布约定。")

        files = rows("File", "File", "FileName", "FileSize", "Component_")
        components = rows("Component", "Component", "Directory_", "Attributes", "KeyPath")
        component_attributes = {name: int(attributes) for name, directory, attributes, key_path in components}
        expected_sizes = {path.name: path.stat().st_size for path in
                          (EXE, ROOT / "LICENSE", ROOT / "THIRD_PARTY_NOTICES.md")}
        actual_sizes = {name.split("|")[-1]: int(size) for _, name, size, _ in files}
        if (actual_sizes != expected_sizes or len(files) != len(expected_sizes) or len(components) != 1
                or set(component_attributes) != {"DesktopApp"} or components[0][1] != "INSTALLDIR"):
            raise SystemExit("MSI 程序、许可证或第三方声明的文件清单不符。")
        if any(component != "DesktopApp" for _, _, _, component in files):
            raise SystemExit("MSI 文件超出已核验的应用组件。")
        if not component_attributes["DesktopApp"] & 256:
            raise SystemExit("MSI 应用组件未声明 x64 架构。")
        registry = rows("Registry", "Root", "Key", "Name", "Value")
        if registry != [["1", r"Software\LiangSCManager\Installer", "Version", VERSION]]:
            raise SystemExit("MSI 的注册表目标或版本不符合当前用户安装范围。")

        shortcuts = rows("Shortcut", "Directory_", "Target", "WkDir")
        if shortcuts != [["ProgramMenuFolder", "[#Executable]", "INSTALLDIR"]]:
            raise SystemExit("开始菜单快捷方式不符合当前发布约定。")
        directories = {key: (parent, name.split("|")[-1])
                       for key, parent, name in rows("Directory", "Directory", "Directory_Parent", "DefaultDir")}
        if directories.get("Applications") != ("LocalAppDataFolder", "Programs") or \
                directories.get("INSTALLDIR") != ("Applications", "LiangSCManager"):
            raise SystemExit("MSI 安装目录不在当前用户 LocalAppData 下。")

        upgrades = rows("Upgrade", "UpgradeCode", "VersionMin", "VersionMax", "Attributes", "ActionProperty")
        expected_ranges = {
            ("", VERSION, "1", "WIX_UPGRADE_DETECTED"),
            (VERSION, "", "2", "WIX_DOWNGRADE_DETECTED"),
        }
        if (len(upgrades) != len(expected_ranges)
                or any(code.strip("{}").upper() != UPGRADE_CODE for code, *_ in upgrades)
                or {tuple(fields) for _, *fields in upgrades} != expected_ranges):
            raise SystemExit("MSI 升级或降级检测范围不符。")
        conditions = {expression.strip() for expression, in rows("LaunchCondition", "Condition")}
        if "NOT WIX_DOWNGRADE_DETECTED" not in conditions:
            raise SystemExit("MSI 缺少阻止降级的启动条件。")

        sequence = dict(rows("InstallExecuteSequence", "Action", "Sequence"))
        try:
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
    finally:
        if summary.value:
            close(summary)
        close(database)


def main():
    if sys.platform != "win32" or sys.maxsize < 2**32:
        raise SystemExit("请在 Windows x64 上运行此核验。")
    if OUT.resolve(strict=True) != OUT or DIST.resolve(strict=True) != DIST:
        raise SystemExit("构建输出目录已被重定向。")
    sys.path.insert(0, str(ROOT))
    installer = check_manifest()
    check_package(installer)
    msiexec = Path(os.environ["SystemRoot"]) / "System32" / "msiexec.exe"
    stage = Path(tempfile.mkdtemp(prefix="verify-msi-", dir=OUT))
    identity = stage.stat()
    try:
        if stage.resolve(strict=True).parent != OUT or any(stage.iterdir()):
            raise SystemExit("临时解压目录无效。")
        subprocess.run([str(msiexec), "/a", str(installer), "/qn", "/norestart", f"TARGETDIR={stage}"],
                       cwd=ROOT, check=True, timeout=180)
        check_payload(stage, installer)
    finally:
        if stage.resolve(strict=True).parent != OUT or not os.path.samestat(identity, stage.stat()):
            raise SystemExit("临时目录位置或标识已改变，已停止自动清理。")
        shutil.rmtree(stage)
    print(f"核验通过：{installer.name} 及 EXE 的清单、架构、安装范围、升级规则和解压文件均符合预期。")


if __name__ == "__main__":
    main()
