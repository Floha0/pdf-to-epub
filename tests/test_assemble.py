from collections import Counter

from pdf2epub.assemble import assemble
from pdf2epub.models import Block, PageText


def page(number, *blocks, header="", footer=""):
    return PageText(
        page=number, engine="ember", blocks=list(blocks), header=header, footer=footer
    )


def para(text, **kwargs):
    return Block("paragraph", text, **kwargs)


def heading(text, level=1):
    return Block("heading", text, level=level)


def block_texts(book):
    return [block.text for chapter in book.chapters for block in chapter.blocks]


def test_pages_are_sorted_by_page_number():
    book = assemble(
        [
            page(2, para("İkinci sayfa metni.")),
            page(1, para("Birinci sayfa metni.")),
        ],
        "Kitap",
        "Yazar",
        "tr",
    )
    assert block_texts(book) == ["Birinci sayfa metni.", "İkinci sayfa metni."]
    assert book.chapters[0].first_page == 1


def test_recurring_running_header_is_dropped():
    words = ["bir", "iki", "üç", "dört"]
    pages = [
        page(i + 1, para("Deneme Kitabı"), para(f"Sayfa {words[i]} için uzun metin burada."), header="Deneme Kitabı")
        for i in range(4)
    ]
    book = assemble(pages, "Kitap", "Yazar", "tr")
    assert "Deneme Kitabı" not in block_texts(book)
    assert len(block_texts(book)) == 4


def test_header_field_counts_as_evidence_for_dropping():
    pages = [
        page(1, para("Ortak Başlık"), para("Birinci metin burada."), header="Ortak Başlık"),
        page(2, para("Ortak Başlık"), para("İkinci metin burada."), header="Ortak Başlık"),
        page(3, para("Üçüncü metin burada."), header="Ortak Başlık"),
    ]
    book = assemble(pages, "Kitap", "Yazar", "tr")
    assert block_texts(book) == [
        "Birinci metin burada.",
        "İkinci metin burada.",
        "Üçüncü metin burada.",
    ]


def test_running_header_on_only_two_pages_is_kept():
    pages = [
        page(1, para("Ortak Başlık"), para("Birinci metin burada.")),
        page(2, para("Ortak Başlık"), para("İkinci metin burada.")),
    ]
    book = assemble(pages, "Kitap", "Yazar", "tr")
    assert block_texts(book).count("Ortak Başlık") == 2


def test_scattered_repeats_are_not_running_headers():
    pages = []
    for number in range(1, 22):
        if number in (1, 11, 21):
            first = para("Ortak Başlık")
        else:
            first = para(f"{'kelime' + 'a' * number} üzerine yazı burada")
        pages.append(page(number, first, para(f"Gövde metni sayfa için {number}. uzun. ")))
        # keep the filler paragraph texts distinct beyond digits
        pages[-1].blocks[1] = para(f"Gövde {'x' * number} metni burada uzun.")
    book = assemble(pages, "Kitap", "Yazar", "tr")
    assert block_texts(book).count("Ortak Başlık") == 3


def test_turkish_header_matching_I_and_dotted_I():
    # "IŞIK" and "Işık" are the same running header under Turkish casing.
    pages = [
        page(1, para("IŞIK"), para("Birinci gövde metni burada."), header="Işık"),
        page(2, para("Işık"), para("İkinci gövde metni burada.")),
        page(3, para("IŞIK"), para("Üçüncü gövde metni burada.")),
    ]
    book = assemble(pages, "Kitap", "Yazar", "tr")
    assert "IŞIK" not in block_texts(book)
    assert "Işık" not in block_texts(book)
    assert len(block_texts(book)) == 3


def test_first_heading_occurrence_is_never_dropped_as_header():
    pages = [
        page(1, heading("Kış Geldi"), para("Birinci metin burada.")),
        page(2, heading("Kış Geldi"), para("İkinci metin burada.")),
        page(3, heading("Kış Geldi"), para("Üçüncü metin burada.")),
        page(4, heading("Kış Geldi"), para("Dördüncü metin burada.")),
    ]
    book = assemble(pages, "Kitap", "Yazar", "tr")
    assert len(book.chapters) == 1
    assert book.chapters[0].title == "Kış Geldi"
    assert block_texts(book) == [
        "Birinci metin burada.",
        "İkinci metin burada.",
        "Üçüncü metin burada.",
        "Dördüncü metin burada.",
    ]


def test_standalone_page_numbers_dropped_only_at_edges():
    pages = [
        PageText(1, "ember", [para("17"), para("Gerçek metin burada başlıyor.")], printed_page="17"),
        PageText(2, "ember", [para("Metin ikinci sayfada sürüyor."), para("xviii")], printed_page="XVIII"),
        page(3, para("Önce"), para("- 42 -"), para("Sonra gelen metin.")),
    ]
    book = assemble(pages, "Kitap", "Yazar", "tr")
    assert block_texts(book) == [
        "Gerçek metin burada başlıyor.",
        "Metin ikinci sayfada sürüyor.",
        "Önce",
        "- 42 -",
        "Sonra gelen metin.",
    ]


def test_footnotes_move_to_end_of_their_chapter():
    pages = [
        page(
            1,
            heading("Bölüm Bir"),
            para("Birinci paragraf."),
            Block("footnote", "Dipnot bir."),
            para("İkinci paragraf."),
        ),
        page(
            2,
            heading("Bölüm İki"),
            Block("footnote", "Dipnot iki."),
            para("Üçüncü paragraf."),
        ),
    ]
    book = assemble(pages, "Kitap", "Yazar", "tr")
    assert [c.title for c in book.chapters] == ["Bölüm Bir", "Bölüm İki"]
    assert [b.text for b in book.chapters[0].blocks] == [
        "Birinci paragraf.",
        "İkinci paragraf.",
        "Dipnot bir.",
    ]
    assert [b.text for b in book.chapters[1].blocks] == [
        "Üçüncü paragraf.",
        "Dipnot iki.",
    ]


def test_join_with_both_flags_even_after_a_period():
    book = assemble(
        [
            page(1, para("Cümle bitti.", continues_next=True)),
            page(2, para("Yeni cümle başladı.", continues_previous=True)),
        ],
        "Kitap",
        "Yazar",
        "tr",
    )
    assert block_texts(book) == ["Cümle bitti. Yeni cümle başladı."]


def test_join_with_one_flag_and_uppercase_next():
    book = assemble(
        [
            page(1, para("Ve sonra", continues_next=True)),
            page(2, para("Kapı açıldı.")),
        ],
        "Kitap",
        "Yazar",
        "tr",
    )
    assert block_texts(book) == ["Ve sonra Kapı açıldı."]


def test_one_flag_does_not_join_after_sentence_punctuation():
    book = assemble(
        [
            page(1, para("Cümle bitti.", continues_next=True)),
            page(2, para("sonra gelen metin.")),
        ],
        "Kitap",
        "Yazar",
        "tr",
    )
    assert block_texts(book) == ["Cümle bitti.", "sonra gelen metin."]


def test_no_flags_join_only_lowercase_after_non_ending():
    joined = assemble(
        [page(1, para("uzun bir")), page(2, para("hikaye anlatıldı."))],
        "Kitap",
        "Yazar",
        "tr",
    )
    assert block_texts(joined) == ["uzun bir hikaye anlatıldı."]

    upper = assemble(
        [page(1, para("uzun bir")), page(2, para("Hikaye anlatıldı."))],
        "Kitap",
        "Yazar",
        "tr",
    )
    assert block_texts(upper) == ["uzun bir", "Hikaye anlatıldı."]

    ending = assemble(
        [page(1, para("Hikaye bitti.")), page(2, para("sonra gelen metin."))],
        "Kitap",
        "Yazar",
        "tr",
    )
    assert block_texts(ending) == ["Hikaye bitti.", "sonra gelen metin."]


def test_sentence_end_with_closing_quote_or_ellipsis_blocks_join():
    for first_text in ('Şöyle dedi: "Bitti."', "Bir an sessizlik…"):
        book = assemble(
            [page(1, para(first_text)), page(2, para("sonra gelen metin."))],
            "Kitap",
            "Yazar",
            "tr",
        )
        assert block_texts(book) == [first_text, "sonra gelen metin."]


def test_dialogue_dash_never_joins():
    for dash in ("—", "–", "-"):
        book = assemble(
            [
                page(1, para("Dedi ki", continues_next=True)),
                page(2, para(f"{dash} gel buraya.", continues_previous=True)),
            ],
            "Kitap",
            "Yazar",
            "tr",
        )
        assert block_texts(book) == ["Dedi ki", f"{dash} gel buraya."]


def test_hyphenated_word_joins_without_space():
    book = assemble(
        [page(1, para("kitab-")), page(2, para("a bakıyordu."))],
        "Kitap",
        "Yazar",
        "tr",
    )
    assert block_texts(book) == ["kitaba bakıyordu."]

    soft = assemble(
        [page(1, para("kitab\u00ad")), page(2, para("a bakıyordu."))],
        "Kitap",
        "Yazar",
        "tr",
    )
    assert block_texts(soft) == ["kitaba bakıyordu."]

    upper = assemble(
        [
            page(1, para("yarım-", continues_next=True)),
            page(2, para("Kaldı.")),
        ],
        "Kitap",
        "Yazar",
        "tr",
    )
    assert block_texts(upper) == ["yarım- Kaldı."]


def test_quotes_join_but_paragraph_to_quote_does_not():
    quoted = assemble(
        [
            page(1, Block("quote", "söz yarım", continues_next=True)),
            page(2, Block("quote", "kaldı burada.", continues_previous=True)),
        ],
        "Kitap",
        "Yazar",
        "tr",
    )
    assert block_texts(quoted) == ["söz yarım kaldı burada."]

    mixed = assemble(
        [
            page(1, para("yarım", continues_next=True)),
            page(2, Block("quote", "devamı.", continues_previous=True)),
        ],
        "Kitap",
        "Yazar",
        "tr",
    )
    assert block_texts(mixed) == ["yarım", "devamı."]


def test_caption_and_footnote_do_not_block_joining():
    book = assemble(
        [
            page(
                1,
                para("uzun bir"),
                Block("caption", "Resim: eski ev."),
                Block("footnote", "Bir dipnot."),
            ),
            page(2, para("hikaye anlatıldı.")),
        ],
        "Kitap",
        "Yazar",
        "tr",
    )
    # joined paragraph first, caption stays, footnote goes to the very end
    assert block_texts(book) == [
        "uzun bir hikaye anlatıldı.",
        "Resim: eski ev.",
        "Bir dipnot.",
    ]


def test_paragraph_spanning_three_pages_and_a_blank_page():
    book = assemble(
        [
            page(1, para("Bir varmış", continues_next=True)),
            page(2, para("bir yokmuş", continues_previous=True, continues_next=True)),
            page(3),
            page(4, para("bir zamanlar.", continues_previous=True)),
        ],
        "Kitap",
        "Yazar",
        "tr",
    )
    assert block_texts(book) == ["Bir varmış bir yokmuş bir zamanlar."]


def test_consecutive_level1_headings_combine_into_one_title():
    book = assemble(
        [
            page(
                1,
                heading("BİRİNCİ BÖLÜM"),
                heading("Kış Geldi"),
                para("Metin burada başlıyor."),
            )
        ],
        "Kitap",
        "Yazar",
        "tr",
    )
    assert len(book.chapters) == 1
    assert book.chapters[0].title == "BİRİNCİ BÖLÜM – Kış Geldi"
    assert [b.text for b in book.chapters[0].blocks] == ["Metin burada başlıyor."]


def test_text_before_first_heading_is_front_matter():
    pages = [
        page(1, para("Giriş metni burada.")),
        page(2, heading("Bölüm"), para("Asıl metin burada.")),
    ]
    tr_book = assemble(pages, "Kitap", "Yazar", "tr")
    assert [c.title for c in tr_book.chapters] == ["Başlangıç", "Bölüm"]
    assert tr_book.chapters[0].first_page == 1
    assert [b.text for b in tr_book.chapters[0].blocks] == ["Giriş metni burada."]

    en_book = assemble(pages, "Book", "Author", "en")
    assert en_book.chapters[0].title == "Front matter"


def test_smallest_heading_level_used_when_no_level1():
    pages = [
        page(
            1,
            heading("Birinci Kısım", level=2),
            para("Metin bir burada."),
            heading("Alt Başlık", level=3),
            para("Metin iki burada."),
        ),
        page(2, heading("İkinci Kısım", level=2), para("Metin üç burada.")),
    ]
    book = assemble(pages, "Kitap", "Yazar", "tr")
    assert [c.title for c in book.chapters] == ["Birinci Kısım", "İkinci Kısım"]
    first_texts = [b.text for b in book.chapters[0].blocks]
    assert heading("Alt Başlık", level=3).text in first_texts
    lower = book.chapters[0].blocks[1]
    assert (lower.type, lower.level) == ("heading", 3)


def test_no_headings_means_one_chapter_with_book_title():
    book = assemble(
        [page(5, para("Birinci metin.")), page(6, para("İkinci metin."))],
        "Kitabım",
        "Yazar",
        "tr",
    )
    assert len(book.chapters) == 1
    assert book.chapters[0].title == "Kitabım"
    assert book.chapters[0].first_page == 5


def test_duplicate_chapter_title_heading_is_dropped():
    pages = [
        page(1, heading("İlk Bölüm"), para("Metin burada.")),
        page(2, heading("İLK BÖLÜM"), para("Devamı burada.")),
    ]
    book = assemble(pages, "Kitap", "Yazar", "tr")
    assert len(book.chapters) == 1
    assert book.chapters[0].title == "İlk Bölüm"
    assert block_texts(book) == ["Metin burada.", "Devamı burada."]


def test_empty_book_has_one_empty_chapter():
    book = assemble([], "Kitap", "Yazar", "tr")
    assert len(book.chapters) == 1
    assert book.chapters[0].title == "Kitap"
    assert book.chapters[0].blocks == []


def test_no_input_block_is_lost():
    pages = [
        page(
            1,
            heading("Bölüm Bir"),
            para("Birinci paragraf burada biter."),
            Block("quote", "Önemli bir söz."),
            Block("verse", "satır bir\nsatır iki"),
        ),
        page(
            2,
            para("İkinci paragraf burada biter."),
            heading("Alt Başlık", level=2),
            Block("list_item", "Madde bir"),
            Block("list_item", "Madde iki"),
            Block("caption", "Şekil 1: ev."),
            Block("table", "a | b\n1 | 2"),
            Block("footnote", "Dipnot metni."),
        ),
    ]
    book = assemble(pages, "Kitap", "Yazar", "tr")

    expected = Counter()
    chapter_titles = []
    for pg in pages:
        for block in pg.blocks:
            if block.type == "heading" and block.level == 1:
                chapter_titles.append(block.text)
            else:
                expected[block.text] += 1
    assert Counter(block_texts(book)) == expected
    assert [c.title for c in book.chapters] == chapter_titles


def test_input_pages_are_not_mutated_by_joining():
    first = para("uzun bir", continues_next=True)
    pages = [page(1, first), page(2, para("hikaye.", continues_previous=True))]
    assemble(pages, "Kitap", "Yazar", "tr")
    assert first.text == "uzun bir"


def test_numeric_chapter_heading_is_not_a_page_number():
    pages = [
        PageText(1, "ember", [Block("heading", "1", 1), Block("paragraph", "İlk bölüm."), Block("paragraph", "7")], printed_page="7"),
        PageText(2, "ember", [Block("heading", "II", 1), Block("paragraph", "İkinci bölüm.")]),
    ]
    book = assemble(pages, "Kitap", "", "tr")
    assert [c.title for c in book.chapters] == ["1", "II"]
    assert [b.text for c in book.chapters for b in c.blocks] == ["İlk bölüm.", "İkinci bölüm."]


def test_short_word_made_of_roman_letters_is_kept():
    pages = [PageText(1, "ember", [Block("paragraph", "dil"), Block("paragraph", "Bir cümle.")])]
    assert assemble(pages, "K", "", "tr").chapters[0].blocks[0].text == "dil"


def test_numbered_subheading_at_level_one_is_levelled():
    pages = [
        page(
            1,
            heading("Ana Bölüm"),
            heading("1 - Birinci", level=2),
            para("Birinci metin burada."),
            heading("2 - İkinci", level=2),
            para("İkinci metin burada."),
            heading("3-Üçüncü", level=2),
            para("Üçüncü metin burada."),
            heading("4 -Dünya Tarihi"),
            para("Dördüncü metin burada."),
            heading("5 - Beşinci", level=2),
            para("Beşinci metin burada."),
        )
    ]
    book = assemble(pages, "Kitap", "Yazar", "tr")
    assert [c.title for c in book.chapters] == ["Ana Bölüm"]
    levelled = [b for b in book.chapters[0].blocks if b.text == "4 -Dünya Tarihi"]
    assert [(b.type, b.level) for b in levelled] == [("heading", 2)]


def test_numbered_chapters_at_level_one_stay_chapters():
    pages = [
        page(1, heading("1. Birinci Bölüm"), para("Birinci metin burada.")),
        page(2, heading("2. İkinci Bölüm"), para("İkinci metin burada.")),
        page(3, heading("3. Üçüncü Bölüm"), para("Üçüncü metin burada.")),
    ]
    book = assemble(pages, "Kitap", "Yazar", "tr")
    assert [c.title for c in book.chapters] == [
        "1. Birinci Bölüm",
        "2. İkinci Bölüm",
        "3. Üçüncü Bölüm",
    ]


def test_levelling_repeats_so_a_corrected_heading_can_be_a_neighbour():
    pages = [
        page(
            1,
            heading("Ana Bölüm"),
            heading("1 - Birinci"),
            para("Birinci metin burada."),
            heading("2 - İkinci"),
            para("İkinci metin burada."),
            heading("3 - Üçüncü", level=2),
            para("Üçüncü metin burada."),
            heading("4 - Dördüncü", level=2),
            para("Dördüncü metin burada."),
            heading("5 - Beşinci", level=2),
            para("Beşinci metin burada."),
        )
    ]
    book = assemble(pages, "Kitap", "Yazar", "tr")
    assert [c.title for c in book.chapters] == ["Ana Bölüm"]
    numbered = [
        (b.text, b.level) for b in book.chapters[0].blocks if b.type == "heading"
    ]
    assert numbered == [
        ("1 - Birinci", 2),
        ("2 - İkinci", 2),
        ("3 - Üçüncü", 2),
        ("4 - Dördüncü", 2),
        ("5 - Beşinci", 2),
    ]


def test_numbered_heading_without_a_majority_level_stays():
    pages = [
        page(
            1,
            heading("Ana Bölüm"),
            heading("1 - Birinci", level=2),
            para("Birinci metin burada."),
            heading("2 - İkinci"),
            para("İkinci metin burada."),
            heading("3 - Üçüncü", level=2),
            para("Üçüncü metin burada."),
            heading("4 - Dördüncü"),
            para("Dördüncü metin burada."),
        )
    ]
    book = assemble(pages, "Kitap", "Yazar", "tr")
    assert [c.title for c in book.chapters] == ["Ana Bölüm", "2 - İkinci", "4 - Dördüncü"]


def test_numbered_heading_without_a_sequential_neighbour_stays():
    pages = [
        page(
            1,
            heading("Ana Bölüm"),
            heading("1 - Birinci", level=2),
            para("Birinci metin burada."),
            heading("2 - İkinci", level=2),
            para("İkinci metin burada."),
            heading("3 - Üçüncü", level=2),
            para("Üçüncü metin burada."),
            heading("9 - Dokuzuncu"),
            para("Dokuzuncu metin burada."),
        )
    ]
    book = assemble(pages, "Kitap", "Yazar", "tr")
    assert [c.title for c in book.chapters] == ["Ana Bölüm", "9 - Dokuzuncu"]


def chapter_titles(book):
    return [c.title for c in book.chapters]


def test_titles_that_differ_only_in_digits_are_separate_chapters():
    for first, second in (("Bölüm 1", "Bölüm 2"), ("16 Mayıs 1919", "19 Mayıs 1919")):
        pages = [page(1, heading(first), para("Sabah erken kalktık.")), page(2, heading(second), para("Yol uzundu."))]
        assert chapter_titles(assemble(pages, "Kitap", "", "tr")) == [first, second]


def test_title_with_its_page_number_repeats_the_chapter_title():
    pages = [
        page(1, heading("GİRİŞ"), para("Sabah erken kalktık.")),
        PageText(45, "ember", [heading("GİRİŞ 45"), para("Yol uzundu.")], printed_page="45"),
    ]
    book = assemble(pages, "Kitap", "", "tr")
    assert chapter_titles(book) == ["GİRİŞ"]
    assert block_texts(book) == ["Sabah erken kalktık.", "Yol uzundu."]


def test_repeated_notes_and_dialogue_at_page_edges_are_kept():
    for block in (
        Block("footnote", "2 A.g.e., s. 50."),
        Block("footnote", "1 Ibid., p. 50."),
        Block("verse", "Gel bahçeye"),
        Block("list_item", "Üç yumurta"),
        para("— Evet."),
        para("— Hayır, dedi."),
    ):
        for engine in ("ember", "glm"):
            pages = [
                PageText(n, engine, [para(f"Gövde metni {'x' * n} burada."), block], footer=block.text)
                for n in range(1, 5)
            ]
            assert block_texts(assemble(pages, "Kitap", "", "tr")).count(block.text) == 4, (engine, block.text)


def test_headings_that_differ_only_in_digits_are_not_running_headers():
    dates = [f"{n} Mayıs 1919" for n in range(16, 20)]
    parts = [f"{n}. BÖLÜM" for n in range(1, 5)]
    for headings, level in ((dates, 2), (parts, 1)):
        pages = [
            page(n, heading(text, level), para(f"Gövde {'x' * n} metni burada."), header="2. Bölüm")
            for n, text in enumerate(headings, 1)
        ]
        assert chapter_titles(assemble(pages, "Kitap", "", "tr")) == headings


def test_front_pages_keep_author_and_book_name():
    pages = [
        PageText(n, "ember", [para("Deniz Feneri"), para("Ayşe Örnek")], header="Deniz Feneri", kind=kind)
        for n, kind in enumerate(("cover", "title", "title", "copyright"), 1)
    ]
    assert block_texts(assemble(pages, "Kitap", "", "tr")) == ["Deniz Feneri", "Ayşe Örnek"] * 4


def test_repeated_ember_paragraph_needs_a_reported_header():
    repeated = [page(n, para("Bir sessizlik oldu."), para(f"Gövde {'x' * n} metni.")) for n in range(1, 5)]
    assert block_texts(assemble(repeated, "Kitap", "", "tr")).count("Bir sessizlik oldu.") == 4
    local = [PageText(p.page, "glm", p.blocks) for p in repeated]
    assert "Bir sessizlik oldu." not in block_texts(assemble(local, "Kitap", "", "tr"))


def test_running_header_with_page_numbers_attached_is_dropped():
    pages = [
        PageText(n, "ember", [para(f"DENİZ FENERİ {n}"), para(f"Gövde {'x' * n} metni.")],
                 header="Deniz Feneri", printed_page=str(n))
        for n in range(1, 5)
    ]
    assert not any("DENİZ" in t for t in block_texts(assemble(pages, "Kitap", "", "tr")))


def test_a_number_that_is_not_the_page_number_is_kept():
    pages = [
        PageText(1, "ember", [para("Deniz Feneri"), para("1982")], kind="title"),
        page(2, para("1923"), para("Sabah erken kalktık.")),
        page(3, para("Yol uzundu."), para("mix")),
    ]
    texts = block_texts(assemble(pages, "Kitap", "", "tr"))
    assert {"1982", "1923", "mix"} <= set(texts)


def test_page_number_that_fits_the_numbering_is_dropped():
    pages = [
        PageText(n, "ember", [para(f"Gövde {'x' * n} metni.")], printed_page=str(n - 2))
        for n in range(5, 9)
    ]
    pages.append(page(9, para("Son sayfa metni."), para("7")))
    assert "7" not in block_texts(assemble(pages, "Kitap", "", "tr"))


def test_no_join_over_a_gap_in_the_page_numbers():
    pages = [page(10, para("Kapıyı açtı ve")), page(50, para("sonra gitti."))]
    assert block_texts(assemble(pages, "Kitap", "", "tr")) == ["Kapıyı açtı ve", "sonra gitti."]


def test_unread_page_leaves_a_note_and_is_not_joined_over():
    pages = [page(1, para("Kapıyı açtı ve")), PageText(2, "none"), page(3, para("sonra gitti."))]
    assert block_texts(assemble(pages, "Kitap", "", "tr")) == [
        "Kapıyı açtı ve", "[PDF sayfası 2 okunamadı]", "sonra gitti.",
    ]
    assert block_texts(assemble(pages, "Book", "", "en"))[1] == "[PDF page 2 could not be read]"


def test_front_page_text_is_not_joined_to_the_next_page():
    pages = [
        PageText(1, "ember", [para("Deniz Feneri")], kind="title"),
        PageText(2, "ember", [para("yayınevi")], kind="copyright"),
    ]
    assert block_texts(assemble(pages, "Kitap", "", "tr")) == ["Deniz Feneri", "yayınevi"]
