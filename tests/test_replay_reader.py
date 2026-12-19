import bz2
import hashlib
import json
import os
import socket
import struct
import time
import zlib
from datetime import datetime

import mpyq
import pytest

from manager import replay_reader as reader


def vint(number):
    encoded = bytearray()
    number <<= 1
    while number >= 128:
        encoded.append((number & 127) | 128)
        number >>= 7
    encoded.append(number)
    return bytes(encoded)


def tagged(value):
    if isinstance(value, dict):
        fields = b''.join(vint(key) + tagged(child) for key, child in value.items())
        return b'\x05' + vint(len(value)) + fields
    if isinstance(value, list):
        return b'\x00' + vint(len(value)) + b''.join(map(tagged, value))
    if isinstance(value, str):
        encoded = value.encode()
        return b'\x02' + vint(len(encoded)) + encoded
    return b'\x09' + vint(value)


def event(name, code=9):
    encoded = name.encode()
    high, low = divmod(len(encoded), 8)
    return bytes([0, 1, code | high << 4, low]) + encoded


def make_replay(tmp_path, build=97364, members=None, loops=2240):
    header = tagged({0: 'StarCraft II replay', 1: {1: 5, 2: 0, 3: 16, 4: build, 5: build}, 3: loops})
    user = struct.pack('<4sIII', b'MPQ\x1b', len(header), 512, len(header)) + header
    body = b''.join((members or {}).values())
    mpq = struct.pack('<4sIIHHIIII', b'MPQ\x1a', 32, 32 + len(body), 0, 3, 32, 32, 0, 0)
    path = tmp_path / '中文 路径.SC2Replay'
    path.write_bytes(user.ljust(512, b'\x00') + mpq + body)
    timestamp = time.time() - 2
    os.utime(path, (timestamp, timestamp))
    return path


def supply_member_table(monkeypatch, members):
    blocks = []
    hashes = []
    offset = 32
    for index, (name, data) in enumerate(members.items()):
        flags = mpyq.MPQ_FILE_EXISTS | mpyq.MPQ_FILE_SINGLE_UNIT
        blocks.append(mpyq.MPQBlockTableEntry(offset, len(data), len(data), flags))
        offset += len(data)
        hashes.append((name, index))

    def table(archive, kind):
        if kind == 'block':
            return blocks
        return [mpyq.MPQHashTableEntry(archive._hash(name, 'HASH_A'), archive._hash(name, 'HASH_B'),
                                       0, 0, index) for name, index in hashes]

    monkeypatch.setattr(mpyq.MPQArchive, 'read_table', table)


def test_offline_replay_summary_and_event_names(tmp_path, monkeypatch):
    stamp = 1700000000
    details = {
        0: [{0: '甲', 2: 'Terran', 5: 0, 7: 0, 8: 1}, {0: '乙', 2: '异虫', 5: 1, 8: 2},
            {0: '旁观', 7: 1}, {0: '丙', 2: '神族', 5: 0, 8: 0}],
        1: '合成 地图', 5: (stamp + 11644473600) * 10**7, 12: 4,
    }
    members = {
        'replay.details': tagged(details),
        'replay.gamemetadata.json': json.dumps({'Duration': 120}).encode(),
        'replay.game.events': event('Progress') + event('progress') + event('中文 进度') + event('../跨界'),
        'replay.message.events': b'unread chat',
    }
    path = make_replay(tmp_path, members=members)
    supply_member_table(monkeypatch, members)
    original = hashlib.sha256(path.read_bytes()).digest()
    requested = []
    read_member = reader._member

    def record_member(archive, name, limit):
        requested.append(name)
        return read_member(archive, name, limit)

    monkeypatch.setattr(reader, '_member', record_member)
    monkeypatch.setattr(socket.socket, 'connect', lambda *_: pytest.fail('unexpected connection'))
    summary = reader.read_replay(path)
    assert summary['error'] is None, summary
    assert summary['map'] == '合成 地图'
    assert summary['duration'] == 120
    assert summary['build'] == '5.0.16.97364'
    assert summary['date'] == datetime.fromtimestamp(stamp).strftime('%Y-%m-%d %H:%M:%S')
    assert summary['players'] == [
        {'name': '甲', 'race': '人族', 'team': '1', 'result': '胜利'},
        {'name': '乙', 'race': '虫族', 'team': '2', 'result': '失败'},
        {'name': '丙', 'race': '星灵', 'team': '1', 'result': '未知'},
    ]
    assert summary['banks'] == [] and 'replay.game.events' not in requested
    linked = reader.read_replay(path, events=True)
    assert linked['error'] is None, linked
    assert linked['banks'] == ['Progress', '中文 进度']
    assert 'replay.message.events' not in requested
    assert hashlib.sha256(path.read_bytes()).digest() == original


def test_campaign_without_metadata_and_invalid_events(tmp_path, monkeypatch):
    members = {'replay.details.backup': tagged({1: '战役'}), 'replay.game.events': b'\x00\x01\x7f'}
    supply_member_table(monkeypatch, members)
    path = make_replay(tmp_path, members=members)
    data = reader.read_replay(path)
    assert data['duration'] is None and data['players'] == [] and data['date'] is None
    assert data['error'] is None and data['map'] == '战役'
    data = reader.read_replay(path, events=True)
    assert data['map'] == '战役' and not data['banks'] and '事件' in data['error']


@pytest.mark.parametrize('parts,label', [
    ((5, 0, 15, 98370, 98370), '5.0.15.98370'),
    ((0, 0, 0, 95740, 95740), '构建 95740'),
    ((0, 0, 0, 95435, 95435), None),
    ((5, 0, 15, 98371, 98371), None),
    ((6, 0, 15, 98370, 98370), None),
])
def test_header_compatibility(parts, label):
    version = dict(enumerate(parts, 1))
    if label:
        assert reader.version_label(version) == label
    else:
        with pytest.raises(reader.ReadFailure):
            reader.version_label(version)


def test_old_event_format():
    assert reader._banks(event('旧录像', code=7), {1: 1, 4: 16561, 5: 16561}) == ['旧录像']


def test_damaged_metadata_keeps_summary_and_bank_events(tmp_path, monkeypatch):
    members = {
        'replay.details': tagged({1: '训练场', 12: 4}),
        'replay.gamemetadata.json': b'{',
        'replay.game.events': event('Progress'),
    }
    supply_member_table(monkeypatch, members)
    path = make_replay(tmp_path, members=members)
    summary = reader.read_replay(path, events=True)
    assert summary['map'] == '训练场' and '元数据' in summary['error']
    assert summary['duration'] == 100 and summary['banks'] == ['Progress']


def test_sector_table_and_mixed_compression(tmp_path, monkeypatch):
    full = b'A' * 4096
    first = b'\x02' + zlib.compress(full)
    tail = b'raw data'
    offsets = struct.pack('<III', 12, 12 + len(first), 12 + len(first) + len(tail))
    name = 'replay.details'
    members = {name: offsets + first + tail}
    supply_member_table(monkeypatch, members)
    path = make_replay(tmp_path, members=members)
    with path.open('rb') as stream:
        archive = reader._archive(stream, path.stat().st_size)
        archive.block_table[0] = archive.block_table[0]._replace(
            size=len(full) + len(tail), flags=mpyq.MPQ_FILE_EXISTS | mpyq.MPQ_FILE_COMPRESS
        )
        assert reader._member(archive, name, reader.MIB) == full + tail
        with pytest.raises(reader.ReadFailure):
            reader._member(archive, name, 4096)


def test_duration_needs_correct_speed():
    assert reader._duration({}, 2240, 4, 97364) == 100
    assert reader._duration({}, 1600, 2, 16561) == 100
    assert reader._duration({}, 2240, None, 97364) is None
    assert reader._duration({'Duration': 0}, 0, 4, 97364) is None


@pytest.mark.parametrize('codec, marker', [(bz2, b'\x10'), (zlib, b'\x02')])
def test_compressed_size_limits(codec, marker):
    original = b'payload' * 300
    encoded = marker + codec.compress(original)
    assert reader._unpack_sector(encoded, len(original)) == original
    with pytest.raises(reader.ReadFailure):
        reader._unpack_sector(encoded, 100)


def test_worker_survives_invalid_and_unknown_builds(tmp_path):
    path = make_replay(tmp_path, build=reader.MAX_BASE_BUILD + 1)
    worker = reader.Reader()
    try:
        first = worker.read(path, events=True)
        assert '未知录像协议' in first['error'], first
        assert first['map'] is None and first['banks'] == []
        process = worker._process
        path.write_bytes(b'BROKEN')
        damaged = worker.read(path)
        assert damaged['error'] and str(path) not in damaged['error']
        assert '缺少录像详情' in worker.read(make_replay(tmp_path))['error']
        assert process is worker._process
    finally:
        worker.close()
    assert worker._process is None


def test_worker_timeout_and_restart(tmp_path):
    path = make_replay(tmp_path)
    worker = reader.Reader(timeout=0)
    try:
        assert '超时' in worker.read(path)['error']
        assert worker._process is None
        worker.timeout = 12
        assert worker.read(path)['build'] == '5.0.16.97364'
    finally:
        worker.close()


def test_file_header_limits(tmp_path):
    path = make_replay(tmp_path)
    raw = bytearray(path.read_bytes())
    struct.pack_into('<I', raw, 512 + 24, 65537)
    path.write_bytes(raw)
    assert '文件表超过' in reader.read_replay(path)['error']


def test_changed_replay_discards_stale_summary(tmp_path, monkeypatch):
    path = make_replay(tmp_path)

    def change_during_read(stream, size, events, result):
        result.update(map='旧地图', banks=['旧存档'])
        with path.open('ab') as writer:
            writer.write(b'changed')

    monkeypatch.setattr(reader, '_decode', change_during_read)
    result = reader.read_replay(path, events=True)
    assert '变化' in result['error']
    assert result['map'] is None and result['banks'] == []


def test_reparse_directory_stops_replay_access(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from pathlib import Path

    path = make_replay(tmp_path)
    original = Path.lstat

    def reparse_directory(current):
        if current == tmp_path:
            return SimpleNamespace(st_file_attributes=0x400, st_mode=0)
        return original(current)

    monkeypatch.setattr(Path, 'lstat', reparse_directory)
    monkeypatch.setattr(reader, '_decode', lambda *_: pytest.fail('unexpected read'))
    assert '重解析' in reader.read_replay(path)['error']
