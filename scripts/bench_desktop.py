"""Measure cached search and screen transitions with synthetic local entries."""

import json
import os
from pathlib import Path
from statistics import median, quantiles
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication

from manager.library import Entry, Library
from manager.window import Window


def elapsed(start):
    return round((perf_counter_ns() - start) / 1_000_000, 2)


def bench(app, folder, count):
    root = folder / 'synthetic'
    profile = '1-S2-1-100'
    folder_name = root / 'Accounts' / '0' / profile / 'Replays' / 'Multiplayer'
    library = Library(root, accounts=['0'], profiles=[('0', profile)])
    player = dict(name='训练选手', team='1', race='人族', result='未知')
    window = Window(folder / 'data', root)
    window.jobs.pause(True)
    window.show()
    app.processEvents()
    window.jobs.stop.set()
    window.jobs.generation += 1
    window.jobs.scanning = False
    summaries = []
    for index in range(count):
        item = Entry(folder_name / f'合成录像 {index}.SC2Replay', '0', profile, '多人目录', 'Multiplayer',
                     123456, 1730000000000000000 - index * 10**9, str(index), str(index))
        library.replays.append(item)
        summaries.append((item, dict(map=f'合成地图 {index % 100:02}', players=[player], duration=1300,
                                     date='2025-02-03 10:20:00', build='5.0.15.98370')))
    window.store.cache(summaries)
    window.accept_scan(library)
    app.processEvents()
    page = window.replays
    timings = []
    cases = [('地图 03', count // 100), ('不存在', 0), ('训练选手', count), ('', count)]
    for iteration in range(44):
        query, expected = cases[iteration % len(cases)]
        start = perf_counter_ns()
        page.search.setText(query)
        app.processEvents()
        page.table.viewport().repaint()
        if page.rows.rowCount() != expected:
            raise AssertionError('unexpected filtered row count')
        if iteration >= 4:
            timings.append(elapsed(start))
    start = perf_counter_ns()
    for index in range(100):
        window.switch(2)
        window.switch(0)
        app.processEvents()
    transitions = elapsed(start)
    start = perf_counter_ns()
    window.close()
    app.processEvents()
    return dict(records=count, median_ms=median(timings), p95_ms=round(quantiles(timings, n=20, method='inclusive')[18], 2),
                max_ms=max(timings), page_round_trips_100_ms=transitions, close_ms=elapsed(start))


if __name__ == '__main__':
    application = QApplication([])
    application.setQuitOnLastWindowClosed(False)
    with TemporaryDirectory(prefix='liang-benchmark-') as temp:
        for size in (2000, 10000):
            print(json.dumps(bench(application, Path(temp) / str(size), size)))
