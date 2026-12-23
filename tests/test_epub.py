import zipfile
from datetime import datetime, timedelta, timezone
from xml.etree import ElementTree as ET

import pytest

from pdf2epub.assemble import Book, Chapter
from pdf2epub.epub import write_epub
from pdf2epub.models import Block

XHTML = "http://www.w3.org/1999/xhtml"
OPF = "http://www.idpf.org/2007/opf"
DC = "http://purl.org/dc/elements/1.1/"
EPUB_NS = "http://www.idpf.org/2007/ops"
FIXED = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)


NCX = "http://www.daisy.org/z3986/2005/ncx/"


def sample_book(**overrides):
    values = dict(
        title="Kış Kitabı",
        author="Ayşe Yazar",
        language="tr",
        chapters=[
            Chapter(
                "Bölüm Bir",
                [
                    Block("paragraph", "Birinci paragraf burada."),
                    Block("list_item", "Madde bir"),
                    Block("list_item", "Madde iki"),
                ],
                1,
            ),
            Chapter("Bölüm İki", [Block("paragraph", "İkinci bölüm metni.")], 9),
        ],
    )
    values.update(overrides)
    return Book(**values)


def read_names(path):
    with zipfile.ZipFile(path) as archive:
        return archive.namelist()


def parse_entry(archive, name):
    return ET.fromstring(archive.read(name))


def dc_texts(opf_root, tag):
    return [
        element.text
        for element in opf_root.findall(f".//{{{DC}}}{tag}")
    ]


def modified_text(opf_root):
    for element in opf_root.iter(f"{{{OPF}}}meta"):
        if element.get("property") == "dcterms:modified":
            return element.text
    return None


def write(tmp_path, book, **kwargs):
    kwargs.setdefault("modified", FIXED)
    path = tmp_path / "book.epub"
    write_epub(book, path, **kwargs)
    return path


def bodies(path, chapter):
    with zipfile.ZipFile(path) as archive:
        root = parse_entry(archive, f"OEBPS/{chapter}")
    return root.find(f"{{{XHTML}}}body")


def test_structure_mimetype_manifest_and_all_xml_parse(tmp_path):
    path = write(tmp_path, sample_book())
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        assert infos[0].filename == "mimetype"
        assert infos[0].compress_type == zipfile.ZIP_STORED
        assert archive.read("mimetype") == b"application/epub+zip"

        # every XML-ish entry parses
        for name in archive.namelist():
            if name.endswith((".xml", ".opf", ".xhtml", ".ncx")):
                ET.fromstring(archive.read(name))

        container = parse_entry(archive, "META-INF/container.xml")
        rootfile = container.find(
            ".//{urn:oasis:names:tc:opendocument:xmlns:container}rootfile"
        )
        assert rootfile.get("full-path") == "OEBPS/content.opf"

        opf_root = parse_entry(archive, "OEBPS/content.opf")
        manifest_hrefs = {
            item.get("href")
            for item in opf_root.findall(f".//{{{OPF}}}item")
        }
        in_zip = set(archive.namelist()) - {
            "mimetype",
            "META-INF/container.xml",
            "OEBPS/content.opf",
        }
        assert {f"OEBPS/{href}" for href in manifest_hrefs} == in_zip

        assert dc_texts(opf_root, "title") == ["Kış Kitabı"]
        assert dc_texts(opf_root, "language") == ["tr"]
        assert dc_texts(opf_root, "creator") == ["Ayşe Yazar"]
        assert modified_text(opf_root) == "2026-01-02T03:04:05Z"

        spine = opf_root.find(f"{{{OPF}}}spine")
        assert spine.get("toc") == "ncx"
        manifest_ids = {
            item.get("id") for item in opf_root.findall(f".//{{{OPF}}}item")
        }
        spine_ids = {
            ref.get("idref") for ref in spine.findall(f"{{{OPF}}}itemref")
        }
        assert spine_ids <= manifest_ids
        assert {"chap-1", "chap-2"} <= spine_ids

        nav_item = next(
            item
            for item in opf_root.findall(f".//{{{OPF}}}item")
            if item.get("href") == "nav.xhtml"
        )
        assert nav_item.get("properties") == "nav"


def test_creator_omitted_when_author_empty(tmp_path):
    path = write(tmp_path, sample_book(author=""))
    with zipfile.ZipFile(path) as archive:
        assert dc_texts(parse_entry(archive, "OEBPS/content.opf"), "creator") == []


def test_default_identifier_is_stable_and_bytes_are_reproducible(tmp_path):
    book = sample_book()
    first = tmp_path / "one.epub"
    second = tmp_path / "two.epub"
    write_epub(book, first, modified=FIXED)
    write_epub(book, second, modified=FIXED)
    assert first.read_bytes() == second.read_bytes()

    def identifier_of(path):
        with zipfile.ZipFile(path) as archive:
            return dc_texts(parse_entry(archive, "OEBPS/content.opf"), "identifier")[0]

    identifier = identifier_of(first)
    assert identifier.startswith("urn:uuid:")
    import uuid

    assert uuid.UUID(identifier.removeprefix("urn:uuid:")).version == 5
    assert identifier_of(second) == identifier

    other = tmp_path / "other.epub"
    write_epub(sample_book(title="Başka Kitap"), other, modified=FIXED)
    assert identifier_of(other) != identifier


def test_custom_identifier_matches_ncx_uid(tmp_path):
    path = write(tmp_path, sample_book(), identifier="urn:isbn:9780000000000")
    with zipfile.ZipFile(path) as archive:
        opf_root = parse_entry(archive, "OEBPS/content.opf")
        assert dc_texts(opf_root, "identifier") == ["urn:isbn:9780000000000"]
        ncx_root = parse_entry(archive, "OEBPS/toc.ncx")
        uid = next(
            meta.get("content")
            for meta in ncx_root.iter(f"{{{NCX}}}meta")
            if meta.get("name") == "dtb:uid"
        )
        assert uid == "urn:isbn:9780000000000"


def test_modified_is_written_in_utc(tmp_path):
    aware = datetime(2026, 1, 1, 5, 0, 0, tzinfo=timezone(timedelta(hours=5)))
    path = write(tmp_path, sample_book(), modified=aware)
    with zipfile.ZipFile(path) as archive:
        assert modified_text(parse_entry(archive, "OEBPS/content.opf")) == (
            "2026-01-01T00:00:00Z"
        )

    naive_path = tmp_path / "naive.epub"
    write_epub(sample_book(), naive_path, modified=datetime(2026, 6, 7, 8, 9, 10))
    with zipfile.ZipFile(naive_path) as archive:
        assert modified_text(parse_entry(archive, "OEBPS/content.opf")) == (
            "2026-06-07T08:09:10Z"
        )


def test_text_is_escaped_and_forbidden_characters_removed(tmp_path):
    book = sample_book(
        title='A <B> & "Işık"',
        chapters=[
            Chapter(
                'Bölüm <1> & "x"',
                [Block("paragraph", '5 < 6 & "şğ" \x00\x0b\x1f bitti\ufffe!?')],
                1,
            )
        ],
    )
    path = write(tmp_path, book)
    with zipfile.ZipFile(path) as archive:
        opf_root = parse_entry(archive, "OEBPS/content.opf")
        assert dc_texts(opf_root, "title") == ['A <B> & "Işık"']
        raw = archive.read("OEBPS/chap-001.xhtml")
    assert b"\x00" not in raw
    body = bodies(path, "chap-001.xhtml")
    paragraph = body.find(f"{{{XHTML}}}p")
    assert paragraph.text == '5 < 6 & "şğ"  bitti!?'
    heading = body.find(f"{{{XHTML}}}h1")
    assert heading.text == 'Bölüm <1> & "x"'


def test_heading_levels_never_skip_h2(tmp_path):
    book = sample_book(
        chapters=[
            Chapter(
                "Bölüm",
                [
                    Block("heading", "Erken Alt", level=3),
                    Block("heading", "Sonraki Alt", level=3),
                    Block("heading", "Ana Alt", level=2),
                    Block("heading", "Daha Sonraki", level=3),
                    Block("paragraph", "Metin."),
                ],
                1,
            )
        ]
    )
    path = write(tmp_path, book)
    tags = [
        element.tag.removeprefix(f"{{{XHTML}}}")
        for element in bodies(path, "chap-001.xhtml")
    ]
    assert tags == ["h1", "h2", "h3", "h2", "h3", "p"]


def test_consecutive_list_items_share_one_ul(tmp_path):
    path = write(tmp_path, sample_book())
    body = bodies(path, "chap-001.xhtml")
    lists = body.findall(f"{{{XHTML}}}ul")
    assert len(lists) == 1
    assert [li.text for li in lists[0].findall(f"{{{XHTML}}}li")] == [
        "Madde bir",
        "Madde iki",
    ]


def test_pipe_table_becomes_table_and_plain_table_becomes_pre(tmp_path):
    book = sample_book(
        chapters=[
            Chapter(
                "Tablolar",
                [
                    Block("table", "| Ad | Yaş |\n| --- | ---: |\n| Ali | 30 |"),
                    Block("table", "satır bir\nsatır iki"),
                ],
                1,
            )
        ]
    )
    path = write(tmp_path, book)
    body = bodies(path, "chap-001.xhtml")
    rows = [
        [cell.text for cell in row.findall(f"{{{XHTML}}}td")]
        for row in body.findall(f".//{{{XHTML}}}tr")
    ]
    assert rows == [["Ad", "Yaş"], ["Ali", "30"]]
    pre = body.find(f"{{{XHTML}}}pre")
    assert pre.text == "satır bir\nsatır iki"


def test_verse_keeps_line_breaks_with_br(tmp_path):
    book = sample_book(
        chapters=[
            Chapter(
                "Şiir",
                [Block("verse", "birinci satır\nikinci satır")],
                1,
            )
        ]
    )
    path = write(tmp_path, book)
    body = bodies(path, "chap-001.xhtml")
    paragraph = body.find(f"{{{XHTML}}}p")
    assert paragraph.get("class") == "verse"
    break_element = paragraph.find(f"{{{XHTML}}}br")
    assert break_element is not None
    assert paragraph.text == "birinci satır"
    assert break_element.tail == "ikinci satır"


def test_quote_footnote_and_caption_classes(tmp_path):
    book = sample_book(
        chapters=[
            Chapter(
                "Sınıflar",
                [
                    Block("quote", "Alıntı söz."),
                    Block("footnote", "Dipnot."),
                    Block("caption", "Şekil: ev."),
                ],
                1,
            )
        ]
    )
    path = write(tmp_path, book)
    classes = [
        element.get("class")
        for element in bodies(path, "chap-001.xhtml").findall(f"{{{XHTML}}}p")
    ]
    assert classes == ["quote", "footnote", "caption"]


def test_stylesheet_has_no_fixed_font_or_colour(tmp_path):
    path = write(tmp_path, sample_book())
    with zipfile.ZipFile(path) as archive:
        css = archive.read("OEBPS/style.css").decode("utf-8")
    assert "font-family" not in css
    assert "color" not in css
    assert "text-indent: 1.5em" in css
    assert "h1 + p" in css
    for selector in (".quote", ".verse", ".footnote", ".caption"):
        assert selector in css


def test_nav_language_toc_links_and_ncx(tmp_path):
    path = write(tmp_path, sample_book())
    with zipfile.ZipFile(path) as archive:
        nav_root = parse_entry(archive, "OEBPS/nav.xhtml")
        ncx_root = parse_entry(archive, "OEBPS/toc.ncx")

    assert nav_root.get("lang") == "tr"
    assert nav_root.get("{http://www.w3.org/XML/1998/namespace}lang") == "tr"
    nav = nav_root.find(f".//{{{XHTML}}}nav")
    assert nav.get(f"{{{EPUB_NS}}}type") == "toc"
    links = nav.findall(f".//{{{XHTML}}}a")
    assert [a.get("href") for a in links] == ["chap-001.xhtml", "chap-002.xhtml"]
    assert [a.text for a in links] == ["Bölüm Bir", "Bölüm İki"]

    points = ncx_root.findall(f".//{{{NCX}}}navPoint")
    assert len(points) == 2
    assert points[0].find(f"{{{NCX}}}content").get("src") == "chap-001.xhtml"


def test_no_temporary_files_are_left_behind(tmp_path):
    path = write(tmp_path, sample_book())
    assert path.exists()
    assert [p.name for p in tmp_path.iterdir()] == ["book.epub"]


def test_chapterless_book_still_writes_a_valid_container(tmp_path):
    path = write(tmp_path, Book("Tek Kitap", "", "en", []))
    names = read_names(path)
    assert "OEBPS/chap-001.xhtml" in names
    with zipfile.ZipFile(path) as archive:
        for name in names:
            if name.endswith((".xml", ".opf", ".xhtml", ".ncx")):
                ET.fromstring(archive.read(name))


@pytest.mark.parametrize("language", ["tr", "en"])
def test_each_chapter_file_exists_in_manifest(language, tmp_path):
    path = write(tmp_path, sample_book(language=language))
    with zipfile.ZipFile(path) as archive:
        opf_root = parse_entry(archive, "OEBPS/content.opf")
        hrefs = {
            item.get("href") for item in opf_root.findall(f".//{{{OPF}}}item")
        }
    assert hrefs == {
        "nav.xhtml",
        "toc.ncx",
        "style.css",
        "chap-001.xhtml",
        "chap-002.xhtml",
    }
