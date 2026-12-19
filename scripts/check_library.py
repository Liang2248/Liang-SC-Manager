"""Local read-only compatibility check. Print counts only."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from manager.library import bank_matches, scan
from manager.paths import documents_root
from manager.replay_reader import Reader


def sample(items, count):
    if len(items) <= count:
        return items
    head = count // 2
    return items[:head] + [items[head + index * (len(items) - head) // (count - head)]
                           for index in range(count - head)]


def check(root, limit):
    start = perf_counter()
    library = scan(root)
    report = dict(scan_ms=round(1000 * (perf_counter() - start)), installation=bool(library.install),
                  skipped=sum(library.issues.values()), accounts=len(library.accounts), profiles=len(library.profiles),
                  replays=len(library.replays), hotkeys=len(library.hotkeys), saves=Counter(item.kind for item in library.saves))
    reader = Reader()
    try:
        for kind in ['多人目录', '战役目录', '其他目录']:
            totals = Counter()
            details = Counter()
            selection = sample([entry for entry in library.replays if entry.kind == kind], limit)
            for entry in selection:
                totals['sample'] += 1
                try:
                    data = reader.read(entry.verify(), events=True)
                    entry.verify()
                except OSError:
                    totals['unavailable'] += 1
                    continue
                for field in ('map', 'date', 'players', 'duration', 'banks'):
                    totals[field] += bool(data.get(field))
                players = data.get('players') or []
                for field in ('race', 'team', 'result'):
                    totals[field] += any(player.get(field) not in ('未知', '', None) for player in players)
                if data.get('error'):
                    details[data['error'] if data['error'] in SAFE_ERRORS else '其他读取错误'] += 1
                names = data.get('banks') or []
                counts = [len(bank_matches(entry, [name], library.saves)) for name in names]
                totals['hit'] += any(counts)
                totals['ambiguous'] += any(count > 1 for count in counts)
            if selection:
                report[kind] = dict(counts=totals, errors=details)
    finally:
        reader.close()
    report['total_ms'] = round(1000 * (perf_counter() - start))
    return report


SAFE_ERRORS = {'未知录像协议，请更新解析器', '缺少录像详情', '游戏事件解码失败，无法读取存档名称',
               '缺少游戏事件，无法读取存档名称', '录像损坏或内容不完整', '缺少本地录像解析组件',
               '录像读取进程已中止，请重试', '无法设置解析内存上限，请检查系统环境',
               '录像解析超时，已停止本次读取', '录像成员使用了不受支持的格式'}

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--documents', type=Path)
    parser.add_argument('--limit', type=int, default=37, help='Maximum replays per directory type')
    options = parser.parse_args()
    if not 0 <= options.limit <= 10000:
        parser.error('limit must be between 0 and 10000')
    print(json.dumps(check(options.documents or documents_root(), options.limit), ensure_ascii=False, indent=2))
