import os
import types

import pytest

import pack_and_crop as cp


def test_mm_to_pt():
    assert cp.mm_to_pt(25.4) == pytest.approx(72)


def test_parse_pagesize_custom_and_presets():
    assert cp.parse_pagesize('210x297') == (
        cp.mm_to_pt(210),
        cp.mm_to_pt(297),
    )
    assert cp.parse_pagesize('A4')[0] > 0
    assert cp.parse_pagesize('Letter')[0] > 0


@pytest.mark.parametrize('arg', ['210x297mm', '210X297', '210X297MM'])
def test_parse_pagesize_accepts_mm_suffix_and_uppercase_x(arg):
    assert cp.parse_pagesize(arg) == (
        cp.mm_to_pt(210),
        cp.mm_to_pt(297),
    )


@pytest.mark.parametrize('arg', ['bad', '10x', '10', '0x100', '-10x20', 'nanx100', 'infx100', '1e307x100'])
def test_parse_pagesize_invalid(arg):
    with pytest.raises(Exception):
        cp.parse_pagesize(arg)


def test_gather_pdfs(tmp_path):
    (tmp_path / 'a.pdf').write_bytes(b'PDF')
    (tmp_path / 'b.pdf').write_bytes(b'PDF')
    files = cp.gather_pdfs([str(tmp_path)])
    assert [f.name for f in files] == ['a.pdf', 'b.pdf']

    files = cp.gather_pdfs([str(tmp_path / 'a.pdf')])
    assert [f.name for f in files] == ['a.pdf']

    empty = tmp_path / 'empty'
    empty.mkdir()
    with pytest.raises(SystemExit):
        cp.gather_pdfs([str(empty)])


def test_gather_pdfs_finds_uppercase_pdf_in_folder(tmp_path):
    (tmp_path / 'LABEL1.PDF').write_bytes(b'PDF')
    files = cp.gather_pdfs([str(tmp_path)])
    assert [f.name for f in files] == ['LABEL1.PDF']


def test_gather_pdfs_excludes_only_the_output_path(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    other = tmp_path / 'other'
    other.mkdir()
    (tmp_path / 'packed.pdf').touch()
    (tmp_path / 'label.pdf').touch()
    (other / 'packed.pdf').touch()

    files = cp.gather_pdfs([str(tmp_path), str(other)], output='packed.pdf')
    assert files == [tmp_path / 'label.pdf', other / 'packed.pdf']


def test_gather_pdfs_rejects_explicit_output_as_input(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    output = tmp_path / 'packed.pdf'
    output.touch()
    with pytest.raises(SystemExit, match='packed.pdf'):
        cp.gather_pdfs(['packed.pdf'], output=output)


def test_gather_pdfs_hard_linked_output_is_not_an_input(tmp_path):
    label = tmp_path / 'label.pdf'
    other = tmp_path / 'other.pdf'
    label.touch()
    other.touch()

    # An output that does not exist yet still works.
    files = cp.gather_pdfs([str(tmp_path)], output=tmp_path / 'packed.pdf')
    assert files == [label, other]

    # packed.pdf is now another name for label.pdf, so neither name is
    # packed again when the folder is gathered.
    os.link(label, tmp_path / 'packed.pdf')
    files = cp.gather_pdfs([str(tmp_path)], output=tmp_path / 'packed.pdf')
    assert files == [other]

    with pytest.raises(SystemExit, match='label.pdf'):
        cp.gather_pdfs([str(label)], output=tmp_path / 'packed.pdf')


@pytest.mark.parametrize('option, value', [
    ('--dpi', '0'), ('--dpi', '-1'),
    ('--threshold', '-1'), ('--threshold', '256'),
    ('--page-margin', '-0.1'), ('--page-margin', 'nan'), ('--page-margin', 'inf'),
    ('--spacing', '-0.1'), ('--spacing', 'nan'), ('--spacing', 'inf'),
])
def test_main_rejects_invalid_numbers_before_reading_inputs(option, value, monkeypatch, capsys):
    monkeypatch.setattr(cp.sys, 'argv', ['pack_and_crop.py', 'missing.pdf', option, value])
    with pytest.raises(SystemExit) as exc:
        cp.main()
    assert exc.value.code == 2
    error = capsys.readouterr().err
    assert option in error.splitlines()[-1]
    assert 'Traceback' not in error


def test_main_ignores_previous_default_output_in_current_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'final_output.pdf').touch()
    monkeypatch.setattr(cp.sys, 'argv', ['pack_and_crop.py', '.'])
    with pytest.raises(SystemExit, match='No PDF files found'):
        cp.main()


def test_gather_pdfs_missing_explicit_path():
    with pytest.raises(SystemExit, match='does-not-exist.pdf'):
        cp.gather_pdfs(['does-not-exist.pdf'])


def test_find_minimal_packing_rotation_needed():
    items = [('img1', 60, 40), ('img2', 60, 40)]
    eff_w, eff_h = 40, 120
    pk, rotate = cp.find_minimal_packing(items, eff_w, eff_h, 0)
    assert rotate is True
    assert len(list(pk)) == 1


@pytest.mark.parametrize('height', [50, 50.05])
def test_rect_rotated_prefers_upright_when_both_orientations_fit(height):
    rect = types.SimpleNamespace(width=51, height=height + 1)
    assert cp.rect_rotated(rect, 50, height, 1) is False


def test_rect_rotated():
    rect = types.SimpleNamespace(width=61, height=41)
    assert cp.rect_rotated(rect, 40, 60, 1)
    rect2 = types.SimpleNamespace(width=42, height=52)
    assert not cp.rect_rotated(rect2, 40, 60, 1)


def test_find_minimal_packing_many_small():
    items = [(f"img{i}", 10, 10) for i in range(10)]
    eff_w, eff_h = 40, 120
    pk, rotate = cp.find_minimal_packing(items, eff_w, eff_h, 0)
    assert rotate is False
    assert len(list(pk)) == 1
    assert len(pk.rect_list()) == 10


def test_find_minimal_packing_too_big():
    items = [("big", 100, 100)]
    with pytest.raises(RuntimeError, match="Packing failed"):
        cp.find_minimal_packing(items, 50, 50, 0)
