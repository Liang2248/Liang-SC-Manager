from collections import deque
from queue import SimpleQueue
from threading import Event, Thread
from time import time_ns

from PySide6.QtCore import QObject, QTimer, Signal, Slot

from .library import scan
from .replay_reader import Reader


class Jobs(QObject):
    scanned = Signal(object)
    parsed = Signal(list)
    problem = Signal(str)
    duplicates = Signal(object)
    progress = Signal(str)
    ready = Signal(int)

    def __init__(self, parent):
        super().__init__(parent)
        self.generation = 0
        self.stop = Event()
        self.inbox = SimpleQueue()
        self.requests = SimpleQueue()
        self.reader = Reader()
        self.ready.connect(self._dispatch)
        self.worker = Thread(target=self._read, daemon=True)
        self.worker.start()
        self.timer = QTimer(self, interval=160)
        self.timer.timeout.connect(self._collect)
        self.current = None
        self.paused = False
        self.scanning = False
        self.hashing = False
        self.pending = {}
        self.priority = deque()
        self.events = {}
        self.background = deque()

    def _read(self):
        try:
            while True:
                request = self.requests.get()
                if request is None:
                    return
                generation, cancel, entry, events = request
                if cancel.is_set():
                    continue
                try:
                    delay = (entry.modified - time_ns()) / 1e9 + 1
                    if delay > 0 and cancel.wait(min(delay, 1)):
                        continue
                    data = self.reader.read(entry.verify(), events=events)
                    entry.verify()
                except OSError:
                    data = {'error': '文件已变动或暂时无法读取，请重扫'}
                except Exception as error:
                    data = {'error': '解析失败 · ' + type(error).__name__}
                if events:
                    data['events_checked'] = True
                self.inbox.put((generation, 'replay', (entry, data)))
                self.ready.emit(generation)
        finally:
            self.reader.close()

    def _task(self, kind, operation):
        generation = self.generation
        cancel = self.stop

        def run():
            try:
                result = operation(cancel)
            except Exception as error:
                result = error
            if not cancel.is_set():
                self.inbox.put((generation, kind, result))

        Thread(target=run, daemon=True).start()
        self.timer.start()

    def rescan(self, root):
        self.stop.set()
        self.stop = Event()
        self.generation += 1
        self.pending.clear()
        self.priority.clear()
        self.events.clear()
        self.background.clear()
        self.scanning = True
        self.current = None
        self.hashing = False
        self._task('scan', lambda cancel: scan(root, cancel))

    def compare(self, entries):
        from .replay_files import duplicate_ids
        if not self.hashing:
            self.hashing = True
            self._task('compare', lambda cancel: duplicate_ids(entries, cancel))

    def enqueue(self, entries):
        self.pending = {entry.identity: entry for entry in entries}
        self.timer.start()

    def prioritize(self, entries):
        self.priority = deque(entry.identity for entry in entries if entry.identity in self.pending)
        if self.priority and not self.paused and not self.timer.isActive():
            self.timer.start()

    def find_banks(self, entry):
        if not self.scanning and self.current != (entry.identity, True):
            self.events[entry.identity] = entry
            self.timer.start()

    def link_all(self, entries):
        self.background = deque(entries)
        self.timer.start()

    def pause(self, paused):
        self.paused = paused
        self.timer.start()

    def _next(self):
        if self.events:
            key, entry = self.events.popitem()
            self.pending.pop(key, None)
            return entry, True
        if not self.paused:
            while self.priority:
                entry = self.pending.pop(self.priority.popleft(), None)
                if entry:
                    return entry, False
            if self.pending:
                return self.pending.pop(next(iter(self.pending))), False
            if self.background:
                return self.background.popleft(), True
        return None, False

    @Slot(int)
    def _dispatch(self, generation):
        if self.stop.is_set() or generation != self.generation or self.scanning:
            return
        self.current = None
        entry, events = self._next()
        if entry:
            self.current = (entry.identity, events)
            self.requests.put((generation, self.stop, entry, events))
        if not self.timer.isActive():
            self.timer.start()

    def _collect(self):
        batch = []
        while not self.inbox.empty():
            generation, kind, result = self.inbox.get()
            if generation != self.generation:
                continue
            if kind == 'scan':
                self.scanning = False
                if isinstance(result, Exception):
                    self.problem.emit('扫描失败 · ' + type(result).__name__)
                else:
                    self.scanned.emit(result)
            elif kind == 'compare':
                self.hashing = False
                if isinstance(result, Exception):
                    self.problem.emit('部分录像已变化，请重扫后再比对')
                else:
                    self.duplicates.emit(result)
            else:
                batch.append(result)
        if batch:
            self.parsed.emit(batch)
        if self.current is None and not self.scanning:
            self._dispatch(self.generation)
        remaining = len(self.pending) + len(self.background) + len(self.events) + int(bool(self.current))
        if self.scanning:
            self.progress.emit('正在扫描本机资料…')
        elif self.hashing:
            self.progress.emit('正在按内容核对重复录像…')
        elif remaining:
            state = '已暂停' if self.paused and not self.current else '正在解析'
            self.progress.emit(f'{state}  ·  剩余 {remaining:,} 份')
        else:
            self.progress.emit('')
        if not (self.scanning or self.hashing or self.current):
            self.timer.stop()

    def shutdown(self):
        self.stop.set()
        self.generation += 1
        self.timer.stop()
        self.requests.put(None)
        self.worker.join(timeout=0.4)
        if self.worker.is_alive():
            self.reader.close()
