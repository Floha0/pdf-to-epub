"""Compare the finished text of each page with its page image. Reports only."""

from __future__ import annotations

import hashlib
import random
import re
from collections.abc import Callable
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, replace
from pathlib import Path

from .assemble import _apply_kinds, _drop_running_headers_and_page_numbers, _page_number_test
from .config import Config
from .corrections import _QUOTES, Kept, _normalize, apply_all, apply_marked, clean_items, clean_rules, corrections_path, replacements_path
from .ember import REVIEW_PROMPT, EmberClient, EmberError, EmberFatal
from .models import PageText, Usage
from .numbering import restore_chapter_numbers
from .pipeline import BudgetExceeded, Ledger, PageResult, ask_ember, book_dir, read_json
from .quality import Speller
from .render import RenderError, encode_image, render_page
from .textfix import polish

_KINDS = ("word", "missing", "added", "other")
_MARK = "mark"  # set by code, never by the reviewer
_KIND_NAMES = {"word": "kelime", "missing": "eksik", "added": "fazla", "other": "diğer", _MARK: "nokta/şapka"}
_SAME_LETTER = str.maketrans("ıİIîÎâÂûÛ", "iiiiiaauu")
_EXCLUDED_KINDS = ("blank", "contents", "cover", "image")


@dataclass
class Finding:
    page: int
    wrong: str
    printed: str
    kind: str


@dataclass
class PageReview:
    page: int
    words: int
    findings: list[Finding]
    error: str = ""


@dataclass
class ReviewSummary:
    report: Path
    checked: int
    clean: int
    failed: list[int]
    words: int
    findings: list[Finding]
    page_rate: float
    word_rate: float
    usage: Usage
    cost: float


def _only_marks(wrong: str, printed: str) -> bool:
    """Whether only i dots, circumflexes or punctuation differ. The reviewer often
    takes specks and italic "fi" for these, and they do not hinder reading."""
    return _letters(wrong) == _letters(printed)


def _letters(text: str) -> str:
    return "".join(c for c in text.translate(_SAME_LETTER).lower() if c.isalnum())


def counted(findings: list[Finding]) -> list[Finding]:
    """Findings that lower the success rates."""
    return [f for f in findings if f.kind != _MARK]


def _verified(page: int, text: str, errors: object) -> list[Finding]:
    if not isinstance(errors, list):
        return []
    in_text = _normalize(text)
    seen: set[tuple[str, str, str]] = set()
    findings: list[Finding] = []
    for row in errors:
        if not isinstance(row, dict):
            continue
        wrong, printed, kind = row.get("wrong"), row.get("printed"), row.get("kind")
        if not all(isinstance(value, str) for value in (wrong, printed, kind)):
            continue
        kind_text = kind.strip().lower()
        if kind_text not in _KINDS:
            kind_text = "other"
        spot, shown = _normalize(wrong), _normalize(printed)
        if not spot or spot == shown or spot not in in_text:
            continue
        if _only_marks(spot, shown):
            kind_text = _MARK
        key = (spot, shown, kind_text)
        if key in seen:
            continue
        seen.add(key)
        findings.append(Finding(page, wrong, printed, kind_text))
    return findings


def mark_weak(findings: list[dict], speller: Speller | None) -> None:
    """Set "weak" on suggestions that would turn dictionary words into unknown
    ones ("tanımış" into "tanmmış"). Either the reviewer misread the page or the
    book has a misprint there; a reader needs neither."""
    def words(finding: dict, key: str) -> set[str]:
        return set(re.findall(r"[^\W\d_]{2,}", str(finding.get(key) or "")))

    rows = [f for f in findings if isinstance(f, dict)]
    knows = speller is not None and getattr(speller, "available", False)
    unknown = speller.unknown(sorted({w for f in rows for k in ("wrong", "printed") for w in words(f, k)})) if knows else set()
    for f in rows:
        ours, theirs = words(f, "wrong"), words(f, "printed")
        f["weak"] = f.get("kind") != _MARK and bool((theirs - ours) & unknown) and not (ours - theirs) & unknown


def answer_path(folder: Path, page_number: int, text: str) -> Path:
    """Where the reviewer answer for one page and text is cached."""
    key = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
    return Path(folder) / "review" / f"{page_number:04d}-{key}.json"


def _saved_readings(
    folder: Path, mode: str, language: str, speller: Speller | None, wanted: list[int] | None = None
) -> list[PageText]:
    """The saved pages (all, or those `wanted`), polished, without corrections or rules."""
    saved: dict[int, dict] = {}
    for directory in (folder / f"final-{mode}", folder / f"partial-{mode}"):
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.json")):
            if not path.stem.isdigit():
                continue
            number = int(path.stem)
            if number in saved or (wanted is not None and number not in wanted):
                continue
            if (data := read_json(path)) is not None:
                saved[number] = data
    readings: list[PageText] = []
    for number in sorted(saved):
        try:
            readings.append(PageResult.from_dict(saved[number]).reading)
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
    pages, _ = polish(restore_chapter_numbers(sorted(readings, key=lambda p: p.page)), language, speller)
    return pages


def epub_pages(
    folder: Path,
    mode: str,
    language: str,
    speller: Speller | None,
    rules: list[dict],
    wanted: list[int] | None,
) -> tuple[list[PageText], list[int], Kept]:
    """The text a rebuilt EPUB of the `wanted` pages gets with these `rules`.

    Returns the pages cut down to the blocks that go into the book, how many
    places each rule changes in them, and the places rules leave alone.
    """
    corrections_data = read_json(corrections_path(folder, mode))
    items = clean_items(corrections_data) if corrections_data is not None else []
    readings = _saved_readings(folder, mode, language, speller, wanted)
    pages, _missed, counts, kept = apply_marked(readings, items, rules)
    book = _drop_running_headers_and_page_numbers(_apply_kinds(pages, folder / "pages")[0], _page_number_test(pages))
    in_book = {number: Counter(b.text for b in blocks if b.type != "image") for number, blocks in book}
    totals = [0] * len(counts)
    result: list[PageText] = []
    result_kept: Kept = {}
    for page in pages:
        left = in_book.get(page.page, Counter())
        blocks = []
        for index, block in enumerate(page.blocks):
            if left[block.text] <= 0:
                continue
            left[block.text] -= 1
            key = (page.page, index)
            for number, count in enumerate(counts):
                totals[number] += count[key]
            if key in kept:
                result_kept[(page.page, len(blocks))] = kept[key]
            blocks.append(block)
        result.append(replace(page, blocks=blocks))
    return result, totals, result_kept


def finished_pages(
    folder: Path, mode: str, language: str, speller: Speller | None, rules: bool = True
) -> dict[int, PageText]:
    """Finished pages as the EPUB shows them, without picture or skipped pages."""
    pages = _saved_readings(folder, mode, language, speller)
    corrections_data = read_json(corrections_path(folder, mode))
    items = clean_items(corrections_data) if corrections_data is not None else []
    rule_items: list[dict] = []
    if rules and (replacements_data := read_json(replacements_path(folder, mode))) is not None:
        rule_items = clean_rules(replacements_data)
    if items or rule_items:
        pages, _missed = apply_all(pages, items, rule_items)
    return {
        page.page: page
        for page in sorted(pages, key=lambda p: p.page)
        if page.kind not in _EXCLUDED_KINDS and re.findall(r"\w+", page.text)
    }


def choose_pages(pages: list[int], sample: int) -> list[int]:
    """All pages when `sample` is 0, otherwise the same sample every time."""
    ordered = sorted(pages)
    if sample <= 0 or sample >= len(ordered):
        return ordered
    return sorted(random.Random(0).sample(ordered, sample))


def _cell(text: str) -> str:
    return " ".join(text.replace("|", "\\|").split())


def _percent(rate: float) -> str:
    return "%" + f"{rate * 100:.2f}".replace(".", ",")


def _ranges(pages: list[int]) -> str:
    if not pages:
        return "Yok."
    parts: list[str] = []
    start = previous = pages[0]
    for page in pages[1:]:
        if page == previous + 1:
            previous = page
            continue
        parts.append(f"{start}-{previous}" if previous > start else str(start))
        start = previous = page
    parts.append(f"{start}-{previous}" if previous > start else str(start))
    return ", ".join(parts)


def _table(findings: list[Finding]) -> list[str]:
    return [
        "| PDF sayfası | EPUB'daki | Basılı olan | Tür |",
        "| --- | --- | --- | --- |",
        *(
            f"| {f.page} | {_cell(f.wrong)} | {_cell(f.printed)} | {_KIND_NAMES.get(f.kind, 'diğer')} |"
            for f in findings
        ),
    ]


def write_review(
    path: Path, pdf_name: str, config: Config, reviews: list[PageReview], usage: Usage
) -> Path:
    """Write the Turkish report and return its path."""
    report_path = path if path.suffix == ".md" else path / f"review-{config.mode}.md"
    ordered = sorted(reviews, key=lambda r: r.page)
    checked = [r for r in ordered if not r.error]
    clean = [r.page for r in checked if not counted(r.findings)]
    failed = [r for r in ordered if r.error]
    everything = [f for r in checked for f in r.findings]
    findings = counted(everything)
    marks = [f for f in everything if f.kind == _MARK]
    words = sum(r.words for r in checked)
    page_rate = len(clean) / len(checked) if checked else 0.0
    word_rate = max(0.0, 1 - len(findings) / words) if checked and words else 0.0
    lines = [
        f"# Denetim raporu: {pdf_name}",
        "",
        "## Özet",
        "",
        "- denetleyen: Ember",
        f"- denetlenen sayfa: {len(checked)}",
        f"- hatasız sayfa: {len(clean)}",
        f"- başarı oranı (sayfa): {_percent(page_rate)}",
        f"- tahmini kelime doğruluğu: {_percent(word_rate)}",
        f"- bulunan olası hata: {len(findings)}",
        f"- nokta/şapka farkı (orana katılmaz): {len(marks)}",
        f"- denetlenemeyen sayfa: {len(failed)}",
        "",
        "## Bulunan olası hatalar",
        "",
    ]
    lines += _table(findings) if findings else ["Hata bulunmadı."]
    if marks:
        lines += ["", "## Nokta ve şapka farkları", "", *_table(marks)]
    lines += ["", "## Hatasız sayfalar", "", _ranges(clean)]
    if failed:
        lines += ["", "## Denetlenemeyen sayfalar", ""]
        lines += [f"- PDF sayfası {r.page}: {' '.join(r.error.split())}" for r in failed]
    lines += [
        "",
        "## Token kullanımı ve tahmini maliyet",
        "",
        f"- input {usage.input:,}, output {usage.output:,}, cache okuma {usage.cache_read:,}, "
        f"tahmini ${config.prices.cost(usage):.4f}",
        "",
        "Bu denetimi de bir yapay zekâ yaptı; bulunanlar olası hatalardır ve "
        "sayfa görüntüsüyle karşılaştırılarak bakılmalıdır.",
    ]
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report_path


def review_prompt() -> str:
    """The review prompt, for pasting into another AI with page images and texts."""
    return (
        "Aşağıdaki denetim istemini, denetlenecek sayfaların görüntüleri ve "
        "metinleriyle birlikte başka bir yapay zekâya verebilirsiniz.\n\n"
        f"{REVIEW_PROMPT}\n\n"
        "Eklentiler: Her sayfa için sayfa görüntüsünü ve o sayfanın metnini ekleyin."
    )


def run_review(
    pdf: Path,
    config: Config,
    ember: EmberClient,
    speller: Speller | None,
    *,
    work_root: Path = Path("work"),
    pages: list[int] | None = None,
    sample: int = 0,
    max_cost: float | None = None,
    progress: Callable[[int, int, PageReview], None] | None = None,
    started: Callable[[Ledger], None] | None = None,
) -> ReviewSummary:
    """Check the finished pages of a converted book (or those in `pages`) against their images."""
    folder = book_dir(work_root, pdf, config)
    finished = finished_pages(folder, config.mode, config.language, speller)
    if pages is not None:
        finished = {n: page for n, page in finished.items() if n in set(pages)}
    if not finished:
        raise ValueError("Denetlenecek bitmiş sayfa bulunamadı; önce kitabın dönüştürülmesi gerekir.")
    wanted = choose_pages(sorted(finished), sample)
    folder.mkdir(parents=True, exist_ok=True)
    ledger = Ledger(folder / "usage.jsonl", config, max_cost)
    if started:
        started(ledger)

    def check(page_number: int) -> PageReview:
        page = finished[page_number]
        text = page.text
        words = len(re.findall(r"\w+", text))
        try:
            image = render_page(pdf, page_number, folder / "pages", config.dpi)
            encoded = encode_image(image, max_side=3000)
        except (RenderError, OSError, SyntaxError, ValueError) as exc:
            return PageReview(page_number, words, [], str(exc))
        path = answer_path(folder, page_number, text)
        try:
            errors = ask_ember(
                ledger,
                path,
                page_number,
                "review",
                lambda: ember.review(encoded[0], encoded[1], page_number, text, may_retry=ledger.affords),
                lambda answer: {"errors": answer},
                lambda saved: saved.get("errors") if isinstance(saved.get("errors"), list) else [],
            )
        except EmberFatal:
            raise
        except BudgetExceeded:
            raise
        except EmberError as exc:
            return PageReview(page_number, words, [], str(exc))
        return PageReview(page_number, words, _verified(page_number, text, errors))

    reviews: list[PageReview] = []
    with ThreadPoolExecutor(max_workers=config.ember_workers) as pool:
        futures = {pool.submit(check, n): n for n in wanted}
        try:
            for future in as_completed(futures):
                review = future.result()
                reviews.append(review)
                if progress:
                    progress(len(reviews), len(wanted), review)
        except BaseException:
            stop = getattr(ember, "stop", None)
            if stop is not None:
                stop.set()
            pool.shutdown(wait=True, cancel_futures=True)
            raise
    reviews.sort(key=lambda r: r.page)

    checked = [r for r in reviews if not r.error]
    clean = sum(not counted(r.findings) for r in checked)
    findings = [f for r in checked for f in r.findings]
    words = sum(r.words for r in checked)
    report = folder / f"review-{config.mode}.md"
    write_review(report, pdf.name, config, reviews, ledger.run)
    return ReviewSummary(
        report=report,
        checked=len(checked),
        clean=clean,
        failed=[r.page for r in reviews if r.error],
        words=words,
        findings=findings,
        page_rate=clean / len(checked) if checked else 0.0,
        word_rate=max(0.0, 1 - len(counted(findings)) / words) if checked and words else 0.0,
        usage=ledger.run,
        cost=config.prices.cost(ledger.run),
    )
