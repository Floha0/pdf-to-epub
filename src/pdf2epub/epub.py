"""Write a Book as an EPUB 3 file, using only zipfile and the stdlib."""

from __future__ import annotations

import os
import re
import tempfile
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

from .assemble import Book
from .models import Block
from .render import jpeg_bytes

_MIMETYPE = b"application/epub+zip"
_TABLE_SEPARATOR_CELL = re.compile(r":?-{1,}:?")


def _clean_xml(text: str) -> str:
    """Remove every character that XML 1.0 forbids."""
    kept = []
    for char in str(text):
        code = ord(char)
        if (
            code in (0x9, 0xA, 0xD)
            or 0x20 <= code <= 0xD7FF
            or 0xE000 <= code <= 0xFFFD
            or 0x10000 <= code <= 0x10FFFF
        ):
            kept.append(char)
    return "".join(kept)


def _text(value: str) -> str:
    return escape(_clean_xml(value))


def _attr(value: str) -> str:
    return escape(_clean_xml(value), {'"': "&quot;"})


def _as_utc(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def _default_identifier(book: Book) -> str:
    """urn:uuid from a uuid5 of title/author/language, so rebuilds match."""
    name = f"{book.title}|{book.author}|{book.language}"
    return f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, name)}"


def _zip_timestamp(moment: datetime) -> tuple[int, ...]:
    """Zip stores dates from 1980; clamp so any `modified` is writable."""
    return (
        min(max(moment.year, 1980), 2107),
        moment.month,
        moment.day,
        moment.hour,
        moment.minute,
        moment.second,
    )


_CSS = """\
p { margin: 0; text-indent: 1.5em; }
h1 + p, h2 + p, h3 + p { text-indent: 0; }
h1, h2, h3 { margin: 0 0 0.5em 0; }
.quote { margin-left: 1.5em; margin-right: 1em; text-indent: 0; }
.verse { margin-left: 1.5em; text-indent: 0; line-height: 1.4; }
.footnote { font-size: 0.85em; text-indent: 0; }
img { max-width: 100%; max-height: 95vh; }
.picture { text-align: center; margin: 1em 0; }
.caption { font-size: 0.85em; font-style: italic; text-indent: 0; }
ul { margin: 0; }
table { border-collapse: collapse; }
td { border: 1px solid; padding: 0.2em 0.4em; }
"""


def _render_table(text: str) -> str:
    if "|" not in text:
        return f"<pre>{_text(text)}</pre>"
    rows: list[list[str]] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if "|" in line:
            body = line
            if body.startswith("|"):
                body = body[1:]
            if body.endswith("|"):
                body = body[:-1]
            cells = [cell.strip() for cell in body.split("|")]
        else:
            cells = [line]
        if cells and all(
            _TABLE_SEPARATOR_CELL.fullmatch(cell) for cell in cells
        ):
            continue  # the |---| separator row
        if cells and all(cell == "" for cell in cells):
            continue
        rows.append(cells)
    if not rows:
        return f"<pre>{_text(text)}</pre>"
    rendered_rows = "".join(
        "<tr>" + "".join(f"<td>{_text(cell)}</td>" for cell in row) + "</tr>"
        for row in rows
    )
    return f"<table>{rendered_rows}</table>"


def _image_name(source: str) -> str:
    return f"images/{Path(source).stem}.jpg"


def _render_blocks(blocks: list[Block]) -> list[str]:
    lines: list[str] = []
    seen_h2 = False
    index = 0
    while index < len(blocks):
        block = blocks[index]
        if block.type == "list_item":
            lines.append("<ul>")
            while index < len(blocks) and blocks[index].type == "list_item":
                lines.append(f"<li>{_text(blocks[index].text)}</li>")
                index += 1
            lines.append("</ul>")
            continue
        if block.type == "heading":
            level = block.level or 2
            if level <= 2 or not seen_h2:
                # never skip from h1 (the chapter title) straight to h3
                tag = "h2"
                seen_h2 = True
            else:
                tag = "h3"
            lines.append(f"<{tag}>{_text(block.text.strip())}</{tag}>")
        elif block.type == "verse":
            verse_lines = block.text.splitlines() or [""]
            body = "<br/>".join(_text(line) for line in verse_lines)
            lines.append(f'<p class="verse">{body}</p>')
        elif block.type == "table":
            lines.append(_render_table(block.text))
        elif block.type == "quote":
            lines.append(f'<p class="quote">{_text(block.text)}</p>')
        elif block.type == "footnote":
            lines.append(f'<p class="footnote">{_text(block.text)}</p>')
        elif block.type == "image":
            lines.append(
                f'<div class="picture"><img src="{_attr(_image_name(block.source))}" alt="{_attr(block.text)}"/></div>'
            )
        elif block.type == "caption":
            lines.append(f'<p class="caption">{_text(block.text)}</p>')
        else:  # paragraph
            lines.append(f"<p>{_text(block.text)}</p>")
        index += 1
    return lines


def _xhtml_document(
    title: str, language: str, body_lines: list[str]
) -> str:
    lang = _attr(language)
    parts = [
        '<?xml version="1.0" encoding="utf-8"?>',
        "<!DOCTYPE html>",
        f'<html xmlns="http://www.w3.org/1999/xhtml" lang="{lang}" xml:lang="{lang}">',
        "<head>",
        f"<title>{_text(title)}</title>",
        '<link rel="stylesheet" type="text/css" href="style.css"/>',
        "</head>",
        "<body>",
        *body_lines,
        "</body>",
        "</html>",
    ]
    return "\n".join(parts) + "\n"


def _chapter_xhtml(
    title: str, blocks: list[Block], language: str
) -> str:
    display_title = title.strip() or "Untitled"
    body = [f"<h1>{_text(display_title)}</h1>"]
    body.extend(_render_blocks(blocks))
    return _xhtml_document(display_title, language, body)


def _nav_xhtml(
    book_title: str,
    language: str,
    chapters: list[tuple[str, str]],
) -> str:
    toc_title = "İçindekiler" if language.lower().startswith("tr") else "Contents"
    items = "\n".join(
        f'<li><a href="{_attr(filename)}">{_text(title.strip() or "Untitled")}</a></li>'
        for title, filename in chapters
    )
    body = [
        '<nav epub:type="toc">',
        f"<h2>{_text(toc_title)}</h2>",
        "<ol>",
        items,
        "</ol>",
        "</nav>",
    ]
    return _xhtml_document(
        book_title.strip() or "Untitled", language, body
    ).replace(
        "<html ", '<html xmlns:epub="http://www.idpf.org/2007/ops" ', 1
    )


def _ncx(
    identifier: str, book_title: str, chapters: list[tuple[str, str]]
) -> str:
    points = []
    for order, (title, filename) in enumerate(chapters, start=1):
        points.append(
            f'<navPoint id="navpoint-{order}" playOrder="{order}">'
            f"<navLabel><text>{_text(title.strip() or 'Untitled')}</text></navLabel>"
            f'<content src="{_attr(filename)}"/>'
            "</navPoint>"
        )
    parts = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">',
        "<head>",
        f'<meta name="dtb:uid" content="{_attr(identifier)}"/>',
        '<meta name="dtb:depth" content="1"/>',
        '<meta name="dtb:totalPageCount" content="0"/>',
        '<meta name="dtb:maxPageNumber" content="0"/>',
        "</head>",
        f"<docTitle><text>{_text(book_title.strip() or 'Untitled')}</text></docTitle>",
        "<navMap>",
        *points,
        "</navMap>",
        "</ncx>",
    ]
    return "\n".join(parts) + "\n"


def _opf(
    book: Book,
    identifier: str,
    modified_text: str,
    language: str,
    chapters: list[tuple[str, str]],
    images: list[str],
) -> str:
    title = book.title.strip() or "Untitled"
    metadata = [
        f'<dc:identifier id="pub-id">{_text(identifier)}</dc:identifier>',
        f"<dc:title>{_text(title)}</dc:title>",
        f"<dc:language>{_text(language)}</dc:language>",
    ]
    if book.author.strip():
        metadata.append(f"<dc:creator>{_text(book.author)}</dc:creator>")
    metadata.append(
        f'<meta property="dcterms:modified">{_text(modified_text)}</meta>'
    )

    cover = _image_name(book.cover) if book.cover else ""
    if cover:
        metadata.append('<meta name="cover" content="cover-image"/>')  # EPUB 2 readers

    manifest = [
        '<item id="nav" href="nav.xhtml" '
        'media-type="application/xhtml+xml" properties="nav"/>',
        '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
        '<item id="css" href="style.css" media-type="text/css"/>',
    ]
    for number, (_title, filename) in enumerate(chapters, start=1):
        manifest.append(
            f'<item id="chap-{number}" href="{_attr(filename)}" '
            'media-type="application/xhtml+xml"/>'
        )

    for number, name in enumerate(images, start=1):
        if name == cover:
            manifest.append(f'<item id="cover-image" href="{name}" media-type="image/jpeg" properties="cover-image"/>')
        else:
            manifest.append(f'<item id="img-{number}" href="{name}" media-type="image/jpeg"/>')
    if cover:
        manifest.append('<item id="cover" href="cover.xhtml" media-type="application/xhtml+xml"/>')

    spine_refs = (['<itemref idref="cover"/>'] if cover else []) + ['<itemref idref="nav"/>'] + [
        f'<itemref idref="chap-{number}"/>'
        for number in range(1, len(chapters) + 1)
    ]

    lang = _attr(language)
    parts = [
        '<?xml version="1.0" encoding="utf-8"?>',
        f'<package xmlns="http://www.idpf.org/2007/opf" '
        f'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        f'unique-identifier="pub-id" version="3.0" xml:lang="{lang}">',
        "<metadata>",
        *metadata,
        "</metadata>",
        "<manifest>",
        *manifest,
        "</manifest>",
        '<spine toc="ncx">',
        *spine_refs,
        "</spine>",
        "</package>",
    ]
    return "\n".join(parts) + "\n"


_CONTAINER = """\
<?xml version="1.0" encoding="utf-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles>
<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
</rootfiles>
</container>
"""


def write_epub(
    book: Book,
    path: Path,
    identifier: str | None = None,
    modified: datetime | None = None,
) -> None:
    """Write `book` as EPUB 3 to `path`, atomically replacing any old file."""
    target = Path(path)
    language = _clean_xml(book.language.strip() or "und")
    resolved_identifier = _clean_xml(
        identifier if identifier is not None else _default_identifier(book)
    )
    moment = _as_utc(modified) if modified is not None else datetime.now(timezone.utc)
    modified_text = moment.strftime("%Y-%m-%dT%H:%M:%SZ")
    timestamp = _zip_timestamp(moment)

    # (title, blocks) per chapter file; a chapterless book still gets one.
    raw_chapters = [(c.title, c.blocks) for c in book.chapters] or [
        (book.title, [])
    ]
    chapter_files: list[tuple[str, str]] = [
        (title, f"chap-{number:03d}.xhtml")
        for number, (title, _blocks) in enumerate(raw_chapters, start=1)
    ]

    sources = ([book.cover] if book.cover else []) + [
        b.source for _title, blocks in raw_chapters for b in blocks if b.type == "image"
    ]
    images = {_image_name(s): s for s in sources}

    entries: list[tuple[str, bytes, int]] = [
        ("mimetype", _MIMETYPE, zipfile.ZIP_STORED),
        ("META-INF/container.xml", _CONTAINER.encode("utf-8"), zipfile.ZIP_DEFLATED),
        (
            "OEBPS/content.opf",
            _opf(
                book, resolved_identifier, modified_text, language, chapter_files, list(images)
            ).encode("utf-8"),
            zipfile.ZIP_DEFLATED,
        ),
        (
            "OEBPS/nav.xhtml",
            _nav_xhtml(book.title, language, chapter_files).encode("utf-8"),
            zipfile.ZIP_DEFLATED,
        ),
        (
            "OEBPS/toc.ncx",
            _ncx(resolved_identifier, book.title, chapter_files).encode("utf-8"),
            zipfile.ZIP_DEFLATED,
        ),
        ("OEBPS/style.css", _CSS.encode("utf-8"), zipfile.ZIP_DEFLATED),
    ]
    for (title, blocks), (_t, filename) in zip(raw_chapters, chapter_files):
        entries.append(
            (
                f"OEBPS/{filename}",
                _chapter_xhtml(title, blocks, language).encode("utf-8"),
                zipfile.ZIP_DEFLATED,
            )
        )

    if book.cover:
        body = [f'<div class="picture"><img src="{_attr(_image_name(book.cover))}" alt="{_attr(book.title)}"/></div>']
        page = _xhtml_document(book.title.strip() or "Untitled", language, body)
        entries.append(("OEBPS/cover.xhtml", page.encode("utf-8"), zipfile.ZIP_DEFLATED))
    for name, source in images.items():
        entries.append((f"OEBPS/{name}", jpeg_bytes(Path(source), 1600, 82), zipfile.ZIP_STORED))

    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        dir=str(target.parent), prefix=f"{target.name}.", suffix=".tmp"
    )
    os.close(fd)
    try:
        with zipfile.ZipFile(temp_name, "w") as archive:
            for name, data, compress_type in entries:
                info = zipfile.ZipInfo(name, date_time=timestamp)
                info.compress_type = compress_type
                info.external_attr = 0o644 << 16
                archive.writestr(info, data)
        os.chmod(temp_name, 0o644)  # mkstemp makes the file private
        os.replace(temp_name, target)
    except BaseException:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise
