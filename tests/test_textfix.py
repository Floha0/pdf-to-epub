from pdf2epub.models import Block, PageText
from pdf2epub.textfix import Fix, polish


class FakeSpeller:
    def __init__(self, known=(), available=True):
        self.known = set(known)
        self.available = available
        self.calls = 0

    def unknown(self, words):
        self.calls += 1
        result = set()
        for word in words:
            if not word or any(char.isdigit() for char in word):
                continue
            checked = word.replace("’", "'").split("'")[0].strip("'")
            if len(checked) < 2:
                continue
            if checked not in self.known:
                result.add(word)
        return result


def pages_with(*texts, page_number=1):
    return [
        PageText(
            page=page_number + index,
            engine="ember",
            blocks=[Block("paragraph", text)],
        )
        for index, text in enumerate(texts)
    ]


def texts(pages):
    return [block.text for page in pages for block in page.blocks]


def test_number_lookalikes_are_repaired_without_a_speller():
    pages = pages_with("l920 19I5 I920")
    result, fixes = polish(pages, "tr", None)
    assert texts(result) == ["1920 1915 1920"]
    assert fixes == [
        Fix(1, "l920", "1920"),
        Fix(1, "19I5", "1915"),
        Fix(1, "I920", "1920"),
    ]


def test_roman_numerals_and_short_numbers_stay():
    pages = pages_with("II XII III l2 I9")
    result, fixes = polish(pages, "en", None)
    assert texts(result) == ["II XII III l2 I9"]
    assert fixes == []


def test_word_lookalike_I_after_lowercase():
    speller = FakeSpeller({"suretle"})
    result, fixes = polish(pages_with("suretIe"), "tr", speller)
    assert texts(result) == ["suretle"]
    assert fixes == [Fix(1, "suretIe", "suretle")]


def test_word_lookalike_digit_one_between_letters():
    speller = FakeSpeller({"altın"})
    result, fixes = polish(pages_with("a1tın"), "tr", speller)
    assert texts(result) == ["altın"]
    assert fixes == [Fix(1, "a1tın", "altın")]


def test_turkish_dotless_i_candidate():
    speller = FakeSpeller({"yapılan"})
    result, _ = polish(pages_with("yapIlan"), "tr", speller)
    assert texts(result) == ["yapılan"]


def test_lowercase_l_between_uppercase_letters():
    speller = FakeSpeller({"HELLO"})
    result, _ = polish(pages_with("HElLO"), "en", speller)
    assert texts(result) == ["HELLO"]


def test_turkish_dotted_capital_candidate():
    speller = FakeSpeller({"BİLİN"})
    result, _ = polish(pages_with("BlLİN"), "tr", speller)
    assert texts(result) == ["BİLİN"]


def test_ambiguous_word_repair_is_left_alone():
    speller = FakeSpeller({"suretle", "suret\u0131e"})
    result, fixes = polish(pages_with("suretIe"), "tr", speller)
    assert texts(result) == ["suretIe"]
    assert fixes == []


def test_known_original_is_left_alone():
    speller = FakeSpeller({"suretIe", "suretle"})
    result, fixes = polish(pages_with("suretIe"), "tr", speller)
    assert texts(result) == ["suretIe"]
    assert fixes == []


def test_more_than_four_suspicious_characters_are_skipped():
    speller = FakeSpeller({"blblblblbl"})
    result, fixes = polish(pages_with("bIbIbIbIbI"), "tr", speller)
    assert texts(result) == ["bIbIbIbIbI"]
    assert fixes == []


def test_footnote_digits_are_not_part_of_a_word():
    speller = FakeSpeller({"suretle"})
    result, fixes = polish(
        pages_with("Atatürk111 bilinmektedir122 a121 suretIe111"), "tr", speller
    )
    assert texts(result) == ["Atatürk111 bilinmektedir122 a121 suretle111"]
    assert fixes == [Fix(1, "suretIe", "suretle")]


def test_apostrophe_suffix_stays():
    speller = FakeSpeller({"suretle"})
    result, fixes = polish(pages_with("suretIe’nin suretIe'nin"), "tr", speller)
    assert texts(result) == ["suretle’nin suretle'nin"]
    assert fixes == [
        Fix(1, "suretIe’nin", "suretle’nin"),
        Fix(1, "suretIe'nin", "suretle'nin"),
    ]


def test_words_are_not_repaired_without_an_available_speller():
    result, fixes = polish(pages_with("l920 suretIe"), "tr", FakeSpeller(available=False))
    assert texts(result) == ["1920 suretIe"]
    assert fixes == [Fix(1, "l920", "1920")]


def test_spaced_capitalised_words_are_joined():
    result, fixes = polish(
        pages_with("K e m a l", "Ö m e r N a c i'nin", "O n u n"), "tr", None
    )
    assert texts(result) == ["Kemal", "Ömer Naci'nin", "Onun"]
    assert fixes[0] == Fix(1, "K e m a l", "Kemal")


def test_spaced_word_after_an_initial():
    result, _ = polish(pages_with("M.K e m a l'in", "M . K e m a l"), "tr", None)
    assert texts(result) == ["M. Kemal'in", "M. Kemal"]


def test_spaced_word_does_not_swallow_following_or_single_words():
    result, fixes = polish(pages_with("K e m a l geldi", "Ali o gün"), "tr", None)
    assert texts(result) == ["Kemal geldi", "Ali o gün"]
    assert fixes == [Fix(1, "K e m a l", "Kemal")]


def test_all_uppercase_spaced_word_needs_the_dictionary():
    known = FakeSpeller({"atatürk"})
    result, fixes = polish(pages_with("A T A T Ü R K' Ü N"), "tr", known)
    assert texts(result) == ["ATATÜRK'ÜN"]
    assert fixes == [Fix(1, "A T A T Ü R K' Ü N", "ATATÜRK'ÜN")]

    unknown = FakeSpeller()
    result, fixes = polish(pages_with("T H E L O N G W A L K", "A B C D"), "en", unknown)
    assert texts(result) == ["T H E L O N G W A L K", "A B C D"]
    assert fixes == []


def test_short_uppercase_sequences_stay():
    result, fixes = polish(pages_with("I I I", "A B C"), "en", FakeSpeller({"iii", "abc"}))
    assert texts(result) == ["I I I", "A B C"]
    assert fixes == []


def test_speller_is_called_at_most_twice_for_the_whole_book():
    speller = FakeSpeller({"suretle", "altın", "atatürk", "yapılan"})
    pages = pages_with(
        "suretIe a1tın",
        "yapIlan geldi",
        "A T A T Ü R K",
        "suretIe yeniden",
    )
    result, _ = polish(pages, "tr", speller)
    assert speller.calls <= 2
    assert texts(result) == [
        "suretle altın",
        "yapılan geldi",
        "ATATÜRK",
        "suretle yeniden",
    ]


def test_input_is_not_mutated():
    pages = pages_with("l920 suretIe K e m a l")
    speller = FakeSpeller({"suretle"})
    result, _ = polish(pages, "tr", speller)
    assert texts(pages) == ["l920 suretIe K e m a l"]
    assert texts(result) == ["1920 suretle Kemal"]
    assert result[0] is not pages[0]
    assert result[0].blocks[0] is not pages[0].blocks[0]


def test_litres_are_not_turned_into_a_number():
    pages, fixes = polish([PageText(1, "ember", [Block("paragraph", "Depo 10l su alır, yıl 192l.")])], "tr", None)
    assert pages[0].text == "Depo 10l su alır, yıl 1921."
    assert len(fixes) == 1


class Words:
    available = True

    def __init__(self, *known):
        self.known = known

    def unknown(self, words):
        return {w for w in words if w not in self.known}


def test_dots_are_repaired_only_where_ember_did_not_read():
    known = Words("yattığını", "kadın", "ahlak", "Tarih", "kısım", "kasım")
    text = "yattığıni kadin ahlâk Tarıh"
    glm, ember = (PageText(1, e, [Block("paragraph", text)]) for e in ("glm", "ember"))
    pages, fixes = polish([glm], "tr", known)
    assert pages[0].text == "yattığını kadın ahlâk Tarih"
    assert [f.after for f in fixes] == ["yattığını", "kadın", "Tarih"]
    assert glm.text == text
    assert polish([ember], "tr", known)[0][0].text == text
    assert polish([glm], "en", known)[0][0].text == text


def test_ambiguous_dots_are_left():
    pages, _ = polish([PageText(1, "glm", [Block("paragraph", "sinir'lı sınır")])], "tr", Words("sınırlı"))
    assert pages[0].text == "sinir'lı sınır"


def test_letter_o_in_numbers():
    pages, _ = polish([PageText(1, "ember", [Block("paragraph", "19O5 yılında 2O0 kişi, O 12 yaşında, CO2")])], "tr", None)
    assert pages[0].text == "1905 yılında 200 kişi, O 12 yaşında, CO2"


def test_letters_between_numbers_are_not_digits_unless_they_make_a_year():
    result, fixes = polish(pages_with("World War I12 Charles I15 I95 O157 500l su 25o"), "en", None)
    assert texts(result) == ["World War I12 Charles I15 I95 O157 500l su 25o"]
    assert fixes == []


def test_lookalike_years_at_the_edge_of_a_number_are_repaired():
    result, _ = polish(pages_with("I915 l923 191l"), "en", None)
    assert texts(result) == ["1915 1923 1911"]


def test_a_five_character_number_is_not_a_year():
    result, fixes = polish(pages_with("O1234 ve I0915"), "en", None)
    assert texts(result) == ["O1234 ve I0915"]
    assert fixes == []


def test_year_after_a_capitalised_word_may_be_a_roman_numeral():
    result, _ = polish(pages_with("Charles I915 ve I915"), "tr", None)
    assert texts(result) == ["Charles I915 ve 1915"]


def test_short_letter_spaced_words_are_not_joined_without_the_dictionary():
    result, fixes = polish(pages_with("triangle A b c", "points A x y are"), "en", None)
    assert texts(result) == ["triangle A b c", "points A x y are"]
    assert fixes == []


def test_short_letter_spaced_word_is_joined_when_the_dictionary_knows_it():
    result, fixes = polish(pages_with("the A b c rule"), "en", FakeSpeller({"abc"}))
    assert texts(result) == ["the Abc rule"]
    assert fixes == [Fix(1, "A b c", "Abc")]
