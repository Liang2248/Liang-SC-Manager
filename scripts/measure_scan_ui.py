"""Exercise the verified offline UI during simulated replay batches in an isolated Edge."""

import json
import argparse
from time import perf_counter

from playwright.sync_api import expect

from . import package_windows as packaging, verify_windows
from .measure_windows import distribution
from .test_ui import OfflineUITest


INSTALL = """count => {
    const model = window.__syntheticModel;
    const source = [model.replays[0], model.replays[2]];
    model.replays = Array.from({length: count}, (_, index) => {
        const seed = source[index % 2];
        const id = 'Scan-' + String(index).padStart(5, '0');
        const name = id + '.SC2Replay';
        const date = source[0].date;
        return {...seed, id, name, date, path:seed.path.slice(0, seed.path.lastIndexOf('/') + 1) + name,
                summary:{...seed.summary, banks:[], date, map:id, events_checked:false}};
    });
    const byId = new Map(model.replays.map(row => [row.id, row]));
    const original = window.__syntheticIPC;
    window.scanProbe = {batches:0, refreshes:0, pending:count};
    window.__syntheticIPC = request => {
        const probe = window.scanProbe;
        if (request.action === 'snapshot') {
            probe.refreshes++;
            probe.pending = count;
            for (const row of model.replays) row.summary.events_checked = false;
        }
        const value = original(request);
        if (request.action !== 'batch') return value;
        const ids = request.args.ids;
        if (!ids.length || ids.length > 16) throw Error('Unexpected replay batch size');
        probe.batches++;
        for (const id of ids) {
            const row = byId.get(id);
            if (!row.summary.events_checked) probe.pending--;
            row.summary = {...row.summary, events_checked:true};
            value[id] = {...row.summary};
        }
        return value;
    };
}"""


SCROLL = """async count => {
    const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
    const list = document.querySelector('.lib-scroll');
    const distance = list.scrollHeight - list.clientHeight;
    const times = [];
    const longTasks = [];
    const collect = records => longTasks.push(...records.map(entry => entry.duration));
    const observer = new PerformanceObserver(records => collect(records.getEntries()));
    if (!PerformanceObserver.supportedEntryTypes.includes('longtask')) throw Error('Missing long-task API');
    observer.observe({entryTypes:['longtask']});
    const start = window.scanProbe.batches;
    const pending = window.scanProbe.pending;
    let previous = await frame();
    for (let tick = 1; tick <= 120; tick++) {
        list.scrollTop = distance * tick / 120;
        const now = await frame();
        times.push(Math.round((now - previous) * 10) / 10);
        previous = now;
    }
    await frame(); await frame();
    collect(observer.takeRecords());
    observer.disconnect();
    const batches = window.scanProbe.batches - start;
    if (!batches || !pending || !window.scanProbe.pending || !document.getElementById('lib-index-' + (count - 1)))
        throw Error('No concurrent scan, or final virtual row not rendered');
    list.scrollTop = 0;
    await frame(); await frame();
    return {times, longTasks, batches};
}"""


def counters(session):
    session.send("HeapProfiler.collectGarbage")
    return session.send("Memory.getDOMCounters")


def exercise(view, count=2000):
    view.go("录像库")
    page = view.page
    session = view.context.new_cdp_session(page)
    page.evaluate(INSTALL, count)
    refresh = page.get_by_title("重新扫描 F5")
    detail = page.locator(".lib-aside")
    filename = detail.locator(".lib-file b")
    row = page.locator("#lib-index-1 .lib-titleline b")
    switches = []
    details = []
    refreshes = []
    snapshots = []
    for turn in range(10):
        started = perf_counter()
        refresh.click()
        page.wait_for_function("turn => window.scanProbe.refreshes === turn && window.scanProbe.pending > 0 "
                               "&& window.scanProbe.pending < window.__syntheticModel.replays.length", arg=turn + 1)
        expect(filename).to_have_text("Scan-00000.SC2Replay")
        refreshes.append(round((perf_counter() - started) * 1000, 1))
        if turn == 0:
            scroll = page.evaluate(SCROLL, count)
        owner = turn % 2
        before = page.evaluate("window.scanProbe.batches")
        view.choose_scope("模拟账号乙" if owner else "模拟账号甲", "模拟角色丙" if owner else "模拟角色甲")
        for cycle in range(10):
            expected_id = f"Scan-{owner + (2 if cycle % 2 == 0 else 4):05}"
            target = row if cycle % 2 == 0 else page.locator("#lib-index-2 .lib-titleline b")
            expect(target).to_have_text(expected_id)
            started = perf_counter()
            target.click()
            expect(filename).to_have_text(expected_id + ".SC2Replay")
            details.append(round((perf_counter() - started) * 1000, 1))
            view.button("添加备注", detail).click()
            expect(view.dialog.locator("textarea")).to_be_visible()
            page.keyboard.press("Escape")
            expect(view.dialog).to_have_count(0)
            expect(filename).to_have_text(expected_id + ".SC2Replay")
            started = perf_counter()
            view.go("地图存档")
            expect(detail).to_contain_text("ProfileGammaBank" if owner else "ProfileAlphaBank")
            view.go("录像库")
            expect(filename).to_have_text(f"Scan-{owner:05}.SC2Replay")
            switches.append(round((perf_counter() - started) * 1000, 1))
        if page.evaluate("window.scanProbe.batches") <= before:
            raise RuntimeError("No batches during the interaction cycle.")
        view.choose_scope("")
        expect(filename).to_have_text("Scan-00000.SC2Replay")
        page.wait_for_function("() => window.scanProbe.pending === 0", timeout=max(30000, count * 12))
        expect(page.get_by_title("暂停读取录像")).to_be_disabled()
        if turn in (0, 4, 9):
            snapshots.append({"cycles": len(details), **counters(session)})
    probe = page.evaluate("window.scanProbe")
    if probe["refreshes"] != 10 or len(details) != 100 or len(switches) != 100:
        raise RuntimeError("Incomplete exercise.")
    return {"synthetic_rows": count, "batch_responses": probe["batches"],
            "batches_during_scroll": scroll["batches"], "frame_ms": distribution(scroll["times"]),
            "frames_over_50ms": sum(delay > 50 for delay in scroll["times"]),
            "scroll_long_tasks_ms": scroll["longTasks"], "rescan_to_first_batch_ms": distribution(refreshes),
            "details_ms": distribution(details), "note_dialog_cancellations": len(details),
            "page_roundtrips_ms": distribution(switches), "dom_after_gc": snapshots}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, choices=(2000, 10000), default=2000,
                        help="Synthetic replay count for each of ten rescans (default: 2000)")
    options = parser.parse_args()
    verify_windows.check_manifest()
    if packaging.channel_settings():
        raise SystemExit("This test requires an offline build.")
    OfflineUITest.setUpClass()
    view = OfflineUITest()
    try:
        view.setUp()
        result = exercise(view, options.rows)
        view.tearDown()
    finally:
        view.doCleanups()
        OfflineUITest.tearDownClass()
    result["web_sha256"] = packaging.sha256(packaging.ROOT / "web/dist/index.html")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
