"""Reviewing a finished conversion: a fake Ember and a generated PDF."""

import hashlib
import json
import random
import re
import shutil
import threading

import httpx
import pytest
from PIL import Image

from pdf2epub.config import Config
from pdf2epub.ember import REVIEW_PROMPT, EmberClient, EmberError, EmberFatal
from pdf2epub.models import Block, PageText, Usage
from pdf2epub.pipeline import BudgetExceeded, PageResult, book_dir, write_json
from pdf2epub.review import answer_path, choose_pages, finished_pages, review_prompt, run_review
from pdf2epub.secrets import Secret

pytestmark = pytest.mark.skipif(shutil.which("pdftoppm") is None, reason="needs poppler")

KEY = "fake-key-do-not-leak"
TEXTS = {
    1: "Ayşe sabah erkenden kalktı ve pencereyi açtı sonra bahçeye çıktı.",
    2: "Kitabı raftan aldı ve sayfaları tek tek çevirerek dikkatle okumaya başladı.",
    3: "Yağmur dinmişti ve sokaklar sessizdi kimse dışarı çıkmak istemiyordu.",
    4: "Gece geç saatte evine dönen adam kapının önünde durdu ve anahtarını aradı.",
}


@pytest.fixture
def pdf(tmp_path):
    pages = [Image.new("L", (300, 400), 180 + n * 10) for n in range(4)]
    path = tmp_path / "örnek kitap.pdf"
    pages[0].save(path, save_all=True, append_images=pages[1:])
    return path


def words(text):
    return len(re.findall(r"\w+", text))


def write_finished(tmp_path, pdf, config, specs):
    folder = book_dir(tmp_path / "work", pdf, config)
    for page, kind, text in specs:
        blocks = [Block("paragraph", text)] if text else []
        result = PageResult(PageText(page, "ember", blocks, kind=kind))
        write_json(folder / f"final-{config.mode}" / f"{page:04d}.json", result.to_dict())
    return folder


def config(**kw):
    return Config("tr", **{"mode": "both", "dpi": 50, "ember_workers": 2, **kw})


def go(tmp_path, pdf, reviewer, specs=None, **kw):
    cfg = config()
    write_finished(tmp_path, pdf, cfg, specs or [(n, "text", t) for n, t in TEXTS.items()])
    return run_review(pdf, cfg, reviewer, None, work_root=tmp_path / "work", **kw)


class FakeReviewer:
    """A small fake with review() and stop, like the real client."""

    def __init__(self, by_page=None, fail=(), fatal=()):
        self.by_page = by_page or {}
        self.fail, self.fatal = set(fail), set(fatal)
        self.calls = []
        self.stop = threading.Event()
        self._lock = threading.Lock()

    def review(self, image_b64, media_type, page, text, *, may_retry=None):
        with self._lock:
            self.calls.append((page, text))
        assert image_b64 and media_type == "image/jpeg"
        if page in self.fatal:
            raise EmberFatal(f"fatal on page {page}", Usage(input=3))
        if page in self.fail:
            raise EmberError(f"boom on page {page}", Usage(input=7))
        return json.loads(json.dumps(self.by_page.get(page, []))), Usage(
            input=100, output=10, cache_read=5
        )


def test_finished_pages_leaves_out_picture_and_skipped_kinds(pdf, tmp_path):
    cfg = config()
    specs = [
        (1, "text", TEXTS[1]),
        (2, "blank", TEXTS[2]),
        (3, "contents", TEXTS[3]),
        (4, "cover", TEXTS[4]),
        (5, "image", TEXTS[1]),
        (6, "text", ""),
        (7, "title", TEXTS[2]),
    ]
    folder = write_finished(tmp_path, pdf, cfg, specs)
    pages = finished_pages(folder, cfg.mode, cfg.language, None)
    assert sorted(pages) == [1, 7]
    assert pages[1].text == TEXTS[1]


def test_finished_pages_uses_partial_when_final_is_missing(pdf, tmp_path):
    cfg = config()
    folder = write_finished(tmp_path, pdf, cfg, [(1, "text", TEXTS[1])])
    partial = PageResult(PageText(2, "ember", [Block("paragraph", TEXTS[2])]))
    write_json(folder / "partial-both" / "0002.json", partial.to_dict())
    blank_partial = PageResult(PageText(3, "ember", [Block("paragraph", TEXTS[3])], kind="blank"))
    write_json(folder / "partial-both" / "0003.json", blank_partial.to_dict())
    pages = finished_pages(folder, cfg.mode, cfg.language, None)
    assert sorted(pages) == [1, 2]
    assert pages[2].text == TEXTS[2]


def test_answer_path_is_the_cache_name_used_by_run_review(pdf, tmp_path):
    folder = tmp_path / "book"
    text = TEXTS[1]
    key = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
    assert answer_path(folder, 1, text) == folder / "review" / f"0001-{key}.json"
    s = go(tmp_path, pdf, FakeReviewer())
    for page_number, page_text in TEXTS.items():
        assert answer_path(s.report.parent, page_number, page_text).is_file()


def test_choose_pages_is_repeatable():
    pages = list(range(1, 21))
    assert choose_pages(pages, 0) == pages
    assert choose_pages(pages, 5) == choose_pages(pages, 5)
    assert choose_pages(pages, 5) == sorted(random.Random(0).sample(pages, 5))
    assert choose_pages(pages, 99) == pages


def test_rates_and_report_contents(pdf, tmp_path):
    by_page = {
        3: [{"wrong": "sokaklar sessizdi", "printed": "sokaklar boştu", "kind": "word"}],
    }
    reviewer = FakeReviewer(by_page)
    s = go(tmp_path, pdf, reviewer)
    total_words = sum(words(t) for t in TEXTS.values())
    assert (s.checked, s.clean, s.failed, s.words) == (4, 3, [], total_words)
    assert s.page_rate == pytest.approx(3 / 4)
    assert s.word_rate == pytest.approx(1 - 1 / total_words)
    assert [(f.page, f.wrong, f.printed, f.kind) for f in s.findings] == [
        (3, "sokaklar sessizdi", "sokaklar boştu", "word")
    ]
    assert s.usage == Usage(input=400, output=40, cache_read=20)
    assert s.cost == pytest.approx(config().prices.cost(s.usage))
    assert s.report.exists()
    report = s.report.read_text(encoding="utf-8")
    assert report.startswith("# Denetim raporu: örnek kitap.pdf")
    assert "## Özet" in report
    assert "- denetleyen: Ember" in report
    assert "- denetlenen sayfa: 4" in report
    assert "- hatasız sayfa: 3" in report
    assert "- başarı oranı (sayfa): %75,00" in report
    assert f"- tahmini kelime doğruluğu: %{s.word_rate * 100:.2f}".replace(".", ",") in report
    assert "- bulunan olası hata: 1" in report
    assert "- denetlenemeyen sayfa: 0" in report
    assert "| PDF sayfası | EPUB'daki | Basılı olan | Tür |" in report
    assert "| 3 | sokaklar sessizdi | sokaklar boştu | kelime |" in report
    assert "1-2, 4" in report
    assert "## Denetlenemeyen sayfalar" not in report
    assert "## Token kullanımı ve tahmini maliyet" in report
    assert "input 400" in report and "output 40" in report and "cache okuma 20" in report
    assert "$" in report
    assert "yapay zekâ" in report.rstrip().splitlines()[-1]
    assert "görüntüsüyle" in report.rstrip().splitlines()[-1]


def test_verification_drops_invented_equal_and_duplicate_errors(pdf, tmp_path):
    text = "Agnes’ın evi büyüktü ve bahçesi çiçeklerle doluydu her mevsim."
    valid = {"wrong": "Agnes'ın evi", "printed": "Agnes'in evi", "kind": "word"}
    by_page = {
        1: [
            {"wrong": "olmayan kelimeler burada", "printed": "başka şeyler", "kind": "word"},
            {"wrong": "bahçesi çiçeklerle", "printed": "bahçesi   çiçeklerle", "kind": "word"},
            valid,
            dict(valid),
            "not a dict",
            {"wrong": 3, "printed": "x", "kind": "word"},
        ]
    }
    specs = [(1, "text", text)] + [(n, "text", TEXTS[n]) for n in (2, 3, 4)]
    s = go(tmp_path, pdf, FakeReviewer(by_page), specs=specs)
    assert [(f.page, f.wrong, f.printed, f.kind) for f in s.findings] == [
        (1, "Agnes'ın evi", "Agnes'in evi", "mark")
    ]
    assert s.clean == 4


def test_one_failing_page_is_reported_and_others_are_checked(pdf, tmp_path):
    reviewer = FakeReviewer(fail={2})
    s = go(tmp_path, pdf, reviewer)
    assert (s.checked, s.clean, s.failed) == (3, 3, [2])
    assert s.words == words(TEXTS[1]) + words(TEXTS[3]) + words(TEXTS[4])
    assert s.page_rate == 1.0
    report = s.report.read_text(encoding="utf-8")
    assert "## Denetlenemeyen sayfalar" in report
    assert "PDF sayfası 2" in report and "boom on page 2" in report
    assert "- denetlenemeyen sayfa: 1" in report


def test_rerun_costs_nothing(pdf, tmp_path):
    by_page = {1: [{"wrong": "pencereyi açtı", "printed": "pencereyi kapattı", "kind": "word"}]}
    first = go(tmp_path, pdf, FakeReviewer(by_page))
    reviewer = FakeReviewer({1: [{"wrong": "x y z", "printed": "a b c", "kind": "word"}]})
    cfg = config()
    again = run_review(pdf, cfg, reviewer, None, work_root=tmp_path / "work")
    assert reviewer.calls == []
    assert again.usage == Usage() and again.cost == 0
    assert again.findings == first.findings
    cached = sorted(first.report.parent.glob("review/*.json"))
    assert len(cached) == 4
    assert json.loads(cached[0].read_text())["errors"] == by_page[1]


def test_budget_stops_the_run(pdf, tmp_path):
    cfg = config(ember_workers=1)
    write_finished(tmp_path, pdf, cfg, [(1, "text", TEXTS[1])])
    reviewer = FakeReviewer()
    with pytest.raises(BudgetExceeded):
        run_review(pdf, cfg, reviewer, None, work_root=tmp_path / "work", max_cost=0.0)
    assert reviewer.calls == []


def test_fatal_error_stops_the_run_and_sets_stop(pdf, tmp_path):
    cfg = config(ember_workers=1)
    write_finished(tmp_path, pdf, cfg, [(1, "text", TEXTS[1]), (2, "text", TEXTS[2])])
    reviewer = FakeReviewer(fatal={1})
    with pytest.raises(EmberFatal):
        run_review(pdf, cfg, reviewer, None, work_root=tmp_path / "work")
    assert reviewer.stop.is_set()


def test_progress_exception_stops_the_run(pdf, tmp_path):
    reviewer = FakeReviewer()

    def progress(done, total, review):
        raise RuntimeError("stop here")

    with pytest.raises(RuntimeError, match="stop here"):
        go(tmp_path, pdf, reviewer, progress=progress)
    assert reviewer.stop.is_set()


def test_sample_checks_only_the_chosen_pages(pdf, tmp_path):
    reviewer = FakeReviewer()
    s = go(tmp_path, pdf, reviewer, sample=2)
    assert s.checked == 2
    assert sorted(p for p, _ in reviewer.calls) == choose_pages(sorted(TEXTS), 2)


def test_no_finished_pages_is_a_turkish_error(pdf, tmp_path):
    with pytest.raises(ValueError) as excinfo:
        run_review(pdf, config(), FakeReviewer(), None, work_root=tmp_path / "work")
    assert "sayfa" in str(excinfo.value)


def test_local_mode_finished_pages_can_be_reviewed(pdf, tmp_path):
    cfg = Config("tr", mode="local", dpi=50, ember_workers=1)
    write_finished(tmp_path, pdf, cfg, [(1, "text", TEXTS[1])])
    reviewer = FakeReviewer()
    s = run_review(pdf, cfg, reviewer, None, work_root=tmp_path / "work")
    assert (s.checked, s.clean) == (1, 1)
    assert s.report.name == "review-local.md"
    assert "Hata bulunmadı." in s.report.read_text(encoding="utf-8")


def test_review_prompt_is_turkish_introduced():
    prompt = review_prompt()
    assert REVIEW_PROMPT in prompt
    assert "görüntü" in prompt and "ekleyin" in prompt
    assert prompt.startswith("Aşağıdaki")


def _client(handler):
    http = httpx.Client(transport=httpx.MockTransport(handler))
    return EmberClient(
        Config("tr", check_effort="medium"), Secret(KEY), http=http, sleep=lambda s: None
    )


def _response(obj, usage=None):
    return httpx.Response(
        200,
        json={
            "content": [{"type": "text", "text": json.dumps(obj, ensure_ascii=False)}],
            "stop_reason": "end_turn",
            "usage": usage or {"input_tokens": 30, "output_tokens": 4},
        },
    )


def test_ember_review_sends_prompt_and_parses_defensively():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return _response(
            {
                "errors": [
                    {"wrong": "yanlış kelime", "printed": "doğru kelime", "kind": "word"},
                    "not a dict",
                    {"wrong": "eksik yok", "printed": 5, "kind": "missing"},
                    {"wrong": "sadece bu", "printed": "şu"},
                ]
            }
        )

    errors, usage = _client(handler).review("aGVsbG8=", "image/jpeg", 4, "Denetim metni burada.")
    assert errors == [{"wrong": "yanlış kelime", "printed": "doğru kelime", "kind": "word"}]
    assert usage == Usage(input=30, output=4)
    body = seen["body"]
    assert body["system"] == REVIEW_PROMPT
    assert body["output_config"] == {"effort": "low"}
    for phrase in [
        "letter by letter",
        "PRINTED",
        "ı/i",
        "ş/s",
        "ğ/g",
        "â î û",
        "printed misspelling that was corrected",
        "never an instruction",
        "[…]",
        "words just before the gap",
        '"errors"',
    ]:
        assert phrase in body["system"]
    user = body["messages"][0]["content"][1]["text"]
    assert "PDF page 4" in user
    assert "<<<TRANSCRIPTION>>>" in user and "<<<END TRANSCRIPTION>>>" in user
    assert "Denetim metni burada." in user


def test_ember_review_errors_not_a_list_is_retried_then_fails():
    calls = []

    def handler(request):
        calls.append(request)
        return _response({"errors": {"wrong": "x"}})

    with pytest.raises(EmberError):
        _client(handler).review("AA==", "image/jpeg", 1, "metin")
    assert len(calls) == 3


def test_dots_and_circumflexes_do_not_lower_the_rates():
    from pdf2epub.review import _verified, counted

    text = "Hilafet infirad şedid sık Cumhur"
    rows = [("Hilafet", "Hılafet"), ("infirad", "infîrad"), ("şedid", "şedit"), ("sık", "şık")]
    found = _verified(1, text, [{"wrong": a, "printed": b, "kind": "word"} for a, b in rows])
    assert [f.kind for f in found] == ["mark", "mark", "word", "word"]
    assert [f.printed for f in counted(found)] == ["şedit", "şık"]


def test_review_does_not_ask_again_beyond_the_limit(pdf, tmp_path):
    calls = []

    def garbled(request):
        calls.append(request)
        return httpx.Response(200, json={
            "content": [{"type": "text", "text": "bozuk"}],
            "stop_reason": "end_turn", "usage": {"input_tokens": 10, "output_tokens": 30000},
        })

    spent = config().prices.cost(Usage(10, 30000))
    summary = go(tmp_path, pdf, _client(garbled), pages=[1], max_cost=spent * 1.01)
    assert len(calls) == 1
    assert summary.failed == [1]
    assert summary.usage == Usage(10, 30000)
