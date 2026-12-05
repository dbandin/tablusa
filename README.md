# Tabnote

Tabnote is an in-progress terminal editor for durable personal guitar and bass
tabs. It uses Python 3.11+ and Textual, with independent native `.tab` files and
no network features. The format is specified in `SPEC.md` and `docs/format.md`.

The terminal editor, practical notation menus, metadata editing and standalone
HTML practice-sheet export are available. Release packaging remains planned.

## Dev env and usage

Planned development environment:

Install the pinned development dependencies and verify:

```bash
python -m pip install -e '.[dev]'
pytest
ruff check .
```

Open an existing tab or create a blank bass tab:

```bash
tabnote --instrument (guitar|bass) song.tab

tabnote song.tab


# For a new guitar document:
tabnote --instrument guitar guitar.tab
# The module entry point also works:
python -m tabnote song.tab
```

Use `i` to enter a fret or literal technique such as `5h7`, Enter to commit, and
Escape to cancel pending input. `t` opens the technique picker. `:metadata` edits
song details; `:section` edits the current section; `:section new` and `:group add`
create song structure. Forms use Ctrl-S to apply and Escape to cancel.

PageUp/PageDown navigate groups and `[`/`]` navigate sections. `:view` enters
scrollable reading mode; Escape returns to editing. `:w` saves atomically,
`:q` quits if clean, and `:q!` discards unsaved work. `u` and Ctrl-R undo/redo.
See `docs/keybindings.md` for complete keys, metadata fields and error behavior.

Malformed groups and unsupported formats are read-only and show diagnostics.
Unknown source content is preserved. Plain terminal fonts are sufficient.
Original bass/guitar examples live in `tests/fixtures/`.

Export the current document, including unsaved edits, with:

```text
:export html practice sheet.html
```

Paths may contain spaces. Existing exports require confirmation (Cancel is the
default; Escape cancels). The active native file cannot be overwritten by export.
Export leaves the native path, dirty state and undo/redo history unchanged; failures
appear in the status line. Destination directories must already exist.

Open the HTML in a browser to read or print it. It contains inline styling, no
scripts or external resources, escaped metadata/raw content and diagnostics.
Screen notation scrolls horizontally; print styling requests landscape pages and
keeps each complete string group together. Sources remain plain text. Browser
print settings can override the layout; oversized malformed groups may not fit
on a page. Release packaging and platform checks are the next increment.

## Screenshots

Normal, insert and command modes.

<img width="852" height="700" alt="image" src="https://github.com/user-attachments/assets/827763b5-f411-4567-a4dd-71e57da97df4" />

<img width="851" height="699" alt="image" src="https://github.com/user-attachments/assets/849d0ffd-50eb-4b38-8545-cd85e89ef63e" />

