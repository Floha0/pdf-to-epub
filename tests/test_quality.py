import threading
from types import SimpleNamespace

import pytest

from pdf2epub import quality
from pdf2epub.models import Block, Issue, PageText
from pdf2epub.quality import (
    apply_answers,
    find_doubts,
    Speller,
    Thresholds,
    best_reading,
    check_page,
    compare,
    normalize_words,
    repetition,
    unknown_word_ratio,
)


def page(text="", engine="glm", header="", footer="", printed_page=""):
    blocks = [Block("paragraph", text)] if text else []
    return PageText(1, engine, blocks, header=header, footer=footer, printed_page=printed_page)


def install_fake_hunspell(monkeypatch, known=(), returncode=0):
    calls = []

    def fake_run(cmd, input="", capture_output=None, text=None, env=None, timeout=None):
        calls.append((list(cmd), input, dict(env or {})))
        if returncode != 0:
            return SimpleNamespace(returncode=returncode, stdout="", stderr="error")
        bad = [w for w in input.splitlines() if w and w not in set(known)]
        return SimpleNamespace(
            returncode=0, stdout="".join(w + "\n" for w in bad), stderr=""
        )

    monkeypatch.setattr(quality.shutil, "which", lambda name: "/fake/hunspell")
    monkeypatch.setattr(quality.subprocess, "run", fake_run)
    return calls


def data_calls(calls):
    return [c for c in calls if c[1]]


# normalize_words

def test_normalize_turkish_case():
    assert normalize_words("IŞIK İYİ Işık", "tr") == ["ışık", "iyi", "ışık"]
    assert normalize_words("I", "tr") == ["ı"]
    assert normalize_words("İ", "tr") == ["i"]


def test_normalize_quotes_apostrophes_and_dashes():
    text = "“ANKARA’nın” ‘Işık’ isn’t—great… well–known"
    assert normalize_words(text, "tr") == ["ankara'nın", "ışık", "isn't", "great", "well", "known"]


def test_normalize_rejoins_hyphenated_line_ends():
    assert normalize_words("sustain-\nable exam-\n  ple plain", "en") == [
        "sustainable",
        "example",
        "plain",
    ]
    # A hyphen that is not at a line end still separates words.
    assert normalize_words("well - known", "en") == ["well", "known"]


def test_normalize_ignores_punctuation_and_keeps_digits():
    assert normalize_words("Hello, world! 42... (yes); 3.14", "en") == [
        "hello",
        "world",
        "42",
        "yes",
        "3",
        "14",
    ]


def test_normalize_empty():
    assert normalize_words("", "tr") == []
    assert normalize_words("  \n ", "en") == []


# compare

def test_compare_identical_and_both_empty():
    a = page("the quick brown fox")
    b = page("the quick brown fox", engine="ember")
    result = compare(a, b, "en")
    assert result.agreement == 1.0
    assert result.only_first == []
    assert result.only_second == []
    assert result.longest_gap == 0
    assert compare(page(""), page("", engine="ember"), "tr").agreement == 1.0


def test_compare_substitution_is_not_a_gap():
    result = compare(page("the cat sat down"), page("the dog sat down", "ember"), "en")
    assert result.agreement == pytest.approx(2 * 3 / 8)
    assert result.only_first == ["cat"]
    assert result.only_second == ["dog"]
    assert result.longest_gap == 0


def test_compare_missing_sentence_is_a_gap():
    words = [f"word{i}" for i in range(50)]
    common = " ".join(words)
    extra = "a whole extra sentence is here now"
    other = " ".join(words[:25] + extra.split() + words[25:])
    result = compare(page(common), page(other, "ember"), "en")
    assert result.longest_gap == len(extra.split())
    assert result.only_first == []
    assert result.only_second == [extra]


def test_compare_ignores_other_readings_header_and_page_number():
    body = "actual body words stay here"
    local = page(f"My Book 17 {body}", engine="glm")
    separated = page(body, engine="ember", header="My Book", printed_page="17")
    result = compare(local, separated, "en")
    assert result.agreement == 1.0
    assert result.only_first == []
    assert result.only_second == []
    assert result.longest_gap == 0
    # And the other way round.
    assert compare(separated, local, "en").agreement == 1.0


def test_compare_footer_words_are_ignored_too():
    local = page("body text here copyright 2020", engine="glm")
    separated = page("body text here", engine="ember", footer="copyright 2020")
    assert compare(local, separated, "en").agreement == 1.0


# Speller

def test_speller_default_dictionary_names(monkeypatch):
    install_fake_hunspell(monkeypatch)
    monkeypatch.setattr(quality, "_find_dictionary", lambda name: None)
    assert Speller("tr").dictionary == "tr_TR"
    assert Speller("en").dictionary == "en_US"
    assert Speller("en", dictionary="custom").dictionary == "custom"


def test_speller_uses_expected_command_and_env(monkeypatch):
    calls = install_fake_hunspell(monkeypatch, known={"hello"})
    monkeypatch.setattr(quality, "_find_dictionary", lambda name: None)
    speller = Speller("en")
    assert speller.available
    assert speller.unknown(["hello", "badword"]) == {"badword"}
    cmd, sent, env = data_calls(calls)[-1]
    assert cmd == ["hunspell", "-l", "-i", "utf-8", "-d", "en_US"]
    assert sent.splitlines() == ["hello", "badword"]
    assert env["LC_ALL"] == "C.UTF-8"


def test_speller_skips_digits_single_letters_and_checks_before_apostrophe(monkeypatch):
    calls = install_fake_hunspell(monkeypatch, known={"Ankara"})
    speller = Speller("tr")
    result = speller.unknown(["Ankara'nın", "Ankara'ya", "x", "abc1", "word2night"])
    assert result == set()
    sent_words = data_calls(calls)[-1][1].splitlines()
    assert sent_words == ["Ankara"]  # proper noun kept, suffix not sent


def test_speller_turkish_apostrophe_word_reported_as_given(monkeypatch):
    install_fake_hunspell(monkeypatch, known=set())
    speller = Speller("tr")
    assert speller.unknown(["Bilinmeyen'nin"]) == {"Bilinmeyen'nin"}


def test_speller_caches_per_word(monkeypatch):
    calls = install_fake_hunspell(monkeypatch, known=set())
    speller = Speller("en")
    assert speller.unknown(["badword"]) == {"badword"}
    assert speller.unknown(["badword", "otherbad"]) == {"badword", "otherbad"}
    assert speller.unknown(["badword"]) == {"badword"}
    sent = [c[1].splitlines() for c in data_calls(calls)]
    assert sent.count(["badword"]) == 1
    assert ["otherbad"] in sent


def test_speller_missing_binary(monkeypatch):
    calls = install_fake_hunspell(monkeypatch)
    monkeypatch.setattr(quality.shutil, "which", lambda name: None)
    speller = Speller("en")
    assert speller.available is False
    assert speller.unknown(["anything"]) == set()
    assert calls == []


def test_speller_missing_dictionary(monkeypatch):
    calls = install_fake_hunspell(monkeypatch, returncode=1)
    speller = Speller("en", dictionary="no_such_dictionary_xyz")
    assert speller.available is False
    assert speller.unknown(["anything"]) == set()
    assert data_calls(calls) == []


def test_speller_thread_safe(monkeypatch):
    calls = install_fake_hunspell(monkeypatch, known=set())
    speller = Speller("en")
    results = []

    def ask():
        results.append(speller.unknown(["badword"]))

    threads = [threading.Thread(target=ask) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results == [{"badword"}] * 8
    assert [c[1].splitlines() for c in data_calls(calls)].count(["badword"]) == 1


def test_unknown_word_ratio(monkeypatch):
    install_fake_hunspell(monkeypatch, known={"good", "words", "here"})
    speller = Speller("en")
    assert unknown_word_ratio("good words here badword", speller) == pytest.approx(0.25)
    assert unknown_word_ratio("", speller) == 0.0
    assert unknown_word_ratio("good words", None) == 0.0


# repetition

def test_repetition_in_a_row():
    text = " ".join(["one two three"] * 4)
    assert repetition(text) == "one two three"
    assert repetition(" ".join(["one two three"] * 3)) is None


def test_repetition_sentence_scattered_through_text():
    sentence = "the cat sat on the mat."
    other = "something completely different happens here."
    text = " ".join([sentence, other, sentence, other, sentence, other, sentence])
    assert repetition(text) == "the cat sat on the mat"


def test_repetition_line_repeated():
    lines = ["a line with six whole words", "short", "a line with six whole words"]
    text = "\n".join(lines * 2)
    assert repetition(text) == "a line with six whole words"


def test_repetition_does_not_fire_on_refrain_or_prose():
    assert repetition("Hayır, hayır, hayır") is None
    prose = (
        "The river winding through the valley carried boats toward the sea. "
        "A farmer watched from the bank and thought about tomorrows rain. "
        "In the village the baker opened his shop before the sun rose fully."
    )
    assert repetition(prose) is None
    assert repetition("") is None


# check_page

def test_check_page_clean_page_passes():
    text = " ".join(f"word{i}" for i in range(40))
    assert check_page(page(text), page(text, "ember"), "en") == []
    assert check_page(page(text), None, "en") == []


def test_check_page_disagreement_lists_phrases():
    words = [f"word{i}" for i in range(40)]
    changed = words.copy()
    changed[5] = "changedone"
    changed[20] = "changedtwo"
    issues = check_page(page(" ".join(words)), page(" ".join(changed), "ember"), "en", thresholds=Thresholds(min_agreement=0.97))
    disagreement = [i for i in issues if i.code == "disagreement"]
    assert len(disagreement) == 1
    assert "word5" in disagreement[0].detail
    assert "changedone" in disagreement[0].detail
    assert 0 < disagreement[0].score <= 1


def test_check_page_small_page_tolerance():
    primary = page("the cat sat on the mat")
    close = page("the dog sat on the mat", "ember")  # one differing word each side
    assert check_page(primary, close, "en") == []
    far = page("the bird flew over the moon", "ember")
    codes = [i.code for i in check_page(primary, far, "en")]
    assert "disagreement" in codes


def test_check_page_missing_text():
    words = [f"word{i}" for i in range(300)]
    extra = "extra words that one engine dropped completely here"
    other_words = words[:150] + extra.split() + words[150:]
    issues = check_page(
        page(" ".join(words), engine="glm"),
        page(" ".join(other_words), engine="ember"),
        "en",
    )
    missing = [i for i in issues if i.code == "missing_text"]
    assert len(missing) == 1
    assert "glm" in missing[0].detail  # primary (glm) lacks the passage
    assert "extra words" in missing[0].detail


def test_check_page_unknown_words(monkeypatch):
    known = (
        "apple banana cherry dog elephant fox grape hotel india jungle "
        "kite lemon mango night ocean piano queen river stone tiger".split()
    )
    install_fake_hunspell(monkeypatch, known=set(known))
    speller = Speller("en")
    text = " ".join(known + ["badone", "badtwo", "badthree", "badfour"])
    issues = check_page(page(text), None, "en", speller=speller)
    unknown = [i for i in issues if i.code == "unknown_words"]
    assert len(unknown) == 1
    assert "badone" in unknown[0].detail
    assert "badfour" in unknown[0].detail


def test_check_page_unknown_words_needs_min_words(monkeypatch):
    install_fake_hunspell(monkeypatch, known=set())
    speller = Speller("en")
    issues = check_page(page("badone badtwo badthree"), None, "en", speller=speller)
    assert "unknown_words" not in [i.code for i in issues]


def test_check_page_repetition():
    text = " ".join(["the model got stuck here"] * 5)
    codes = [i.code for i in check_page(page(text), None, "en")]
    assert "repetition" in codes


def test_check_page_empty_primary():
    issues = check_page(page(""), page("some real text is present here", "ember"), "en")
    empty = [i for i in issues if i.code == "empty"]
    assert len(empty) == 1
    assert empty[0].score == 1.0


def test_check_page_both_empty_is_not_an_issue():
    assert check_page(page(""), page("", "ember"), "en") == []


@pytest.mark.parametrize(
    "text",
    [
        "this word is bad�word broken in the middle of a sentence here",
        "this sentence has привет mixed into the middle of the text here",
        "some text with a […] placeholder left behind by a model here",
        "some text with a [...] placeholder left behind by a model here",
    ],
)
def test_check_page_suspicious_characters(text):
    codes = [i.code for i in check_page(page(text), None, "en")]
    assert {"suspicious_characters", "unreadable"} & set(codes)


def test_check_page_turkish_text_is_not_suspicious():
    text = "Işık hızı çok büyüktür ve yıldızlar gökyüzünde parıldar her gece"
    assert check_page(page(text), None, "tr") == []


def test_check_page_header_noise_is_not_flagged():
    body = " ".join(f"word{i}" for i in range(40))
    issues = check_page(
        page(f"Running Head 9 {body}"),
        page(body, "ember", header="Running Head", printed_page="9"),
        "en",
    )
    assert issues == []


def test_thresholds_defaults():
    thresholds = Thresholds()
    assert thresholds.min_agreement == 0.80
    assert thresholds.max_gap == 6
    assert thresholds.max_unknown == 0.12
    assert thresholds.min_words == 20
    with pytest.raises(Exception):
        thresholds.min_words = 5  # frozen


# best_reading

def test_best_reading_picks_lowest_score():
    worse = page("bad", engine="glm")
    better = page("good", engine="ember")
    result = best_reading(
        [(worse, [Issue("disagreement", "", 0.8)]), (better, [Issue("unknown_words", "", 0.1)])]
    )
    assert result is better


def test_best_reading_ties_go_to_later_and_empty_raises():
    first = page("one")
    second = page("two", engine="ember")
    result = best_reading(
        [(first, [Issue("repetition", "", 0.5)]), (second, [Issue("empty", "", 0.5)])]
    )
    assert result is second
    with pytest.raises(ValueError):
        best_reading([])


def test_proper_nouns_are_checked_in_their_original_case(monkeypatch):
    seen = []

    def fake_run(args, **kwargs):
        seen.extend(kwargs.get("input", "").split())
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(quality.shutil, "which", lambda name: "/usr/bin/hunspell")
    monkeypatch.setattr(quality.subprocess, "run", fake_run)
    page = PageText(1, "ember", [Block("paragraph", "İstanbul'da Ayşe Irmak ile buluştu. " * 5)])
    check_page(page, None, "tr", Speller("tr"))
    assert {"İstanbul", "Ayşe", "Irmak"} <= set(seen)


def test_dictionary_in_home_is_passed_by_path(monkeypatch, tmp_path):
    folder = tmp_path / ".local" / "share" / "hunspell"
    folder.mkdir(parents=True)
    (folder / "xx_XX.dic").write_text("0")
    monkeypatch.setattr(quality.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(quality.shutil, "which", lambda name: "/usr/bin/hunspell")
    assert Speller("tr", "xx_XX").dictionary == str(folder / "xx_XX")


class KnownWords:
    """A speller that knows exactly the given words."""

    available = True

    def __init__(self, *words):
        self.words = set(words)

    def unknown(self, words):
        return {w for w in words if w not in self.words}


def one(text, engine="ember", **kw):
    return PageText(1, engine, [Block("paragraph", text)], **kw)


def test_dictionary_settles_a_misread_word():
    speller = KnownWords("bir", "böcek", "kovar", "gibi")
    assert find_doubts(one("bir böcek kovar gibi"), one("bir bocek kovar gibi", "glm"), "tr", speller) == []


def test_two_real_words_are_a_doubt():
    speller = KnownWords("kimi", "araştırmacılar", "araştırıcılar", "da")
    page = one("kimi araştırmacılar da")
    doubts = find_doubts(page, one("kimi araştırıcılar da", "glm"), "tr", speller)
    assert [(d.ours, d.theirs) for d in doubts] == [("araştırmacılar", "araştırıcılar")]
    assert apply_answers(page, doubts, {0: "araştırıcılar"}).text == "kimi araştırıcılar da"


def test_a_word_only_the_other_reading_has():
    page = one("onun içmeyişi garip")
    doubts = find_doubts(page, one("onun içki içmeyişi garip", "glm"), "tr", None)
    assert apply_answers(page, doubts, {0: "içki"}).text == "onun içki içmeyişi garip"
    assert apply_answers(page, doubts, {0: ""}).text == page.text


def test_page_furniture_and_superscripts_are_no_doubts():
    page = one("savunmuşlardır38 demek ki", header="KİTABIN ADI", printed_page="22")
    other = one("22 Kitabın Adı savunmuşlardır³⁸ demek ki", "glm")
    assert find_doubts(page, other, "tr", None) == []


def test_several_answers_on_one_line_keep_their_places():
    page = one("bir iki üç dört")
    doubts = find_doubts(page, one("bir İKİZ üç dörtlü", "glm"), "tr", None)
    assert apply_answers(page, doubts, {0: "ikiz", 1: "dörtlü"}).text == "bir ikiz üç dörtlü"


def test_unrelated_answer_is_ignored():
    page = one("bir iki üç")
    doubts = find_doubts(page, one("bir ikı üç", "glm"), "tr", None)
    assert apply_answers(page, doubts, {0: "okunamıyor maalesef"}).text == page.text


def test_single_reading_doubts_unknown_words():
    doubts = find_doubts(one("bir kavruyr üç"), None, "tr", KnownWords("bir", "üç"))
    assert [d.ours for d in doubts] == ["kavruyr"]


def test_line_end_splits_need_no_question():
    speller = KnownWords("bilinmektedir", "bilinmekte", "dir", "kavrıyor", "deki", "Türkiye", "Türkiye'deki")
    whole = one("öyle bilinmektedir Türkiye'deki gibi")
    split = one("öyle bilinmekte dir Türkiye deki gibi", "glm")
    assert find_doubts(whole, split, "tr", speller) == []
    broken = one("eli kav rıyor yine")
    doubts = find_doubts(broken, one("eli kavrıyor yine", "glm"), "tr", speller)
    assert apply_answers(broken, doubts, {}).text == "eli kavrıyor yine"


def test_answer_that_only_spaces_letters_out_is_ignored():
    page = one("ATATÜRK'ÜN düşünce")
    doubts = find_doubts(page, one("ATATURK düşünce", "glm"), "tr", None)
    assert apply_answers(page, doubts, {0: "A T A T Ü R K Ü N"}).text == page.text


def test_word_missing_at_the_start_of_the_page_is_put_back():
    page = one("“yeni başlar her şey")
    doubts = find_doubts(page, one("“Ama yeni başlar her şey", "glm"), "tr", None)
    assert apply_answers(page, doubts, {0: "Ama"}).text == "“Ama yeni başlar her şey"


def test_word_missing_at_the_start_of_a_paragraph_goes_there():
    page = PageText(1, "ember", [Block("paragraph", "Her şey bitti."), Block("paragraph", "yeni başlar gün")])
    other = PageText(1, "glm", [Block("paragraph", "Her şey bitti."), Block("paragraph", "Ama yeni başlar gün")])
    doubts = find_doubts(page, other, "tr", None)
    fixed = apply_answers(page, doubts, {0: "Ama"})
    assert [b.text for b in fixed.blocks] == ["Her şey bitti.", "Ama yeni başlar gün"]


def test_unknown_running_header_is_not_asked_about_as_a_first_word():
    page = one("yeni başlar gün")
    other = PageText(1, "glm", [Block("paragraph", "KARDELEN"), Block("paragraph", "yeni başlar gün")])
    assert find_doubts(page, other, "tr", None) == []


def test_answers_fit_when_the_text_starts_with_spaces():
    page = one("  bir iki üç dört")
    doubts = find_doubts(page, one("bor iki üç dürt", "glm"), "tr", None)
    assert apply_answers(page, doubts, {0: "bor", 1: "dürt"}).text == "bor iki üç dürt"


_OURS = "rüzgar perdeyi usulca kaldırdı ve masadaki mektuplar yere saçıldı kadın onları tek tek toplayıp çekmeceye koydu"
_THEIRS = "liman sabahları balıkçı teknelerinin gürültüsüyle uyanır martılar iskelede bekleşirken çaycı ilk demliği ocağa sürer"


def _around(middle):
    start = " ".join(f"baş{chr(97 + n % 26)}{chr(97 + n // 26)}" for n in range(120))
    end = " ".join(f"son{chr(97 + n % 26)}{chr(97 + n // 26)}" for n in range(120))
    return f"{start} {middle} {end}"


def _paragraphs(*texts, engine="ember"):
    return PageText(1, engine, [Block("paragraph", t) for t in texts])


def test_other_text_of_the_same_length_is_an_issue():
    issues = check_page(_paragraphs(_around(_OURS)), _paragraphs(_around(_THEIRS), engine="glm"), "tr")
    assert [i.code for i in issues] == ["replaced_text"]


def test_bad_spelling_and_other_block_order_are_not_replaced_text():
    plain = _OURS.translate(str.maketrans("ışğçöü", "isgcou"))
    assert check_page(_paragraphs(_around(_OURS)), _paragraphs(_around(plain), engine="glm"), "tr") == []
    ours, theirs = _paragraphs(_around(_OURS), _THEIRS), _paragraphs(_THEIRS, _around(_OURS), engine="glm")
    assert "replaced_text" not in [i.code for i in check_page(ours, theirs, "tr")]


def test_doubt_over_two_blocks_is_split_at_the_border():
    ours = _paragraphs("Akşam eve dondu", "Kapi açıktı.")
    theirs = _paragraphs("Akşam eve döndü Kapı açıktı.", engine="glm")
    doubts = find_doubts(ours, _paragraphs("Akşam eve döndüKapı açıktı.", engine="glm"), "tr", None)
    assert [(d.block, d.ours) for d in doubts] == [(0, "dondu"), (1, "Kapi")]
    assert [(d.block, d.ours) for d in find_doubts(ours, theirs, "tr", None)] == [(0, "dondu"), (1, "Kapi")]


def test_number_that_only_the_other_reading_has_is_doubted():
    ours = _paragraphs("Savaş yılında başladı ve uzun sürdü.")
    theirs = _paragraphs("Savaş 1914 yılında başladı ve uzun sürdü.", engine="glm")
    assert [d.theirs for d in find_doubts(ours, theirs, "tr", None)] == ["1914"]


def test_page_number_and_note_markers_are_not_doubted():
    ours = PageText(1, "ember", [Block("paragraph", "Savaş başladı ve sürdü."), Block("footnote", "3 Aynı eser.")],
                    printed_page="41")
    theirs = _paragraphs("41 Savaş başladı.12 ve sürdü 3", "3 Aynı eser.", engine="glm")
    assert find_doubts(ours, theirs, "tr", None) == []
