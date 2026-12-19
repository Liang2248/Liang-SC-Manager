"""Measure the packaged desktop and cached offline lists with only synthetic data."""

import argparse
import json
from math import ceil
from pathlib import Path
from statistics import median
import tempfile

from . import package_windows as packaging, smoke_windows, verify_windows
from .test_ui import OfflineUITest


def distribution(values):
    ordered = sorted(values)
    return {"runs": len(ordered), "min": ordered[0], "median": median(ordered),
            "p95": ordered[ceil(0.95 * len(ordered)) - 1], "max": ordered[-1]}


def startup():
    samples = []
    for attempt in range(11):
        with tempfile.TemporaryDirectory(prefix="measure-", dir=packaging.OUT, ignore_cleanup_errors=True) as temp:
            check = smoke_windows.check(None, Path(temp))
            stages = check["stages_ms"]
            if attempt:
                samples.append({"ui_ms": stages["uiReady"], "process_ms": check["process_ms"],
                                "finish_to_exit_ms": check["process_ms"] - stages["finish"]})
    return {field: distribution([sample[field] for sample in samples]) for field in samples[0]}


POPULATE = """count => {
    const model = window.__syntheticModel;
    const seed = model.replays[0];
    model.replays = Array.from({length: count}, (_, index) => {
        const name = 'Fixture-' + String(index).padStart(5, '0');
        return {...seed, id:name, name:name+'.SC2Replay', path:seed.path+'/'+name+'.SC2Replay',
                summary:{...seed.summary, map:name}};
    });
}"""


MEASURE = """async count => {
    const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
    const search = document.querySelector('.lib-search input');
    const setValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;
    const visible = () => document.querySelector('.lib-row .lib-titleline b')?.textContent;
    const times = [];
    for (let trial=0; trial<32; trial++) {
        const target = 'Fixture-' + String((trial*613+97)%count).padStart(5,'0');
        const start = performance.now();
        setValue.call(search,target);
        search.dispatchEvent(new Event('input',{bubbles:true}));
        while (visible() !== target) {
            if (performance.now()-start>3000) throw Error('Search result not displayed: '+target);
            await frame();
        }
        await frame();
        if (trial>=2) times.push(Math.round((performance.now()-start)*10)/10);
    }
    setValue.call(search,'');
    search.dispatchEvent(new Event('input',{bubbles:true}));
    await frame(); await frame();
    const list = document.querySelector('.lib-scroll');
    const gap = list.scrollHeight - list.clientHeight;
    if (gap<count*30) throw Error('The full list did not return');
    const frames = [];
    let previous = await frame();
    for (let tick=1; tick<=120; tick++) {
        list.scrollTop = gap*tick/120;
        const now = await frame();
        frames.push(Math.round((now-previous)*10)/10);
        previous=now;
    }
    await frame(); await frame();
    if (!document.getElementById('lib-index-'+(count-1))) throw Error('Last row not rendered');
    return {times,frames,rendered:document.querySelectorAll('.lib-row').length};
}"""


def cached_lists():
    results = {}
    OfflineUITest.setUpClass()
    try:
        for count in (2000, 10000):
            view = OfflineUITest()
            try:
                view.setUp()
                view.page.evaluate(POPULATE, count)
                view.page.get_by_title("重新扫描 F5").click()
                view.go("录像库")
                view.page.wait_for_function("document.querySelector('.lib-top small')?.textContent.replace(/[^0-9]/g,'') === '" + str(count) + "'")
                sample = view.page.evaluate(MEASURE, count)
                view.tearDown()
                results[str(count)] = {"search_ms": distribution(sample["times"]),
                                       "frame_ms": distribution(sample["frames"]),
                                       "frames_over_50ms": sum(delay > 50 for delay in sample["frames"]),
                                       "rendered_at_end": sample["rendered"]}
            finally:
                view.doCleanups()
    finally:
        OfflineUITest.tearDownClass()
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=("startup", "lists"))
    args = parser.parse_args()
    verify_windows.check_manifest()
    results = {"web_sha256": packaging.sha256(packaging.ROOT / "web/dist/index.html")}
    if args.only != "lists":
        results["startup"] = startup()
    if args.only != "startup":
        results["lists"] = cached_lists()
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
