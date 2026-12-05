"""Standalone practice sheets, independent of terminal rendering."""

from html import escape

from .model import Document

_CSS = """
body { margin: 2rem; color: #111; background: white; font-family: sans-serif; }
h1, h2 { overflow-wrap: anywhere; }
h2 { break-after: avoid; }
.metadata { white-space: pre-wrap; overflow-wrap: anywhere; }
pre { font-family: monospace; line-height: 1.4; }
.group, .raw { overflow-x: auto; }
.group { break-inside: avoid; page-break-inside: avoid; }
.diagnostics { overflow-wrap: anywhere; }
@page { size: landscape; margin: 12mm; }
@media print {
  body { margin: 0; font-size: 10pt; }
  .group { overflow: visible; font-size: 7pt; white-space: pre; }
  .raw { overflow: visible; white-space: pre-wrap; overflow-wrap: anywhere; }
}
"""


def render_html(document: Document) -> str:
    """Render current model content in source order without changing its state."""
    title = next((e.value for e in document.metadata if e.key == "Title"), "Tabnote")
    metadata = {e.line: e for e in document.metadata}
    for section in document.sections:
        metadata.update((e.line, e) for e in section.metadata)
    sections = {s.line_start: s for s in document.sections}
    groups = {g.line_start: g for g in document.groups}
    output = [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{escape(title)}</title><style>{_CSS}</style></head><body>",
        '<h1>Tabnote practice sheet</h1>',
    ]
    index = 0
    while index < len(document.lines):
        if index in groups:
            group = groups[index]
            text = "\n".join(
                f"{label}|{row}" for label, row in zip(group.labels, group.rows)
            )
            output.append(f'<pre class="group">{escape(text)}</pre>')
            index += len(group.rows)
            continue
        if index in sections:
            output.append(f"<h2>{escape(sections[index].name)}</h2>")
        elif index in metadata:
            entry = metadata[index]
            output.append(
                f'<div class="metadata"><strong>{escape(entry.key)}:</strong> '
                f"{escape(entry.value)}</div>"
            )
        else:
            start = index
            index += 1
            while index < len(document.lines) and not (
                index in groups or index in sections or index in metadata
            ):
                index += 1
            text = "".join(document.lines[start:index])
            output.append(f'<pre class="raw">{escape(text)}</pre>')
            continue
        index += 1
    if document.diagnostics:
        output.append('<aside class="diagnostics"><h2>Diagnostics</h2><ul>')
        for diagnostic in document.diagnostics:
            output.append(
                f"<li>Line {diagnostic.line}: {escape(diagnostic.message)}</li>"
            )
        output.append("</ul></aside>")
    output.append("</body></html>\n")
    return "\n".join(output)
