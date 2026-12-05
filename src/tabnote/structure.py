"""Source-preserving, undoable metadata and section operations."""

from dataclasses import replace
import re

from .editing import EditError
from .format import METADATA_KEYS, new_document, parse, serialize
from .model import Document, MetadataEntry

SECTION_KEYS = ("Meter", "Tempo", "Repeat", "Note", "Source")


def _check(document: Document) -> None:
    if not document.editable:
        raise EditError("document is read-only")


def _reparse(document: Document, lines: list[str]) -> Document:
    return replace(parse("".join(lines)), saved_source=document.saved_source)


def _newline(document: Document) -> str:
    return "\r\n" if "\r\n" in document.source else "\n"


def _single_line(value: str) -> None:
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise EditError("values must be single lines without control characters")


def metadata_text(entries: tuple[MetadataEntry, ...]) -> str:
    return "\n".join(f"{entry.key}: {entry.value}" for entry in entries)


def update_metadata(
    document: Document,
    text: str,
    section_index: int | None = None,
    name: str | None = None,
) -> Document:
    _check(document)
    # Reparse pending group edits to obtain current source positions.
    current = parse(serialize(document))
    if section_index is not None and not 0 <= section_index < len(current.sections):
        raise EditError("no active section")
    section = current.sections[section_index] if section_index is not None else None
    entries = section.metadata if section else current.metadata
    if text == metadata_text(entries) and (
        name is None or section and name == section.name
    ):
        return document
    allowed = SECTION_KEYS if section else METADATA_KEYS
    values: dict[str, list[str]] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        key, separator, value = line.partition(":")
        if not separator or key not in allowed:
            raise EditError(f"expected metadata field: {', '.join(allowed)}")
        value = value.strip()
        _single_line(value)
        values.setdefault(key, []).append(value)
        if key not in {"Note", "Source"} and len(values[key]) > 1:
            raise EditError(f"{key} cannot repeat")
    new_labels: tuple[str, ...] | None = None
    if section is None:
        original_instrument = next(
            (e.value.strip() for e in entries if e.key == "Instrument"), ""
        )
        if values.get("Instrument") != [original_instrument]:
            raise EditError("instrument conversion is not supported")
        if "Tuning" in values:
            pitches = values["Tuning"][0].split()
            count = 4 if original_instrument.lower() == "bass" else 6
            if len(pitches) != count or any(
                not re.fullmatch(r"[A-G](?:#|b)?[0-9]", p) for p in pitches
            ):
                raise EditError(f"tuning requires {count} pitches such as E2")
            original_tuning = next((e.value for e in entries if e.key == "Tuning"), "")
            if values["Tuning"][0] != original_tuning:
                if any(not group.editable for group in current.groups):
                    raise EditError("cannot retune malformed groups")
                new_labels = tuple(pitch[:-1] for pitch in pitches)
    if name is not None:
        _single_line(name)
        if not name.strip() or "[" in name or "]" in name:
            raise EditError("section name must be nonempty and contain no brackets")
    lines = list(current.lines)
    newline = _newline(document)
    replacements: dict[int, str] = {}
    for entry in entries:
        candidates = values.get(entry.key, [])
        if candidates:
            value = candidates.pop(0)
            if value != entry.value:
                ending = (
                    "\r\n"
                    if lines[entry.line].endswith("\r\n")
                    else "\n"
                    if lines[entry.line].endswith("\n")
                    else ""
                )
                replacements[entry.line] = f"{entry.key}: {value}{ending}"
        else:
            replacements[entry.line] = ""
    insert_at = max(
        (entry.line + 1 for entry in entries),
        default=section.line_start + 1 if section else 1,
    )
    extra = [
        f"{key}: {value}{newline}" for key, items in values.items() for value in items
    ]
    if section and name is not None and name.strip() != section.name:
        original = lines[section.line_start]
        ending = (
            "\r\n"
            if original.endswith("\r\n")
            else "\n"
            if original.endswith("\n")
            else ""
        )
        replacements[section.line_start] = f"[{name.strip()}]{ending}"
    result = []
    for i, line in enumerate(lines):
        if i == insert_at:
            if extra and result and not result[-1].endswith("\n"):
                result[-1] += newline
            result.extend(extra)
        result.append(replacements.get(i, line))
    if insert_at == len(lines):
        if extra and result and not result[-1].endswith("\n"):
            result[-1] += newline
        result.extend(extra)
    updated = _reparse(document, result)
    if new_labels is not None:
        for index, group in enumerate(updated.groups):
            updated = updated.replace_group(index, replace(group, labels=new_labels))
    return updated


def _blank_group(document: Document) -> str:
    instrument = next(
        e.value.strip().lower() for e in document.metadata if e.key == "Instrument"
    )
    tuning = next((e.value.split() for e in document.metadata if e.key == "Tuning"), [])
    group = new_document(instrument).groups[0]
    if tuning and (
        len(tuning) != len(group.labels)
        or any(not re.fullmatch(r"[A-G](?:#|b)?[0-9]", pitch) for pitch in tuning)
    ):
        raise EditError("repair Tuning metadata before adding a group")
    labels = (
        tuple(pitch[:-1] for pitch in tuning)
        if len(tuning) == len(group.labels)
        else group.labels
    )
    newline = _newline(document)
    return "".join(f"{label}|{'-' * 160}{newline}" for label in labels)


def add_section(document: Document, name: str) -> Document:
    _check(document)
    _single_line(name)
    if not name.strip() or "[" in name or "]" in name:
        raise EditError("section name must be nonempty and contain no brackets")
    newline = _newline(document)
    source = serialize(document)
    separator = newline if source.endswith("\n") else newline * 2
    return _reparse(
        document,
        [source, separator, f"[{name.strip()}]{newline}", _blank_group(document)],
    )


def add_group(document: Document, section_index: int) -> Document:
    _check(document)
    current = parse(serialize(document))
    if not 0 <= section_index < len(current.sections):
        raise EditError("no active section; create one with :section new")
    section = current.sections[section_index]
    lines = list(current.lines)
    newline = _newline(document)
    prefix = "".join(lines[: section.line_end])
    suffix = "".join(lines[section.line_end :])
    separator = newline if prefix.endswith("\n") else newline * 2
    return _reparse(
        document,
        [prefix, separator, _blank_group(document), newline if suffix else "", suffix],
    )
