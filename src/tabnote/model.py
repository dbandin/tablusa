"""Typed, terminal-independent document types and source-preserving rendering."""

from __future__ import annotations

from dataclasses import dataclass, replace

GRID_WIDTH = 160


@dataclass(frozen=True)
class Diagnostic:
    line: int
    message: str


@dataclass(frozen=True)
class MetadataEntry:
    line: int
    key: str
    value: str


@dataclass(frozen=True)
class Section:
    name: str
    line_start: int
    line_end: int
    metadata: tuple[MetadataEntry, ...]
    group_indices: tuple[int, ...]


@dataclass(frozen=True)
class StringGroup:
    line_start: int
    labels: tuple[str, ...]
    rows: tuple[str, ...]
    editable: bool = True


@dataclass(frozen=True)
class Document:
    source: str
    lines: tuple[str, ...]
    groups: tuple[StringGroup, ...]
    diagnostics: tuple[Diagnostic, ...] = ()
    changed_groups: frozenset[int] = frozenset()
    metadata: tuple[MetadataEntry, ...] = ()
    sections: tuple[Section, ...] = ()
    editable: bool = True
    saved_source: str | None = None

    def __post_init__(self) -> None:
        if self.saved_source is None:
            object.__setattr__(self, "saved_source", self.source)

    def render(self) -> str:
        lines = list(self.lines)
        for index in sorted(self.changed_groups, reverse=True):
            group = self.groups[index]
            original = lines[group.line_start : group.line_start + len(group.rows)]
            replacement = []
            for label, row, line in zip(group.labels, group.rows, original):
                ending = (
                    "\r\n"
                    if line.endswith("\r\n")
                    else "\n"
                    if line.endswith("\n")
                    else ""
                )
                replacement.append(f"{label}|{row}{ending}")
            lines[group.line_start : group.line_start + len(group.rows)] = replacement
        return "".join(lines)

    @property
    def dirty(self) -> bool:
        return self.render() != self.saved_source

    def replace_group(self, index: int, group: StringGroup) -> Document:
        if group == self.groups[index]:
            return self
        groups = list(self.groups)
        groups[index] = group
        return replace(
            self, groups=tuple(groups), changed_groups=self.changed_groups | {index}
        )
