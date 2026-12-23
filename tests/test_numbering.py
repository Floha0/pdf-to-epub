from pdf2epub.models import Block, PageText
from pdf2epub.numbering import check_numbering, describe, restore_chapter_numbers


def pages(offset, *printed):
    return [(n + offset, str(n)) for n in printed]


def test_constant_offset_is_fine_with_gaps_between_read_pages():
    n = check_numbering(pages(10, 1, 2, 15, 200) + [(12, "")])
    assert (n.status, n.jumps, n.first_page) == ("ok", [], 11)


def test_missing_pages_are_found():
    n = check_numbering(pages(10, 1, 2, 3, 4) + pages(8, 7, 8, 9))
    (jump,) = n.jumps
    assert (jump.after, jump.before, jump.pages) == (14, 15, 2)
    assert "2 basılı sayfa eksik" in " ".join(describe(n))


def test_doubled_scan_is_found():
    n = check_numbering(pages(10, 1, 2, 3) + pages(11, 3, 4, 5))
    assert [j.pages for j in n.jumps] == [-1]


def test_a_misread_number_is_ignored_and_reported():
    n = check_numbering(pages(10, 9, 10, 12, 13) + [(21, "II"), (30, "218-219"), (31, "71")])
    assert n.jumps == []
    assert n.ignored == [(21, "II"), (30, "218-219"), (31, "71")]


def test_roman_front_matter_is_normal():
    n = check_numbering([(3, "iii"), (4, "iv")] + pages(8, 1, 2, 3))
    assert n.ignored == [] and n.first_page == 9


def test_no_numbers_and_two_page_scans():
    assert check_numbering([(1, ""), (2, "")]).status == "none"
    assert check_numbering([(p, str(2 * p)) for p in range(1, 9)]).status == "irregular"


def test_gap_near_the_end_is_not_called_fine():
    n = check_numbering(pages(10, *range(1, 98)) + pages(9, 99, 100))
    assert [(p, k) for p, _, k in n.suspects] == [(108, 1), (109, 1)]
    text = " ".join(describe(n))
    assert "1 sayfa eksik olabilir" in text and "atlama yok" not in text


def test_doubled_then_missing_page_is_not_called_fine():
    n = check_numbering(pages(10, 37, 38, 39, 40) + pages(11, 40) + pages(10, 42, 43, 44))
    assert n.jumps == [] and [s[2] for s in n.suspects] == [-1]
    assert "atlama yok" not in " ".join(describe(n))


def test_a_few_agreeing_numbers_among_many_prove_nothing():
    odd = [(p, str(3 * p)) for p in range(20, 40)]
    assert check_numbering(pages(10, 1, 2, 3) + odd).status == "irregular"


def ember_pages(offset, *printed):
    return [PageText(n + offset, "ember", [Block("paragraph", "metin")], printed_page=str(n)) for n in printed]


def test_chapter_number_at_the_top_goes_back_into_the_text():
    fits = PageText(20, "glm", [Block("paragraph", "Metin.")], printed_page="10", printed_page_at_top=True)
    chapter = PageText(30, "glm", [Block("paragraph", "Yeni bölüm.")], printed_page="7", printed_page_at_top=True)
    result = restore_chapter_numbers(ember_pages(10, 1, 2, 3, 4, 5) + [fits, chapter])
    assert result[-2] == fits
    assert result[-1].blocks == [Block("heading", "7", 1), Block("paragraph", "Yeni bölüm.")]
    assert result[-1].printed_page == "" and not result[-1].printed_page_at_top


def test_roman_number_at_the_top_after_the_front_matter_is_a_chapter():
    front = PageText(3, "glm", [Block("paragraph", "Önsöz.")], printed_page="iii", printed_page_at_top=True)
    chapter = PageText(30, "glm", [Block("paragraph", "Metin.")], printed_page="II", printed_page_at_top=True)
    result = restore_chapter_numbers(ember_pages(10, 1, 2, 3, 4, 5) + [front, chapter])
    assert result[-2] == front
    assert result[-1].blocks[0] == Block("heading", "II", 1)


def test_number_at_the_bottom_or_without_settled_numbering_is_kept():
    bottom = PageText(30, "glm", [Block("paragraph", "Metin.")], printed_page="7")
    assert restore_chapter_numbers(ember_pages(10, 1, 2, 3, 4, 5) + [bottom])[-1] == bottom
    top = PageText(30, "glm", [Block("paragraph", "Metin.")], printed_page="7", printed_page_at_top=True)
    assert restore_chapter_numbers([top]) == [top]
