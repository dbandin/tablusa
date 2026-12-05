"""Minimum modal Textual editor backed by the pure document core."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from rich.text import Text
from textual.app import App, ComposeResult
from textual.containers import ScrollableContainer
from textual.events import Key, Resize
from textual.widgets import Input, Static

from ..editing import (
    EditError,
    History,
    clear_token,
    delete_room,
    insert_room,
    replace_token,
    editable_group,
)
from ..format import new_document, parse
from ..export import render_html
from ..model import Document, StringGroup
from ..structure import add_group, add_section, metadata_text, update_metadata
from ..tokens import TOKEN_RUN
from .forms import ExportConfirmation, MetadataForm, TechniqueForm
from ..storage import inspect_export, write_export
from ..storage import ExternalModificationError, FileStamp, save, stamp

_TOKEN_RUN = TOKEN_RUN


class TabnoteApp(App[None]):
    """A deliberately small modal editor for one recognized document group."""

    CSS = """
    Screen { layout: vertical; }
    #grid { height: 1fr; border: round $accent; background: $surface; }
    #notation { width: auto; min-width: 164; padding: 0 1; }
    #status { height: 1; background: $panel; color: $text; padding: 0 1; }
    #command { display: none; }
    """

    def __init__(self, path: Path, instrument: str = "bass") -> None:
        super().__init__()
        self.path = path
        self.mode = "NORMAL"
        self.buffer = ""
        self.group_index = 0
        self.string_index = 0
        self.column = 0
        self.feedback = ""
        if path.exists():
            self.history = History(parse(path.read_bytes().decode("utf-8")))
            self.file_stamp: FileStamp | None = stamp(path)
        else:
            self.history = History(new_document(instrument))
            self.file_stamp = None

    def compose(self) -> ComposeResult:
        yield ScrollableContainer(Static(id="notation"), id="grid")
        yield Input(placeholder="Command", id="command")
        yield Static(id="status", markup=False)

    def on_mount(self) -> None:
        self.refresh_view()

    @property
    def document(self) -> Document:
        return self.history.current

    def refresh_view(self, message: str | None = None) -> None:
        """Render the grid without deriving positions from rendered text."""
        if message is not None:
            self.feedback = message
        if len(self.screen_stack) > 1:
            return
        self.group_index = max(0, min(self.group_index, len(self.document.groups) - 1))
        if self.document.groups:
            self.string_index = min(self.string_index, len(self._group().rows) - 1)
        notation = Text()
        self._row_positions: dict[tuple[int, int], int] = {}
        label_width = max(
            (len(label) for group in self.document.groups for label in group.labels),
            default=1,
        )
        for group_number, group in enumerate(self.document.groups):
            active_group = group_number == self.group_index
            group_style = "bold cyan" if active_group else "dim"
            notation.append(
                f"[ {self._section_name(group_number)} / group {group_number + 1}{'' if group.editable else ' · read-only'} ]\n",
                style=group_style,
            )
            notation.append(
                " " * (label_width + 2) + self._ruler_labels() + "\n", style="dim"
            )
            notation.append(
                " " * (label_width + 2) + self._ruler_ticks(group) + "\n", style="dim"
            )
            for string_number, (label, row) in enumerate(zip(group.labels, group.rows)):
                marker = (
                    ">"
                    if (group_number, string_number)
                    == (self.group_index, self.string_index)
                    else " "
                )
                self._row_positions[(group_number, string_number)] = (
                    notation.plain.count("\n")
                )
                row_start = len(notation)
                notation.append(f"{marker}{label:>{label_width}}|{row}")
                if active_group and string_number == self.string_index:
                    notation.stylize("on $boost", row_start, len(notation))
                    cursor_start = row_start + label_width + 2 + self.column
                    if cursor_start < len(notation):
                        notation.stylize("bold reverse", cursor_start, cursor_start + 1)
                notation.append("\n")
            if group_number != len(self.document.groups) - 1:
                notation.append("\n")
        notation.append("\nSong metadata\n", style="bold")
        notation.append(metadata_text(self.document.metadata) + "\n")
        for section in self.document.sections:
            notation.append(f"[{section.name}]\n", style="bold")
            notation.append(metadata_text(section.metadata) + "\n")
        if not self.document.groups:
            notation.append(self.document.source)
        else:
            recognized_lines = {0}
            recognized_lines.update(entry.line for entry in self.document.metadata)
            for section in self.document.sections:
                recognized_lines.add(section.line_start)
                recognized_lines.update(entry.line for entry in section.metadata)
            for group in self.document.groups:
                recognized_lines.update(
                    range(group.line_start, group.line_start + len(group.rows))
                )
            raw = "".join(
                line
                for i, line in enumerate(self.document.lines)
                if i not in recognized_lines and line.strip()
            )
            if raw:
                notation.append("\nOther source content\n", style="bold")
                notation.append(raw)
        for diagnostic in self.document.diagnostics:
            notation.append(
                f"\nLine {diagnostic.line}: {diagnostic.message}", style="yellow"
            )
        self.query_one("#notation", Static).update(notation)
        dirty = "*" if self.document.dirty else ""
        buffer = f" buffer={self.buffer!r}" if self.mode == "EDIT" else ""
        self.query_one("#status", Static).update(
            f"{self.mode}{dirty}  section={self._section_name(self.group_index)} group={self.group_index + 1} string={self.string_index + 1} "
            f"column={self.column + 1}{buffer}  {self.feedback or 'i edit · : commands · ? help'}"
        )
        if self.mode != "READ":
            self.call_after_refresh(self._follow_cursor)

    def _ruler_labels(self) -> str:
        labels = [" "] * 160
        for column in range(0, 160, 10):
            number = str(column + 1)
            labels[column : column + len(number)] = number
        return "".join(labels)

    def _ruler_ticks(self, group: StringGroup) -> str:
        bars = {
            column
            for column in range(160)
            if group.rows
            and all(len(row) > column and row[column] == "|" for row in group.rows)
        }
        return "".join(
            "|"
            if column in bars
            else "+"
            if column % 10 == 0
            else "."
            if column % 5 == 0
            else "-"
            for column in range(160)
        )

    def _follow_cursor(self) -> None:
        """Keep the logical anchor in view after movement and terminal resizes."""
        if len(self.screen_stack) > 1:
            return
        grid = self.query_one("#grid", ScrollableContainer)
        label_width = max(
            (len(label) for group in self.document.groups for label in group.labels),
            default=1,
        )
        cursor_x = label_width + 2 + self.column
        cursor_y = self._row_positions.get((self.group_index, self.string_index), 0)
        grid.scroll_to(
            x=max(0, cursor_x - max(1, grid.size.width // 2)),
            y=max(0, cursor_y - max(1, grid.size.height // 2)),
            animate=False,
            immediate=True,
        )

    def on_resize(self, _: Resize) -> None:
        self.call_after_refresh(self._follow_cursor)

    def on_key(self, event: Key) -> None:
        if len(self.screen_stack) > 1:
            return
        if self.mode == "COMMAND":
            if event.key == "escape":
                self.query_one("#command", Input).styles.display = "none"
                self.mode = "NORMAL"
                self.set_focus(None)
                self.refresh_view()
                event.stop()
            return
        if self.mode == "EDIT":
            self._handle_edit_key(event)
            event.stop()
            event.prevent_default()
            return
        if self.mode == "READ":
            if event.key == "escape":
                self.mode = "NORMAL"
                self.refresh_view()
            elif event.key in {"h", "left", "l", "right", "j", "down", "k", "up"}:
                grid = self.query_one("#grid", ScrollableContainer)
                dx = (
                    -8
                    if event.key in {"h", "left"}
                    else 8
                    if event.key in {"l", "right"}
                    else 0
                )
                dy = (
                    -1
                    if event.key in {"k", "up"}
                    else 1
                    if event.key in {"j", "down"}
                    else 0
                )
                grid.scroll_relative(x=dx, y=dy, animate=False)
            elif event.key in {
                "pageup",
                "pagedown",
                "[",
                "]",
                "left_square_bracket",
                "right_square_bracket",
            }:
                self._navigate_group(event.key)
                self.refresh_view()
                self.call_after_refresh(self._follow_cursor)
            event.stop()
            event.prevent_default()
            return
        self._handle_normal_key(event)
        event.stop()
        event.prevent_default()

    def _handle_normal_key(self, event: Key) -> None:
        self.feedback = ""
        key = event.key
        if key in {
            "pageup",
            "pagedown",
            "[",
            "]",
            "left_square_bracket",
            "right_square_bracket",
        }:
            self._navigate_group(key)
            self.refresh_view()
            return
        if not self.document.groups and key in {
            "h",
            "l",
            "j",
            "k",
            "left",
            "right",
            "up",
            "down",
            "i",
            "enter",
            "x",
            "o",
            "d",
            "t",
        }:
            self.refresh_view(
                "No recognized groups; use :section new for a supported document"
            )
            return
        if key in {"h", "left"}:
            self._move_horizontal(-1)
        elif key in {"l", "right"}:
            self._move_horizontal(1)
        elif key in {"j", "down"}:
            self.string_index = min(self.string_index + 1, len(self._group().rows) - 1)
        elif key in {"k", "up"}:
            self.string_index = max(self.string_index - 1, 0)
        elif key in {"i", "enter"}:
            try:
                editable_group(self.document, self.group_index)
                self.mode, self.buffer = "EDIT", ""
            except EditError as error:
                self.feedback = str(error)
        elif key == "t":
            try:
                editable_group(self.document, self.group_index)
                self.push_screen(TechniqueForm(), self._technique_result)
            except EditError as error:
                self.feedback = str(error)
        elif key == "x":
            token = self._token_at_cursor()
            if token:
                self._try(
                    lambda: clear_token(
                        self.document,
                        self.group_index,
                        self.string_index,
                        self.column,
                        len(token),
                    )
                )
        elif key == "o":
            token = self._token_at_cursor()
            self._try(
                lambda: insert_room(
                    self.document,
                    self.group_index,
                    min(self.column + len(token or "-"), 160),
                )
            )
        elif key == "d":
            self._try(lambda: delete_room(self.document, self.group_index, self.column))
        elif key == "u":
            self.history = self.history.undo()
        elif key == "ctrl+r":
            self.history = self.history.redo()
        elif key in {":", "colon"}:
            self.mode = "COMMAND"
            command = self.query_one("#command", Input)
            command.styles.display = "block"
            command.value = ":"
            command.focus()
        elif key in {"?", "question_mark"}:
            self.refresh_view("i edit · Enter/move commits · :w save · :q quit")
            return
        self.refresh_view()

    def _handle_edit_key(self, event: Key) -> None:
        self.feedback = ""
        if event.key == "escape":
            self.mode, self.buffer = "NORMAL", ""
        elif event.key == "enter":
            self._finish_edit(1)
        elif event.key == "backspace":
            self.buffer = self.buffer[:-1]
        elif event.key in {"left", "right", "up", "down"}:
            direction = -1 if event.key == "left" else 1 if event.key == "right" else 0
            if self._finish_edit(direction):
                if event.key in {"j", "down"}:
                    self.string_index = min(
                        self.string_index + 1, len(self._group().rows) - 1
                    )
                elif event.key in {"k", "up"}:
                    self.string_index = max(self.string_index - 1, 0)
        elif (
            event.character
            and event.character.isascii()
            and event.character.isprintable()
        ):
            self.buffer += event.character
        self.refresh_view()

    def _finish_edit(self, direction: int) -> bool:
        if not self.buffer:
            self.mode = "NORMAL"
            return True
        try:
            self._token_at_cursor()
            document = replace_token(
                self.document,
                self.group_index,
                self.string_index,
                self.column,
                self.buffer,
            )
        except EditError as error:
            self.feedback = str(error)
            return False
        self.history = self.history.commit(document)
        self.mode, self.buffer = "NORMAL", ""
        if direction:
            self._move_horizontal(direction)
        return True

    def _group(self) -> StringGroup:
        return self.document.groups[self.group_index]

    def _anchors(self) -> list[int]:
        anchors = {0}
        for row in self._group().rows:
            anchors.update(match.start() for match in _TOKEN_RUN.finditer(row))
        return sorted(anchors)

    def _move_horizontal(self, direction: int) -> None:
        anchors = self._anchors()
        if direction < 0:
            choices = [anchor for anchor in anchors if anchor < self.column]
            self.column = choices[-1] if choices else 0
        else:
            choices = [anchor for anchor in anchors if anchor > self.column]
            token_end = max(
                (
                    match.end()
                    for row in self._group().rows
                    for match in _TOKEN_RUN.finditer(row)
                    if match.start() <= self.column < match.end()
                ),
                default=self.column,
            )
            self.column = choices[0] if choices else min(token_end + 1, 159)

    def _token_at_cursor(self) -> str | None:
        row = self._group().rows[self.string_index]
        for match in _TOKEN_RUN.finditer(row):
            if match.start() <= self.column < match.end():
                self.column = match.start()
                return match.group(0)
        return None

    def _commit(self, document: Document) -> None:
        self.history = self.history.commit(document)

    def _try(self, operation: Callable[[], Document]) -> None:
        try:
            self._commit(operation())
        except EditError as error:
            self.feedback = str(error)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if len(self.screen_stack) > 1 or event.input.id != "command":
            return
        command = event.value.strip()
        field = self.query_one("#command", Input)
        field.styles.display = "none"
        self.mode = "NORMAL"
        self.set_focus(None)
        self._run_command(command)

    def _run_command(self, command: str) -> None:
        parts = command.lstrip(":").split(maxsplit=1)
        name = parts[0] if parts else ""
        argument = parts[1] if len(parts) == 2 else None
        if name in {"w", "wq"}:
            target = Path(argument) if argument else self.path
            try:
                if target == self.path and self.file_stamp is None and target.exists():
                    raise ExternalModificationError("file appeared outside Tabnote")
                self.file_stamp = save(
                    self.document,
                    target,
                    self.file_stamp if target == self.path else None,
                )
                self.path = target
                self.history = self.history.saved()
                if name == "wq":
                    self.exit()
                self.refresh_view("saved")
            except (OSError, ExternalModificationError) as error:
                self.refresh_view(f"save failed: {error}")
        elif name == "export":
            self._export_command(argument)
        elif name == "metadata":
            if not self.document.editable:
                self.refresh_view("document is read-only")
                return
            self.push_screen(
                MetadataForm(
                    "Document metadata (Instrument cannot change)",
                    metadata_text(self.document.metadata),
                    None,
                    lambda text, _: update_metadata(self.document, text),
                ),
                self._form_result,
            )
        elif name == "section":
            if not self.document.editable:
                self.refresh_view("document is read-only")
                return
            index = self._section_index(self.group_index)
            if argument == "new":
                self.push_screen(
                    MetadataForm(
                        "New section",
                        "",
                        "Untitled",
                        lambda text, title: update_metadata(
                            add_section(self.document, title or ""),
                            text,
                            len(self.document.sections),
                        ),
                    ),
                    self._new_section_result,
                )
            elif index is not None:
                section = self.document.sections[index]
                self.push_screen(
                    MetadataForm(
                        "Section metadata: Meter, Tempo, Repeat, Note, Source",
                        metadata_text(section.metadata),
                        section.name,
                        lambda text, title: update_metadata(
                            self.document, text, index, title
                        ),
                    ),
                    self._form_result,
                )
            else:
                self.refresh_view("No active section; use :section new")
        elif name == "group" and argument == "add":
            index = self._section_index(self.group_index)
            self._try(
                lambda: add_group(self.document, index if index is not None else -1)
            )
            if index is not None:
                self.group_index = self.document.sections[index].group_indices[-1]
            self.refresh_view()
        elif name == "q":
            self.refresh_view(
                "unsaved changes: use :q!" if self.document.dirty else "quitting"
            )
            if not self.document.dirty:
                self.exit()
        elif name == "q!":
            self.exit()
        elif name == "view":
            self.mode = "READ"
            self.refresh_view("Escape returns to Normal")
        elif name == "help":
            self.refresh_view(
                "i edit; t technique; PgUp/PgDn groups; [/] sections; :metadata :section :section new :group add :view :export html PATH :w :q; Escape cancels"
            )
        else:
            self.refresh_view(f"unknown command: {command}")

    def _export_command(self, argument: str | None) -> None:
        parts = (argument or "").split(maxsplit=1)
        if len(parts) != 2 or parts[0] != "html":
            self.refresh_view("usage: :export html PATH")
            return
        target = Path(parts[1])
        try:
            expected = inspect_export(target, self.path)
            html = render_html(self.document)
        except (OSError, ValueError, RuntimeError) as error:
            self.refresh_view(f"export failed: {error}")
            return

        def finish(confirmed: bool) -> None:
            if not confirmed:
                self.refresh_view("export cancelled")
                return
            try:
                write_export(html, target, self.path, expected)
            except (OSError, ValueError, RuntimeError) as error:
                self.refresh_view(f"export failed: {error}")
            else:
                self.refresh_view(f"exported {target}")

        if expected.identity is not None:
            self.push_screen(ExportConfirmation(str(target)), finish)
        else:
            finish(True)

    def _section_index(self, group_index: int) -> int | None:
        return next(
            (
                i
                for i, section in enumerate(self.document.sections)
                if group_index in section.group_indices
            ),
            None,
        )

    def _section_name(self, group_index: int) -> str:
        index = self._section_index(group_index)
        return (
            self.document.sections[index].name if index is not None else "Unsectioned"
        )

    def _navigate_group(self, key: str) -> None:
        if not self.document.groups:
            return
        forward = key in {"pagedown", "]", "right_square_bracket"}
        if key in {"pageup", "pagedown"}:
            self.group_index = max(
                0,
                min(
                    len(self.document.groups) - 1,
                    self.group_index + (1 if forward else -1),
                ),
            )
        else:
            starts = [
                section.group_indices[0]
                for section in self.document.sections
                if section.group_indices
            ]
            candidates = (
                [i for i in starts if i > self.group_index]
                if forward
                else [i for i in starts if i < self.group_index]
            )
            if candidates:
                self.group_index = candidates[0] if forward else candidates[-1]

    def _form_result(self, document: Document | None) -> None:
        if document is not None:
            self._commit(document)
        self.refresh_view()

    def _new_section_result(self, document: Document | None) -> None:
        if document is not None:
            self._commit(document)
            self.group_index = len(document.groups) - 1
        self.refresh_view()

    def _technique_result(self, token: str | None) -> None:
        if token is not None:
            self.mode, self.buffer = "EDIT", token
            self._finish_edit(0)
        self.refresh_view()
