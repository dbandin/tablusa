"""Keyboard-friendly modal forms; document changes remain in the pure core."""

from collections.abc import Callable

from textual.app import ComposeResult
from textual.containers import VerticalScroll, Horizontal
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Select, Static, TextArea

from ..editing import EditError
from ..model import Document
from ..tokens import valid_token


class MetadataForm(ModalScreen[Document | None]):
    BINDINGS = [("escape", "cancel", "Cancel"), ("ctrl+s", "accept", "Apply")]
    DEFAULT_CSS = """
    MetadataForm { align: center middle; }
    MetadataForm > VerticalScroll { width: 90%; height: 90%; border: round $accent; background: $surface; padding: 1; }
    MetadataForm TextArea { height: 1fr; min-height: 4; }
    MetadataForm Horizontal { height: 3; }
    """

    def __init__(
        self,
        title: str,
        text: str,
        name: str | None,
        apply: Callable[[str, str | None], Document],
    ) -> None:
        super().__init__()
        self.title_text, self.initial_text, self.initial_name = title, text, name
        self.apply_change = apply

    def compose(self) -> ComposeResult:
        with VerticalScroll():
            yield Static(self.title_text, markup=False)
            if self.initial_name is not None:
                yield Input(self.initial_name, placeholder="Section name", id="name")
            yield Static(
                "One Field: value per line. Note/Source may repeat. Ctrl-S applies; Escape cancels."
            )
            yield TextArea(self.initial_text, id="fields")
            yield Static("", id="error", markup=False)
            with Horizontal():
                yield Button("Apply", id="apply", variant="primary")
                yield Button("Cancel", id="cancel")

    def action_cancel(self) -> None:
        self.dismiss(None)

    def action_accept(self) -> None:
        name = (
            self.query_one("#name", Input).value
            if self.initial_name is not None
            else None
        )
        try:
            document = self.apply_change(self.query_one("#fields", TextArea).text, name)
        except EditError as error:
            self.query_one("#error", Static).update(str(error))
        else:
            self.dismiss(document)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "apply":
            self.action_accept()
        else:
            self.action_cancel()


class TechniqueForm(ModalScreen[str | None]):
    BINDINGS = [("escape", "cancel", "Cancel"), ("ctrl+s", "accept", "Apply")]
    DEFAULT_CSS = """
    TechniqueForm { align: center middle; }
    TechniqueForm > VerticalScroll { width: 90%; max-width: 65; height: 90%; border: round $accent; background: $surface; padding: 1; }
    TechniqueForm Horizontal { height: 3; }
    """

    def compose(self) -> ComposeResult:
        with VerticalScroll():
            yield Static("Technique - Ctrl-S applies; Escape cancels")
            yield Select(
                [
                    (label, value)
                    for label, value in (
                        ("Hammer-on", "h"),
                        ("Pull-off", "p"),
                        ("Slide up", "/"),
                        ("Slide down", "\\"),
                        ("Vibrato", "~"),
                        ("Bend", "b"),
                        ("Bend and release", "br"),
                        ("Tie", "="),
                        ("Muted", "x"),
                    )
                ],
                value="h",
                allow_blank=False,
                id="technique",
            )
            yield Input("5", placeholder="Starting fret (0-36)", id="start")
            yield Input("7", placeholder="Target fret (0-36)", id="target")
            yield Input("5", placeholder="Release fret (0-36)", id="release")
            yield Static("", id="preview", markup=False)
            with Horizontal():
                yield Button("Apply", id="apply", variant="primary")
                yield Button("Cancel", id="cancel")

    def token(self) -> str:
        technique = self.query_one("#technique", Select).value
        start = self.query_one("#start", Input).value
        target = self.query_one("#target", Input).value
        release = self.query_one("#release", Input).value
        if technique == "x":
            return "x"
        if technique == "br":
            return f"{start}b{target}r{release}"
        return f"{start}{technique}" + (
            target if technique in {"h", "p", "/", "\\", "b"} else ""
        )

    def on_mount(self) -> None:
        self.update_preview()

    def update_preview(self) -> None:
        token = self.token()
        self.query_one("#preview", Static).update(
            f"Token: {token}" + ("" if valid_token(token) else " (invalid fret/token)")
        )

    def on_input_changed(self, _: Input.Changed) -> None:
        self.update_preview()

    def on_select_changed(self, _: Select.Changed) -> None:
        self.update_preview()

    def action_accept(self) -> None:
        token = self.token()
        if valid_token(token):
            self.dismiss(token)
        else:
            self.update_preview()

    def action_cancel(self) -> None:
        self.dismiss(None)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "apply":
            self.action_accept()
        else:
            self.action_cancel()


class ExportConfirmation(ModalScreen[bool]):
    """Explicit, cancel-first replacement of an existing practice sheet."""

    BINDINGS = [("escape", "cancel", "Cancel")]
    DEFAULT_CSS = """
    ExportConfirmation { align: center middle; }
    ExportConfirmation > VerticalScroll { width: 90%; height: auto; max-height: 90%; border: round $accent; background: $surface; padding: 1; }
    ExportConfirmation Horizontal { height: 3; }
    """

    def __init__(self, path: str) -> None:
        super().__init__()
        self.destination = path

    def compose(self) -> ComposeResult:
        with VerticalScroll():
            yield Static(f"Replace existing HTML export?\n{self.destination}", markup=False)
            with Horizontal():
                yield Button("Cancel", id="cancel")
                yield Button("Replace", id="replace", variant="warning")

    def on_mount(self) -> None:
        self.query_one("#cancel", Button).focus()

    def action_cancel(self) -> None:
        self.dismiss(False)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "replace")
