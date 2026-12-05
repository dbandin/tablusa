import asyncio
from pathlib import Path

from textual.widgets import Input, Select, TextArea

from tabnote.format import new_document, serialize
from tabnote.tui.app import TabnoteApp


def test_literal_techniques_vertical_commit_cancel_and_history(tmp_path: Path) -> None:
    async def exercise():
        app = TabnoteApp(tmp_path / "song.tab")
        async with app.run_test(size=(60, 16)) as pilot:
            await pilot.press("i", "5", "h", "7", "down")
            assert app.document.groups[0].rows[0].startswith("5h7")
            assert (app.column, app.string_index) == (0, 1)
            await pilot.press("i", "7", "b", "9", "r", "8", "backspace", "7", "enter")
            assert app.document.groups[0].rows[1].startswith("7b9r7")
            await pilot.press("i", "1", "2", "escape")
            assert app.buffer == ""
            await pilot.press("colon", "w", "enter")
            assert not app.document.dirty
            await pilot.press("u")
            assert app.document.dirty
            await pilot.press("ctrl+r")
            assert not app.document.dirty
            await pilot.press("colon", "escape")
            assert app.mode == "NORMAL"

    asyncio.run(exercise())


def test_forms_sections_groups_read_navigation_and_resize(tmp_path: Path) -> None:
    async def exercise():
        app = TabnoteApp(tmp_path / "song.tab")
        async with app.run_test(size=(80, 24)) as pilot:
            app._run_command(":metadata")
            await pilot.pause()
            fields = app.screen.query_one("#fields", TextArea)
            fields.load_text(
                fields.text.replace("Untitled", "<Song [title]>")
                + "\nNote: first\nNote: second"
            )
            await pilot.press("ctrl+s")
            await pilot.pause()
            assert any(e.value == "<Song [title]>" for e in app.document.metadata)
            assert len([e for e in app.document.metadata if e.key == "Note"]) == 2
            before = serialize(app.document)
            app._run_command(":metadata")
            await pilot.pause()
            app.screen.query_one("#fields", TextArea).load_text("Instrument: guitar")
            await pilot.press("ctrl+s")
            assert len(app.screen_stack) == 2
            await pilot.press("escape")
            assert serialize(app.document) == before
            app._run_command(":section new")
            await pilot.pause()
            app.screen.query_one("#name", Input).value = "Chorus"
            app.screen.query_one("#fields", TextArea).load_text(
                "Tempo: 120\nMeter: 3/4"
            )
            await pilot.resize_terminal(45, 12)
            await pilot.press("ctrl+s")
            await pilot.pause()
            assert app.document.sections[-1].name == "Chorus"
            assert app.group_index == 1
            app._run_command(":group add")
            assert app.group_index == 2
            assert app.document.sections[1].group_indices == (1, 2)
            await pilot.press("pageup")
            assert app.group_index == 1
            await pilot.press("left_square_bracket")
            assert app.group_index == 0
            await pilot.press("right_square_bracket")
            assert app.group_index == 1
            app._run_command(":section")
            await pilot.pause()
            app.screen.query_one("#name", Input).value = "Refrain"
            await pilot.press("ctrl+s")
            await pilot.pause()
            assert app.document.sections[1].name == "Refrain"
            app._run_command(":view")
            before = serialize(app.document)
            await pilot.press("i", "x", "d", "o", "t", "u")
            assert serialize(app.document) == before
            await pilot.press("pagedown")
            assert app.group_index == 2
            old_y = app.query_one("#grid").scroll_y
            await pilot.press("down", "down")
            await pilot.pause()
            assert app.query_one("#grid").scroll_y >= old_y
            await pilot.press("escape")
            app._run_command(":w")
            assert not app.document.dirty

    asyncio.run(exercise())


def test_technique_picker_and_cancel(tmp_path: Path) -> None:
    async def exercise():
        app = TabnoteApp(tmp_path / "song.tab")
        async with app.run_test() as pilot:
            await pilot.press("t")
            await pilot.pause()
            app.screen.query_one("#technique", Select).value = "br"
            app.screen.query_one("#start", Input).value = "7"
            app.screen.query_one("#target", Input).value = "9"
            app.screen.query_one("#release", Input).value = "7"
            await pilot.press("ctrl+s")
            await pilot.pause()
            assert app.document.groups[0].rows[0].startswith("7b9r7")
            assert len(app.history.undo_stack) == 1
            await pilot.press("t", "escape")
            assert len(app.history.undo_stack) == 1
            await pilot.press("u")
            assert not app.document.dirty

    asyncio.run(exercise())


def test_crlf_readonly_raw_and_save_failure(tmp_path: Path) -> None:
    path = tmp_path / "song.tab"
    original = serialize(new_document("bass")).replace("\n", "\r\n").encode()
    path.write_bytes(original)

    async def exercise():
        app = TabnoteApp(path)
        async with app.run_test() as pilot:
            app._run_command(":w")
            assert path.read_bytes() == original
            await pilot.press("i", "1", "2", "enter")
            path.unlink()
            app._run_command(":w")
            assert app.document.dirty
            assert "save failed" in app.feedback
            assert not path.exists()
        path.write_text("opaque unsupported content\n")
        app = TabnoteApp(path)
        async with app.run_test() as pilot:
            await pilot.press("i", "x", "d", "o", "t", "left", "down")
            assert not app.document.dirty
            app._run_command(":metadata")
            assert "read-only" in app.feedback
            assert (
                "opaque unsupported content"
                in app.query_one("#notation").renderable.plain
            )
        path.write_text(
            serialize(new_document("bass")).replace("# tabnote: 1", "# tabnote: 99")
        )
        app = TabnoteApp(path)
        async with app.run_test() as pilot:
            await pilot.press("i", "x", "d", "o", "t")
            assert not app.document.dirty
            assert len(app.screen_stack) == 1

    asyncio.run(exercise())
