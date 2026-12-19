import codecs

import pytest

from manager.hotkeys_model import Scheme, guard_delete


@pytest.mark.parametrize(('encoding', 'bom'), [('utf-8', b''), ('utf-8', codecs.BOM_UTF8),
                                               ('utf-16-le', codecs.BOM_UTF16_LE),
                                               ('utf-16-be', codecs.BOM_UTF16_BE)])
def test_round_trip_and_only_target_changed(encoding, bom):
    text = ('[Settings]\r\nIgnoreHotkeyConflicts=1\r\n[Hotkeys]\n'
            'TargetChoose = LeftMouseButton,Q  ; 保留注释\r\nBuild=\r\n'
            '[Unknown]\nUnknown=retain\n# 最后一行')
    original = bom + text.encode(encoding)
    scheme = Scheme(original)
    assert not scheme.reason
    assert scheme.render() == original
    target = scheme.bindings[1]
    scheme.set(target, 'LeftMouseButton,Q,E')
    assert scheme.render() == bom + text.replace('LeftMouseButton,Q', 'LeftMouseButton,Q,E').encode(encoding)
    scheme.set(target, target.value)
    assert scheme.render() == original
    with pytest.raises(ValueError):
        scheme.set(scheme.bindings[0], '0')


def test_duplicate_is_read_only_and_unrecognized_encoding_retains_original():
    scheme = Scheme(b'[Hotkeys]\nA=Q\nA=E\n')
    with pytest.raises(ValueError):
        scheme.set(scheme.bindings[0], 'W')
    unknown = Scheme(b'\xff\xfe\x01')
    assert unknown.reason and unknown.render() == b'\xff\xfe\x01'


def test_explicit_empty_and_remove_are_distinct():
    scheme = Scheme(b'[Hotkeys]\nA=Q\nB=\n')
    scheme.set(scheme.bindings[0], '')
    scheme.set(scheme.bindings[1], None)
    assert scheme.render() == b'[Hotkeys]\nA=\n'


def test_empty_value_with_inline_comment_remains_parseable():
    scheme = Scheme(b'[Hotkeys]\r\nA=  ; keep this comment\r\nB=Q; keep this too\r\nC=# note')
    for item in scheme.bindings:
        scheme.set(item, 'R')
    expected = b'[Hotkeys]\r\nA=R  ; keep this comment\r\nB=R; keep this too\r\nC=R # note'
    assert scheme.render() == expected
    assert [item.value for item in Scheme(expected).bindings] == ['R', 'R', 'R']


def test_compares_all_three_changes_and_contextual_conflicts():
    first = Scheme(b'[Hotkeys]\nA=Q\nB=R\n')
    second = Scheme(b'[Hotkeys]\nA=E\nC=W\n')
    assert {line.split()[0] for line in first.compare(second)} == {'修改', '新增', '删除'}
    first.set(first.bindings[0], 'Ctrl+R')
    assert not first.conflicts()
    first.set(first.bindings[0], 'R')
    assert len(first.conflicts()) == 1
    scoped = Scheme(b'[Commands]\nA/One=Q\nB/Two=W\n')
    scoped.set(scoped.bindings[0], 'W')
    assert not scoped.conflicts()


@pytest.mark.parametrize('value', ['Q,,E', 'bad;key', 'a\nb', 'x=y'])
def test_rejects_invalid_binding_values(value):
    scheme = Scheme(b'[Hotkeys]\nA=Q\n')
    with pytest.raises(ValueError):
        scheme.set(scheme.bindings[0], value)


def test_reference_protection_fails_closed(tmp_path):
    account = tmp_path / 'Accounts' / '10001'
    path = account / 'Hotkeys' / 'selected.SC2Hotkeys'
    path.parent.mkdir(parents=True)
    path.write_bytes(b'[Hotkeys]\nA=Q\n')
    for scope in (tmp_path, account):
        config = scope / 'Variables.txt'
        config.write_text('hotkeyprofile=SELECTED.SC2Hotkeys\n', encoding='utf-8')
        with pytest.raises(ValueError):
            guard_delete(tmp_path, path)
        config.write_bytes(b'\xff\xfe\x01')
        with pytest.raises(ValueError):
            guard_delete(tmp_path, path)
        config.unlink()
    guard_delete(tmp_path, path)
