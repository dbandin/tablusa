# Tabnote — implementation plan

Status: active. Complete one increment before starting the next.

| Increment | Status | Completion record |
| --- | --- | --- |
| 0. Agree format and interactions | Complete | 2026-10-11 — Revised governing docs, added format/keybinding docs, pinned package metadata and original fixtures. Verified 160-column fixture areas and metadata parsing. No parser/TUI yet. |
| 1. Build document core | Complete | 2026-10-11 — Added terminal-independent parser/serializer, immutable edit/history operations, atomic storage and focused tests. Verified byte preservation, diagnostics, techniques, aligned room edits, undo/redo, edited save/reload, permissions and external-change protection. TUI remains unimplemented. |
| 2. Deliver minimum terminal editor | Complete | 2026-10-11 — Added the Textual modal grid, blank/open workflow, token entry, group room edits, save/quit commands, dirty protection, history, reading mode and resize-safe logical cursor. Verified Textual key sequence and resize harness checks plus a live terminal launch. Metadata editing and technique menu remain later work. |
| 2a. Polish music-forward grid navigation | Complete | 2026-10-11 — Added a styled, non-shifting logical-anchor cursor, active row/group hierarchy, 1-based ASCII column ruler with barline markers, compact feedback and resize-safe viewport follow. Verified with expanded Textual harness checks, `pytest` (9 passed), `ruff check .`, and a pseudo-terminal plain-mode launch. No parser, model, storage, format or keybinding changes. Next increment: practical notation and song structure. |
| 3. Add practical notation and song structure | Complete | 2026-12-05 — Delivered literal techniques/picker, atomic aligned token growth, source-preserving metadata/section forms, whole-group creation, reading/navigation and preservation/history fixes. Verified 38 tests, Ruff and diff checks. Pseudo-terminal grid rendered; injected-key interaction could not be verified (also fails in a minimal upstream Textual app). Next: increment 4 HTML export. |
| 4. Export a practice sheet | Complete | 2026-12-05 — Added independent escaped HTML rendering, source-order content/diagnostics, landscape whole-group printing and guarded atomic export with replacement confirmation. Verified 43 tests, Ruff, diff checks and Chromium PDF pagination. Interactive print-preview and physical printing remain unverified. Next: increment 5 packaging. |
| 5. Package usable v0.1 | Not started | — |
| 6. Optional rhythm | Deferred | Begin after actual transcription sessions. |

On each completion record delivered behaviour, checks, limitations and next step.

## 0. Agree format and interactions — complete

Native v1 is fixed 160-column continuous-hyphen groups. Complete groups have
four bass or six guitar labelled rows; internal bars are aligned visuals only.
Tokens align in ASCII columns and wider edits shift later group content.
Patched-font decoration is optional UI chrome.

## 1. Build document core — complete

Parse sections/groups/token anchors, preserve opaque source, serialize changed
recognized groups only, implement set/clear and aligned room edits, history,
atomic save and external-change detection. Test byte/semantic round trips,
alignment, techniques, malformed preservation, undo/redo and failed saves.
Verified by the focused core test suite. The next increment is the minimum
terminal editor; no Textual UI behaviour has been implemented yet.

## 2. Deliver minimum terminal editor — complete

Add tabnote PATH, setup, custom grid/scrolling, modes, token/chord entry, room
operations, save/quit, dirty prompts, history and resize. The interactive
instrument choice is currently the `--instrument` command-line option.

Verified with the Textual test harness and a live 80-column terminal launch.
The next increment adds practical notation and song structure.

## 3. Add practical notation and song structure — complete

1. Repair preservation and read-only guards: retain original UTF-8/newlines,
   reject mutations of unsupported/legacy files and malformed groups, display
   diagnostics and handle files without groups.
2. Share token validation; support literal techniques, Backspace, arrow commits,
   vertical anchor preservation and atomic aligned growth within 160 columns.
3. Model metadata and sections with source locations; preserve unknown content;
   support repeated Note/Source and reversible structure/metadata edits.
4. Add command-opened metadata/section forms, section creation, whole-group
   insertion and a technique picker with fret inputs and literal preview.
5. Add group/section navigation, section/metadata presentation and navigable
   read mode. Keep logical anchors stable through resizing.
6. Correct saved-baseline dirty/history behavior and external deletion detection.
7. Verify core and Textual regression scenarios; update format/keybinding/usage
   docs. Record delivered behavior, verification and limitations before completion.

Defaults: command-opened forms; prerequisite fixes are part of this increment.
No destructive section/group management, instrument conversion or rhythm.

Delivered: shared literal-token validation and a keyboard technique picker;
whole-token replacement with aligned group growth and atomic rejection; typed
source-aware metadata and sections; command-opened reversible forms; complete
group/section creation; group/section navigation and scrollable reading with
metadata/raw content/line diagnostics. Retuning preserves string count and
relabels valid groups in one action. Preserved CRLF and missing final newlines,
read-only guards, saved-baseline history, and external-change/deletion detection.

Verification: `python -m pytest -q` (38 passed), `python -m ruff check .`, and
`git diff --check`. Tests cover original fixtures, all supported techniques,
chord/bar shifts, overflow/read-only rejection, metadata order and preservation,
structure edits/history, simulated save failure, modal cancellation and resizing.
Pseudo-terminal launch rendered the grid, but injected keys were not delivered
to the app; the same limitation reproduced in a minimal upstream Textual app.
Human interactive terminal/font/platform checks remain unavailable and are not
claimed as passed. HTML export remains unimplemented. Next increment: 4.

## 4. Export a practice sheet — complete

1. Add terminal-independent render_html(document) -> str using the structured model.
2. Render metadata, sections, notes/sources, whole labelled groups and raw content
   with diagnostics; escape every user-provided value.
3. Produce standalone HTML with inline CSS, no scripts or external resources;
   horizontal screen scrolling and landscape printing without split string groups.
4. Implement :export html PATH without changing native path, dirty state or history;
   confirm existing-export replacement, reject native-path overwrite, report errors.
5. Verify escaping, content order, whole groups and failures; record actual browser
   print-preview checks and unavailable checks honestly.

Delivered: pure `render_html(document) -> str`, source-order metadata/sections,
repeated notes/sources, current labelled groups, raw content and diagnostics with
all dynamic text escaped. Standalone inline CSS provides screen scrolling and
landscape printing with whole-group page-break avoidance. `:export html PATH`
supports spaces, cancel-first replacement confirmation, native-path/alias guards,
destination rechecks, atomic output and preserved permissions. Success, cancel
and failure leave native state and history unchanged. Usage/help docs updated.

Verification: `python -m pytest -q` (43 passed), `python -m ruff check .` and
`git diff --check`. New tests cover both original fixtures, current edits,
escaping/order, malformed/raw documents, overwrite/cancel, alias protection,
external destination changes, failed replacement/cleanup, missing directories,
modal key isolation and resizing. Chromium 155 headless printing produced a
landscape Letter PDF. A 25-group guitar sheet printed across four pages with
5/8/8/4 complete groups; extracted rows retained all 160 notation columns.
Interactive browser print-preview, physical printing and other browsers remain
unverified. Browser print overrides or oversized malformed groups can exceed
page constraints. Destination checks do not provide filesystem locking against
concurrent changes after the final check. Next increment: 5; no release packaging
or version change in this increment.

## 5. Package usable v0.1 — not started

1. Document installation and complete bass/guitar editing, reading, save and export
   workflows. Expand original examples with sections, repeated groups and metadata.
2. Build wheel/source distributions with pinned tooling; verify installed tabnote
   and python -m tabnote entry points in a clean environment.
3. Run tests/lint and create/edit/save/reopen/export plus narrow-terminal smoke tests.
4. Record platform/terminal coverage and unavailable manual checks; keep optional
   fonts optional and rhythm deferred.
5. Advance to 0.1.0 only after release checks pass; record delivery and limitations.

## 6. Optional rhythm

Design backward-compatible durations only after actual transcription sessions.
