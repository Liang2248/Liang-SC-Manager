from __future__ import annotations

import bz2
import json
import multiprocessing
import os
import struct
import time
import zlib
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from .paths import Unavailable, require_local


MIB = 1024 * 1024
MAX_ARCHIVE = 128 * MIB
MAX_EVENT_STREAM = 32 * MIB
MAX_BASE_BUILD = 97364
PATCH_5015 = frozenset({97426, 97579, 98370})
UNVERSIONED = frozenset({95556, 95621, 95687, 95740})
MAX_REPLY = MIB


class ReadFailure(Exception):
    pass


def _result(error=None):
    return dict(map=None, date=None, duration=None, build=None, players=[], banks=[], error=error)


def _archive(stream, size):
    import mpyq

    magic, _, offset, length = struct.unpack('<4sIII', stream.read(16))
    if magic != b'MPQ\x1b' or offset < 16 or offset + 32 > size or length > offset:
        raise ReadFailure('录像头损坏或格式不受支持')
    if length > 65536:
        raise ReadFailure('录像头超过读取上限')
    stream.seek(offset)
    magic, _, _, _, shift, hash_pos, block_pos, hashes, blocks = struct.unpack(
        '<4sIIHHIIII', stream.read(32)
    )
    if magic != b'MPQ\x1a':
        raise ReadFailure('录像归档头损坏')
    if shift > 14 or max(hashes, blocks) > 65536:
        raise ReadFailure('录像分区或文件表超过读取上限')
    if offset + max(hash_pos + hashes * 16, block_pos + blocks * 16) > size:
        raise ReadFailure('录像文件表不完整')
    stream.seek(0)
    return mpyq.MPQArchive(stream, listfile=False)


def _unpack_sector(raw, size):
    if len(raw) == size:
        return raw
    if raw[:1] == b'\x02':
        decoder = zlib.decompressobj()
    elif raw[:1] == b'\x10':
        decoder = bz2.BZ2Decompressor()
    else:
        raise ReadFailure('录像成员的压缩格式不受支持')
    data = decoder.decompress(raw[1:], size + 1)
    if len(data) > size:
        raise ReadFailure('录像成员解压超过声明的大小')
    if len(data) != size or not decoder.eof:
        raise ReadFailure('录像成员压缩数据不完整')
    return data


def _member(archive, name, limit):
    import mpyq

    entry = archive.get_hash_table_entry(name)
    if entry is None:
        return None
    block = archive.block_table[entry.block_table_index]
    if not block.flags & mpyq.MPQ_FILE_EXISTS or not block.size:
        return None
    if max(block.size, block.archived_size) > limit:
        raise ReadFailure('录像成员超过解压上限')
    if block.flags & (mpyq.MPQ_FILE_ENCRYPTED | mpyq.MPQ_FILE_IMPLODE):
        raise ReadFailure('录像成员使用了不受支持的格式')
    archive.file.seek(archive.header['offset'] + block.offset)
    data = archive.file.read(block.archived_size)
    if len(data) != block.archived_size:
        raise ReadFailure('录像成员数据不完整')
    if not block.flags & mpyq.MPQ_FILE_COMPRESS:
        if len(data) != block.size:
            raise ReadFailure('录像成员长度不符')
        return data
    if block.flags & mpyq.MPQ_FILE_SINGLE_UNIT:
        return _unpack_sector(data, block.size)
    sector_size = 512 << archive.header['sector_size_shift']
    count = (block.size + sector_size - 1) // sector_size
    offsets = struct.unpack_from(f'<{count + 1}I', data)
    if offsets[0] < 4 * (count + 1) or offsets[-1] > len(data):
        raise ReadFailure('录像成员分区不完整')
    decoded = bytearray()
    for start, end in zip(offsets, offsets[1:]):
        if end <= start:
            raise ReadFailure('录像成员分区顺序错误')
        decoded.extend(_unpack_sector(data[start:end], min(sector_size, block.size - len(decoded))))
    return bytes(decoded)


def _text(value):
    if isinstance(value, bytes):
        value = value.decode('utf-8', errors='replace')
    if not isinstance(value, str):
        return None
    return ''.join(char for char in value[:512] if char.isprintable()).strip() or None


def _players(details):
    from sc2reader.constants import LOCALIZED_RACES

    records = details.get(0) or []
    if not isinstance(records, list) or len(records) > 128:
        raise ReadFailure('录像玩家列表无效')
    races = {'Terran': '人族', 'Zerg': '虫族', 'Protoss': '星灵'}
    players = []
    for record in records:
        if not isinstance(record, dict) or record.get(7):
            continue
        race = _text(record.get(2))
        team = record.get(5)
        players.append({
            'name': _text(record.get(0)) or '未知玩家',
            'team': str(team + 1) if isinstance(team, int) and 0 <= team < 128 else '未知',
            'race': races.get(LOCALIZED_RACES.get(race), race or '未知'),
            'result': {1: '胜利', 2: '失败'}.get(record.get(8), '未知'),
        })
    return players


def _duration(metadata, loops, speed, build):
    seconds = metadata.get('Duration')
    if type(seconds) in (int, float) and 1 <= seconds <= 604800:
        return int(seconds)
    if not isinstance(loops, int) or not isinstance(speed, int) or speed not in range(5):
        return None
    rates = (0.2, 0.4, 0.6, 0.8, 1.0) if build >= 34784 else (0.6, 0.8, 1.0, 1.2, 1.4)
    fps = 22.4 if build >= 34784 else 16.0
    seconds = round(loops / (fps * rates[speed]))
    return seconds if 1 <= seconds <= 604800 else None


def _banks(data, version):
    from sc2reader.resources import Replay

    protocol = Replay.__new__(Replay)
    protocol.registered_readers = defaultdict(list)
    protocol.build = version[4]
    protocol.base_build = version[5]
    protocol.versions = version
    protocol.opt = {'debug': False}
    protocol.register_default_readers()
    reader = protocol._get_reader('replay.game.events')
    names = {}

    def bank_event(frame, player, entry):
        name = entry['name']
        if name and name.isprintable() and not any(char in name for char in '/\\:'):
            if len(names) >= 512 and name.casefold() not in names:
                raise ReadFailure('录像中的存档名称超过上限')
            names.setdefault(name.casefold(), name)

    reader.EVENT_DISPATCH = {
        code: (bank_event if parser == reader.bank_file_event else None, parser)
        for code, (_, parser) in reader.EVENT_DISPATCH.items()
    }
    reader(data, protocol)
    return list(names.values())


def version_label(version):
    major, minor, patch, build, base = (version[index] for index in range(1, 6))
    if (major, minor, patch) == (0, 0, 0) and build == base and base in UNVERSIONED:
        return f'构建 {build}'
    known_patch = (major, minor, patch) == (5, 0, 15) and build == base and base in PATCH_5015
    if known_patch or (1 <= major <= 5 and 15405 <= base <= MAX_BASE_BUILD):
        return f'{major}.{minor}.{patch}.{build}'
    raise ReadFailure('未知录像协议，请更新解析器')


def _decode(stream, size, events, result):
    from sc2reader.decoders import BitPackedDecoder

    archive = _archive(stream, size)
    header = BitPackedDecoder(archive.header['user_data_header']['content']).read_struct()
    version = header[1]
    if not all(type(version[key]) is int and 0 <= version[key] < 2**32 for key in (1, 2, 3, 4, 5)):
        raise ReadFailure('录像版本信息无效')
    result['build'] = '.'.join(str(version[key]) for key in (1, 2, 3, 4))
    result['build'] = version_label(version)
    data = _member(archive, 'replay.details', 4 * MIB) or _member(archive, 'replay.details.backup', 4 * MIB)
    details = BitPackedDecoder(data).read_struct() if data else {}
    result['map'] = _text(details.get(1))
    stamp = details.get(5)
    if isinstance(stamp, int) and 126227520000000000 <= stamp <= 157469184000000000:
        result['date'] = datetime.fromtimestamp(stamp // 10000000 - 11644473600).strftime('%Y-%m-%d %H:%M:%S')
    result['players'] = _players(details)
    metadata = {}
    try:
        raw = _member(archive, 'replay.gamemetadata.json', MIB)
        if raw:
            metadata = json.loads(raw)
            if not isinstance(metadata, dict):
                raise ValueError
    except (OSError, ValueError, EOFError, IndexError, RecursionError, struct.error, zlib.error, ReadFailure):
        result['error'] = '录像元数据损坏或超限'
        metadata = {}
    result['duration'] = _duration(metadata, header.get(3), details.get(12), version[4])
    if not details:
        result['error'] = '缺少录像详情'
    if events:
        payload = _member(archive, 'replay.game.events', MAX_EVENT_STREAM)
        if not payload:
            result['error'] = '缺少游戏事件，无法读取存档名称'
        else:
            try:
                result['banks'] = _banks(payload, version)
            except (ReadFailure, MemoryError):
                raise
            except Exception:
                raise ReadFailure('游戏事件解码失败，无法读取存档名称') from None


def read_replay(path: Path, events: bool = False) -> dict:
    result = _result()
    try:
        path = require_local(path)
        if path.suffix.casefold() != '.sc2replay':
            raise ReadFailure('请选择 SC2Replay 录像')
        selected = path.lstat()
        with path.open('rb') as stream:
            before = os.fstat(stream.fileno())
            if _changed(selected, before):
                raise Unavailable('录像打开前发生变化，请重新扫描')
            if before.st_size > MAX_ARCHIVE:
                raise ReadFailure('录像大小超过读取上限')
            if time.time() - before.st_mtime < 1:
                time.sleep(0.2)
                if _changed(before, os.fstat(stream.fileno())):
                    raise ReadFailure('录像仍在写入，请稍后重试')
            try:
                _decode(stream, before.st_size, events, result)
            finally:
                if _changed(before, require_local(path).lstat()):
                    raise Unavailable('录像在解析期间发生变化，请重新扫描')
    except Unavailable as error:
        return _result(str(error))
    except ReadFailure as error:
        result['error'] = str(error)
    except FileNotFoundError:
        return _result('录像已移走或删除')
    except PermissionError:
        return _result('读取被拒绝，请检查权限或文件占用')
    except MemoryError:
        result['error'] = '录像解析超过内存上限'
    except ImportError:
        result['error'] = '缺少本地录像解析组件'
    except Exception:
        result['error'] = '录像损坏或内容不完整'
    return result


def _changed(before, after):
    return (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino)


def _memory_limit():
    limit = 256 * MIB
    if os.name == 'nt':
        import win32api
        import win32job

        from uuid import uuid4

        job = win32job.CreateJobObject(None, 'LiangSCReader-' + uuid4().hex)
        kind = win32job.JobObjectExtendedLimitInformation
        info = win32job.QueryInformationJobObject(job, kind)
        info['BasicLimitInformation']['LimitFlags'] = win32job.JOB_OBJECT_LIMIT_PROCESS_MEMORY
        info['ProcessMemoryLimit'] = limit
        win32job.SetInformationJobObject(job, kind, info)
        win32job.AssignProcessToJobObject(job, win32api.GetCurrentProcess())
        return job
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))


def _worker(pipe):
    os.environ.pop('SC2READER_CACHE_DIR', None)
    os.environ.pop('SC2READER_CACHE_MAX_SIZE', None)
    with pipe:
        try:
            _job = _memory_limit()
        except Exception:
            pipe.send_bytes(json.dumps(_result('无法设置解析内存上限，请检查系统环境')).encode())
            return
        while True:
            try:
                request = pipe.recv()
                if request is None:
                    return
                result = read_replay(*request)
                pipe.send_bytes(json.dumps(result, ensure_ascii=False).encode())
            except (EOFError, BrokenPipeError):
                return


class Reader:
    def __init__(self, timeout=12.0):
        self.timeout = timeout
        self._pipe = None
        self._process = None

    def _start(self):
        context = multiprocessing.get_context('spawn')
        parent, child = context.Pipe()
        with child:
            process = context.Process(target=_worker, args=(child,), daemon=True)
            process.start()
        self._pipe = parent
        self._process = process

    def read(self, path: Path, events: bool = False) -> dict:
        try:
            if self._process is None or not self._process.is_alive():
                self.close()
                self._start()
            pipe = self._pipe
            pipe.send((path, events))
            if not pipe.poll(self.timeout):
                self.close()
                return _result('录像解析超时，已停止本次读取')
            return json.loads(pipe.recv_bytes(MAX_REPLY))
        except (EOFError, OSError, ValueError, RuntimeError, AttributeError):
            self.close()
            return _result('录像读取进程已中止，请重试')

    def close(self):
        process, pipe = self._process, self._pipe
        self._process = self._pipe = None
        if process is not None:
            pipe.close()
            if process.is_alive():
                process.terminate()
            process.join(0.5)
            if not process.is_alive():
                process.close()
