"""Exercise the built offline desktop UI using isolated Edge and synthetic IPC."""

from __future__ import annotations

import json
import os
import re
import unittest
from datetime import datetime
from pathlib import Path

from playwright.sync_api import expect, Browser, BrowserContext, Page, Playwright, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "web" / "dist" / "index.html"
ORDERED_SECONDARIES = list("QWERTYUIOPASDFGHJKLZXCVBNM")
EDGE = next((
    candidate for candidate in (
        Path(os.environ.get("PROGRAMFILES(X86)", r"C:/Program Files (x86)"))
        / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(os.environ.get("PROGRAMFILES", r"C:/Program Files"))
        / "Microsoft" / "Edge" / "Application" / "msedge.exe",
    ) if candidate.is_file()
), None)


def profile(account: str, identifier: str, label: str, region: str, tail: str) -> dict:
    return {"account": account, "id": identifier, "label": label, "region": region,
            "player": label, "count": 1, "tail": tail, "last": "2026-12-20 09:00:00"}


def replay(identifier: str, account: str, character: str, filename: str, map_name: str,
           player: str, bank_names: list[str], date: str) -> dict:
    return {"id": identifier, "account": account, "profile": character,
            "kind": "多人对局", "date": date, "name": filename,
            "size": 145_000, "path": f"C:/SYNTHETIC-ONLY/Accounts/{account}/{character}/Replays/Multiplayer/{filename}",
            "summary": {"map": map_name, "date": date, "duration": 834, "build": "Synthetic 1.0",
                        "players": [{"name": player, "clan": "[TEST]", "profile": character,
                                     "team": "1", "race": "人族", "result": "胜利"},
                                    {"name": "训练对手", "team": "2", "race": "星灵", "result": "失败"}],
                        "banks": bank_names, "events_checked": True}}


def bank(identifier: str, account: str, character: str, filename: str, date: str, folder: str,
         kind: str = "地图进度") -> dict:
    root = f"C:/SYNTHETIC-ONLY/Accounts/{account}/{character}" if account else "C:/SYNTHETIC-ONLY"
    directory = "Saves" if kind == "游戏存档" else "Banks"
    parent = f"{root}/{directory}/{folder}".rstrip("/")
    return {"id": identifier, "account": account, "profile": character, "kind": kind,
            "date": date, "name": filename, "size": 2_048,
            "folder": parent.split("/")[-1], "path": f"{parent}/{filename}"}


def fixture() -> dict:
    accounts = [
        {"id": "synthetic-account-a", "label": "模拟账号甲", "current": "模拟方案甲",
         "tail": "00421", "last": "2026-12-20", "schemes": [
             {"name": "模拟方案甲", "overrides": {"TargetChoose": ["LeftMouseButton", *ORDERED_SECONDARIES]}},
             {"name": "另一个隔离方案", "overrides": {"TargetChoose": ["LeftMouseButton", "Q"]}},
         ]},
        {"id": "synthetic-account-b", "label": "模拟账号乙", "current": "模拟方案乙",
         "tail": "00864", "last": "2026-12-19", "schemes": [{"name": "模拟方案乙"}]},
    ]
    profiles = [
        profile("synthetic-account-a", "synthetic-character-a", "模拟角色甲", "美服", "21001"),
        profile("synthetic-account-a", "synthetic-character-a2", "模拟角色乙", "欧服", "21002"),
        profile("synthetic-account-b", "synthetic-character-b", "模拟角色丙", "亚服", "32003"),
    ]
    replays = [
        replay("replay-synthetic-a", "synthetic-account-a", "synthetic-character-a", "Synthetic-A.SC2Replay",
               "合成海岸线", "模拟玩家甲", ["ProfileAlphaBank"], "2026-12-20 10:30:00"),
        replay("replay-synthetic-a2", "synthetic-account-a", "synthetic-character-a2", "Synthetic-A2.SC2Replay",
               "合成高地", "模拟玩家乙", ["ProfileBetaBank"], "2026-12-19 09:45:00"),
        replay("replay-synthetic-b", "synthetic-account-b", "synthetic-character-b", "Synthetic-B.SC2Replay",
               "合成沙丘", "模拟玩家丙", ["ProfileGammaBank"], "2026-12-18 08:15:00"),
    ]
    saves = [
        bank("bank-synthetic-a", "synthetic-account-a", "synthetic-character-a",
             "ProfileAlphaBank.SC2Bank", "2026-12-20 10:00:00", "SyntheticMapAlpha"),
        bank("bank-synthetic-a-copy", "synthetic-account-a", "synthetic-character-a",
             "ProfileAlphaBank.SC2Bank", "2026-12-19 10:00:00", "SyntheticDuplicateCopy"),
        bank("bank-synthetic-a2", "synthetic-account-a", "synthetic-character-a2",
             "ProfileBetaBank.SC2Bank", "2026-12-19 09:00:00", "SyntheticMapBeta"),
        bank("bank-synthetic-b", "synthetic-account-b", "synthetic-character-b",
             "ProfileGammaBank.SC2Bank", "2026-12-18 08:00:00", "SyntheticMapGamma"),
    ]
    saves.append({"id": "save-synthetic", "account": "", "profile": "", "kind": "游戏存档",
                  "date": "2026-12-17 07:00:00", "name": "Synthetic-Save.SC2Save", "size": 8192,
                  "path": "C:/SYNTHETIC-ONLY/Accounts/Synthetic-Save.SC2Save"})
    return {"accounts": accounts, "profiles": profiles, "root": "C:/SYNTHETIC-ONLY/Documents",
            "installed": False, "version": "0.synthetic", "updates": False, "skipped": 0,
            "presets": [
                {"id": "standard", "name": "标准排列", "description": "离线合成键位。"},
                {"id": "standard-left", "name": "标准排列（惯用左手）", "description": "离线合成键位。"},
                {"id": "grid", "name": "顺序排列", "description": "离线合成键位。"},
                {"id": "grid-left", "name": "顺序排列（惯用左手）", "description": "离线合成键位。"},
                {"id": "classic", "name": "传统排列", "description": "离线合成键位。"},
                {"id": "us", "name": "美国标准排列", "description": "离线合成键位。"},
                {"id": "us-left", "name": "美国标准排列（惯用左手）", "description": "离线合成键位。"},
            ], "replays": replays, "saves": saves,
            "prefs": {"scope": {"account": "", "profile": ""}, "aliases": {}, "marks": {}, "links": {},
                      "saveNames": {}, "theme": "light", "motion": False}}


def bridge_script(model: dict) -> str:
    encoded = json.dumps(model, ensure_ascii=False, separators=(",", ":"))
    return f"""
window.__syntheticModel = {encoded};
window.__syntheticRequests = [];
window.__syntheticHistory = [{{id:'synthetic-recovery',title:'模拟操作 · 合成录像和存档',
  date:'2026-12-20 09:00:00',state:'completed',items:[
    {{path:'合成地图/ProfileAlphaBank.SC2Bank',status:'可安全恢复',canRestore:true,current:'before-synthetic-one'}},
    {{path:'合成录像/Synthetic-A.SC2Replay',status:'文件有变化，请核对',canRestore:true,current:'before-synthetic-two'}},
    {{path:'合成备份/no-longer-present.SC2Bank',status:'当前不存在',canRestore:false,current:null}}
  ]}}];
window.__syntheticSnapshot = () => {{
  const data = structuredClone(window.__syntheticModel);
  for (const owner of data.accounts) {{
    owner.label = data.prefs.aliases?.[owner.id] || owner.label;
    owner.schemes = owner.schemes.map(item => ({{name:item.name}}));
  }}
  for (const row of data.profiles) row.label = data.prefs.aliases?.[row.account + '/' + row.id] || row.label;
  return data;
}};
window.__syntheticKeyView = args => {{
  const key = args.account + '::' + args.name;
  const owner = window.__syntheticModel.accounts.find(item => item.id === args.account);
  const chosen = args.name ? owner?.schemes.find(item => item.name === args.name) : {{preset:args.preset}};
  if (!chosen) throw Error('Unknown synthetic scheme');
  const overrides = {{...chosen.overrides, ...args.changes}};
  const definitions = [
    ['TargetChoose','选择技能或AI目标','单位管理',['LeftMouseButton']],
    ['TargetCancel','取消目标','单位管理',['RightMouseButton']],
    ['ArmySelect','选择所有部队','单位管理',['F2']],
    ['Selection','框选','单位管理',['LeftMouseButton']],
    ['Ping','选择提示目标','单位管理',['LeftMouseButton']],
    ['CameraCenter','镜头移至所选单位','镜头',['Control+F']],
    ['ChatDefault','打开聊天','聊天',['Enter']],
    ['ControlGroupRecall1','选择编组 1','编组',['1']],
    ['ReplayRestart','重新播放','录像',['Control+E']],
  ];
  const commands = definitions.map(([id,name,group,base]) => ({{id,name,group,section:'Hotkeys',base}}));
  commands.push({{id:'CommandCenter/SCV',name:'建造指挥中心',group:'人类',kind:'单位',unit:'工程兵',section:'Commands',
    base:['C']}});
  for (let index=1;index<=36;index++) commands.push({{id:'Marine/Barracks' + index,name:'合成训练功能 ' + index,
    group:'人类',kind:'建筑',unit:'兵营',section:'Commands',base:['M']}});
  for (const command of commands) {{
    const binding = overrides[command.id];
    Object.assign(command, {{keys:[...(binding ?? command.base)],custom:binding != null,known:true,slot:null}});
  }}
  return {{commands,hash:'synthetic-hash-' + key,preset:chosen.preset || 'standard',origin:'离线合成方案'}};
}};
window.__syntheticIPC = request => {{
  window.__syntheticRequests.push(structuredClone(request));
  const {{action,args={{}}}} = request;
  if (action==='bootstrap' || action==='snapshot') return window.__syntheticSnapshot();
  if (action==='keysView') return window.__syntheticKeyView(args);
  if (action==='keysSave') {{
    if(args.confirmed!==true) throw Error('Blocked unconfirmed synthetic key write');
    const saved = window.__syntheticKeyView(args);
    const targetName = args.target;
    const owner = window.__syntheticModel.accounts.find(item=>item.id===args.account);
    const target = owner.schemes.find(item => item.name === targetName);
    const overrides = Object.fromEntries(saved.commands.filter(row => row.custom).map(row => [row.id, row.keys]));
    const scheme = {{name:targetName, preset:saved.preset, overrides}};
    if (target) Object.assign(target, scheme);
    else owner.schemes.push(scheme);
    return {{name:targetName}};
  }}
  if (action==='keysAction') {{
    if(args.confirmed!==true) throw Error('Blocked unconfirmed synthetic key action');
    const owner=window.__syntheticModel.accounts.find(item=>item.id===args.account);
    if(args.operation!=='default') throw Error('Unexpected key action');
    owner.current=args.name;
    return {{name:args.target || args.name}};
  }}
  if (action==='preferences') {{
    const changes=args.changes||{{}};
    window.__syntheticModel.prefs={{...window.__syntheticModel.prefs,...changes}};
    if(changes.scope) window.__syntheticModel.prefs.scope=changes.scope;
    return window.__syntheticSnapshot().prefs;
  }}
  if (action==='history') return structuredClone(window.__syntheticHistory);
  if (action==='restore') {{
    if(args.confirmed!==true) throw Error('Blocked unconfirmed synthetic restore');
    window.__syntheticRestores=(window.__syntheticRestores||[]).concat([structuredClone(args)]);
    return {{restored:true}};
  }}
  if(action==='batch') return {{}};
  if(action==='updateCancel'||action==='updateDownload') return null;
  if(action==='window') {{
    if(args.operation==='toggleMaximize') {{
      window.__syntheticMaximized = !window.__syntheticMaximized;
      window.__liangSetMaximized(window.__syntheticMaximized);
    }}
    return null;
  }}
  if(action==='finish' && (!Object.keys(args).length || args.manifest)) return null;
  if(action==='resetRoot') {{
    window.__syntheticModel.root='SYNTHETIC-ONLY/second';
    window.__syntheticModel.prefs.updateMode=0;
    return window.__syntheticSnapshot();
  }}
  throw Error('Unexpected offline synthetic IPC action: ' + action);
}};
window.ipc={{postMessage(raw) {{
  const request=JSON.parse(raw);
  if(request.action==='updateCheck') {{
    window.__syntheticRequests.push(request);
    window.completeUpdateCheck=()=>window.__liangReceive({{id:request.id,value:{{version:'9.8.7',notes:'模拟更新',
      channel:request.args.channel||'stable'}}}});
    return;
  }}
  queueMicrotask(()=>{{
    try {{ window.__liangReceive({{id:request.id,value:window.__syntheticIPC(request)}}); }}
    catch (error) {{ window.__liangReceive({{id:request.id,error:String(error?.message||error)}}); }}
  }});
}}}};
"""


class OfflineUITest(unittest.TestCase):
    browser: Browser
    playwright: Playwright
    output: Path

    @classmethod
    def setUpClass(cls) -> None:
        if not ENTRY.is_file():
            raise RuntimeError(f"Built offline UI was not found: {ENTRY}")
        if EDGE is None:
            raise RuntimeError("Installed Microsoft Edge was not found at its standard installation paths.")
        cls.output = ROOT / "out" / "ui-review" / datetime.now().strftime("%Y%m%d-%H%M%S")
        cls.output.mkdir(parents=True, exist_ok=True)
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(
            executable_path=str(EDGE), headless=True,
            args=["--disable-background-networking", "--disable-sync", "--no-first-run",
                  "--no-default-browser-check", "--disable-extensions", "--disable-component-update"],
        )

    @classmethod
    def tearDownClass(cls) -> None:
        if hasattr(cls, "browser"):
            cls.browser.close()
        if hasattr(cls, "playwright"):
            cls.playwright.stop()
        if hasattr(cls, "output"):
            print(f"Synthetic screenshots: {cls.output.relative_to(ROOT)}")

    def setUp(self) -> None:
        self.context: BrowserContext = self.browser.new_context(
            viewport={"width": 1180, "height": 810}, device_scale_factor=1,
            locale="zh-CN", color_scheme="light", reduced_motion="reduce",
            accept_downloads=False, service_workers="block", offline=True,
        )
        self.addCleanup(self.context.close)
        self.blocked = []
        self.context.route("**/*", self._offline_route)
        self.context.add_init_script(bridge_script(fixture()))
        self.page: Page = self.context.new_page()
        self.page.set_default_timeout(4_000)
        expect.set_options(timeout=4_000)
        self.page_errors: list[str] = []
        self.page.on("pageerror", lambda error: self.page_errors.append(str(error)))
        self.page.goto(ENTRY.as_uri(), wait_until="load")
        self.page.get_by_role("navigation").get_by_role("button", name="录像库").wait_for(state="visible")

    def _offline_route(self, route) -> None:
        url = route.request.url
        if url == ENTRY.as_uri() or url.startswith("data:"):
            route.continue_()
        else:
            self.blocked.append(url)
            route.abort("blockedbyclient")

    def tearDown(self) -> None:
        self.assertFalse(self.blocked, "Unexpected resource requests")
        self.assertFalse(self.page_errors, "JavaScript errors")
        allowed = {"bootstrap", "snapshot", "keysView", "keysSave", "keysAction", "preferences", "history", "restore", "batch"}
        if self._testMethodName.startswith("test_pending_update"):
            allowed.update({"updateCancel", "updateCheck", "resetRoot", "updateDownload"})
        if self._testMethodName.startswith("test_update_channel_switch"):
            allowed.update({"updateCancel", "updateCheck", "updateDownload", "finish"})
        if self._testMethodName.startswith("test_window"):
            allowed.update({"window", "finish", "updateCancel"})
        requests = self.page.evaluate("window.__syntheticRequests")
        self.assertFalse({item["action"] for item in requests} - allowed)
        for item in requests:
            if item["action"] in {"keysSave", "keysAction", "restore"}:
                self.assertIs(item["args"].get("confirmed"), True)

    def screenshot(self, name: str) -> None:
        path = self.output / f"{name}.png"
        self.page.screenshot(path=str(path), full_page=True, animations="disabled")
        print(f"Screenshot: {path.relative_to(ROOT)}")

    @property
    def dialog(self):
        return self.page.get_by_role("dialog")

    def button(self, name, root=None):
        return (root or self.page).get_by_role("button", name=name, exact=isinstance(name, str))

    def requests(self, action):
        return self.page.evaluate("action => window.__syntheticRequests.filter(row=>row.action===action).map(row=>row.args)", action)

    def go(self, page: str) -> None:
        self.button(page, self.page.locator(".rail")).click()
        heading = {"快捷键": "快捷键", "录像库": "录像", "地图存档": "存档", "设置": "设置"}[page]
        expect(self.page.locator("main h1")).to_have_text(heading)

    def choose_scope(self, owner: str, role: str = "") -> None:
        self.button("切换账号与角色").click()
        people = self.page.locator(".people")
        if not owner:
            self.button(re.compile("全部账号"), people).click()
        else:
            person = people.locator(".person").filter(has_text=owner)
            if role:
                person.locator(".character").filter(has_text=role).click()
            else:
                person.locator("button:not(.character)").first.click()
        expect(people).to_have_count(0)

    def expect_generic_controls(self) -> None:
        labels = re.compile(r"^(?:快速施法|补全 A–Z|A–Z 已齐全)$")
        expect(self.page.locator(".keys-work").get_by_text(labels)).to_have_count(0)

    def expect_first_command(self) -> None:
        expect(self.page.locator(".keys-inspector-head")).to_contain_text("镜头移至所选单位")
        expect(self.page.locator(".keys-option").first).to_have_attribute("aria-selected", "true")
        self.expect_generic_controls()

    def find_command(self, name: str) -> None:
        search = self.page.get_by_role("textbox", name="搜索功能、单位或按键")
        expect(search).to_be_visible()
        for _ in range(5):
            self.page.keyboard.press("Control+f")
            if search.evaluate("node => document.activeElement === node"):
                break
            self.page.wait_for_timeout(100)
        expect(search).to_be_focused()
        search.fill(name)
        expect(self.page.locator(".keys-option")).to_have_count(1)
        expect(self.page.locator(".keys-inspector-head")).to_contain_text(name)
        self.expect_generic_controls()

    def bind_key(self, action: str, key: str) -> None:
        self.button(action).click()
        expect(self.dialog).to_be_visible()
        self.page.keyboard.press(key)
        self.button("应用", self.dialog).click()
        expect(self.dialog).to_have_count(0)

    def open_partial_scheme(self) -> None:
        self.button("切换快捷键方案").click()
        self.page.get_by_role("menuitem", name=re.compile("另一个隔离方案")).click()
        self.expect_first_command()
        self.find_command("选择技能或AI目标")
        expect(self.page.locator(".keys-edit-set kbd")).to_have_text(["Q"])

    def test_window_header_layout_and_controls(self) -> None:
        self.page.set_viewport_size({"width": 910, "height": 595})
        self.page.emulate_media(reduced_motion="reduce", color_scheme="dark")
        controls = self.page.get_by_role("group", name="窗口控制")
        for name in ("录像库", "地图存档", "设置", "快捷键"):
            self.go(name)
            expect(controls.get_by_role("button")).to_have_count(3)
            self.assertTrue(self.page.evaluate("""() => {
              const frame = document.querySelector('.window-controls').getBoundingClientRect();
              const title = document.querySelector('main h1').getBoundingClientRect();
              return Math.abs(frame.top + frame.height/2 - title.top - title.height/2) < 4 &&
                frame.right <= innerWidth && [...document.querySelectorAll('.lib-top button,.keys-heading button')]
                  .every(button => button.getBoundingClientRect().right < frame.left);
            }"""), name)
        self.expect_first_command()
        expect(self.page.locator(".keys-default")).to_be_visible()
        expect(self.page.locator(".keys-current")).to_have_count(0)
        self.screenshot("17-window-compact")
        self.assertFalse(self.requests("window"))
        self.button("最小化窗口").click()
        self.button("最大化窗口").click()
        expect(self.page.locator(".window-resize")).to_have_count(0)
        self.button("还原窗口").press("Enter")
        expect(self.page.locator(".window-resize")).to_have_count(8)
        self.page.mouse.click(908, 593)
        self.assertEqual(self.requests("window"), [
            {"operation": "minimize"}, {"operation": "toggleMaximize"}, {"operation": "toggleMaximize"},
            {"operation": "resize", "edge": "se"},
        ])
        self.page.locator(".brand").dblclick()
        expect(self.button("还原窗口")).to_be_visible()
        self.page.evaluate("window.__liangSetMaximized(false)")
        expect(self.button("最大化窗口")).to_be_visible()

    def test_window_close_keeps_draft_until_confirmation(self) -> None:
        self.go("快捷键")
        self.open_partial_scheme()
        self.bind_key("添加副键", "w")
        self.button("关闭窗口").click()
        expect(self.dialog).to_contain_text("快捷键还有未保存的改动")
        self.button("返回编辑", self.dialog).click()
        expect(self.page.locator(".keys-edit-set kbd")).to_have_text(["Q", "W"])
        self.assertFalse(self.requests("finish"))
        self.button("关闭窗口").click()
        self.button("放弃修改并继续", self.dialog).click()
        self.page.wait_for_function("window.__syntheticRequests.some(item=>item.action==='finish')")
        self.assertEqual(self.requests("finish"), [{}])
        self.assertFalse(self.requests("keysSave"))

    def test_minimum_window_forced_colors_keyboard_and_cancel(self) -> None:
        self.page.set_viewport_size({"width": 910, "height": 595})
        self.page.emulate_media(forced_colors="active", reduced_motion="reduce")
        self.assertTrue(self.page.evaluate("matchMedia('(forced-colors: active)').matches"))
        self.assertTrue(self.page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches"))
        self.go("快捷键")
        self.find_command("选择技能或AI目标")
        expect(self.page.locator(".keys-edit-set kbd")).to_have_text(ORDERED_SECONDARIES)
        self.open_partial_scheme()
        self.button("添加副键").press("Enter")
        expect(self.dialog).to_be_visible()
        self.page.keyboard.press("w")
        self.button("应用", self.dialog).press("Enter")
        expect(self.page.locator(".keys-edit-set kbd")).to_have_text(["Q", "W"])
        self.page.keyboard.press("Control+s")
        expect(self.dialog).to_contain_text("1 项差异")
        for name in ("取消", "确认保存"):
            control = self.button(name, self.dialog)
            expect(control).to_be_in_viewport(ratio=0.99)
            control.click(trial=True)
        self.button("取消", self.dialog).press("Space")
        expect(self.dialog).to_have_count(0)
        self.assertFalse(self.requests("keysSave"))
        self.page.keyboard.press("Control+z")
        expect(self.page.locator(".keys-edit-set kbd")).to_have_text(["Q"])
        self.go("录像库")
        self.page.keyboard.press("Control+f")
        search = self.page.get_by_role("textbox", name="搜索录像")
        expect(search).to_be_focused()
        search.fill("合成海岸线")
        expect(self.page.get_by_role("option")).to_have_count(1)
        expect(self.page.get_by_role("option")).to_contain_text("合成海岸线")
        self.go("地图存档")
        self.button("备份这份存档").press("Enter")
        expect(self.dialog).to_contain_text("备份存档")
        for name in ("取消", "备份 1 个文件"):
            control = self.button(name, self.dialog)
            expect(control).to_be_in_viewport(ratio=0.99)
            control.click(trial=True)
        self.button("取消", self.dialog).press("Enter")
        expect(self.dialog).to_have_count(0)
        self.assertFalse(self.requests("fileAction"))

    def test_hotkey_binding_order_search_and_comparison(self) -> None:
        self.go("快捷键")
        self.expect_first_command()
        expect(self.button("切换快捷键方案")).to_contain_text("模拟方案甲")
        self.assertEqual(self.requests("keysView")[-1]["name"], "模拟方案甲")
        self.screenshot("01-hotkeys-default")
        self.page.get_by_role("treeitem", name="单位管理", exact=True).click()
        self.page.get_by_role("treeitem", name=re.compile("选择技能或AI目标")).click()
        expect(self.page.locator(".keys-inspector-head")).to_contain_text("全局 · 单位管理")
        expect(self.button("编辑主键 LeftMouseButton")).to_be_visible()
        self.expect_generic_controls()
        secondary = self.page.locator(".keys-edit-set kbd")
        expect(secondary).to_have_text(ORDERED_SECONDARIES)
        self.screenshot("02-hotkeys-ordered-bindings")
        self.page.locator(".keys-source summary").click()
        expect(self.page.locator(".keys-source")).to_contain_text("模拟方案甲.SC2Hotkeys")
        expect(self.page.locator(".keys-source code")).to_have_text(
            "[Hotkeys] TargetChoose=LeftMouseButton," + ",".join(ORDERED_SECONDARIES))
        expect(self.page.locator(".keys-inspect")).to_contain_text("离线合成方案")
        self.page.locator(".keys-source summary").click()
        self.button("比较方案").click()
        expect(self.button("对照方案", self.dialog)).to_contain_text("另一个隔离方案")
        expect(self.dialog).to_contain_text("1 项差异")
        expect(self.dialog.locator(".keys-diff:not(.keys-diff-head) kbd")).to_have_count(29)
        self.button("关闭", self.dialog.locator(".keys-footer")).click()
        self.page.get_by_role("treeitem", name=re.compile("选择提示目标")).click()
        expect(self.page.locator(".keys-inspector-head")).to_contain_text("选择提示目标")
        expect(secondary).to_have_count(0)
        self.button("全部折叠").click()
        expect(self.page.locator(".keys-option")).to_have_count(0)
        self.button("人类", self.page.locator(".keys-scopes")).click()
        self.button("建筑", self.page.locator(".keys-groups")).click()
        expect(self.page.get_by_role("treeitem", name="建筑 · 兵营", exact=True)).to_be_visible()
        self.page.keyboard.press("Control+f")
        search = self.page.get_by_role("textbox", name="搜索功能、单位或按键")
        expect(search).to_be_focused()
        search.fill("快速施法")
        expect(self.page.locator(".keys-results")).to_contain_text("没有匹配的功能")
        self.find_command("选择技能或AI目标")
        expect(secondary).to_have_text(ORDERED_SECONDARIES)
        self.assertFalse(self.requests("keysSave"))

    def test_hotkey_scheme_name_does_not_define_bindings(self) -> None:
        model = fixture()
        owner = model["accounts"][0]
        owner["current"] = "快速施法"
        owner["schemes"] = [{"name": owner["current"], "overrides": {
            "ArmySelect": ["F2", *ORDERED_SECONDARIES], "TargetChoose": ["MiddleMouseButton", "Z", "B"],
        }}]
        self.scan_fixture(model)
        self.go("快捷键")
        self.expect_first_command()
        expect(self.button("切换快捷键方案")).to_contain_text(owner["current"])
        self.find_command("选择技能或AI目标")
        expect(self.button("编辑主键 MiddleMouseButton")).to_be_visible()
        expect(self.page.locator(".keys-edit-set kbd")).to_have_text(["Z", "B"])
        self.find_command("选择所有部队")
        expect(self.page.locator(".keys-edit-set kbd")).to_have_text(ORDERED_SECONDARIES)
        self.assertFalse(self.requests("keysSave"))

    def test_hotkey_preview_cancel_save_and_discard(self) -> None:
        self.go("快捷键")
        self.open_partial_scheme()
        secondary = self.page.locator(".keys-edit-set kbd")
        self.bind_key("编辑主键 LeftMouseButton", "F7")
        self.bind_key("添加副键", "w")
        self.bind_key("编辑副键 1 Q", "z")
        expect(secondary).to_have_text(["Z", "W"])
        self.button("撤销").click()
        expect(secondary).to_have_text(["Q", "W"])
        self.button("重做").click()
        expect(secondary).to_have_text(["Z", "W"])
        self.page.keyboard.press("Control+s")
        expect(self.dialog.get_by_text("1 项差异", exact=True)).to_be_visible()
        expect(self.dialog.locator(".keys-diff:not(.keys-diff-head) kbd")).to_have_count(5)
        self.screenshot("03-save-preview")
        self.button("取消", self.dialog).click()
        expect(secondary).to_have_text(["Z", "W"])
        self.assertFalse(self.requests("keysSave"))
        self.page.keyboard.press("Control+s")
        self.button("确认保存", self.dialog).click()
        expect(self.dialog).to_have_count(0)
        expect(self.page.get_by_role("status")).to_contain_text("修改已保存")
        saved, = self.requests("keysSave")
        self.assertEqual(saved["account"], "synthetic-account-a")
        self.assertEqual(saved["name"], "另一个隔离方案")
        self.assertEqual(saved["changes"], {"TargetChoose": ["F7", "Z", "W"]})
        self.find_command("选择技能或AI目标")
        expect(self.button("编辑主键 F7")).to_be_visible()
        expect(secondary).to_have_text(["Z", "W"])
        self.button("编辑主键 F7").click()
        self.button("移除按键", self.dialog).click()
        expect(self.button("编辑主键 Z")).to_be_visible()
        expect(secondary).to_have_text(["W"])
        self.button("撤销").click()
        self.button("编辑副键 1 Z").click()
        self.button("移除按键", self.dialog).click()
        expect(secondary).to_have_text(["W"])
        self.button("录像库", self.page.locator(".rail")).click()
        expect(self.dialog).to_contain_text("快捷键还有未保存的改动")
        self.screenshot("04-unsaved-navigation-guard")
        self.button("返回编辑", self.dialog).click()
        expect(secondary).to_have_text(["W"])
        self.button("录像库", self.page.locator(".rail")).click()
        self.button("放弃修改并继续", self.dialog).click()
        expect(self.page.locator("main h1")).to_have_text("录像")
        self.go("快捷键")
        expect(self.button("切换快捷键方案")).to_contain_text("模拟方案甲")
        self.find_command("选择技能或AI目标")
        expect(secondary).to_have_text(ORDERED_SECONDARIES)
        self.button("切换快捷键方案").click()
        self.page.get_by_role("menuitem", name=re.compile("另一个隔离方案")).click()
        self.find_command("选择技能或AI目标")
        expect(self.button("编辑主键 F7")).to_be_visible()
        expect(secondary).to_have_text(["Z", "W"])
        expect(self.page.locator(".keys-toolbar > .keys-primary")).to_be_disabled()
        self.assertEqual(len(self.requests("keysSave")), 1)

    def test_templates_capture_default_and_account_isolation(self) -> None:
        self.go("快捷键")
        for template in fixture()["presets"]:
            self.button("从模板新建").click()
            expect(self.dialog.locator(".keys-templates > button")).to_have_count(7)
            if template["id"] == "standard":
                self.screenshot("05-template-picker")
            self.dialog.get_by_text(template["name"], exact=True).click()
            self.expect_first_command()
            self.assertEqual(self.requests("keysView")[-1]["preset"], template["id"])
            self.find_command("选择技能或AI目标")
            expect(self.button("编辑主键 LeftMouseButton")).to_be_visible()
            expect(self.page.locator(".keys-edit-set kbd")).to_have_count(0)
        self.find_command("选择所有部队")
        self.bind_key("添加副键", "a")
        self.button("添加副键").click()
        self.page.keyboard.press("a")
        expect(self.dialog).to_contain_text("这个功能已经绑定了此键。")
        expect(self.button("应用", self.dialog)).to_be_disabled()
        self.page.keyboard.press("Control+Shift+q")
        self.button("应用", self.dialog).click()
        expect(self.page.locator(".keys-edit-set kbd").last).to_have_attribute("title", "Control+Shift+Q")
        self.page.locator(".keys-toolbar > .keys-primary").click()
        self.dialog.locator("input").fill("模拟方案甲")
        expect(self.button("创建方案", self.dialog)).to_be_disabled()
        self.dialog.locator("input").fill("合成训练方案")
        self.button("创建方案", self.dialog).click()
        expect(self.button("切换快捷键方案")).to_contain_text("合成训练方案")
        self.assertEqual(self.requests("keysSave")[-1]["changes"], {"ArmySelect": ["F2", "A", "Control+Shift+Q"]})
        self.find_command("选择所有部队")
        expect(self.page.locator(".keys-edit-set kbd")).to_have_count(2)
        self.button("设为默认").click()
        self.assertFalse(self.requests("keysAction"))
        self.button("确认设为游戏默认", self.dialog).click()
        expect(self.button("切换快捷键方案")).to_contain_text("合成训练方案")
        expect(self.page.locator(".keys-default")).to_be_visible()
        self.assertEqual(self.requests("keysAction")[-1]["operation"], "default")
        self.choose_scope("模拟账号乙")
        expect(self.button("切换快捷键方案")).to_contain_text("模拟方案乙")
        self.expect_first_command()
        self.find_command("选择所有部队")
        expect(self.page.locator(".keys-edit-set kbd")).to_have_count(0)
        self.assertEqual(self.requests("keysView")[-1]["account"], "synthetic-account-b")

    def test_accounts_stay_bounded_and_search_across_pages(self) -> None:
        model = fixture()
        for index in range(30):
            owner = f"local-{index}"
            model["accounts"].append({**model["accounts"][0], "id": owner, "label": f"测试组 {index:02}",
                                      "tail": f"{index:05}", "schemes": [], "current": ""})
            for position in range(11 if index == 29 else 1):
                role = profile(owner, f"test-{position}", f"合成选手 {index:02}-{position:02}", "国服", f"{position:05}")
                model["profiles"].append({**role, "count": int(position == 10)})
        self.scan_fixture(model)
        self.page.set_viewport_size({"width": 910, "height": 595})
        self.go("设置")
        panel = self.page.locator(".account-directory")
        expect(panel.locator(".account-card")).to_have_count(8)
        expect(panel.locator(".account-card [aria-expanded=true]")).to_have_count(1)
        expect(panel).not_to_contain_text("模拟方案甲")
        self.button("下一页账号", panel).click()
        expect(panel).to_contain_text("2 / 4")
        self.page.keyboard.press("Control+f")
        search = panel.get_by_role("textbox")
        expect(search).to_be_focused()
        search.fill("测试组 29")
        expect(panel.locator(".account-card")).to_have_count(1)
        expect(panel.locator(".account-role")).to_have_count(8)
        self.button("下一页角色", panel).click()
        expect(panel.locator(".account-role")).to_have_count(3)
        self.button("收起账号 测试组 29", panel).click()
        expect(panel.locator(".account-role")).to_have_count(0)
        search.press("Escape")
        panel.get_by_role("combobox").select_option(label="国服")
        panel.get_by_role("checkbox", name="只看有录像").check()
        expect(panel.locator(".account-role")).to_have_count(1)
        expect(panel.locator(".account-role")).to_contain_text("合成选手 29-10")
        self.button("切换到 国服 合成选手 29-10", panel).click()
        expect(self.button("切换账号与角色")).to_contain_text("合成选手 29-10")
        self.button("清除筛选", panel).click()
        expect(panel.locator(".account-card").first).to_contain_text("当前账号")
        self.assertTrue(panel.evaluate("element => element.scrollWidth <= element.clientWidth"))
        self.screenshot("16-many-accounts-compact")
        self.button("切换账号与角色").click()
        picker = self.page.locator(".people")
        expect(picker.locator(".person")).to_have_count(5)
        picker.get_by_role("textbox").fill("模拟角色丙")
        expect(picker.locator(".person")).to_have_count(1)
        picker.locator(".character").click()
        expect(self.button("切换账号与角色")).to_contain_text("模拟角色丙")

    def test_reference_templates_do_not_claim_a_local_install(self) -> None:
        model = fixture()
        for layout in model["presets"]:
            layout["source"] = "reference"
        self.scan_fixture(model)
        self.go("快捷键")
        self.button("从模板新建").click()
        expect(self.dialog).to_contain_text("从离线参考新建")
        expect(self.dialog).to_contain_text("未匹配本机游戏资源")
        self.button("关闭", self.dialog).click()
        self.button("切换快捷键方案").click()
        expect(self.page.get_by_role("menu")).to_contain_text("离线参考")
        expect(self.page.get_by_role("menu")).not_to_contain_text("游戏预设")

    def test_settings_account_alias_and_appearance(self) -> None:
        self.go("设置")
        self.button("编辑名称 模拟账号甲").click()
        self.dialog.locator("input.field").fill("本机合成队伍")
        self.screenshot("06-settings-account-name-dialog")
        self.button("保存名称", self.dialog).click()
        expect(self.dialog).to_have_count(0)
        expect(self.button("编辑名称 本机合成队伍")).to_be_visible()
        self.assertEqual(self.requests("preferences")[-1]["changes"]["aliases"], {"synthetic-account-a": "本机合成队伍"})
        self.button("编辑名称 模拟角色甲").click()
        self.dialog.locator("input.field").fill("队伍主力")
        self.page.keyboard.press("Enter")
        expect(self.button("编辑名称 队伍主力")).to_be_visible()
        self.assertEqual(self.requests("preferences")[-1]["changes"]["aliases"]["synthetic-account-a/synthetic-character-a"], "队伍主力")
        self.screenshot("07-settings-local-alias-saved")
        self.button("外观").click()
        self.button("深色").click()
        expect(self.page.locator("html")).to_have_attribute("data-theme", "dark")
        self.screenshot("08-settings-dark")
        self.button("版本与更新").click()
        expect(self.page.locator(".setting-scroll")).to_contain_text("本地离线版")
        self.assertFalse(self.requests("updateCheck"))

    def start_pending_update(self) -> None:
        self.page.evaluate("""() => {
          window.__syntheticModel.updates = true;
          window.__syntheticModel.prefs.updateMode = 2;
        }""")
        self.page.keyboard.press("F5")
        self.go("设置")
        self.button("版本与更新").click()
        expect(self.page.get_by_role("radio", name="自动下载，退出时询问安装")).to_be_checked()
        self.button("立即检查").click()
        expect(self.button("取消")).to_be_visible()
        self.assertEqual(len(self.requests("updateCheck")), 1)

    def test_pending_update_cannot_cross_documents_roots(self) -> None:
        self.start_pending_update()
        self.button("资料位置").click()
        self.page.get_by_title("恢复自动查找").first.click()
        expect(self.page.get_by_text("SYNTHETIC-ONLY/second")).to_be_visible()
        self.page.evaluate("window.completeUpdateCheck()")
        self.button("版本与更新").click()
        expect(self.page.get_by_role("radio", name="手动检查")).to_be_checked()
        expect(self.button("立即检查")).to_be_visible()
        self.assertTrue(self.requests("updateCancel"))
        self.assertFalse(self.requests("updateDownload"))
        self.assertFalse(any("lastCheck" in request["changes"] for request in self.requests("preferences")))

    def test_pending_update_download_still_requires_install_confirmation(self) -> None:
        self.start_pending_update()
        self.page.evaluate("window.completeUpdateCheck()")
        expect(self.button("退出并安装")).to_be_visible()
        self.assertEqual(len(self.requests("updateDownload")), 1)
        self.page.evaluate("window.__liangClose()")
        expect(self.dialog).to_contain_text("退出并安装更新？")
        self.button("稍后安装", self.dialog).click()
        expect(self.dialog).to_have_count(0)
        self.assertFalse(self.requests("finish"))

    def test_pending_update_manual_mode_and_confirmation_before_download(self) -> None:
        self.page.clock.install()
        self.page.evaluate("window.__syntheticModel.updates = true")
        self.page.keyboard.press("F5")
        self.go("设置")
        self.button("版本与更新").click()
        expect(self.page.get_by_role("radio", name="手动检查")).to_be_checked()
        self.page.clock.fast_forward(6500)
        self.assertFalse(self.requests("updateCheck"))
        self.button("立即检查").click()
        expect(self.button("取消")).to_be_visible()
        self.page.evaluate("window.completeUpdateCheck()")
        expect(self.button("下载更新")).to_be_visible()
        self.assertFalse(self.requests("updateDownload"))
        self.button("下载更新").click()
        expect(self.button("退出并安装")).to_be_visible()
        downloaded, = self.requests("updateDownload")
        self.assertEqual(downloaded["manifest"]["version"], "9.8.7")
        self.button("退出并安装").click()
        expect(self.dialog).to_contain_text("退出并安装更新？")
        self.button("稍后安装", self.dialog).click()
        self.assertFalse(self.requests("finish"))

    def test_pending_update_daily_check_requires_consent_and_throttles(self) -> None:
        self.page.clock.install()
        self.page.evaluate("window.__syntheticModel.updates = true")
        self.page.keyboard.press("F5")
        self.go("设置")
        self.button("版本与更新").click()
        daily = self.page.get_by_role("radio", name="每日检查，下载前询问")
        daily.click()
        expect(daily).to_be_checked()
        self.page.clock.fast_forward(6000)
        expect(self.button("取消")).to_be_visible()
        self.page.evaluate("window.completeUpdateCheck()")
        expect(self.button("下载更新")).to_be_visible()
        self.assertFalse(self.requests("updateDownload"))
        self.page.get_by_role("radio", name="手动检查").click()
        expect(self.button("立即检查")).to_be_visible()
        daily.click()
        expect(daily).to_be_checked()
        self.page.clock.fast_forward(6000)
        self.assertEqual(len(self.requests("updateCheck")), 1)
        self.page.clock.fast_forward(24 * 60 * 60 * 1000)
        expect(self.button("取消")).to_be_visible()
        self.assertEqual(len(self.requests("updateCheck")), 2)
        self.button("取消").click()
        self.page.evaluate("window.completeUpdateCheck()")
        expect(self.button("立即检查")).to_be_visible()
        self.assertFalse(self.requests("updateDownload"))
        self.assertEqual(sum("lastCheck" in request["changes"] for request in self.requests("preferences")), 1)

    def test_update_channel_switch_cancels_old_work_and_binds_check_download_install(self) -> None:
        self.page.evaluate("window.__syntheticModel.updates = true")
        self.page.keyboard.press("F5")
        self.go("设置")
        self.button("版本与更新").click()
        channel = self.page.get_by_label("更新通道")
        expect(channel).to_have_value("stable")

        self.button("立即检查").click()
        expect(self.button("取消")).to_be_visible()
        checked, = self.requests("updateCheck")
        self.assertEqual(checked["channel"], "stable")
        channel.select_option("beta")
        expect(channel).to_have_value("beta")
        self.assertTrue(self.requests("updateCancel"))
        self.page.wait_for_function(
            "window.__syntheticRequests.some(request=>request.action==='preferences'"
            "&&request.args.changes.updateChannel==='beta')")
        preference = [args["changes"] for args in self.requests("preferences")
                      if "updateChannel" in args["changes"]][-1]
        self.assertEqual(preference, {"updateChannel": "beta", "lastCheck": 0})

        self.page.evaluate("window.completeUpdateCheck()")
        expect(self.button("立即检查")).to_be_visible()
        self.assertFalse(self.requests("updateDownload"))

        self.button("立即检查").click()
        expect(self.button("取消")).to_be_visible()
        self.assertEqual(len(self.requests("updateCheck")), 2)
        self.assertEqual(self.requests("updateCheck")[-1]["channel"], "beta")
        self.page.evaluate("window.completeUpdateCheck()")
        expect(self.button("下载更新")).to_be_visible()
        self.button("下载更新").click()
        expect(self.button("退出并安装")).to_be_visible()
        downloaded, = self.requests("updateDownload")
        self.assertEqual(downloaded["channel"], "beta")
        self.assertEqual(downloaded["manifest"]["channel"], "beta")

        self.button("退出并安装").click()
        expect(self.dialog).to_contain_text("退出并安装更新？")
        self.button("退出并安装", self.dialog).click()
        self.page.wait_for_function(
            "window.__syntheticRequests.some(request=>request.action==='finish'&&request.args.manifest)")
        installed = [args for args in self.requests("finish") if args.get("manifest")][-1]
        self.assertEqual(installed["channel"], "beta")
        self.assertEqual(installed["manifest"]["channel"], "beta")
        self.assertTrue(installed["confirmed"])

    def test_pending_update_close_prompts_for_editor_before_install(self) -> None:
        self.start_pending_update()
        self.go("快捷键")
        self.open_partial_scheme()
        self.bind_key("添加副键", "w")
        expect(self.page.locator(".keys-edit-set kbd")).to_have_text(["Q", "W"])
        self.page.evaluate("window.completeUpdateCheck()")
        self.page.wait_for_function("window.__syntheticRequests.some(request=>request.action==='updateDownload')")
        self.page.evaluate("window.__liangClose()")
        expect(self.dialog).to_contain_text("快捷键还有未保存的改动")
        self.button("返回编辑", self.dialog).click()
        expect(self.page.locator(".keys-edit-set kbd")).to_have_text(["Q", "W"])
        self.page.evaluate("window.__liangClose()")
        self.button("放弃修改并继续", self.dialog).click()
        expect(self.dialog).to_contain_text("退出并安装更新？")
        self.button("稍后安装", self.dialog).click()
        self.assertFalse(self.requests("finish"))
        self.assertFalse(self.requests("keysSave"))

    def test_recovery_preview_requires_explicit_confirmation(self) -> None:
        self.button("备份与恢复", self.page.locator(".rail")).click()
        self.dialog.locator(".receipt").filter(has_text="模拟操作").click()
        checks = self.dialog.get_by_role("checkbox")
        expect(checks).to_have_count(3)
        expect(checks.nth(2)).to_be_disabled()
        expect(self.button(re.compile("预览恢复"), self.dialog)).to_be_disabled()
        checks.first.check()
        self.screenshot("09-recovery-synthetic-history")
        self.button(re.compile("预览恢复"), self.dialog).click()
        expect(self.dialog.get_by_role("heading")).to_have_text("确认恢复 1 项")
        expect(checks).to_have_count(1)
        expect(checks.first).to_be_disabled()
        self.screenshot("10-recovery-explicit-confirmation")
        self.button("返回", self.dialog).click()
        self.assertFalse(self.requests("restore"))
        self.button(re.compile("预览恢复"), self.dialog).click()
        self.button("确认恢复", self.dialog).click()
        expect(self.dialog).to_have_count(0)
        restore, = self.requests("restore")
        self.assertEqual(restore["id"], "synthetic-recovery")
        self.assertEqual(restore["selection"], [{"index": 0, "current": "before-synthetic-one"}])

    def scan_fixture(self, model: dict) -> None:
        self.page.evaluate("model => { window.__syntheticModel = model }", model)
        self.page.get_by_title("重新扫描 F5").click()

    def staged_replays(self, count: int = 81) -> dict:
        self.go("录像库")
        model = fixture()
        seed = model["replays"][0]
        model["replays"] = [
            {**seed, "id": f"progress-{index:03}", "name": f"Progress-{index:03}.SC2Replay",
             "path": seed["path"].rsplit("/", 1)[0] + f"/Progress-{index:03}.SC2Replay",
             "summary": {**seed["summary"], "map": f"初始-{index:03}", "events_checked": False}}
            for index in range(count)
        ]
        self.page.evaluate("""() => {
            const original = window.ipc.postMessage;
            window.pendingScan = [];
            window.ipc.postMessage = raw => {
                const request = JSON.parse(raw);
                if (request.action !== 'batch') return original(raw);
                window.__syntheticRequests.push(request);
                const value = {};
                for (const id of request.args.ids) {
                    const row = window.__syntheticModel.replays.find(item => item.id === id);
                    value[id] = {...row.summary, events_checked: true, map: '已解析-' + id.slice(-3)};
                }
                window.pendingScan.push(error => window.__liangReceive({id: request.id, value, error}));
            };
        }""")
        self.scan_fixture(model)
        return model

    def release_scan(self, index: int, error: str = "") -> None:
        self.page.wait_for_function("index => window.pendingScan.length > index", arg=index)
        self.page.evaluate("([index, error]) => window.pendingScan[index](error)", [index, error])

    def test_paused_rescan_recounts_the_new_snapshot_and_ignores_late_failure(self) -> None:
        model = self.staged_replays()
        self.release_scan(0)
        self.page.wait_for_function("() => window.pendingScan.length === 2")
        self.page.get_by_title("暂停读取录像").click()
        resume = self.page.get_by_title("继续读取录像")
        expect(resume).to_have_text("已暂停 · 65")
        model["replays"] = model["replays"][:3]
        model["replays"][0]["summary"]["map"] = "新版快照"
        self.scan_fixture(model)
        expect(self.page.locator(".lib-hero h2")).to_have_text("新版快照")
        expect(resume).to_have_text("已暂停 · 3")
        self.assertEqual(len(self.requests("batch")), 2)
        resume.click()
        self.release_scan(2)
        expect(self.page.get_by_title("暂停读取录像")).to_be_disabled()
        self.release_scan(1, "已过期的读取失败")
        self.page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
        expect(self.page.locator(".lib-hero h2")).to_have_text("已解析-000")
        expect(self.page.get_by_title("暂停读取录像")).to_be_disabled()
        expect(self.page.get_by_text("已过期的读取失败")).to_have_count(0)

    def test_scan_failure_resumes_at_the_first_unfinished_replay(self) -> None:
        model = self.staged_replays()
        self.release_scan(0)
        self.release_scan(1)
        self.release_scan(2, "模拟读取中断")
        resume = self.page.get_by_title("继续读取录像")
        expect(resume).to_have_text("已暂停 · 49")
        search = self.page.get_by_role("textbox", name="搜索录像")
        search.fill("已解析-031")
        expect(self.page.locator(".lib-file b")).to_have_text("Progress-031.SC2Replay")
        resume.click()
        for index in range(3, 7):
            self.release_scan(index)
        expect(self.page.get_by_title("暂停读取录像")).to_be_disabled()
        retried = [key for batch in self.requests("batch")[3:] for key in batch["ids"]]
        self.assertEqual(retried, [item["id"] for item in model["replays"][32:]])
        search.fill("初始-")
        expect(self.page.get_by_role("option")).to_have_count(0)

    def test_replay_scan_tail_and_updated_annotations_remain_searchable(self) -> None:
        model = self.staged_replays()
        self.release_scan(0)
        detail = self.page.locator(".lib-aside")
        expect(detail.locator("h2")).to_have_text("已解析-000")
        self.button("收藏这局", detail).click()
        expect(self.button("取消收藏", detail)).to_be_visible()
        for index in range(1, 6):
            self.release_scan(index)
        expect(self.page.get_by_title("暂停读取录像")).to_be_disabled()
        requests = self.requests("batch")
        self.assertEqual([len(batch["ids"]) for batch in requests], [16, 16, 16, 16, 16, 1])
        self.assertEqual([batch["last"] for batch in requests], [False] * 5 + [True])
        self.assertEqual([key for batch in requests for key in batch["ids"]], [row["id"] for row in model["replays"]])
        search = self.page.get_by_role("textbox", name="搜索录像")
        search.fill("已解析-080")
        expect(detail.locator(".lib-file b")).to_have_text("Progress-080.SC2Replay")
        search.fill("初始-")
        expect(self.page.get_by_role("option")).to_have_count(0)
        search.fill("")
        self.button("收藏").click()
        expect(self.page.get_by_role("option")).to_have_count(1)
        expect(detail.locator("h2")).to_have_text("已解析-000")
        self.button("取消收藏", detail).click()
        expect(self.page.get_by_role("option")).to_have_count(0)

    def test_delayed_replay_batches_cannot_overwrite_new_scope_or_rescan(self) -> None:
        self.go("录像库")
        self.page.evaluate("""() => {
            const original = window.ipc.postMessage;
            window.heldBatches = [];
            window.ipc.postMessage = raw => {
                const request = JSON.parse(raw);
                if (request.action !== 'batch') return original(raw);
                window.__syntheticRequests.push(request);
                window.heldBatches.push(title => {
                    const value = {};
                    for (const id of request.args.ids) {
                        const row = window.__syntheticModel.replays.find(row => row.id === id);
                        value[id] = {...row.summary, events_checked: true, map: title};
                    }
                    window.__liangReceive({id: request.id, value});
                });
            };
        }""")
        def wait_batch(count: int) -> None:
            self.page.wait_for_function("count => window.heldBatches.length === count", arg=count)

        model = fixture()
        for row in model["replays"]:
            row["summary"]["events_checked"] = False
        self.scan_fixture(model)
        wait_batch(1)
        self.choose_scope("模拟账号甲", "模拟角色乙")
        wait_batch(2)
        self.choose_scope("模拟账号乙", "模拟角色丙")
        wait_batch(3)
        self.assertEqual(self.requests("batch")[-1]["ids"][0], "replay-synthetic-b")
        self.go("地图存档")
        self.go("设置")
        self.go("录像库")
        self.page.keyboard.press("F5")
        wait_batch(4)
        self.page.evaluate("window.heldBatches[3]('最新结果')")
        rows = self.page.locator('.lib-results [role="option"]')
        expect(rows).to_have_count(1)
        expect(rows.first).to_contain_text("最新结果")
        self.page.evaluate("""async () => {
            for (const index of [2, 1, 0]) window.heldBatches[index]('迟到的旧结果');
            await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
        }""")
        expect(rows.first).to_contain_text("最新结果")
        expect(self.page.locator(".lib-aside")).to_contain_text("模拟玩家丙")
        self.choose_scope("")
        expect(rows).to_have_count(3)
        expect(rows).to_contain_text(["最新结果"] * 3)
        self.assertEqual(len(self.requests("batch")), 4)

    def test_grouped_bank_scope_and_manual_character_bank(self) -> None:
        model = fixture()
        owner, other = (account["id"] for account in model["accounts"])
        character, sibling, _ = (role["id"] for role in model["profiles"])
        model["profiles"][2]["id"] = character
        model["replays"] = [model["replays"][0],
            replay("sibling", owner, sibling, "Sibling.SC2Replay", "其他角色地图", "模拟玩家乙",
                   ["ProfileAlphaBank"], "2026-12-19 10:00:00"),
            replay("other", other, character, "Other.SC2Replay", "其他账号地图", "模拟玩家丙",
                   ["ProfileAlphaBank"], "2026-12-18 10:00:00")]
        filename = "ProfileAlphaBank.SC2Bank"
        date = "2026-12-17 10:00:00"
        model["saves"] = [model["saves"][0],
            bank("direct", owner, character, filename, date, "", "角色进度"),
            bank("backup", owner, character, filename, date, "Group/backup", "游戏备份"),
            bank("ordinary", owner, character, "ProfileAlphaBank.SC2Save", date, "", "游戏存档"),
            bank("shared", "", "", filename, date, "", "本机共享"),
            bank("sibling-bank", owner, sibling, filename, date, "SiblingGroup"),
            bank("other-bank", other, character, filename, date, "OtherGroup")]
        self.scan_fixture(model)
        self.go("录像库")
        rows = self.page.get_by_role("option")
        detail = self.page.locator(".lib-aside")
        expect(rows).to_contain_text(["合成海岸线", "其他角色地图", "其他账号地图"])
        self.button("查看 1 份", detail).click()
        expect(rows).to_have_count(1)
        expect(detail).to_contain_text("存档分组 · SyntheticMapAlpha")
        expect(detail.locator(".lib-candidate")).to_have_count(1)
        expect(detail).not_to_contain_text("同名进度")
        self.button("查看全部存档").click()
        self.button("地图进度").click()
        expect(rows).to_contain_text(["合成海岸线", "其他角色地图", "其他账号地图"])
        self.button("全部").click()
        for kind in ("游戏备份", "游戏存档", "本机共享"):
            rows.filter(has_text=kind).click()
            expect(detail.locator(".lib-candidate")).to_have_count(0)
            expect(self.button("从录像中选择地图", detail)).to_have_count(0)
        rows.filter(has_text="角色进度").click()
        expect(detail).to_contain_text("仅支持手动选择地图")
        expect(detail.locator(".lib-candidate")).to_have_count(0)
        self.button("从录像中选择地图", detail).click()
        choices = self.dialog.locator(".lib-map-option")
        expect(choices).to_have_count(1)
        choices.click()
        self.button("确认地图", self.dialog).click()
        expect(detail).to_contain_text("已确认 · 合成海岸线")
        self.assertEqual(self.requests("preferences")[-1]["changes"]["links"]["direct"]["replayId"], "replay-synthetic-a")
        self.button(re.compile("查看来源录像"), detail).click()
        expect(self.button("查看 2 份", detail)).to_be_visible()
        expect(detail.locator(".lib-ref").filter(has_text="已确认")).to_contain_text("Banks")
        rows.filter(has_text="其他账号地图").click()
        expect(self.button("查看 1 份", detail)).to_be_visible()
        expect(detail).to_contain_text("OtherGroup")
        expect(detail).not_to_contain_text("已确认")

    def test_exclude_map_and_undo_confirmation_independently(self) -> None:
        model = fixture()
        original = model["replays"][0]
        model["replays"] = [original, replay("alternative", original["account"], original["profile"],
            "New.SC2Replay", "另一张地图", "同一玩家", ["profilealphabank.SC2Bank"], "2026-12-21 11:00:00")]
        model["saves"] = model["saves"][:1]
        self.scan_fixture(model)
        self.go("地图存档")
        detail = self.page.locator(".lib-aside")
        candidates = detail.locator(".lib-candidate")
        expect(candidates).to_have_count(2)
        self.button("排除此地图", candidates.filter(has_text="合成海岸线")).click()
        expect(candidates).to_have_count(1)
        expect(candidates).to_contain_text("另一张地图")
        self.go("录像库")
        self.page.get_by_role("option").filter(has_text="合成海岸线").click()
        expect(detail.locator(".lib-ref")).to_have_count(0)
        self.go("地图存档")
        self.button("确认这张地图", detail).click()
        expect(detail).to_contain_text("已确认 · 另一张地图")
        self.button("撤销这次确认", detail).click()
        expect(candidates).to_have_count(1)
        self.assertEqual(self.requests("preferences")[-1]["changes"]["links"]["bank-synthetic-a"],
                         {"excluded": ["合成海岸线"]})
        self.button("重新显示已排除的 1 张地图", detail).click()
        expect(candidates).to_have_count(2)
        self.assertEqual(self.requests("preferences")[-1]["changes"]["links"], {})

    def test_same_title_replay_evidence_and_missing_source(self) -> None:
        model = fixture()
        original = model["replays"][0]
        model["saves"] = model["saves"][:1]
        model["replays"] = [original]
        for day, player, names in [(21, "另一场有线索", ["ProfileAlphaBank", "PROFILEALPHABANK.sc2bank"]),
                                   (22, "无事件场次", []), (23, "不同存档名", ["OtherBank"])]:
            model["replays"].append(replay(f"match-{day}", original["account"], original["profile"],
                f"Game-{day}.SC2Replay", "合成海岸线", player, names, f"2026-12-{day} 10:00:00"))
        model["replays"][1]["summary"]["bank_status"] = "只读取了部分开局事件"
        model["replays"][2]["summary"]["bank_status"] = "本局没有游戏事件"
        self.scan_fixture(model)
        self.go("录像库")
        rows = self.page.get_by_role("option")
        detail = self.page.locator(".lib-aside")
        rows.filter(has_text="模拟玩家甲").click()
        self.button("查看 1 份", detail).click()
        expect(detail.locator(".lib-candidate")).to_contain_text("2 场录像")
        expect(detail.locator(".lib-candidate")).to_contain_text("Synthetic-A.SC2Replay")
        self.button("确认这张地图", detail).click()
        expect(detail).to_contain_text("已确认 · 合成海岸线")
        self.assertEqual(self.requests("preferences")[-1]["changes"]["links"]["bank-synthetic-a"]["replayId"], original["id"])
        self.button("返回录像").click()
        expect(detail.locator(".lib-ref")).to_contain_text("已确认")
        rows.filter(has_text="无事件场次").click()
        expect(detail).to_contain_text("本局没有游戏事件")
        expect(detail.locator(".lib-ref")).to_have_count(0)
        rows.filter(has_text="不同存档名").click()
        expect(detail.locator(".lib-ref")).to_have_count(0)
        rows.filter(has_text="另一场有线索").click()
        expect(detail).to_contain_text("只读取了部分开局事件")
        expect(detail.locator(".lib-ref")).to_contain_text("候选文件")
        self.button("查看 1 份", detail).click()
        expect(rows).to_contain_text("待核对")
        expect(detail).to_contain_text("手动确认的来源是另一场录像")
        expect(detail).to_contain_text("Synthetic-A")
        self.page.evaluate("window.__syntheticModel.replays.shift()")
        self.page.get_by_title("重新扫描 F5").click()
        expect(rows).to_contain_text("来源缺失")
        expect(detail).to_contain_text("来源录像缺失")
        expect(self.button("撤销这次确认", detail)).to_be_visible()
        self.button("重新选择来源录像", detail).click()
        choices = self.dialog.locator(".lib-map-option")
        expect(choices).to_have_count(3)
        choices.filter(has_text="Game-22.SC2Replay").click()
        self.button("确认地图", self.dialog).click()
        expect(detail).to_contain_text("Game-22")
        self.assertEqual(self.requests("preferences")[-1]["changes"]["links"]["bank-synthetic-a"]["replayId"], "match-22")
        self.button(re.compile("查看来源录像"), detail).click()
        expect(detail).to_contain_text("本局没有游戏事件")
        expect(detail.locator(".lib-ref")).to_contain_text("已确认")
        self.button("查看 1 份", detail).click()
        self.button("撤销这次确认", detail).click()
        expect(rows).to_have_count(0)
        self.assertEqual(self.requests("preferences")[-1]["changes"]["links"], {})

    def test_replay_map_link_and_account_character_isolation(self) -> None:
        self.go("录像库")
        self.button("切换账号与角色").click()
        expect(self.page.locator(".people .character")).to_have_count(3)
        self.screenshot("11-account-switcher")
        self.page.keyboard.press("Escape")
        self.choose_scope("模拟账号甲", "模拟角色甲")
        rows = self.page.locator('.lib-results [role="option"]')
        expect(rows).to_have_count(1)
        expect(rows.first).to_contain_text("合成海岸线")
        self.screenshot("12-replay-account-role-filter")
        rows.first.click()
        detail = self.page.locator(".lib-aside")
        expect(detail).to_contain_text("模拟玩家甲")
        self.button("收藏这局", detail).click()
        expect(self.button("取消收藏", detail)).to_be_visible()
        self.button("添加备注", detail).click()
        self.dialog.locator("textarea").fill("模拟对局笔记")
        self.button("保存", self.dialog).click()
        expect(detail).to_contain_text("模拟对局笔记")
        self.assertEqual(self.requests("preferences")[-1]["changes"]["marks"]["replay-synthetic-a"], {"text":"模拟对局笔记", "star":True})
        self.button("查看 2 份", detail).click()
        expect(self.page.locator(".lib-source")).to_contain_text("合成海岸线")
        expect(rows).to_have_count(2)
        expect(rows.first).to_contain_text("待核对")
        expect(detail).to_contain_text("此角色有 2 份同名进度")
        self.screenshot("13-ambiguous-map-save-candidates")
        self.button("确认这张地图", detail).click()
        expect(detail).to_contain_text("已确认 · 合成海岸线")
        link = self.requests("preferences")[-1]["changes"]["links"]["bank-synthetic-a"]
        self.assertEqual(link["replayId"], "replay-synthetic-a")
        self.assertEqual(link["map"], "合成海岸线")
        self.screenshot("14-synthetic-map-association")
        self.button("备份这份存档", detail).click()
        expect(self.dialog).to_contain_text("ProfileAlphaBank.SC2Bank")
        self.button("取消", self.dialog).click()
        self.assertFalse(self.requests("fileAction"))
        self.button("返回录像").click()
        expect(self.page.locator("main h1")).to_have_text("录像")
        self.choose_scope("")
        expect(rows).to_have_count(3)
        expect(rows).to_contain_text(["合成海岸线", "合成高地", "合成沙丘"])
        self.choose_scope("模拟账号乙", "模拟角色丙")
        expect(rows).to_have_count(1)
        expect(rows.first).to_contain_text("合成沙丘")
        self.page.set_viewport_size({"width": 996, "height": 670})
        self.screenshot("15-isolated-account-b-profile")
        self.go("地图存档")
        expect(rows).to_have_count(2)
        expect(rows).to_contain_text(["合成沙丘", "Synthetic-Save"])
        self.button("共享").click()
        expect(rows).to_have_count(1)
        expect(rows.first).to_contain_text("Synthetic-Save")


if __name__ == "__main__":
    unittest.main(verbosity=2)
