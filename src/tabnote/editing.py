"""Pure document edits and reversible history."""

from __future__ import annotations

from dataclasses import dataclass, replace

from .model import Document, GRID_WIDTH, StringGroup
from .tokens import TOKEN_RUN, valid_token


class EditError(ValueError):
    pass


def editable_group(document: Document, index: int) -> StringGroup:
    if not document.editable or not 0 <= index < len(document.groups):
        raise EditError("document is read-only or has no group")
    group = document.groups[index]
    if not group.editable:
        raise EditError("group is read-only due to format diagnostics")
    return group


def _position(group: StringGroup, string: int, column: int) -> None:
    if not 0 <= string < len(group.rows) or not 0 <= column < GRID_WIDTH:
        raise EditError("string or column is outside the group")


def set_token(
    document: Document, group_index: int, string_index: int, column: int, token: str
) -> Document:
    """Place a token in empty space (no implicit replacement)."""
    group = editable_group(document, group_index)
    _position(group, string_index, column)
    if not valid_token(token):
        raise EditError(f"unsupported token: {token!r}")
    if column + len(token) > GRID_WIDTH:
        raise EditError("token would exceed column 160")
    row = group.rows[string_index]
    if any(char != "-" for char in row[column : column + len(token)]):
        raise EditError("target must be empty; clear or make room first")
    if column and row[column - 1] not in "-|":
        raise EditError("a token needs a separating hyphen")
    if column + len(token) < GRID_WIDTH and row[column + len(token)] not in "-|":
        raise EditError("a token needs a separating hyphen")
    rows = list(group.rows)
    rows[string_index] = row[:column] + token + row[column + len(token) :]
    return document.replace_group(group_index, replace(group, rows=tuple(rows)))


def replace_token(
    document: Document, group_index: int, string_index: int, column: int, token: str
) -> Document:
    """Replace at a logical anchor, making aligned room as one immutable edit."""
    group = editable_group(document, group_index)
    _position(group, string_index, column)
    if not valid_token(token):
        raise EditError(f"unsupported token: {token!r}")
    row = group.rows[string_index]
    old = next(
        (m for m in TOKEN_RUN.finditer(row) if m.start() <= column < m.end()), None
    )
    if old:
        column = old.start()
        document = clear_token(
            document, group_index, string_index, column, len(old.group())
        )
    row = document.groups[group_index].rows[string_index]
    end = column + len(token)
    if end > GRID_WIDTH or "|" in row[column:end]:
        raise EditError("token would cross a barline or exceed column 160")
    # Grow at the next group-wide content boundary, preserving chord starts and
    # any overlapping chord tones. Never cut a token in another string.
    later = [
        m.start()
        for r in group.rows
        for m in TOKEN_RUN.finditer(r)
        if m.start() > column
    ]
    later += [i for i, char in enumerate(row) if char == "|" and i >= column]
    boundary = min(later, default=GRID_WIDTH)
    needed = max(
        0, end + (1 if boundary < GRID_WIDTH and row[boundary] != "|" else 0) - boundary
    )
    if needed:
        document = insert_room(document, group_index, boundary, needed)
    return set_token(document, group_index, string_index, column, token)


def clear_token(
    document: Document, group_index: int, string_index: int, column: int, width: int
) -> Document:
    group = editable_group(document, group_index)
    _position(group, string_index, column)
    match = next(
        (
            m
            for m in TOKEN_RUN.finditer(group.rows[string_index])
            if m.start() == column and len(m.group()) == width
        ),
        None,
    )
    if match is None:
        raise EditError("clear must select a whole token")
    rows = list(group.rows)
    row = rows[string_index]
    rows[string_index] = row[:column] + "-" * width + row[column + width :]
    return document.replace_group(group_index, replace(group, rows=tuple(rows)))


def insert_room(
    document: Document, group_index: int, column: int, width: int = 1
) -> Document:
    group = editable_group(document, group_index)
    if width < 1 or width > GRID_WIDTH or not 0 <= column <= GRID_WIDTH - width:
        raise EditError("insert range is outside the group")
    if any(
        m.start() < column < m.end()
        for row in group.rows
        for m in TOKEN_RUN.finditer(row)
    ):
        raise EditError("insertion would split a token")
    if any(any(char != "-" for char in row[-width:]) for row in group.rows):
        raise EditError("not enough trailing room in 160-column group")
    rows = tuple(
        row[:column] + "-" * width + row[column : GRID_WIDTH - width]
        for row in group.rows
    )
    return document.replace_group(group_index, replace(group, rows=rows))


def delete_room(
    document: Document, group_index: int, column: int, width: int = 1
) -> Document:
    group = editable_group(document, group_index)
    if width < 1 or not 0 <= column <= GRID_WIDTH - width:
        raise EditError("delete range is outside the group")
    if any(
        any(char != "-" for char in row[column : column + width]) for row in group.rows
    ):
        raise EditError("can only delete empty aligned room")
    rows = tuple(
        row[:column] + row[column + width :] + "-" * width for row in group.rows
    )
    if (
        column
        and column < GRID_WIDTH - width
        and any(row[column - 1] not in "-|" and row[column] not in "-|" for row in rows)
    ):
        raise EditError("a token needs a separating hyphen")
    return document.replace_group(group_index, replace(group, rows=rows))


@dataclass(frozen=True)
class History:
    current: Document
    undo_stack: tuple[Document, ...] = ()
    redo_stack: tuple[Document, ...] = ()

    def commit(self, document: Document) -> History:
        if document.render() == self.current.render():
            return self
        return History(document, self.undo_stack + (self.current,), ())

    def undo(self) -> History:
        if not self.undo_stack:
            return self
        return History(
            self.undo_stack[-1], self.undo_stack[:-1], self.redo_stack + (self.current,)
        )

    def redo(self) -> History:
        if not self.redo_stack:
            return self
        return History(
            self.redo_stack[-1], self.undo_stack + (self.current,), self.redo_stack[:-1]
        )

    def saved(self) -> History:
        from .format import mark_saved

        clean = mark_saved(self.current)

        def rebase(items: tuple[Document, ...]) -> tuple[Document, ...]:
            return tuple(replace(item, saved_source=clean.source) for item in items)

        return History(clean, rebase(self.undo_stack), rebase(self.redo_stack))
