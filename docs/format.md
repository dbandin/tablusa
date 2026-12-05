# Tabnote v1 format

Files are UTF-8 and begin exactly with # tabnote: 1. Top-level metadata precedes
the first [section]. Recognized metadata is Title, Artist, Instrument, Tuning,
Meter, Tempo, Repeat, Note and Source. Note/Source repeat. Unknown metadata,
comments, blanks and raw blocks remain verbatim.

Instrument is guitar (six rows, E4 B3 G3 D3 A2 E2) or bass (four rows,
G2 D2 A1 E1). Each complete group has that many consecutive rows:

    <label>|<160 notation characters>

The first bar is outside the notation area. Padding is hyphen. Groups repeat
after blank lines. Tokens occupy consecutive columns; chords share starts; token
neighbours need a hyphen. Internal bars align across every group row and are
visual only. Recognize frets 0–36, x, and generalized hammer, pull, slide,
vibrato, bend/release and tie tokens. Unknown text is retained/diagnosed.

Wider edits insert aligned room across the active group and fail past column 160.
Untouched files write byte-identically. Only changed recognized groups may
canonicalize. Bad row counts, inconsistent bars and wrong widths are read-only
diagnostics. Unsupported versions and old separator drafts remain raw.


## Metadata and section edits

The parser exposes ordered metadata entries (including source line locations)
and named sections with complete-group membership. Document metadata precedes
the first section/group. Section metadata precedes that section's first group.
Unknown metadata and other source content remain verbatim; unknown metadata
and malformed groups produce line diagnostics. Metadata names are recognized
case-insensitively. New or changed fields use the documented capitalization.

Metadata edits replace only changed recognized lines and insert/remove explicit
fields; repeated Note and Source values retain their order. Creating a section
appends a named header and complete group; adding a group appends it to the
current section. Timing changes should be recorded as a new named section.
Tuning edits keep the instrument's string count and update recognized group
labels in one undo action; malformed groups cannot be retuned.

Original newline endings, including CRLF and a missing final newline, are
preserved for untouched content and edited group rows. New structure uses the
document's newline convention. Native UTF-8 input is loaded without universal
newline conversion. Unsupported versions remain wholly read-only. Files with
malformed groups retain those groups as read-only source.

A token replacement consumes available empty space before shifting subsequent
content at a group-wide boundary. Shifts preserve chord alignment and move
later visual bars across every row. Tokens cannot cross a bar, shifts cannot
split another string's token, and content cannot be pushed beyond column 160.
Deleting empty room cannot remove the required hyphen between tokens.

Dirty state compares serialized content with the last successful save, including
after undo/redo. Failed saves leave history and dirty state intact; external
changes or deletion are conflicts. Unedited files save byte-for-byte identically.
