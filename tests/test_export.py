import asyncio
import os
from html.parser import HTMLParser
from pathlib import Path

import pytest
from textual.widgets import Button

from tabnote.editing import replace_token
from tabnote.export import render_html
from tabnote.format import new_document, parse
from tabnote.storage import ExternalModificationError, inspect_export, write_export
from tabnote.tui.app import TabnoteApp


class Sheet(HTMLParser):
    def __init__(self, html: str):
        super().__init__()
        self.tags = []
        self.groups = []
        self.text = []
        self.in_group = False
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        if tag == 'pre' and dict(attrs).get('class') == 'group':
            self.in_group = True
            self.groups.append('')

    def handle_endtag(self, tag):
        if tag == 'pre':
            self.in_group = False

    def handle_data(self, data):
        self.text.append(data)
        if self.in_group:
            self.groups[-1] += data


@pytest.mark.parametrize('instrument', ['bass', 'guitar'])
def test_original_groups_and_current_edits(instrument):
    doc = parse(Path(f'tests/fixtures/{instrument}_demo.tab').read_text())
    doc = replace_token(doc, 0, 0, 0, '7b9r7')
    before = doc.render(), doc.dirty
    html = render_html(doc)
    sheet = Sheet(html)
    assert len(sheet.groups) == len(doc.groups)
    for rendered, group in zip(sheet.groups, doc.groups):
        assert rendered.splitlines() == [
            f'{label}|{row}' for label, row in zip(group.labels, group.rows)
        ]
    assert before == (doc.render(), doc.dirty)
    assert 'break-inside: avoid' in html and 'size: landscape' in html
    assert 'overflow-x: auto' in html
    assert not any(tag in {'script', 'link', 'img', 'iframe'} for tag, _ in sheet.tags)


def test_order_escaping_raw_and_diagnostics():
    source = new_document('bass').render().replace(
        'Title: Untitled', 'Title: <script>"&\'</script>\nNote: one\nNote: two'
    ).replace('[Untitled]', 'opaque <img src=x>\n[<Verse & chorus>]')
    source += 'raw <svg onload=bad>\n[Second]\nSource: javascript:bad\n'
    source += 'G|<script>bad</script>\n'
    doc = parse(source)
    html = render_html(doc)
    sheet = Sheet(html)
    assert not any(tag in {'script', 'img', 'svg', 'a'} for tag, _ in sheet.tags)
    text = ''.join(sheet.text)
    assert '<script>"&\'</script>' in text
    assert text.index('one') < text.index('two') < text.index('opaque')
    assert text.index('<Verse & chorus>') < text.index('raw <svg')
    assert text.index('raw <svg') < text.index('Second')
    assert 'Line ' in text and 'expected 4 string rows' in text
    assert sheet.groups[-1] == 'G|<script>bad</script>'
    assert '&quot;' in html and '&#x27;' in html
    raw = '<script>unsupported</script>\n'
    assert raw in ''.join(Sheet(render_html(parse(raw))).text)


def test_export_storage_guards_and_failures(tmp_path, monkeypatch):
    native = tmp_path / 'song.tab'
    native.write_text('native')
    for alias in (native, tmp_path / 'link', tmp_path / 'hard'):
        if alias.name == 'link':
            alias.symlink_to(native)
        if alias.name == 'hard':
            os.link(native, alias)
        with pytest.raises(ValueError, match='native'):
            inspect_export(alias, native)
    target = tmp_path / 'sheet.html'
    expected = inspect_export(target, native)
    target.write_text('appeared')
    with pytest.raises(ExternalModificationError):
        write_export('new', target, native, expected)
    target.chmod(0o640)
    expected = inspect_export(target, native)
    write_export('new', target, native, expected)
    assert target.read_text() == 'new'
    assert target.stat().st_mode & 0o777 == 0o640
    expected = inspect_export(target, native)

    def fail(*args):
        raise OSError('simulated replacement failure')

    monkeypatch.setattr('tabnote.storage.os.replace', fail)
    with pytest.raises(OSError):
        write_export('lost', target, native, expected)
    assert target.read_text() == 'new'
    assert not list(tmp_path.glob('.sheet.html.*'))
    assert native.read_text() == 'native'


def test_export_command_modal_and_state(tmp_path):
    async def exercise():
        app = TabnoteApp(tmp_path / 'song.tab')
        target = tmp_path / 'practice sheet.html'
        async with app.run_test() as pilot:
            await pilot.press('i', '1', '2', 'enter')
            before = (app.history, app.path, app.file_stamp, app.column,
                      app.string_index, app.group_index)
            await pilot.press('colon')
            app.query_one('#command').value = f':export html {target}'
            await pilot.press('enter')
            assert '12' in target.read_text()
            app._run_command(f':export html {target}')
            await pilot.pause()
            assert app.screen.focused.id == 'cancel'
            await pilot.resize_terminal(45, 12)
            await pilot.press('i', 'x', 'u', 'escape')
            assert 'cancelled' in app.feedback
            app._run_command(f':export html {target}')
            await pilot.pause()
            app.screen.query_one('#replace', Button).focus()
            await pilot.press('enter')
            assert 'exported' in app.feedback
            app._run_command(f':export html {target}')
            await pilot.pause()
            target.write_text('external change')
            app.screen.query_one('#replace', Button).focus()
            await pilot.press('enter')
            assert 'changed' in app.feedback
            assert target.read_text() == 'external change'
            for command in (':export', ':export pdf x', ':export html'):
                app._run_command(command)
                assert 'usage:' in app.feedback
            app._run_command(f':export html {app.path}')
            assert 'native' in app.feedback
            app._run_command(f':export html {tmp_path}/absent/file.html')
            assert 'export failed' in app.feedback
            assert before == (app.history, app.path, app.file_stamp, app.column,
                              app.string_index, app.group_index)
            assert app.document.dirty

    asyncio.run(exercise())
