import zipfile
from xml.etree import ElementTree as ET

import pytest
from PIL import Image, ImageDraw

from pdf2epub.assemble import assemble
from pdf2epub.epub import write_epub
from pdf2epub.kinds import _CONTENTS_LINE, looks_blank, looks_like_contents, pages_to_picture, settle_kind
from pdf2epub.models import Block, PageText

LONG = "Uzun bir sayfa dolusu yazı burada devam ediyor. " * 10


def page(n, text="", kind="text", type_="paragraph", **kw):
    return PageText(n, "ember", [Block(type_, text, int(type_ == "heading"))] if text else [], kind=kind, **kw)


@pytest.fixture
def pictures(tmp_path):
    """page-0001 white, 0002 white with specks, 0003 drawing, 0004 red."""
    for n, colour in ((1, "white"), (2, "white"), (3, "white"), (4, (150, 30, 40))):
        im = Image.new("RGB", (800, 1200), colour)
        d = ImageDraw.Draw(im)
        if n == 2:
            d.ellipse((400, 500, 404, 504), fill="black")
        if n == 3:
            d.rectangle((200, 300, 600, 900), fill="black")
        im.save(tmp_path / f"page-{n:04d}.jpg")
    return tmp_path


def kind(p, image, other=None, by_model=True, at_edge=False):
    return settle_kind(p, other, image, by_model=by_model, at_edge=at_edge)


def test_blank_detection(pictures):
    assert looks_blank(pictures / "page-0001.jpg") and looks_blank(pictures / "page-0002.jpg")
    assert not looks_blank(pictures / "page-0003.jpg") and not looks_blank(pictures / "page-0004.jpg")


def test_a_wrong_kind_does_not_lose_text(pictures):
    white = pictures / "page-0001.jpg"
    assert kind(page(1, "Bir satır", "blank"), white) == "text"
    assert kind(page(1, "", "blank"), white, other=page(1, "Bir satır")) == "text"
    assert kind(page(1, "", "blank"), pictures / "page-0003.jpg") == "image"
    book = assemble([page(1, LONG, "contents")], "K", "", "tr")
    assert [b.text for c in book.chapters for b in c.blocks] == [LONG]
    for wrong in ("image", "cover"):
        book = assemble([page(1, "Önce."), page(2, LONG, wrong)], "K", "", "tr", pictures)
        assert any(b.text == LONG for c in book.chapters for b in c.blocks)


def test_a_page_with_only_a_part_number_is_kept(pictures):
    white = pictures / "page-0001.jpg"
    part = page(1, "I", type_="heading")
    assert kind(part, white) == "text"
    part.kind = "blank"
    assert kind(part, white) == "text"
    assert kind(page(1, "."), white) == "blank"  # a speck
    part.kind = "text"
    chapters = assemble([part, page(2, LONG), page(3, "II", type_="heading"), page(4, LONG)], "K", "", "tr").chapters
    assert [c.title for c in chapters] == ["I", "II"]


def test_guesses_without_a_model(pictures):
    white, red = pictures / "page-0001.jpg", pictures / "page-0004.jpg"
    assert kind(page(1, "Ederi 250 Lira"), red, by_model=False, at_edge=True) == "cover"
    assert kind(page(1, "Son. Kısa sayfa."), white, by_model=False, at_edge=True) == "text"
    assert kind(page(5), white, by_model=False) == "blank"
    drawing = page(3, "Leone Caetani, İslâm Tarihi")
    drawing.engine = "glm"
    assert kind(drawing, pictures / "page-0003.jpg", by_model=False) == "image"
    drawing.kind = "image"
    blocks = assemble([drawing], "K", "", "tr", pictures).chapters[0].blocks
    assert [b.type for b in blocks] == ["image", "paragraph"]
    lines = [Block("paragraph", f"Bölüm {n} ..... {n * 7}") for n in range(1, 6)]
    assert kind(PageText(6, "glm", [Block("paragraph", "İÇİNDEKİLER"), *lines]), white, by_model=False) == "contents"
    assert kind(PageText(73, "glm", lines), white, by_model=False) == "text"  # an index


def test_contents_and_its_continuation_are_dropped():
    toc = PageText(2, "ember", [Block("heading", "Table of Contents", 1), Block("paragraph", "Chapter 1")], kind="contents")
    more = page(3, "Chapter 17", "contents")
    book = assemble([toc, more, page(4, LONG)], "K", "", "en")
    assert [b.text for c in book.chapters for b in c.blocks] == [LONG]


def test_book_name_inside_the_book_is_no_chapter():
    pages = [page(1, "ESKİ DÜNYANIN DÜŞÜNCE YAPISI", "cover"), page(2, "Eski Dünyanın Düşünce Yapısı", type_="heading"), page(3, "Giriş", type_="heading"), page(4, LONG)]
    assert [c.title for c in assemble(pages, "K", "", "tr").chapters] == ["Başlangıç", "Giriş"]


def test_title_page_starts_no_chapter_but_the_book_does():
    pages = [
        page(1, "KARDELEN", "title", "heading"),
        page(2, "Birinci Bölüm", type_="heading"),
        page(3, LONG),
    ]
    book = assemble(pages, "Kardelen", "", "tr")
    assert [c.title for c in book.chapters] == ["Başlangıç", "Birinci Bölüm"]


def test_index_letters_are_not_chapters():
    index = PageText(2, "ember", [Block("heading", "Genel Dizin", 1), Block("heading", "A", 1), Block("paragraph", "Ankara: 3")], kind="index")
    book = assemble([page(1, "Giriş", type_="heading"), index], "K", "", "tr")
    assert len(book.chapters) == 1  # "A" did not open another chapter
    assert "A" in [b.text for c in book.chapters for b in c.blocks]


def test_cover_and_pictures_end_up_in_the_epub(pictures, tmp_path):
    plate = PageText(3, "ember", [Block("paragraph", "[…]"), Block("caption", "Leone Caetani, İslâm Tarihi")], kind="image")
    pages = [page(4, "KİTAP", "cover"), plate, page(5, "Son söz.")]
    pages[0].page, plate.page = 1, 3
    (pictures / "page-0001.jpg").write_bytes((pictures / "page-0004.jpg").read_bytes())
    book = assemble(pages, "Kitap", "", "tr", pictures)
    out = tmp_path / "k.epub"
    write_epub(book, out)
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
        assert {"OEBPS/images/page-0001.jpg", "OEBPS/images/page-0003.jpg", "OEBPS/cover.xhtml"} <= set(names)
        opf = z.read("OEBPS/content.opf").decode()
        assert 'properties="cover-image"' in opf
        for n in names:
            if n.endswith((".xhtml", ".opf", ".ncx")):
                ET.fromstring(z.read(n))
        text = "".join(z.read(n).decode() for n in names if "chap-" in n)
    assert 'src="images/page-0003.jpg"' in text and "İslâm Tarihi" in text and "[…]" not in text


def test_picture_does_not_break_a_paragraph_across_pages(pictures):
    pages = [page(1, "Cümle burada"), page(2, "", "image"), page(3, "devam ediyor.")]
    book = assemble(pages, "K", "", "tr", pictures)
    assert "Cümle burada devam ediyor." in [b.text for c in book.chapters for b in c.blocks]


def test_book_name_is_found_despite_different_spacing():
    pages = [page(1, "OLAYLAR, DÜŞÜNÜRLER,KİTAPLAR", "cover"), page(2, "Olaylar, Düşünürler, Kitaplar", type_="heading"), page(3, "Giriş", type_="heading"), page(4, LONG)]
    assert [c.title for c in assemble(pages, "K", "", "tr").chapters] == ["Başlangıç", "Giriş"]


@pytest.mark.parametrize("first", ["1", "I", "Giriş"])
def test_first_chapter_is_not_taken_for_the_book_name(first):
    pages = [page(1, "Fikirlerin Girişimi 1", "cover"), page(2, first, type_="heading"), page(3, LONG)]
    blocks = [b for c in assemble(pages, "K", "", "tr").chapters for b in c.blocks]
    titles = [c.title for c in assemble(pages, "K", "", "tr").chapters]
    assert first in titles, (titles, blocks)


def test_short_text_called_an_image_is_kept_with_its_picture(pictures):
    book = assemble([page(3, "Anneme, sevgiyle.", "image")], "K", "", "tr", pictures)
    assert [b.type for b in book.chapters[0].blocks] == ["image", "paragraph"]


def test_book_is_made_without_a_picture_that_is_gone(pictures, tmp_path):
    book = assemble([page(9, "KİTAP", "cover"), page(10, LONG)], "K", "", "tr", pictures)
    write_epub(book, tmp_path / "k.epub")
    assert book.cover == "" and "KİTAP" in [b.text for c in book.chapters for b in c.blocks]


def test_local_contents_continuation_is_dropped_but_not_the_text_after_it():
    def toc(n, *first):
        return PageText(n, "glm", [Block("paragraph", x) for x in (*first, *(f"Bölüm {k} .... {k * 9}" for k in range(1, 6)))])
    start = toc(1, "İÇİNDEKİLER")
    start.kind = "contents"
    book = assemble([start, toc(2), PageText(3, "glm", [Block("paragraph", LONG)]), toc(4)], "K", "", "tr")
    texts = [b.text for c in book.chapters for b in c.blocks]
    assert texts[0] == LONG and len(texts) == 6  # page 4 is no continuation any more


class Dictionary:
    available = True

    def unknown(self, words):
        return {w for w in words if w.startswith("xx")}


def test_unreadable_and_foreign_document_pages_get_their_picture(pictures):
    foreign = page(3, "xxmot " * 50)
    pages = [page(1, "Sayfa […] burada"), page(2, LONG), foreign]
    assert pages_to_picture(pages, Dictionary()) == {1, 3}
    assert pages_to_picture(pages, None) == {1}
    whole_book = [page(n, "xxmot " * 50) for n in range(1, 21)]
    assert pages_to_picture(whole_book, Dictionary()) == set()
    blocks = assemble(pages, "K", "", "tr", pictures, {1, 3}).chapters[0].blocks
    assert [b.type for b in blocks if b.type == "image"] == ["image"] * 2
    assert blocks[0].text == "Sayfa […] burada" and blocks[1].type == "image"


def test_words_ending_in_roman_letters_are_no_contents_lines():
    abbreviations = PageText(
        2, "glm",
        [Block("paragraph", "TBMM: Türkiye Büyük Millet Meclisi"), Block("paragraph", "DP: Demokrat Parti"), Block("paragraph", "CHP: Cumhuriyet Halk Partisi")],
    )
    assert not looks_like_contents(abbreviations)


def test_contents_lines_with_page_numbers_still_count():
    toc = PageText(2, "glm", [Block("paragraph", "Giriş .... 3"), Block("paragraph", "Bölüm 1 .... 17"), Block("paragraph", "Sonuç .... xii")])
    assert looks_like_contents(toc)


def test_long_line_without_a_break_is_checked_quickly():
    import time

    started = time.perf_counter()
    assert _CONTENTS_LINE.search("i" * 40000 + " ab") is None
    assert time.perf_counter() - started < 1
