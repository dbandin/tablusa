from dataclasses import replace
from pathlib import Path

import pytest

from tabnote.editing import (
    EditError,
    History,
    clear_token,
    delete_room,
    insert_room,
    replace_token,
    set_token,
)
from tabnote.format import mark_saved, new_document, parse, serialize
from tabnote.storage import ExternalModificationError, save, stamp
from tabnote.structure import add_group, add_section, metadata_text, update_metadata


@pytest.mark.parametrize(
    "token", ["0", "36", "x", "5h7", "7p5", "7/9", "9\\7", "7~", "7b9", "7b9r7", "7="]
)
def test_shared_technique_grammar(token: str) -> None:
    document = replace_token(new_document("bass"), 0, 0, 0, token)
    reopened = parse(serialize(document))
    assert not reopened.diagnostics
    assert reopened.groups[0].rows[0].startswith(token)


def test_growth_shifts_chords_and_bar_as_one_undo() -> None:
    doc = new_document("bass")
    for string in range(4):
        doc = set_token(doc, 0, string, 3, "12")
    doc = set_token(doc, 0, 0, 0, "5")
    group = doc.groups[0]
    doc = doc.replace_group(
        0, replace(group, rows=tuple(r[:20] + "|" + r[21:] for r in group.rows))
    )
    edited = replace_token(doc, 0, 0, 0, "7b9r7")
    assert all(r[6:8] == "12" and r[23] == "|" for r in edited.groups[0].rows)
    assert not parse(serialize(edited)).diagnostics
    history = History(doc).commit(edited)
    assert history.undo().current == doc
    assert history.undo().redo().current == edited


def test_growth_rejections_are_atomic() -> None:
    doc = set_token(new_document("bass"), 0, 0, 3, "2")
    doc = set_token(doc, 0, 1, 159, "1")
    before = serialize(doc)
    with pytest.raises(EditError):
        replace_token(doc, 0, 0, 0, "7b9r7")
    assert serialize(doc) == before
    group = new_document("bass").groups[0]
    barred = new_document("bass").replace_group(
        0, replace(group, rows=tuple(r[:2] + "|" + r[3:] for r in group.rows))
    )
    with pytest.raises(EditError, match="barline"):
        replace_token(barred, 0, 0, 0, "5h7")
    with pytest.raises(EditError):
        replace_token(doc, 0, 0, 159, "12")


def test_room_edits_preserve_token_boundaries() -> None:
    doc = set_token(new_document("bass"), 0, 0, 0, "12")
    doc = set_token(doc, 0, 0, 3, "3")
    for operation in (
        lambda: insert_room(doc, 0, 1),
        lambda: delete_room(doc, 0, 2),
        lambda: clear_token(doc, 0, 0, 0, 1),
    ):
        with pytest.raises(EditError):
            operation()


@pytest.mark.parametrize(
    "source",
    [
        serialize(new_document("bass")).replace("# tabnote: 1", "# tabnote: 99"),
        serialize(new_document("bass")).replace("G|", "G|z", 1),
        "# tabnote: 1\nInstrument: bass\nG|5 | 7\n",
        serialize(new_document("bass")).replace(
            "Instrument: bass", "Instrument: unknown"
        ),
    ],
)
def test_all_group_mutations_respect_read_only(source: str) -> None:
    doc = parse(source)
    for operation in (
        lambda: set_token(doc, 0, 0, 10, "5"),
        lambda: replace_token(doc, 0, 0, 10, "5"),
        lambda: clear_token(doc, 0, 0, 0, 1),
        lambda: insert_room(doc, 0, 10),
        lambda: delete_room(doc, 0, 10),
    ):
        with pytest.raises(EditError):
            operation()
    assert serialize(doc) == source


def test_metadata_structure_preserves_unknown_and_crlf(tmp_path: Path) -> None:
    source = serialize(new_document("guitar")).replace(
        "Title: Untitled",
        "Title: Original\nOdd: opaque\n# keep this\nNote: one\nNote: two\nSource: local",
    )
    source = source.replace("\n", "\r\n").rstrip("\r\n")
    doc = parse(source)
    assert serialize(doc).encode() == source.encode()
    changed = update_metadata(
        doc,
        metadata_text(doc.metadata)
        .replace("Original", "Changed")
        .replace("Note: one", "Note: first"),
    )
    assert "Odd: opaque\r\n# keep this\r\n" in serialize(changed)
    assert "Note: first\r\nNote: two\r\nSource: local\r\n" in serialize(changed)
    changed = add_group(changed, 0)
    changed = add_section(changed, "Chorus")
    changed = update_metadata(
        changed,
        "Meter: 3/4\nTempo: 120\nNote: repeat softly\nSource: notebook",
        1,
        "Chorus A",
    )
    assert [s.name for s in changed.sections] == ["Untitled", "Chorus A"]
    assert [len(s.group_indices) for s in changed.sections] == [2, 1]
    assert all(len(g.rows) == 6 for g in changed.groups)
    assert changed.dirty
    path = tmp_path / "song.tab"
    save(changed, path)
    assert path.read_bytes() == serialize(changed).encode()
    assert not mark_saved(changed).dirty


def test_metadata_noop_and_validation() -> None:
    doc = new_document("bass")
    assert not update_metadata(doc, metadata_text(doc.metadata)).dirty
    for text in (
        "Instrument: guitar",
        "Instrument: bass\nTuning: E2 A2",
        "Instrument: bass\nTitle: A\nTitle: B",
        "Instrument: bass\nBogus: test",
    ):
        with pytest.raises(EditError):
            update_metadata(doc, text)
    with pytest.raises(EditError):
        add_section(doc, "bad\nname")
    with pytest.raises(EditError):
        update_metadata(doc, "Instrument: guitar", 0)


def test_saved_history_uses_latest_disk_baseline() -> None:
    doc = new_document("bass")
    edited = replace_token(doc, 0, 0, 0, "12")
    history = History(doc).commit(edited).saved()
    assert not history.current.dirty
    assert history.undo().current.dirty
    assert not history.undo().redo().current.dirty
    restored = clear_token(history.current, 0, 0, 0, 2)
    assert restored.dirty
    assert not History(doc).commit(edited).undo().current.dirty


def test_external_deletion_and_replace_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "song.tab"
    path.write_text(serialize(new_document("bass")))
    baseline = stamp(path)
    doc = replace_token(new_document("bass"), 0, 0, 0, "7")
    path.unlink()
    with pytest.raises(ExternalModificationError):
        save(doc, path, baseline)
    path.write_text(serialize(new_document("bass")))
    original = path.read_bytes()

    def fail(*args):
        raise OSError("simulated replace failure")

    monkeypatch.setattr("tabnote.storage.os.replace", fail)
    with pytest.raises(OSError):
        save(doc, path, baseline)
    assert doc.dirty
    assert path.read_bytes() == original
    assert sorted(p.name for p in tmp_path.iterdir()) == ["song.tab"]


def test_repeated_metadata_appends_in_order_and_retuning_updates_labels() -> None:
    doc = new_document("bass")
    doc = update_metadata(
        doc, metadata_text(doc.metadata) + "\nNote: one\nSource: first"
    )
    doc = update_metadata(
        doc, metadata_text(doc.metadata) + "\nNote: two\nSource: second"
    )
    assert [e.value for e in doc.metadata if e.key == "Note"] == ["one", "two"]
    assert [e.value for e in doc.metadata if e.key == "Source"] == ["first", "second"]
    changed = update_metadata(
        doc, metadata_text(doc.metadata).replace("G2 D2 A1 E1", "G2 D2 A1 D1")
    )
    assert changed.groups[0].labels == ("G", "D", "A", "D")
    extended = add_group(changed, 0)
    assert extended.groups[1].labels == ("G", "D", "A", "D")
    assert History(doc).commit(changed).undo().current == doc


def test_group_edits_and_metadata_edits_keep_current_positions() -> None:
    doc = replace_token(new_document("bass"), 0, 0, 0, "5h7")
    doc = update_metadata(
        doc, metadata_text(doc.metadata) + "\nNote: one\nSource: source"
    )
    doc = add_section(doc, "Next")
    doc = replace_token(doc, 1, 3, 10, "12")
    doc = update_metadata(doc, "Tempo: 90", 1, "Last")
    reopened = parse(serialize(doc))
    assert reopened.groups[0].rows[0].startswith("5h7")
    assert reopened.groups[1].rows[3][10:12] == "12"
    assert reopened.sections[-1].name == "Last"
    assert not reopened.diagnostics


def test_metadata_change_preserves_unedited_final_line_without_newline() -> None:
    doc = parse("# tabnote: 1\nTitle: Old\nInstrument: bass")
    changed = update_metadata(doc, metadata_text(doc.metadata).replace("Old", "New"))
    assert serialize(changed) == "# tabnote: 1\nTitle: New\nInstrument: bass"
    changed = add_section(changed, "Intro")
    assert len(changed.groups) == 1
    assert not changed.diagnostics
