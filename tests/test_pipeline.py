"""End to end: a generated PDF, a fake Ember API and a fake local OCR."""

import json
import re
import shutil
import threading
import zipfile

import httpx
import pytest
from PIL import Image

from pdf2epub import cli, pipeline
from pdf2epub.config import Config
from pdf2epub.ember import EmberClient, EmberFatal
from pdf2epub.glm import GlmError, parse_blocks
from pdf2epub.models import Block, PageText
from pdf2epub.pipeline import BudgetExceeded, PageResult, run_book
from pdf2epub.review import finished_pages
from pdf2epub.secrets import Secret

pytestmark = pytest.mark.skipif(shutil.which("pdftoppm") is None, reason="needs poppler")

KEY = "fake-key-do-not-leak"
FILLER = "Eski evin penceresinden sokağa bakan çocuk yağmurun dinmesini bekliyordu ve kimse konuşmuyordu"
TRUE = {
    1: [("heading", "Birinci Bölüm"), ("paragraph", f"{FILLER}. Sonra kapı ağır ağır açıl-")],
    2: [("paragraph", f"dı ve içeri Ayşe girdi. {FILLER}.")],
    3: [("heading", "İkinci Bölüm"), ("paragraph", f"Ertesi sabah güneş çıktı. {FILLER}.")],
}


@pytest.fixture
def pdf(tmp_path):
    pages = [Image.new("L", (300, 400), 200 + n) for n in TRUE]
    path = tmp_path / "örnek kitap.pdf"
    pages[0].save(path, save_all=True, append_images=pages[1:])
    return path


def as_json(blocks):
    return {
        "blocks": [{"type": t, "text": x, "level": int(t == "heading")} for t, x in blocks],
        "header": "", "footer": "", "printed_page": "",
    }


class FakeEmber:
    """Counts requests. `wrong` maps a page to what the first reading returns."""

    word = "Ayşe"

    def __init__(self, wrong=None, arbiter=None, status=None):
        self.wrong, self.arbiter, self.status = wrong or {}, arbiter or {}, status or {}
        self.calls = []
        self._lock = threading.Lock()

    def __call__(self, request):
        assert request.headers["authorization"] == f"Bearer {KEY}"
        text = json.loads(request.content)["messages"][0]["content"][1]["text"]
        page = int(re.search(r"PDF page (\d+)", text).group(1))
        step = "arbitrate" if "First reading" in text else "words" if "Places to check" in text else "read"
        with self._lock:
            self.calls.append((page, step))
        if page in self.status:
            return httpx.Response(self.status[page], json={"error": {"message": f"no {KEY}"}})
        if step == "words":
            n = text.count("⟦?⟧")
            answers = [{"n": i + 1, "text": self.word} for i in range(n)]
            return httpx.Response(200, json={
                "content": [{"type": "text", "text": json.dumps({"answers": answers})}],
                "stop_reason": "end_turn", "usage": {"input_tokens": 100, "output_tokens": 10},
            })
        source = self.arbiter if step == "arbitrate" else self.wrong
        body = as_json(source.get(page, TRUE[page]))
        return httpx.Response(200, json={
            "content": [{"type": "text", "text": json.dumps(body)}],
            "stop_reason": "end_turn",
            "usage": {"input_tokens": 1000, "output_tokens": 500, "cache_read_input_tokens": 100},
        })

    def client(self, config):
        return EmberClient(config, Secret(KEY), http=httpx.Client(transport=httpx.MockTransport(self)), sleep=lambda s: None)


class FakeGlm:
    def __init__(self, wrong=None, fail=()):
        self.wrong, self.fail, self.calls = wrong or {}, fail, []

    def check(self):
        pass

    def read_page(self, image, page):
        assert image.stat().st_size > 0
        self.calls.append(page)
        if page in self.fail:
            raise GlmError("out of memory")
        raw = "\n\n".join(("# " if t == "heading" else "") + x for t, x in self.wrong.get(page, TRUE[page]))
        return PageText(page, "glm", parse_blocks(raw))


def go(pdf, tmp_path, ember=None, glm=None, mode="both", **kw):
    config = Config("tr", mode=mode, dpi=50, ember_workers=3)
    return run_book(
        pdf, tmp_path / "out.epub", config, "Örnek", "Yazar", work_root=tmp_path / "work",
        ember=ember.client(config) if ember else None, glm=glm, **kw,
    )


def book_text(path):
    with zipfile.ZipFile(path) as z:
        return "\n".join(z.read(n).decode() for n in sorted(z.namelist()) if "chap-" in n)


def all_files_text(folder):
    return "".join(p.read_text(errors="replace") for p in folder.rglob("*") if p.is_file())


def test_agreeing_engines_need_one_call_per_page(pdf, tmp_path):
    ember, glm = FakeEmber(), FakeGlm()
    s = go(pdf, tmp_path, ember, glm)
    assert sorted(ember.calls) == [(1, "read"), (2, "read"), (3, "read")]
    assert (s.pages, s.rechecked, s.doubtful) == (3, 0, [])
    assert (s.usage.input, s.usage.output, s.usage.cache_read) == (3000, 1500, 300)
    text = book_text(s.epub)
    assert "ağır ağır açıldı ve içeri Ayşe girdi" in text  # joined across the page break
    assert "<h1>Birinci Bölüm</h1>" in text and "<h1>İkinci Bölüm</h1>" in text


def test_disagreement_is_settled_by_a_second_look(pdf, tmp_path):
    lost = [("paragraph", "dı ve içeri Ayşe girdi.")]
    ember = FakeEmber(wrong={2: lost})
    s = go(pdf, tmp_path, ember, FakeGlm())
    assert ember.calls.count((2, "arbitrate")) == 1
    assert (s.rechecked, s.doubtful) == (1, [])
    assert book_text(s.epub).count(FILLER) == 3


def test_unsettled_page_is_reported_and_the_book_still_finishes(pdf, tmp_path):
    ember = FakeEmber(
        wrong={2: [("paragraph", "Bir iki üç dört beş altı yedi sekiz dokuz on. " * 3)]},
        arbiter={2: [("paragraph", "[…] " + FILLER)]},
    )
    s = go(pdf, tmp_path, ember, FakeGlm())
    assert s.doubtful == [2]
    assert ember.calls.count((2, "arbitrate")) == 2
    assert "PDF sayfası 2" in s.report.read_text()
    assert s.epub.exists()


def test_second_run_pays_nothing(pdf, tmp_path):
    first = go(pdf, tmp_path, FakeEmber(), FakeGlm())
    ember, glm = FakeEmber(), FakeGlm()
    again = go(pdf, tmp_path, ember, glm)
    assert ember.calls == [] and glm.calls == []
    assert again.cost == 0 and again.total_usage == first.total_usage


def test_one_failed_page_falls_back_and_is_retried_next_time(pdf, tmp_path):
    s = go(pdf, tmp_path, FakeEmber(status={3: 400}), FakeGlm())
    assert s.doubtful == [3]
    assert "Ertesi sabah" in book_text(s.epub)
    ember = FakeEmber()
    assert go(pdf, tmp_path, ember, FakeGlm()).doubtful == []
    assert ember.calls == [(3, "read")]


def test_local_ocr_failure_does_not_lose_the_page(pdf, tmp_path):
    s = go(pdf, tmp_path, FakeEmber(), FakeGlm(fail={1}))
    assert s.doubtful == [1]
    assert "Birinci Bölüm" in book_text(s.epub)


def test_bad_key_stops_the_run_without_leaking_it(pdf, tmp_path):
    with pytest.raises(EmberFatal) as e:
        go(pdf, tmp_path, FakeEmber(status={1: 401, 2: 401, 3: 401}), FakeGlm())
    assert KEY not in str(e.value)
    assert KEY not in all_files_text(tmp_path)


def test_key_is_in_no_output_file(pdf, tmp_path):
    go(pdf, tmp_path, FakeEmber(status={2: 400}), FakeGlm())
    assert KEY not in all_files_text(tmp_path)


def test_budget_stops_the_run_and_keeps_finished_pages(pdf, tmp_path):
    with pytest.raises(BudgetExceeded):
        go(pdf, tmp_path, FakeEmber(), FakeGlm(), max_cost=0.0)
    s = go(pdf, tmp_path, FakeEmber(), FakeGlm(), max_cost=1.0)
    assert s.pages == 3


def test_local_mode_sends_nothing(pdf, tmp_path, monkeypatch):
    def forbidden(*a, **k):
        raise AssertionError("local mode touched the key or the Ember client")

    monkeypatch.setattr(cli, "load_ember_key", forbidden)
    monkeypatch.setattr(cli, "EmberClient", forbidden)
    monkeypatch.setattr(cli, "GlmClient", lambda config: FakeGlm())
    out = tmp_path / "yerel.epub"
    code = cli.main([str(pdf), "--lang", "tr", "--mode", "local", "--dpi", "50", "--out", str(out), "--work-dir", str(tmp_path / "w")])
    assert code == 0 and out.exists()


def test_local_mode_refuses_an_ember_client(pdf, tmp_path):
    config = Config("tr", mode="local")
    client = FakeEmber().client(Config("tr"))
    with pytest.raises(ValueError):
        run_book(pdf, tmp_path / "x.epub", config, "T", ember=client, work_root=tmp_path / "w")


def test_page_ranges():
    assert cli.parse_pages("1-3,7") == [1, 2, 3, 7]
    with pytest.raises(cli.argparse.ArgumentTypeError):
        cli.parse_pages("5-2")


def test_work_folder_depends_on_content(pdf, tmp_path):
    a = pipeline.book_dir(tmp_path, pdf, Config("tr"))
    pdf.write_bytes(pdf.read_bytes() + b"\n")
    assert pipeline.book_dir(tmp_path, pdf, Config("tr")) != a


def test_empty_second_look_cannot_erase_a_page(pdf, tmp_path):
    """The local OCR sees nothing and so does the arbiter; the first reading must win."""
    ember = FakeEmber(arbiter={2: []})
    s = go(pdf, tmp_path, ember, FakeGlm(wrong={2: []}))
    assert s.doubtful == [2]
    assert "içeri Ayşe girdi" in book_text(s.epub)


def test_shortened_second_look_needs_confirmation(pdf, tmp_path):
    short = [("paragraph", "dı ve içeri Ayşe girdi.")]
    ember = FakeEmber(arbiter={2: short})
    go(pdf, tmp_path, ember, FakeGlm(wrong={2: short}))
    assert ember.calls.count((2, "arbitrate")) == 2


def test_unrenderable_page_does_not_stop_the_book(pdf, tmp_path, monkeypatch):
    real = pipeline.render_page

    def render(path, page, *rest):
        if page == 2:
            raise pipeline.RenderError("broken page")
        return real(path, page, *rest)

    monkeypatch.setattr(pipeline, "render_page", render)
    s = go(pdf, tmp_path, FakeEmber(), FakeGlm())
    assert s.doubtful == [2] and s.epub.exists()
    assert "render_failed" in s.report.read_text()


def test_damaged_page_image_is_rendered_again(pdf, tmp_path):
    folder = pipeline.book_dir(tmp_path / "work", pdf, Config("tr", dpi=50)) / "pages"
    folder.mkdir(parents=True)
    (folder / "page-0001.jpg").write_bytes(b"\xff\xd8 cut off")
    assert go(pdf, tmp_path, FakeEmber(), FakeGlm()).doubtful == []


def test_no_readable_page_is_an_error(pdf, tmp_path):
    with pytest.raises(pipeline.NothingRead):
        go(pdf, tmp_path, FakeEmber(status={1: 400, 2: 400, 3: 400}), mode="ember")
    assert not (tmp_path / "out.epub").exists()


def test_second_looks_are_not_paid_twice(pdf, tmp_path):
    odd = {1: [("paragraph", "Yağmur yağdı. " + "\ufffd " + FILLER)]}
    go(pdf, tmp_path, FakeEmber(wrong=odd), FakeGlm(fail={1}))
    ember = FakeEmber(wrong=odd)
    go(pdf, tmp_path, ember, FakeGlm(fail={1}))  # local OCR is still down
    assert ember.calls == []


def test_torn_ledger_line_is_tolerated(pdf, tmp_path):
    first = go(pdf, tmp_path, FakeEmber(), FakeGlm())
    ledger = first.report.parent / "usage.jsonl"
    with ledger.open("a") as f:
        f.write('{"page": 1, "st')
    assert go(pdf, tmp_path, FakeEmber(), FakeGlm()).total_usage == first.total_usage


def test_budget_counts_requests_in_flight(pdf, tmp_path):
    ember = FakeEmber()
    one_call = Config("tr").prices.cost(pipeline._PENDING)
    with pytest.raises(BudgetExceeded):
        go(pdf, tmp_path, ember, FakeGlm(), max_cost=one_call * 1.01)
    assert len(ember.calls) <= 1


def test_repeated_page_numbers_are_read_once(pdf, tmp_path):
    ember = FakeEmber()
    assert go(pdf, tmp_path, ember, FakeGlm(), pages=[2, 2, 3]).pages == 2
    assert sorted(ember.calls) == [(2, "read"), (3, "read")]


def test_local_mode_needs_a_local_ollama():
    with pytest.raises(ValueError):
        Config("tr", mode="local", ollama_url="http://example.com:11434")


def test_one_doubtful_word_is_checked_without_rereading_the_page(pdf, tmp_path):
    misread = [("paragraph", TRUE[2][0][1].replace("Ayşe", "Ayşa"))]
    ember = FakeEmber(wrong={2: misread})
    s = go(pdf, tmp_path, ember, FakeGlm())
    assert [c for c in ember.calls if c[0] == 2] == [(2, "read"), (2, "words")]
    assert (s.words_checked, s.rechecked, s.doubtful) == (1, 0, [])
    assert "içeri Ayşe girdi" in book_text(s.epub)
    again = FakeEmber(wrong={2: misread})
    assert go(pdf, tmp_path, again, FakeGlm()).cost == 0


def test_many_doubtful_words_are_all_asked_in_parts(pdf, tmp_path):
    right = [("paragraph", " ".join(f"kelime{chr(97 + i // 26)}{chr(97 + i % 26)} ve sonra bir gün daha geçti" for i in range(70)))]
    off = [("paragraph", right[0][1].replace("kelime", "kelima"))]
    ember = FakeEmber(wrong={2: right})
    s = go(pdf, tmp_path, ember, FakeGlm(wrong={2: off}))
    assert ember.calls.count((2, "words")) == 2
    assert s.words_checked == 70


def test_deleted_cover_picture_is_rendered_again(pdf, tmp_path):
    ember, glm = FakeEmber(), FakeGlm()
    go(pdf, tmp_path, ember, glm)
    (final,) = (tmp_path / "work").rglob("final-both/0001.json")
    data = json.loads(final.read_text())
    data["reading"]["kind"] = "cover"
    final.write_text(json.dumps(data))
    (picture,) = (tmp_path / "work").rglob("page-0001.jpg")
    picture.unlink()
    before = len(ember.calls)
    s = go(pdf, tmp_path, ember, glm)
    assert len(ember.calls) == before
    assert "OEBPS/images/page-0001.jpg" in zipfile.ZipFile(s.epub).namelist()


def test_incomplete_page_writes_partial_then_complete_removes_it(pdf, tmp_path):
    folder = pipeline.book_dir(tmp_path / "work", pdf, Config("tr", dpi=50))
    s = go(pdf, tmp_path, FakeEmber(status={3: 400}), FakeGlm())
    assert s.missed == []
    partial = folder / "partial-both" / "0003.json"
    assert partial.is_file()
    assert not (folder / "final-both" / "0003.json").exists()
    data = json.loads(partial.read_text(encoding="utf-8"))
    assert "Ertesi sabah" in json.dumps(data, ensure_ascii=False)
    again = go(pdf, tmp_path, FakeEmber(), FakeGlm())
    assert again.doubtful == []
    assert (folder / "final-both" / "0003.json").is_file()
    assert not partial.exists()


def test_render_failure_writes_partial_with_engine_none(pdf, tmp_path, monkeypatch):
    real = pipeline.render_page

    def render(path, page, *rest):
        if page == 2:
            raise pipeline.RenderError("broken page")
        return real(path, page, *rest)

    monkeypatch.setattr(pipeline, "render_page", render)
    s = go(pdf, tmp_path, FakeEmber(), FakeGlm())
    assert s.doubtful == [2]
    folder = pipeline.book_dir(tmp_path / "work", pdf, Config("tr", dpi=50))
    partial = folder / "partial-both" / "0002.json"
    assert partial.is_file()
    data = json.loads(partial.read_text(encoding="utf-8"))
    assert data["reading"]["engine"] == "none"
    assert not (folder / "final-both" / "0002.json").exists()


def test_renamed_pdf_keeps_its_folder(tmp_path):
    work = tmp_path / "work"
    config = Config("tr")
    old = tmp_path / "[eski] *kitap?.pdf"
    old.write_bytes(b"%PDF-invented")
    first = pipeline.book_dir(work, old, config)
    assert first.parent.name.startswith("[eski] *kitap?-")
    pipeline.make_book_dir(first)
    renamed = old.rename(tmp_path / "yeni ad.pdf")
    assert pipeline.book_dir(work, renamed, config) == first
    # Several folders: the one that has these settings, else the first in order.
    digest = first.parent.name.rsplit("-", 1)[1]
    other = work / f"A-{digest}"
    other.mkdir()
    assert pipeline.book_dir(work, renamed, config) == first
    english = pipeline.book_dir(work, renamed, Config("en"))
    assert english.parent == other


def test_book_folder_is_private_only_when_created(tmp_path):
    folder = tmp_path / "work" / "kitap-0123456789" / "tr-50dpi-abc"
    pipeline.make_book_dir(folder)
    assert folder.parent.stat().st_mode & 0o777 == 0o700
    folder.parent.chmod(0o755)
    pipeline.make_book_dir(folder)
    assert folder.parent.stat().st_mode & 0o777 == 0o755


def test_run_creates_a_private_book_folder(pdf, tmp_path):
    go(pdf, tmp_path, FakeEmber(), FakeGlm())
    (book,) = (tmp_path / "work").iterdir()
    assert book.stat().st_mode & 0o777 == 0o700


def test_usage_is_recorded_when_saving_the_answer_fails(tmp_path):
    ledger = pipeline.Ledger(tmp_path / "usage.jsonl", Config("tr"), None)

    def dump(answer):
        raise UnicodeEncodeError("utf-8", "\ud835", 0, 1, "surrogates not allowed")

    with pytest.raises(UnicodeEncodeError):
        pipeline.ask_ember(
            ledger, tmp_path / "a.json", 1, "read", lambda: ("yanıt", pipeline.Usage(11, 13)), dump, dict
        )
    assert ledger.run == pipeline.Usage(11, 13)
    assert ledger._pending == 0


def test_bad_answers_are_not_asked_again_beyond_the_limit(pdf, tmp_path):
    calls = []

    def garbled(request):
        calls.append(request)
        return httpx.Response(200, json={
            "content": [{"type": "text", "text": "bozuk"}],
            "stop_reason": "end_turn", "usage": {"input_tokens": 10, "output_tokens": 30000},
        })

    config = Config("tr", dpi=50, ember_workers=1)
    ember = EmberClient(config, Secret(KEY), http=httpx.Client(transport=httpx.MockTransport(garbled)))
    one = config.prices.cost(pipeline._PENDING)
    spent = config.prices.cost(pipeline.Usage(10, 30000))
    # The first page is not asked again, so the second one hits the limit.
    with pytest.raises(BudgetExceeded):
        run_book(
            pdf, tmp_path / "out.epub", config, "Örnek", work_root=tmp_path / "work",
            ember=ember, pages=[1, 2], max_cost=spent + one * 0.5,
        )
    assert len(calls) == 1
    (usage,) = (tmp_path / "work").rglob("usage.jsonl")
    assert json.loads(usage.read_text())["output"] == 30000


def test_huge_old_page_picture_is_rendered_again(pdf, tmp_path, monkeypatch):
    folder = pipeline.book_dir(tmp_path / "work", pdf, Config("tr", dpi=50)) / "pages"
    folder.mkdir(parents=True)
    Image.new("L", (900, 900), 128).save(folder / "page-0001.jpg")
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 300_000)
    s = go(pdf, tmp_path, FakeEmber(), FakeGlm(), pages=[1])
    assert s.doubtful == []


def numbered_book():
    ember = [PageText(n + 10, "ember", [Block("paragraph", f"Sayfa {n} metni.")], printed_page=str(n)) for n in range(1, 6)]
    chapter = PageText(30, "glm", [Block("paragraph", "Yeni bölüm burada başlar.")], printed_page="7", printed_page_at_top=True)
    return ember + [chapter]


def test_chapter_number_at_the_top_of_a_page_is_kept_in_the_book(pdf, tmp_path):
    config = Config("tr", mode="local", dpi=50)
    pipeline._assemble_and_write(
        pdf, tmp_path / "out.epub", config, "Örnek", "Yazar", tmp_path / "folder", numbered_book(), None
    )
    assert "Yeni bölüm burada başlar." in book_text(tmp_path / "out.epub")
    assert ">7<" in book_text(tmp_path / "out.epub")


def test_chapter_number_at_the_top_is_kept_in_finished_pages(tmp_path):
    folder = tmp_path / "folder"
    (folder / "final-local").mkdir(parents=True)
    for page in numbered_book():
        result = PageResult(page)
        (folder / "final-local" / f"{page.page:04d}.json").write_text(json.dumps(result.to_dict()), encoding="utf-8")
    pages = finished_pages(folder, "local", "tr", None)
    assert pages[30].blocks[0] == Block("heading", "7", 1)
    assert pages[30].printed_page == ""
