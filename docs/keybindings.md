# Tabnote v0.1 keybindings

Normal mode navigates logical token anchors. The ASCII ruler is 1-based;
ten-column numbers, five-column ticks and aligned barlines are visual aids only.
The status shows mode, section, group, string, column and `*` for unsaved changes.

| Key | Action |
| --- | --- |
| h/l or Left/Right | Previous/next token anchor; advance into empty space after the last token |
| j/k or Down/Up | Same column on adjacent string |
| PageUp/PageDown | Previous/next complete string group |
| [ / ] | Previous/next section start |
| i, Enter | Edit selected anchor |
| x | Clear a complete token |
| o | Insert one aligned empty position after the selected token/position |
| d | Delete one aligned empty position without joining tokens |
| t | Technique picker with fret inputs and literal preview |
| u, Ctrl-R | Undo/redo one complete change |
| : / ? | Commands/help |

Edit mode takes a complete literal token, including `h`, `p`, `/`, `\`, `~`,
`b`, `r` and `=`. Digits never timeout. Backspace removes a pending character.
Enter commits and advances; Left/Right commit and move; Up/Down commit and keep
the column on the adjacent string. Escape drops only pending input. Invalid
input stays pending with an error. Replacing a wider token makes aligned room
when needed; an overflow, split token or bar crossing rejects the whole edit.

| Command | Action |
| --- | --- |
| :w / :w PATH | Atomic save / save to a path (spaces permitted) |
| :q / :q! / :wq | Quit if clean / discard and quit / save and quit |
| :metadata | Document metadata form |
| :section | Active section name and metadata form |
| :section new | Append a named section and one complete blank group |
| :group add | Append a blank group to the active section |
| :view | Read mode |
| :export html PATH | Export current content as a standalone HTML practice sheet |
| :help | Key/command reminder |

Forms use Tab/Shift-Tab to move focus, Ctrl-S or Apply to accept, and Escape or
Cancel to discard. Metadata uses one `Field: value` per line. Note and Source
may repeat; removing a field removes its recognized metadata line. Unknown
source lines remain untouched. Document fields are Title, Artist, Instrument,
Tuning, Meter, Tempo, Repeat, Note and Source. Section fields are Meter, Tempo,
Repeat, Note and Source. Instrument conversion is not supported. Tuning must
contain four bass or six guitar pitches; changing it relabels recognized groups
as part of the same undo action and is refused for malformed groups.

Read mode uses h/j/k/l or arrows to scroll through notation, metadata, other
source content and diagnostics. PageUp/PageDown and brackets select groups and
sections. Escape returns to Normal. Editing keys have no effect in Read mode.
Escape also closes the command input. Commands never invoke a shell.

HTML export includes unsaved edits, read-only content and line diagnostics.
Paths may contain spaces; no shell quoting is required. Existing exports open a
Cancel/Replace dialog with Cancel focused; Tab selects Replace, Enter activates
the focused button, and Escape cancels. Export cannot overwrite the active native
path, including symlink/hard-link aliases. A changed destination requires retrying
the command. Errors leave the document and existing export unchanged.
Export never changes the native path, dirty state or history. Missing destination
directories are not created. Open the resulting file manually in a browser;
landscape print styling keeps complete groups together on ordinary pages.
Destructive section/group management and rhythm are deferred.
