import json
import time
import zipfile
from types import SimpleNamespace

import pytest

from pdf2epub import corrections
from pdf2epub.config import Config
from pdf2epub.models import Block, PageText
from pdf2epub.pipeline import PageResult, book_dir, rebuild_book, write_json
from pdf2epub.review import epub_pages


def page(number, *texts, kind="text"):
    return PageText(
        number,
        "ember",
        [Block("paragraph", text) for text in texts],
        kind=kind,
    )


def test_find_respects_word_borders():
    text = "söyle söylemek, sonra söyle."
    found = corrections.find(text, "söyle")
    assert [text[start:end] for start, end in found] == ["söyle", "söyle"]
    assert corrections.find("önsöyle söyle", "söyle")[0][0] == 8
    assert corrections.places(page(1, "söylemek söyle ve söylemek"), "söyle") == 1


def test_find_tolerates_whitespace_and_quotes():
    text = "Agnes’ın evi\n\n  büyüktü ve “güzel”  günlerdi."
    assert corrections.find(text, "Agnes'ın evi büyüktü")
    assert corrections.find(text, '"güzel" günlerdi')
    assert corrections.find(text, "  büyüktü   ve ")
    assert corrections.find(text, "") == []
    assert corrections.find(text, "olmayan") == []


def test_apply_replaces_everywhere_literally_without_mutating():
    original = page(17, "yanlis burada ve yanlis yine.", "yanlislik burada kalır.")
    other = page(18, "yanlis öbür sayfada.")
    replacement = r"$1 \1 \\d"
    result = corrections.apply(
        [original, other],
        [{"page": 17, "wrong": "yanlis", "replacement": replacement}],
    )
    assert result[0].blocks[0].text == f"{replacement} burada ve {replacement} yine."
    assert result[0].blocks[1].text == "yanlislik burada kalır."
    assert result[1].blocks[0].text == "yanlis öbür sayfada."
    assert original.blocks[0].text == "yanlis burada ve yanlis yine."
    assert result[0] is not original
    assert result[0].blocks[0] is not original.blocks[0]


def test_apply_uses_list_order_and_places_counts_blocks():
    source = page(1, "aaa", "bbb aaa")
    assert corrections.places(source, "aaa") == 2
    result = corrections.apply(
        [source],
        [
            {"page": 1, "wrong": "aaa", "replacement": "bbb"},
            {"page": 1, "wrong": "bbb", "replacement": "ccc"},
        ],
    )
    assert [block.text for block in result[0].blocks] == ["ccc", "ccc ccc"]


def test_apply_reporting_reports_missed_items_and_apply_hides_them():
    source = page(1, "yanlis burada ve yanlis yine.")
    items = [
        {"page": 1, "wrong": "yanlis", "replacement": "doğru"},
        {"page": 1, "wrong": "olmayan", "replacement": "yok"},
        {"page": 9, "wrong": "yanlis", "replacement": "doğru"},
    ]
    result, missed = corrections.apply_reporting([source], items)
    assert result[0].blocks[0].text == "doğru burada ve doğru yine."
    assert missed == [
        {"page": 1, "wrong": "olmayan", "replacement": "yok"},
        {"page": 9, "wrong": "yanlis", "replacement": "doğru"},
    ]
    plain = corrections.apply([source], items)
    assert isinstance(plain, list) and plain[0].blocks[0].text == result[0].blocks[0].text


def test_apply_reporting_keeps_list_order_for_a_chain():
    source = page(1, "A burada.")
    result, missed = corrections.apply_reporting(
        [source],
        [
            {"page": 1, "wrong": "A", "replacement": "B"},
            {"page": 1, "wrong": "B", "replacement": "C"},
        ],
    )
    assert result[0].blocks[0].text == "C burada."
    assert missed == []


def test_replacements_path_and_clean_rules(tmp_path):
    assert corrections.replacements_path(tmp_path, "local") == tmp_path / "replacements-local.json"
    data = {
        "rules": [
            {"find": "a", "replace": "b"},
            {"find": "  ", "replace": "b"},
            {"find": "a", "replace": ""},
            {"find": 3, "replace": "b"},
            {"find": "a"},
            "bozuk",
            {"find": "c", "replace": "d"},
        ]
    }
    assert corrections.clean_rules(data) == [
        {"find": "a", "replace": "b"},
        {"find": "c", "replace": "d"},
    ]
    assert corrections.clean_rules(None) == []
    assert corrections.clean_rules({}) == []


def test_apply_rules_counts_order_apostrophe_and_no_mutation():
    source = page(1, "Agnes’ın evi ve Agnes’ın kitabı.", "aaa bbb yanlislik")
    result, counts = corrections.apply_rules(
        [source],
        [
            {"find": "Agnes'ın", "replace": "Agnes'in"},
            {"find": "aaa", "replace": "bbb"},
            {"find": "bbb", "replace": "ccc"},
            {"find": "yanlis", "replace": "doğru"},
        ],
    )
    assert result[0].blocks[0].text == "Agnes’in evi ve Agnes’in kitabı."
    assert result[0].blocks[1].text == "ccc ccc yanlislik"
    assert counts == [2, 1, 2, 0]
    assert source.blocks[0].text == "Agnes’ın evi ve Agnes’ın kitabı."
    assert source.blocks[1].text == "aaa bbb yanlislik"
    assert result[0] is not source
    assert result[0].blocks[0] is not source.blocks[0]


def test_apply_rules_keeps_the_matched_apostrophe_ascii():
    source = page(1, "Agnes'ın evi büyüktü.")
    result, counts = corrections.apply_rules(
        [source], [{"find": "Agnes’ın", "replace": "Agnes’in"}]
    )
    assert result[0].blocks[0].text == "Agnes'in evi büyüktü."
    assert counts == [1]


def test_search_counts_pages_and_samples():
    long_before = "x " * 30
    first = page(2, f"{long_before}hedef burada ve hedef yine.")
    second = page(5, "hedef ikinci sayfada.")
    found = corrections.search([first, second], "hedef")
    assert found["count"] == 3
    assert found["pages"] == [2, 5]
    assert len(found["samples"]) == 3
    assert found["samples"][0]["page"] == 2
    assert found["samples"][0]["match"] == "hedef"
    assert len(found["samples"][0]["before"]) == 40
    assert found["samples"][0]["before"].endswith("x ")
    assert found["samples"][0]["after"].startswith(" burada")
    assert corrections.search([first], "olmayan") == {"count": 0, "pages": [], "samples": []}


def test_apply_all_finding_quoted_before_a_rule():
    source = page(1, "yanlis burada.")
    result, missed = corrections.apply_all(
        [source],
        [{"page": 1, "wrong": "yanlis", "replacement": "doğru"}],
        [{"find": "yanlis", "replace": "hatali"}],
    )
    assert result[0].blocks[0].text == "doğru burada."
    assert missed == []


def test_apply_all_finding_quoted_after_a_rule():
    source = page(1, "yanlis burada.")
    result, missed = corrections.apply_all(
        [source],
        [{"page": 1, "wrong": "hatali", "replacement": "doğru"}],
        [{"find": "yanlis", "replace": "hatali"}],
    )
    assert result[0].blocks[0].text == "doğru burada."
    assert missed == []


def test_apply_all_missed_and_no_rules():
    source = page(1, "yanlis burada.")
    items = [
        {"page": 1, "wrong": "yanlis", "replacement": "doğru"},
        {"page": 1, "wrong": "olmayan", "replacement": "yok"},
    ]
    plain, plain_missed = corrections.apply_reporting([source], items)
    result, missed = corrections.apply_all([source], items, [])
    assert result[0].blocks[0].text == plain[0].blocks[0].text == "doğru burada."
    assert missed == plain_missed == [{"page": 1, "wrong": "olmayan", "replacement": "yok"}]
    result, missed = corrections.apply_all(
        [source], items, [{"find": "yanlis", "replace": "hatali"}]
    )
    assert missed == [{"page": 1, "wrong": "olmayan", "replacement": "yok"}]


def _suggestion_pages(*texts):
    return [page(number, text) for number, text in enumerate(texts, 1)]


def _spellings(pages):
    return [[(s["text"], s["count"]) for s in group["spellings"]] for group in corrections.suffix_groups(pages)]


def test_suffix_groups_list_the_frequent_spelling_first():
    pages = _suggestion_pages("Agnes’ın " * 12 + "Agnes’in " * 3, "Agnes'in yine geldi.")
    assert _spellings(pages) == [[("Agnes’ın", 12), ("Agnes’in", 4)]]
    rare = corrections.suffix_groups(pages)[0]["spellings"][1]
    assert rare["pages"] == [1, 2] and rare["samples"][0]["match"] == "Agnes’in"
    assert {k: rare[k] for k in ("count", "pages", "samples")} == corrections.search(pages, "Agnes’in")


def test_suffix_groups_need_no_majority():
    assert _spellings(_suggestion_pages("Descartes’in ve Descartes’ın.")) == [[("Descartes’in", 1), ("Descartes’ın", 1)]]
    assert _spellings(_suggestion_pages("Ali’la Ali’le Ali’le Can’ün Can’un Can’ün")) == [
        [("Ali’le", 2), ("Ali’la", 1)], [("Can’ün", 2), ("Can’un", 1)]]


def test_suffix_groups_ignore_other_suffixes_and_longer_words():
    assert _spellings(_suggestion_pages("Ali’nin Ali’ye Ali’ın xAli’nun Ali’NUN Ali’nun’u ali’nin ali’nun")) == []


def test_suffix_groups_put_the_most_places_first():
    pages = _suggestion_pages("Agnes’in " + "Agnes’ın " * 9 + "Zeynep’in " * 2 + "Zeynep’ın " * 9)
    assert [group[1][0] for group in _spellings(pages)] == ["Zeynep’in", "Agnes’in"]


def _bbox(words):
    body = "".join(
        f'<word xMin="{x0}" yMin="{y0}" xMax="{x1}" yMax="{y1}">{text}</word>'
        for x0, y0, x1, y1, text in words
    )
    return f'<html><body><page width="600" height="800">{body}</page></body></html>'


def test_locate_matches_printed_word_in_text_layer(tmp_path, monkeypatch):
    calls = []

    def fake_run(args, **kwargs):
        calls.append((args, kwargs))
        output = _bbox(
            [
                (10, 100, 60, 120, "bir"),
                (200, 300, 250, 330, "dogru"),
                (260, 300, 320, 330, "kelime"),
            ]
        )
        return SimpleNamespace(returncode=0, stdout=output, stderr="")

    monkeypatch.setattr(corrections.subprocess, "run", fake_run)
    pdf = tmp_path / "kitap.pdf"
    pdf.write_bytes(b"%PDF-fake")
    box = corrections.locate(pdf, 2, "yanlis kelime burada", "yanlis", "doğru")
    assert calls[0][0] == [
        "pdftotext", "-bbox", "-f", "2", "-l", "2", str(pdf.resolve()), "-"
    ]
    assert calls[0][1]["timeout"] == 20
    assert box == pytest.approx(
        (200 / 600 - 0.12, (300 - 0.9 * 30) / 800, 250 / 600 + 0.12, (330 + 0.9 * 30) / 800)
    )


def test_locate_joins_letter_spaced_words_and_uses_first_line(tmp_path, monkeypatch):
    def fake_run(args, **kwargs):
        words = [
            (10 + n * 12, 10, 20 + n * 12, 30, letter)
            for n, letter in enumerate("doğru")
        ]
        words.append((10, 200, 70, 220, "devamı"))
        return SimpleNamespace(returncode=0, stdout=_bbox(words), stderr="")

    monkeypatch.setattr(corrections.subprocess, "run", fake_run)
    box = corrections.locate(tmp_path / "k.pdf", 1, "yanlis devamı", "yanlis", "doğru devamı")
    assert box[0] < 0.1
    assert box[1] == pytest.approx(max(0.0, (10 - 0.9 * 20) / 800))
    assert box[3] == pytest.approx((30 + 0.9 * 20) / 800)


def test_locate_fallback_estimates_from_text_position(tmp_path, monkeypatch):
    monkeypatch.setattr(
        corrections.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=1, stdout="", stderr="yok"),
    )
    text = "bir iki üç dört beş yanlis kelime sonda"
    start = text.index("yanlis")
    center = 0.08 + start / len(text) * 0.84
    box = corrections.locate(tmp_path / "k.pdf", 1, text, "yanlis", "doğru")
    assert box == pytest.approx((0.0, center - 0.08, 1.0, center + 0.08))


def _write_finals(work, pdf, config, texts, kinds=None):
    folder = book_dir(work, pdf, config)
    for page_number, text in texts.items():
        kind = (kinds or {}).get(page_number, "text")
        result = PageResult(page(page_number, text, kind=kind))
        write_json(folder / f"final-{config.mode}" / f"{page_number:04d}.json", result.to_dict())
    return folder


def _epub_text(path):
    with zipfile.ZipFile(path) as archive:
        return "\n".join(
            archive.read(name).decode("utf-8")
            for name in archive.namelist()
            if "chap-" in name
        )


def test_rebuild_applies_corrections_without_any_engine(tmp_path, monkeypatch):
    pdf = tmp_path / "kitap.pdf"
    pdf.write_bytes(b"%PDF-fake")
    config = Config("tr", mode="local", dpi=50)
    work = tmp_path / "work"
    folder = _write_finals(
        work, pdf, config, {1: "yanlis bir ve yanlis iki.", 2: "Sıradan bir sayfa metni burada."}
    )
    write_json(
        folder / "corrections-local.json",
        {"items": [{"page": 1, "wrong": "yanlis", "replacement": "doğru"}]},
    )

    def forbidden(*args, **kwargs):
        raise AssertionError("rebuild called an engine")

    monkeypatch.setattr("pdf2epub.pipeline.EmberClient", forbidden)
    monkeypatch.setattr("pdf2epub.pipeline.GlmClient", forbidden)
    monkeypatch.setattr("pdf2epub.pipeline.page_count", forbidden)
    out = tmp_path / "out.epub"
    rebuild_book(
        pdf, out, config, "Kitap", "Yazar", work_root=work, pages=[1, 2], speller=None
    )
    text = _epub_text(out)
    assert "doğru bir ve doğru iki" in text
    assert "yanlis" not in text
    assert not (folder / "report-local.md").exists()


def test_rebuild_keeps_a_part_number_saved_as_a_blank_page(tmp_path):
    pdf = tmp_path / "kitap.pdf"
    pdf.write_bytes(b"%PDF-fake")
    config = Config("tr", dpi=50)
    work = tmp_path / "work"
    folder = _write_finals(work, pdf, config, {1: "Önceki bölümün son cümlesi.", 3: "Yeni kısmın ilk cümlesi."})
    part = PageText(2, "ember", [Block("heading", "I", 1)], kind="blank")
    write_json(folder / "final-both" / "0002.json", PageResult(part).to_dict())
    write_json(folder / "final-both" / "0004.json", PageResult(PageText(4, "ember", [], kind="blank")).to_dict())
    out = tmp_path / "out.epub"
    rebuild_book(pdf, out, config, "Kitap", work_root=work)
    with zipfile.ZipFile(out) as archive:
        assert ">I</a>" in archive.read("OEBPS/nav.xhtml").decode("utf-8")
    shown, _, _ = epub_pages(folder, "both", "tr", None, [], None)
    assert [p.page for p in shown if p.blocks] == [1, 2, 3]


def test_rebuild_missing_finals_raises_and_keeps_old_epub(tmp_path):
    pdf = tmp_path / "kitap.pdf"
    pdf.write_bytes(b"%PDF-fake")
    config = Config("tr", mode="local", dpi=50)
    work = tmp_path / "work"
    _write_finals(work, pdf, config, {1: "Yalnız bir sayfa metni burada var."})
    out = tmp_path / "eski.epub"
    out.write_bytes(b"eski epub")
    with pytest.raises(ValueError) as excinfo:
        rebuild_book(pdf, out, config, "Kitap", work_root=work, pages=[1, 2], speller=None)
    assert str(excinfo.value) == "1 sayfa eksik; önce kitabı yeniden dönüştürün."
    assert out.read_bytes() == b"eski epub"


def test_rebuild_ignores_corrupt_final_and_reports_count(tmp_path):
    pdf = tmp_path / "kitap.pdf"
    pdf.write_bytes(b"%PDF-fake")
    config = Config("tr", mode="local", dpi=50)
    folder = _write_finals(tmp_path / "work", pdf, config, {1: "Metin"})
    (folder / "final-local" / "0002.json").write_text("{bozuk", encoding="utf-8")
    with pytest.raises(ValueError, match="1 sayfa eksik"):
        rebuild_book(
            pdf, tmp_path / "o.epub", config, "K", work_root=tmp_path / "work", pages=[1, 2], speller=None
        )
    assert json.loads((folder / "final-local" / "0001.json").read_text())["reading"]["page"] == 1


def test_rebuild_uses_partial_page_and_returns_missed_items(tmp_path):
    pdf = tmp_path / "kitap.pdf"
    pdf.write_bytes(b"%PDF-fake")
    config = Config("tr", mode="local", dpi=50)
    work = tmp_path / "work"
    folder = _write_finals(work, pdf, config, {1: "yanlis bir sayfa metni burada var."})
    partial = PageResult(page(2, "ikinci sayfanın metni burada duruyor."))
    write_json(folder / "partial-local" / "0002.json", partial.to_dict())
    write_json(
        folder / "corrections-local.json",
        {
            "items": [
                {"page": 1, "wrong": "yanlis", "replacement": "doğru"},
                {"page": 2, "wrong": "olmayan", "replacement": "yok"},
            ]
        },
    )
    out = tmp_path / "out.epub"
    missed = rebuild_book(
        pdf, out, config, "Kitap", "Yazar", work_root=work, pages=[1, 2], speller=None
    )
    assert missed == [{"page": 2, "wrong": "olmayan", "replacement": "yok"}]
    text = _epub_text(out)
    assert "doğru bir sayfa" in text
    assert "ikinci sayfanın metni" in text


def test_rebuild_writes_rules_and_works_without_them(tmp_path):
    pdf = tmp_path / "kitap.pdf"
    pdf.write_bytes(b"%PDF-fake")
    config = Config("tr", mode="local", dpi=50)
    work = tmp_path / "work"
    folder = _write_finals(
        work, pdf, config, {1: "Agnes’in evi ve yanlis bir söz burada.", 2: "Sıradan metin burada."}
    )
    out = tmp_path / "out.epub"
    rebuild_book(pdf, out, config, "Kitap", "Yazar", work_root=work, pages=[1, 2], speller=None)
    assert "Agnes’in evi" in _epub_text(out)

    write_json(
        folder / "corrections-local.json",
        {"items": [{"page": 1, "wrong": "yanlis", "replacement": "doğru"}]},
    )
    write_json(
        folder / "replacements-local.json",
        {"rules": [{"find": "Agnes’in", "replace": "Agnes'ın"}]},
    )
    rebuild_book(pdf, out, config, "Kitap", "Yazar", work_root=work, pages=[1, 2], speller=None)
    text = _epub_text(out)
    assert "Agnes’ın evi ve doğru bir söz" in text


def test_finished_pages_rules_flag(tmp_path):
    from pdf2epub.review import finished_pages

    pdf = tmp_path / "kitap.pdf"
    pdf.write_bytes(b"%PDF-fake")
    config = Config("tr", mode="local", dpi=50)
    folder = _write_finals(tmp_path / "work", pdf, config, {1: "yanlis bir söz burada var."})
    write_json(
        folder / "corrections-local.json",
        {"items": [{"page": 1, "wrong": "yanlis", "replacement": "doğru"}]},
    )
    write_json(
        folder / "replacements-local.json",
        {"rules": [{"find": "söz", "replace": "laf"}]},
    )
    assert finished_pages(folder, "local", "tr", None)[1].text == "doğru bir laf burada var."
    assert finished_pages(folder, "local", "tr", None, rules=False)[1].text.startswith("doğru bir söz")


def test_a_rule_leaves_the_corrected_place_and_changes_the_others():
    pages = [page(1, "Selim’ın evi, Selim’in bahçesi."), page(2, "Selim’in kapısı.")]
    items = [{"page": 1, "wrong": "Selim’ın evi", "replacement": "Selim’in küçük evi"}]
    rules = [{"find": "Selim’in", "replace": "Selim’ın"}]
    result, missed, counts, kept = corrections.apply_marked(pages, items, rules)
    assert [p.blocks[0].text for p in result] == ["Selim’in küçük evi, Selim’ın bahçesi.", "Selim’ın kapısı."]
    assert missed == []
    assert sum(counts[0].values()) == 2
    assert corrections.search(result, "Selim’in", kept)["count"] == 0
    assert corrections.suffix_groups(result, kept) == []


def test_kept_places_move_with_later_edits_in_the_block():
    pages = [page(1, "Ada dedi, Selim’in evi, ada sustu.")]
    items = [{"page": 1, "wrong": "Selim’in", "replacement": "Selim’in"}]
    rules = [
        {"find": "Ada", "replace": "Uzunca bir ada"},
        {"find": "dedi", "replace": "d"},
        {"find": "Selim’in", "replace": "Selim’ın"},
    ]
    result, _missed, counts, kept = corrections.apply_marked(pages, items, rules)
    text = result[0].blocks[0].text
    assert text == "Uzunca bir ada d, Selim’in evi, ada sustu."
    ((start, end),) = kept[(1, 0)]
    assert text[start:end] == "Selim’in"
    assert sum(counts[2].values()) == 0


def test_a_correction_of_text_a_rule_wrote_is_not_counted_for_the_rule():
    pages = [page(1, "Selim’in evi ve Selim’in bahçesi.")]
    items = [{"page": 1, "wrong": "Selim’ın evi", "replacement": "Selim’in evi"}]
    result, missed, counts, _kept = corrections.apply_marked(pages, items, [{"find": "Selim’in", "replace": "Selim’ın"}])
    assert result[0].blocks[0].text == "Selim’in evi ve Selim’ın bahçesi."
    assert missed == []
    assert sum(counts[0].values()) == 1


def test_suffix_words_with_very_long_letter_runs():
    started = time.monotonic()
    assert corrections.suffix_groups([page(1, "a" * 40_000)]) == []
    assert time.monotonic() - started < 3
    long = "A" + "a" * 70
    assert corrections.suffix_groups([page(1, f"{long}’in ve {long}’ın.")]) == []


def test_a_correction_protects_only_the_words_it_changed():
    rule = [{"find": "Agnes’in", "replace": "Agnes’ın"}]
    source = page(1, "Dün Agnes’in kızı yanlis bir söz etti, Agnes’in evi uzak.")
    item = {"page": 1, "wrong": "Agnes’in kızı yanlis bir söz", "replacement": "Agnes’in kızı doğru bir söz"}
    result, missed = corrections.apply_all([source], [item], rule)
    assert result[0].blocks[0].text == "Dün Agnes’ın kızı doğru bir söz etti, Agnes’ın evi uzak."
    assert missed == []
    same = {"page": 1, "wrong": "Agnes’in kızı", "replacement": "Agnes’in kızı"}
    result, _ = corrections.apply_all([source], [same], rule)
    assert result[0].blocks[0].text == "Dün Agnes’in kızı yanlis bir söz etti, Agnes’ın evi uzak."


@pytest.mark.parametrize("old, new", [("a b c", "a c"), ("a c", "a b c"), ("dik", "dik dik"), ("dik dik", "dik"), ("a a", "a"), ("x y", "z"), ("a b a", "a a")])
def test_words_added_or_removed_by_a_correction(old, new):
    result = corrections.apply([page(1, f"ön {old} son")], [{"page": 1, "wrong": old, "replacement": new}])
    assert result[0].blocks[0].text == f"ön {new} son"
