"""Runs a book from PDF to EPUB with nobody watching.

Every result is written to disk as soon as it exists, so an interrupted run
continues where it stopped and no page is paid for twice.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .assemble import assemble
from .config import Config
from .corrections import apply_all
from .corrections import clean_items as correction_items
from .corrections import clean_rules, corrections_path, replacements_path
from .ember import EmberClient, EmberError, EmberFatal
from .epub import write_epub
from .glm import GlmClient, GlmError
from .kinds import KEEP_TEXT_WORDS, is_part_number, pages_to_picture, settle_kind, word_count
from .models import Issue, PageText, Usage
from .numbering import check_numbering, describe, restore_chapter_numbers
from .quality import (
    Doubt,
    Speller,
    Thresholds,
    apply_answers,
    best_reading,
    check_page,
    find_doubts,
    lost_words,
)
from .textfix import Fix, polish
from .render import RenderError, encode_image, page_count, render_page

# Raise this when a prompt or a parser changes, so old readings are not reused.
READINGS_VERSION = 3

_WORDS_PER_REQUEST = 60

# Assumed cost of a request that is still running: a page image and a full answer.
_PENDING = Usage(input=6000, output=6000)


class BudgetExceeded(RuntimeError):
    """The spending limit was reached. Finished pages are kept."""


class NothingRead(RuntimeError):
    """Not a single page could be read, so there is no book to write."""


@dataclass
class PageResult:
    reading: PageText
    issues: list[Issue] = field(default_factory=list)  # what is still doubtful
    arbiter_rounds: int = 0
    words_checked: int = 0
    complete: bool = True  # False: an engine failed, so a rerun tries again

    def to_dict(self) -> dict:
        return {
            "reading": self.reading.to_dict(),
            "issues": [asdict(i) for i in self.issues],
            "arbiter_rounds": self.arbiter_rounds,
            "words_checked": self.words_checked,
        }

    @classmethod
    def from_dict(cls, d: dict) -> PageResult:
        return cls(
            PageText.from_dict(d["reading"]),
            [Issue(**i) for i in d["issues"]],
            d["arbiter_rounds"],
            d["words_checked"],
        )


@dataclass
class Summary:
    epub: Path
    report: Path
    pages: int
    rechecked: int
    words_checked: int
    doubtful: list[int]
    usage: Usage  # this run
    cost: float
    total_usage: Usage  # all runs on this book
    total_cost: float
    missed: list[dict] = field(default_factory=list)


def tidy(reading: PageText, language: str) -> PageText:
    """Models sometimes write the Romanian s with comma for the Turkish ş."""
    if language == "tr":
        for block in reading.blocks:
            block.text = block.text.replace("\u0219", "ş").replace("\u0218", "Ş")
    return reading


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.stem}.{uuid.uuid4().hex}.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def read_json(path: Path) -> dict | None:
    """None if the file is missing or damaged; the work is then done again."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def book_dir(work_root: Path, pdf: Path, config: Config) -> Path:
    """Work folder tied to the PDF's content and the settings that change readings."""
    with pdf.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()[:10]
    engines = f"{READINGS_VERSION}|{config.glm_model}|{config.ember_model}"
    version = hashlib.sha256(engines.encode()).hexdigest()[:6]
    leaf = f"{config.language}-{config.dpi}dpi-{version}"
    # A renamed PDF keeps the folder, and the paid pages, of its old name.
    try:
        with os.scandir(work_root) as entries:
            known = sorted(e.name for e in entries if e.name.endswith(f"-{digest}") and e.is_dir())
    except (FileNotFoundError, NotADirectoryError):
        known = []
    name = f"{pdf.stem}-{digest}"
    if known:
        name = next((n for n in known if (work_root / n / leaf).is_dir()), known[0])
    return work_root / name / leaf


def make_book_dir(folder: Path) -> None:
    """Private: the book folder holds the pages of the user's book."""
    folder.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder.mkdir(exist_ok=True)


class Ledger:
    """Token use, appended to disk per call and checked against the budget."""

    def __init__(self, path: Path, config: Config, max_cost: float | None) -> None:
        self._path = path
        self._prices = config.prices
        self._max_cost = max_cost
        self._lock = threading.Lock()
        self.run = Usage()
        self.total = Usage()
        self.by_page: dict[int, Usage] = {}  # this run only
        self._pending = 0
        if path.exists():
            text = path.read_text(encoding="utf-8", errors="replace")
            for line in text.splitlines():
                try:
                    row = json.loads(line)
                    self.total += Usage(row["input"], row["output"], row["cache_read"])
                except (ValueError, KeyError, TypeError):
                    continue  # a line cut short by a crash
            if text and not text.endswith("\n"):
                with path.open("a", encoding="utf-8") as f:
                    f.write("\n")

    def add(self, page: int, step: str, usage: Usage) -> None:
        if usage == Usage():
            return
        with self._lock:
            self.run += usage
            self.total += usage
            self.by_page[page] = self.by_page.get(page, Usage()) + usage
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"page": page, "step": step, **asdict(usage)}) + "\n")

    def reserve(self) -> None:
        """Call before each request; requests still running count as spent."""
        with self._lock:
            expected = self._prices.cost(self.run) + (self._pending + 1) * self._prices.cost(_PENDING)
            if self._max_cost is not None and expected > self._max_cost:
                raise BudgetExceeded(f"spending limit of ${self._max_cost:.2f} reached; run again to continue")
            self._pending += 1

    def affords(self, unrecorded: Usage) -> bool:
        """Whether a running request may be sent again; `unrecorded` is what it has used."""
        with self._lock:
            if self._max_cost is None:
                return True
            spent = self._prices.cost(self.run + unrecorded)
            return spent + self._pending * self._prices.cost(_PENDING) <= self._max_cost

    def release(self) -> None:
        with self._lock:
            self._pending -= 1


def ask_ember[T](
    ledger: Ledger,
    path: Path,
    page: int,
    step: str,
    call: Callable[[], tuple[T, Usage]],
    dump: Callable[[T], object],
    load: Callable[[dict], T],
) -> T:
    """One paid request, or its saved answer."""
    if (saved := read_json(path)) is not None:
        return load(saved)
    ledger.reserve()
    usage = Usage()
    try:
        answer, usage = call()
        write_json(path, dump(answer))  # first, so that a paid answer is never lost
    except EmberError as e:
        usage = e.usage
        raise
    finally:
        ledger.release()
        ledger.add(page, step, usage)
    return answer


class PageReader:
    def __init__(
        self,
        pdf: Path,
        folder: Path,
        config: Config,
        ledger: Ledger,
        glm: GlmClient | None,
        ember: EmberClient | None,
        speller: Speller | None,
        last_page: int = 0,
    ) -> None:
        self.last_page = last_page
        if ember is not None and not config.uses_ember:
            raise ValueError("local mode must not be given an Ember client")
        self.pdf, self.folder, self.config, self.ledger = pdf, folder, config, ledger
        self.glm, self.ember, self.speller = glm, ember, speller
        self._gpu = threading.Lock()  # one local OCR request at a time

    def _final_path(self, page: int) -> Path:
        return self.folder / f"final-{self.config.mode}" / f"{page:04d}.json"

    def _partial_path(self, page: int) -> Path:
        return self.folder / f"partial-{self.config.mode}" / f"{page:04d}.json"

    def process(self, page: int) -> PageResult:
        done = self._final_path(page)
        if (saved := read_json(done)) is not None:
            result = PageResult.from_dict(saved)
            if result.reading.kind == "blank" and is_part_number(result.reading):  # saved by an older version
                result.reading.kind = "text"
            self._partial_path(page).unlink(missing_ok=True)
            if result.reading.kind in ("cover", "image"):  # its picture goes into the book
                try:
                    self._image(page)
                except (RenderError, OSError, SyntaxError, ValueError) as e:
                    (self.folder / "pages" / f"page-{page:04d}.jpg").unlink(missing_ok=True)
                    result.issues.append(Issue("picture_missing", str(e), 0.5))
            return result
        try:
            image, encoded = self._image(page)
        except (RenderError, OSError, SyntaxError, ValueError) as e:  # Pillow raises all of these
            result = PageResult(PageText(page, "none"), [Issue("render_failed", str(e), 1.0)], complete=False)
            write_json(self._partial_path(page), result.to_dict())
            return result
        result = self._read(page, image, encoded)
        if result.reading.engine != "none":
            result.reading.kind = self._kind(result.reading, None, image)
        if result.complete:
            write_json(done, result.to_dict())
            self._partial_path(page).unlink(missing_ok=True)
        else:
            write_json(self._partial_path(page), result.to_dict())
        return result

    def _kind(self, reading: PageText, other: PageText | None, image: Path) -> str:
        return settle_kind(
            reading,
            other,
            image,
            by_model=reading.engine != "glm",
            at_edge=reading.page in (1, self.last_page),
        )

    def _image(self, page: int) -> tuple[Path, tuple[str, str]]:
        image = render_page(self.pdf, page, self.folder / "pages", self.config.dpi)
        try:
            return image, encode_image(image)
        except (RenderError, OSError, SyntaxError, ValueError):
            image.unlink(missing_ok=True)  # damaged by an earlier crash: render again
            image = render_page(self.pdf, page, self.folder / "pages", self.config.dpi)
            return image, encode_image(image)

    def _ask_reading(self, path: Path, page: int, step: str, call: Callable[[], tuple[PageText, Usage]]) -> PageText:
        reading = ask_ember(self.ledger, path, page, step, call, PageText.to_dict, PageText.from_dict)
        return tidy(reading, self.config.language)

    def _read(self, page: int, image: Path, encoded: tuple[str, str]) -> PageResult:
        failures: list[Issue] = []
        by_ember = by_glm = None

        if self.ember is not None:
            ember = self.ember
            path = self.folder / "ember" / f"{page:04d}.json"
            try:
                by_ember = self._ask_reading(
                    path, page, "read", lambda: ember.read_page(*encoded, page, may_retry=self.ledger.affords)
                )
            except EmberFatal:
                raise
            except EmberError as e:
                failures.append(Issue("ember_failed", str(e), 1.0))
        if self.glm is not None:
            path = self.folder / "glm" / f"{page:04d}.json"
            try:
                if (saved := read_json(path)) is not None:
                    by_glm = PageText.from_dict(saved)
                else:
                    with self._gpu:
                        by_glm = self.glm.read_page(image, page)
                    write_json(path, by_glm.to_dict())
                tidy(by_glm, self.config.language)
            except GlmError as e:
                failures.append(Issue("glm_failed", str(e), 0.5))

        primary = by_ember or by_glm
        if primary is None:
            return PageResult(PageText(page, "none"), failures, complete=False)
        other = by_glm if by_ember is not None else None
        issues = self._check(primary, other)
        if self.ember is None:
            return PageResult(primary, failures + issues, complete=not failures)
        kind = self._kind(primary, other, image)
        if kind in ("cover", "image", "blank") and word_count(other) <= word_count(primary) + KEEP_TEXT_WORDS:
            # Shown as a picture (or skipped), so exact words matter little.
            primary.kind = kind
            return PageResult(primary, failures, complete=not failures)
        # Unknown words are settled one by one below; the rest needs a new reading.
        issues = [i for i in issues if i.code != "unknown_words"]
        if issues:
            result = self._arbitrate(page, encoded, primary, other, issues, failures)
        else:
            result = PageResult(primary, failures, complete=not failures)
        return self._settle_words(result, image, other)

    def _settle_words(self, result: PageResult, image: Path, other: PageText | None) -> PageResult:
        """Ask only about the words that the readings and the dictionary leave open."""
        assert self.ember is not None
        reading = result.reading
        doubts = find_doubts(reading, other, self.config.language, self.speller)
        open_doubts = sum(d.answer is None for d in doubts)
        if not open_doubts:
            result.reading = apply_answers(reading, doubts, {})
            return result
        sharp = encode_image(image, max_side=3000)
        answers: dict[int, str] = {}
        try:
            for first in range(0, len(doubts), _WORDS_PER_REQUEST):
                part = doubts[first : first + _WORDS_PER_REQUEST]
                if any(d.answer is None for d in part):
                    found = self._ask_words(reading, part, sharp)
                    answers |= {first + n: text for n, text in found.items() if 0 <= n < len(part)}
        except EmberFatal:
            raise
        except EmberError as e:
            result.issues.append(Issue("words_unchecked", str(e), 0.5))
            result.complete = False
            return result
        result.reading = tidy(apply_answers(reading, doubts, answers), self.config.language)
        result.words_checked = open_doubts
        return result

    def _ask_words(self, reading: PageText, doubts: list[Doubt], sharp: tuple[str, str]) -> dict[int, str]:
        assert self.ember is not None
        ember = self.ember
        asked = json.dumps([reading.to_dict(), [asdict(d) for d in doubts]])
        key = hashlib.sha256(asked.encode()).hexdigest()[:12]
        path = self.folder / "words" / f"{reading.page:04d}-{key}.json"
        return ask_ember(
            self.ledger,
            path,
            reading.page,
            "words",
            lambda: ember.resolve(*sharp, reading, doubts, may_retry=self.ledger.affords),
            lambda a: {str(n): text for n, text in a.items()},
            lambda d: {int(n): text for n, text in d.items()},
        )

    def _check(self, reading: PageText, other: PageText | None) -> list[Issue]:
        return check_page(reading, other, self.config.language, self.speller)

    def _arbitrate(
        self,
        page: int,
        encoded: tuple[str, str],
        primary: PageText,
        other: PageText | None,
        issues: list[Issue],
        failures: list[Issue],
    ) -> PageResult:
        """Look again until a new reading is confirmed by an earlier one."""
        assert self.ember is not None
        ember = self.ember
        originals = [r for r in (primary, other) if r is not None]
        readings = [(primary, issues)]
        candidates = [(primary, issues)]  # never a reading that lost text without confirmation
        looks: list[PageText] = []
        for _ in range(self.config.max_arbiter_rounds):
            first, hints = readings[-1]
            asked = json.dumps([[r.to_dict() for r in (first, *originals[1:])], [asdict(i) for i in hints]])
            key = hashlib.sha256(asked.encode()).hexdigest()[:12]
            path = self.folder / "arbiter" / f"{page:04d}-{key}.json"
            try:
                reading = self._ask_reading(
                    path,
                    page,
                    "arbitrate",
                    lambda: ember.arbitrate(*encoded, page, first, other, hints, may_retry=self.ledger.affords),
                )
            except EmberFatal:
                raise
            except EmberError as e:
                failures = [*failures, Issue("ember_failed", str(e), 1.0)]
                break
            lost = self._lost(reading, originals)
            # Text that an original has and this reading lacks may be a mistake of
            # this look, so then only a second look can confirm it. An empty page
            # is never confirmed while an original has text.
            witnesses = looks if lost else originals + looks
            if not (lost and not reading.text.strip()) and any(self._confirms(w, reading) for w in witnesses):
                unread = [i for i in self._check(reading, None) if i.code == "unreadable"]
                return PageResult(reading, failures + unread, len(readings), complete=not failures)
            found = self._check(reading, other)
            if lost is None:
                candidates.append((reading, found))
            elif not any(i.code in ("missing_text", "empty") for i in found):
                found.append(lost)
            readings.append((reading, found))
            looks.append(reading)
        best = best_reading(candidates)
        left = next(i for r, i in candidates if r is best)
        return PageResult(best, failures + left, len(readings) - 1, complete=not failures)

    def _confirms(self, witness: PageText, reading: PageText) -> bool:
        # Odd words or letters that survive a second look are most likely in the book.
        odd = ("unknown_words", "suspicious_characters", "unreadable")
        return not [i for i in self._check(reading, witness) if i.code not in odd]

    def _lost(self, reading: PageText, originals: list[PageText]) -> Issue | None:
        lost = max(lost_words(reading, o, self.config.language) for o in originals)
        limit = Thresholds().max_gap if reading.text.strip() else 0
        if lost <= limit:
            return None
        return Issue("missing_text", f"lacks {lost} consecutive words that an earlier reading has", 1.0)


def write_report(path: Path, pdf: Path, config: Config, results: dict[int, PageResult], ledger: Ledger, fixes: list[Fix]) -> None:
    doubtful = {p: r for p, r in sorted(results.items()) if r.issues}
    p = config.prices
    lines = [
        f"# {pdf.name}",
        "",
        f"- Mod: {config.mode}; dil: {config.language}; sayfa: {len(results)}",
        f"- Baştan okunan sayfa: {sum(r.arbiter_rounds > 0 for r in results.values())}",
        f"- Görüntüden tek tek kontrol edilen kelime: {sum(r.words_checked for r in results.values())}",
        f"- Elle bakılması iyi olacak sayfa: {len(doubtful)}",
        "",
        "## Token kullanımı ve tahmini maliyet",
        "",
        f"1M token fiyatı: input ${p.input}, output ${p.output}, cache okuma ${p.cache_read}",
        "",
    ]
    for name, u in (("Bu çalıştırma", ledger.run), ("Bu kitap, toplam", ledger.total)):
        lines.append(
            f"- {name}: input {u.input:,}, output {u.output:,}, cache okuma {u.cache_read:,}, tahmini ${p.cost(u):.4f}"
        )
    lines += ["", "## Sayfa numaraları", ""]
    numbers = [(n, r.reading.printed_page) for n, r in results.items()]
    lines += [f"- {line}" for line in describe(check_numbering(numbers))]
    lines += ["", "## Özel sayfalar", ""]
    names = {
        "cover": "kapak (görüntü)", "title": "iç kapak", "copyright": "künye", "contents": "içindekiler",
        "index": "dizin", "image": "resim (görüntü)", "blank": "boş (atlandı)",
    }
    for kind, name in names.items():
        if found := [str(n) for n, r in sorted(results.items()) if r.reading.kind == kind]:
            lines.append(f"- {name}: PDF {', '.join(found)}")
    if fixes:
        lines += ["", "## Kodla düzeltilen yazımlar", ""]
        lines += [f"- PDF {f.page}: “{f.before}” → “{f.after}”" for f in fixes]
    if doubtful:
        lines += ["", "## Şüpheli sayfalar", ""]
        for page, result in doubtful.items():
            lines.append(f"- PDF sayfası {page} (`pages/page-{page:04d}.jpg`)")
            lines += [f"  - {i.code}: {' '.join(i.detail.split())}" for i in result.issues]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _assemble_and_write(
    pdf: Path,
    out: Path,
    config: Config,
    title: str,
    author: str,
    folder: Path,
    source_pages: list[PageText],
    speller: Speller | None,
    *,
    results: dict[int, PageResult] | None = None,
    ledger: Ledger | None = None,
) -> tuple[Path, list[dict]]:
    """Polish, apply the accepted corrections and write the EPUB.

    The extract report is written only when `results` and `ledger` are given.
    Returns the report path and the corrections that matched nothing.
    """
    readings, fixes = polish(restore_chapter_numbers(source_pages), config.language, speller)
    corrections_data = read_json(corrections_path(folder, config.mode))
    replacements_data = read_json(replacements_path(folder, config.mode))
    readings, missed = apply_all(
        readings,
        correction_items(corrections_data) if corrections_data is not None else [],
        clean_rules(replacements_data) if replacements_data is not None else [],
    )
    report = folder / f"report-{config.mode}.md"
    if results is not None and ledger is not None:
        write_report(report, pdf, config, results, ledger, fixes)
    pictured = pages_to_picture(readings, speller)
    book = assemble(readings, title, author, config.language, folder / "pages", pictured)
    write_epub(book, out)  # already atomic: a failure keeps any old EPUB
    return report, missed


def rebuild_book(
    pdf: Path,
    out: Path,
    config: Config,
    title: str,
    author: str = "",
    *,
    work_root: Path = Path("work"),
    pages: list[int] | None = None,
    speller: Speller | None = None,
) -> list[dict]:
    """Rewrite the EPUB from the saved final pages only; no engine is called.

    Returns the corrections that matched nothing. A partial page stands in
    for a missing final one.
    """
    folder = book_dir(work_root, pdf, config)
    make_book_dir(folder)
    final_dir = folder / f"final-{config.mode}"
    partial_dir = folder / f"partial-{config.mode}"
    if pages is not None:
        wanted = sorted(set(pages))
    else:
        found: set[int] = set()
        for directory in (final_dir, partial_dir):
            if directory.is_dir():
                found.update(int(p.stem) for p in directory.glob("*.json") if p.stem.isdigit())
        wanted = sorted(found)

    readings: list[PageText] = []
    missing = 0
    for page_number in wanted:
        data = read_json(final_dir / f"{page_number:04d}.json")
        if data is None:
            data = read_json(partial_dir / f"{page_number:04d}.json")
        reading = None
        if data is not None:
            try:
                reading = PageResult.from_dict(data).reading
            except (AttributeError, KeyError, TypeError, ValueError):
                reading = None
        if reading is None:
            missing += 1
        else:
            readings.append(reading)
    if missing:
        raise ValueError(f"{missing} sayfa eksik; önce kitabı yeniden dönüştürün.")

    for reading in readings:
        if reading.kind not in ("cover", "image"):
            continue
        picture = folder / "pages" / f"page-{reading.page:04d}.jpg"
        try:
            encode_image(render_page(pdf, reading.page, folder / "pages", config.dpi))
        except (RenderError, OSError, SyntaxError, ValueError):
            picture.unlink(missing_ok=True)
            try:
                encode_image(render_page(pdf, reading.page, folder / "pages", config.dpi))
            except (RenderError, OSError, SyntaxError, ValueError):
                picture.unlink(missing_ok=True)

    _, missed = _assemble_and_write(pdf, out, config, title, author, folder, readings, speller)
    return missed


def run_book(
    pdf: Path,
    out: Path,
    config: Config,
    title: str,
    author: str = "",
    *,
    work_root: Path = Path("work"),
    pages: list[int] | None = None,
    max_cost: float | None = None,
    glm: GlmClient | None = None,
    ember: EmberClient | None = None,
    speller: Speller | None = None,
    progress: Callable[[int, int, PageResult], None] | None = None,
    started: Callable[[Ledger], None] | None = None,
) -> Summary:
    """`started` receives the ledger, for showing tokens while the book runs.
    An exception raised by `progress` stops the run; finished pages are kept."""
    total = page_count(pdf)
    wanted = sorted(set(pages)) if pages is not None else list(range(1, total + 1))
    if bad := [n for n in wanted if not 1 <= n <= total]:
        raise ValueError(f"the PDF has {total} pages; not found: {bad[:5]}")
    folder = book_dir(work_root, pdf, config)
    make_book_dir(folder)
    ledger = Ledger(folder / "usage.jsonl", config, max_cost)
    if started:
        started(ledger)
    reader = PageReader(pdf, folder, config, ledger, glm, ember, speller, last_page=total)
    if glm is not None:
        glm.check()

    results: dict[int, PageResult] = {}
    with ThreadPoolExecutor(max_workers=config.ember_workers) as pool:
        futures = {pool.submit(reader.process, n): n for n in wanted}
        try:
            for future in as_completed(futures):
                n = futures[future]
                results[n] = future.result()
                if progress:
                    progress(len(results), len(wanted), results[n])
        except BaseException:
            # Requests already sent are paid for, so they finish and are saved;
            # nothing new is started.
            if ember is not None:
                ember.stop.set()
            pool.shutdown(wait=True, cancel_futures=True)
            raise
    if all(r.reading.engine == "none" for r in results.values()):
        reason = next((i.detail for r in results.values() for i in r.issues), "no pages")
        raise NothingRead(f"no page could be read: {reason}")

    report, missed = _assemble_and_write(
        pdf,
        out,
        config,
        title,
        author,
        folder,
        [results[n].reading for n in sorted(results)],
        speller,
        results=results,
        ledger=ledger,
    )
    return Summary(
        epub=out,
        report=report,
        pages=len(results),
        rechecked=sum(r.arbiter_rounds > 0 for r in results.values()),
        words_checked=sum(r.words_checked for r in results.values()),
        doubtful=[n for n, r in sorted(results.items()) if r.issues],
        usage=ledger.run,
        cost=config.prices.cost(ledger.run),
        total_usage=ledger.total,
        total_cost=config.prices.cost(ledger.total),
        missed=missed,
    )
