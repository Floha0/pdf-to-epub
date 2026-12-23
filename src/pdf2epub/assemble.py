"""Deterministically assemble per-page OCR blocks into a book."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

from .kinds import KEEP_TEXT_WORDS, has_contents_title, looks_like_contents, word_count
from .models import Block, PageText

_PAGE_NUMBER_RE = re.compile(
    r"[\s\-–—]*(\d+|(?=[ivxlcdm])m{0,3}(cm|cd|d?c{0,3})(xc|xl|l?x{0,3})(ix|iv|v?i{0,3}))[\s\-–—]*",
    re.IGNORECASE | re.ASCII,
)
_SENTENCE_ENDING = ".!?…"
_CLOSING_CHARS = "\"'”’»›)]}"
_DIALOGUE_DASHES = ("—", "–", "-")
_BODY_EXCLUDED = ("footnote", "caption", "image")
_FRONT_KINDS = ("cover", "title", "copyright")
# (word, PDF page) -> whether the word is that page's printed number
_PageNumberTest = Callable[[str, int], bool]


@dataclass
class Chapter:
    title: str
    blocks: list[Block] = field(default_factory=list)
    first_page: int = 1


@dataclass
class Book:
    title: str
    author: str
    language: str
    chapters: list[Chapter] = field(default_factory=list)
    cover: str = ""  # path of the cover picture


def turkish_lower(text: str) -> str:
    """Lowercase with Turkish I/İ rules: I->ı and İ->i before lower()."""
    return text.replace("I", "ı").replace("İ", "i").lower()


def _normalize_key(text: str) -> str:
    """Comparison key ignoring digits, punctuation and case (Turkish-aware)."""
    kept = []
    for char in turkish_lower(text):
        if char.isdigit():
            continue
        if unicodedata.category(char).startswith("P"):
            continue
        kept.append(char)
    return " ".join("".join(kept).split())


def _title_key(text: str) -> str:
    """Like `_normalize_key`, but digits count: "Bölüm 1" is not "Bölüm 2"."""
    kept = (c for c in turkish_lower(text) if not unicodedata.category(c).startswith("P"))
    return " ".join("".join(kept).split())


def _squeezed(text: str) -> str:
    return _normalize_key(text).replace(" ", "")


def _is_book_name(heading: str, names: set[str], all_names: str) -> bool:
    """Spacing is ignored. A short heading such as "I" must match a whole line."""
    key = _squeezed(heading)
    return key in names or (len(key) >= 12 and key in all_names)


def _bare_number(text: str) -> str:
    return "".join(c for c in text if c.isalnum()).lower()


def _page_number_test(pages: list[PageText]) -> _PageNumberTest:
    """A page without a printed number is judged by the numbering of the others."""
    printed = {page.page: _bare_number(page.printed_page) for page in pages}
    offsets = Counter(page - int(n) for page, n in printed.items() if n.isdecimal())

    def is_number_of(word: str, page: int) -> bool:
        number = _bare_number(word)
        if printed[page]:
            return number == printed[page]
        return number.isdecimal() and offsets[page - int(number)] >= 3

    return is_number_of


def _without_page_number(text: str, page: int, is_number_of: _PageNumberTest) -> str:
    """ "GİRİŞ 45" on page 45 is "GİRİŞ"."""
    words = [w for w in text.split() if any(c.isalnum() for c in w)]
    if len(words) > 1:
        if is_number_of(words[-1], page):
            words.pop()
        elif is_number_of(words[0], page):
            words.pop(0)
    return " ".join(words)


def _titles_equal(heading: str, title: str, page: int, is_number_of: _PageNumberTest) -> bool:
    key, title_key = _title_key(heading), _title_key(title)
    if not any(c.isalpha() for c in key):
        return False
    return title_key in (key, _title_key(_without_page_number(heading, page, is_number_of)))


def _is_page_number(text: str) -> bool:
    return bool(_PAGE_NUMBER_RE.fullmatch(text.strip()))


def _qualifies_as_running_header(page_indices: set[int]) -> bool:
    """At least 3 pages, with at least 2 inside one window of 6 consecutive pages."""
    if len(page_indices) < 3:
        return False
    ordered = sorted(page_indices)
    return any(
        sum(1 for index in ordered if start <= index < start + 6) >= 2
        for start in ordered
    )


def _drop_running_headers_and_page_numbers(
    sorted_pages: list[PageText], is_number_of: _PageNumberTest
) -> list[tuple[int, list[Block]]]:
    """Step 1: drop recurring first/last blocks and standalone page numbers.

    Only headings and paragraphs outside the front pages can go. Digits must
    match too, and a paragraph read by Ember must also be a text that some page
    reported as its header or footer. GLM does not separate those, so its
    paragraphs go on repetition alone, whatever their digits.
    Works on copies so the caller's pages are never mutated.
    """
    page_blocks = [
        [replace(block) for block in page.blocks] for page in sorted_pages
    ]

    def bare_key(text: str, page: int) -> str:
        return _title_key(_without_page_number(text, page, is_number_of))

    reported: set[str] = set()  # header and footer fields
    unnumbered: set[str] = set()  # texts seen without a page number
    for page, blocks in zip(sorted_pages, page_blocks):
        for text in (page.header, page.footer):
            reported.update((_title_key(text), bare_key(text, page.page)))
            unnumbered.add(bare_key(text, page.page))
        unnumbered.update(_title_key(block.text) for block in blocks[:1] + blocks[-1:])
    reported.discard("")

    def key_of(text: str, page: int) -> str:
        bare = bare_key(text, page)
        return bare if bare in unnumbered else _title_key(text)

    # Keys are (position, with digits?, text).
    occurrences: dict[tuple[str, bool, str], set[int]] = {}
    first_heading: dict[tuple[str, str], int] = {}

    def note(position: str, index: int, text: str) -> None:
        for digits, key in ((True, key_of(text, sorted_pages[index].page)), (False, _normalize_key(text))):
            if key:
                occurrences.setdefault((position, digits, key), set()).add(index)

    for index, (page, blocks) in enumerate(zip(sorted_pages, page_blocks)):
        if blocks:
            for position, block in (
                ("first", blocks[0]),
                ("last", blocks[-1]),
            ):
                if len(block.text.split()) <= 12:
                    note(position, index, block.text)
                    if block.type == "heading":
                        first_heading.setdefault((position, key_of(block.text, page.page)), index)
        # The header/footer fields were kept out of the blocks, but they
        # still count as evidence that the same text is a running header.
        note("first", index, page.header)
        note("last", index, page.footer)

    qualifying = {
        key
        for key, indices in occurrences.items()
        if _qualifies_as_running_header(indices)
    }

    def should_drop(block: Block, position: str, index: int) -> bool:
        page = sorted_pages[index]
        if block.type not in ("heading", "paragraph") or page.kind in _FRONT_KINDS:
            return False
        # A heading such as "3" or "IV" is a chapter number, not a page number.
        if block.type == "paragraph" and _is_page_number(block.text):
            # Ember names the page number; another number is part of the text.
            return page.engine == "glm" or is_number_of(block.text, page.page)
        if _starts_with_dialogue_dash(block.text) or len(block.text.split()) > 12:
            return False
        if block.type == "paragraph" and page.engine == "glm":
            return (position, False, _normalize_key(block.text)) in qualifying
        key = key_of(block.text, page.page)
        if (position, True, key) not in qualifying or not any(c.isalpha() for c in key):
            return False
        if block.type == "paragraph":
            return key in reported
        # The first occurrence may be the chapter title itself, repeated
        # afterwards as the running header; never drop that one.
        return first_heading.get((position, key)) != index

    result: list[tuple[int, list[Block]]] = []
    for index, (page, blocks) in enumerate(zip(sorted_pages, page_blocks)):
        if not blocks:
            result.append((page.page, []))
            continue
        drop_first = should_drop(blocks[0], "first", index)
        if len(blocks) == 1:
            drop_first = drop_first or should_drop(blocks[0], "last", index)
            drop_last = drop_first
        else:
            drop_last = should_drop(blocks[-1], "last", index)
        kept = [
            block
            for position, block in enumerate(blocks)
            if not (
                (position == 0 and drop_first)
                or (position == len(blocks) - 1 and drop_last)
            )
        ]
        result.append((page.page, kept))
    return result


@dataclass
class _FootnoteRef:
    """A footnote plus the last non-footnote block seen before it."""

    anchor: Block | None
    block: Block


def _extract_footnotes(
    pages_data: list[tuple[int, list[Block]]],
) -> tuple[list[tuple[int, list[Block]]], list[_FootnoteRef]]:
    """Step 2 (extraction): remove footnotes, remembering their anchor block."""
    footnotes: list[_FootnoteRef] = []
    cleaned: list[tuple[int, list[Block]]] = []
    anchor: Block | None = None
    for page_number, blocks in pages_data:
        kept: list[Block] = []
        for block in blocks:
            if block.type == "footnote":
                footnotes.append(_FootnoteRef(anchor, block))
            else:
                kept.append(block)
                anchor = block
        cleaned.append((page_number, kept))
    return cleaned, footnotes


def _is_body_block(block: Block) -> bool:
    return block.type not in _BODY_EXCLUDED


def _ends_with_sentence_punctuation(text: str) -> bool:
    stripped = text.rstrip()
    while stripped and stripped[-1] in _CLOSING_CHARS:
        stripped = stripped[:-1].rstrip()
    return bool(stripped) and stripped[-1] in _SENTENCE_ENDING


def _starts_with_lowercase(text: str) -> bool:
    stripped = text.lstrip()
    return bool(stripped) and stripped[0].islower()


def _starts_with_dialogue_dash(text: str) -> bool:
    stripped = text.lstrip()
    return bool(stripped) and stripped[0] in _DIALOGUE_DASHES


def _join_texts(previous: str, following: str) -> str:
    prev = previous.rstrip()
    nxt = following.lstrip()
    if not prev:
        return nxt
    if not nxt:
        return prev
    # "word-" / "word<soft hyphen>" + lowercase: join with no space, no hyphen
    if (
        prev[-1] in ("-", "\u00ad")
        and len(prev) >= 2
        and prev[-2].isalpha()
        and nxt[0].islower()
    ):
        return prev[:-1] + nxt
    return f"{prev} {nxt}"


def _should_join(previous: Block, following: Block) -> bool:
    if _starts_with_dialogue_dash(following.text):
        return False
    if previous.type != following.type or previous.type not in ("paragraph", "quote"):
        return False
    if previous.continues_next and following.continues_previous:
        return True
    if previous.continues_next or following.continues_previous:
        return not _ends_with_sentence_punctuation(previous.text)
    return not _ends_with_sentence_punctuation(
        previous.text
    ) and _starts_with_lowercase(following.text)


def _remove_by_identity(blocks: list[Block], target: Block) -> None:
    for position, block in enumerate(blocks):
        if block is target:
            del blocks[position]
            return


def _unbroken_runs(pages: list[PageText]) -> dict[int, int]:
    """Number the stretches of pages a paragraph may run through: consecutive,
    readable and not front pages."""
    runs: dict[int, int] = {}
    run, previous = 0, None
    for page in pages:
        if previous is not None and (
            page.page != previous.page + 1
            or "none" in (page.engine, previous.engine)
            or page.kind in _FRONT_KINDS
            or previous.kind in _FRONT_KINDS
        ):
            run += 1
        runs[page.page], previous = run, page
    return runs


def _unread_note(page: int, language: str) -> Block:
    if turkish_lower(language).startswith("tr"):
        return Block("paragraph", f"[PDF sayfası {page} okunamadı]")
    return Block("paragraph", f"[PDF page {page} could not be read]")


def _join_split_paragraphs(
    pages_data: list[tuple[int, list[Block]]], runs: dict[int, int]
) -> dict[int, int]:
    """Step 3: join paragraphs/quotes split across page breaks.

    Returns a map from id(removed block) to id(block it merged into),
    so footnote anchors pointing at removed blocks can be re-pointed.
    """
    merged_into: dict[int, int] = {}
    pending: Block | None = None  # last body block of the previous pages
    pending_run = 0
    for page_number, blocks in pages_data:
        if runs[page_number] != pending_run:
            pending = None
        first_body = next((b for b in blocks if _is_body_block(b)), None)
        if pending is not None and first_body is not None and _should_join(
            pending, first_body
        ):
            pending.text = _join_texts(pending.text, first_body.text)
            pending.continues_next = first_body.continues_next
            merged_into[id(first_body)] = id(pending)
            _remove_by_identity(blocks, first_body)
        last_body = next(
            (b for b in reversed(blocks) if _is_body_block(b)), None
        )
        if last_body is not None:
            pending, pending_run = last_body, runs[page_number]
        # A page with no body block leaves `pending` in place, so a
        # paragraph can span three or more pages (and blank pages).
    return merged_into


@dataclass
class _ChapterBuilder:
    title: str
    first_page: int
    blocks: list[Block] = field(default_factory=list)
    accepting_title: bool = True  # still collecting consecutive headings


def _build_chapters(
    items: list[tuple[int, Block]],
    book_title: str,
    language: str,
    default_first_page: int,
    is_number_of: _PageNumberTest,
) -> tuple[list[Chapter], dict[int, int]]:
    """Step 4: split the flat block flow into chapters.

    Returns the chapters plus a map id(block) -> chapter index, covering
    title headings too, for footnote placement.
    """
    heading_levels = [
        block.level
        for _page, block in items
        if block.type == "heading" and block.level >= 1
    ]
    if not heading_levels:
        chapter_level: int | None = None
    elif 1 in heading_levels:
        chapter_level = 1
    else:
        chapter_level = min(heading_levels)

    front_title = (
        "Başlangıç" if turkish_lower(language).startswith("tr") else "Front matter"
    )

    builders: list[_ChapterBuilder] = []
    block_to_chapter: dict[int, int] = {}
    current: _ChapterBuilder | None = None

    def start(title: str, first_page: int, accepting: bool) -> _ChapterBuilder:
        nonlocal current
        current = _ChapterBuilder(title, first_page, accepting_title=accepting)
        builders.append(current)
        return current

    for page_number, block in items:
        if chapter_level is None:
            if current is None:
                start(book_title, page_number, accepting=False)
            assert current is not None
            current.blocks.append(block)
            block_to_chapter[id(block)] = len(builders) - 1
            continue

        if block.type == "heading" and block.level == chapter_level:
            heading_text = block.text.strip()
            if current is not None and _titles_equal(heading_text, current.title, page_number, is_number_of):
                # Repeat of the current chapter title: dropped, same chapter.
                block_to_chapter[id(block)] = len(builders) - 1
                continue
            if current is not None and current.accepting_title:
                if heading_text:
                    current.title = f"{current.title} – {heading_text}"
                block_to_chapter[id(block)] = len(builders) - 1
                continue
            start(heading_text or book_title, page_number, accepting=True)
            block_to_chapter[id(block)] = len(builders) - 1
            continue

        if current is None:
            start(front_title, page_number, accepting=False)
        assert current is not None
        current.blocks.append(block)
        current.accepting_title = False
        block_to_chapter[id(block)] = len(builders) - 1

    if not builders:
        builders.append(_ChapterBuilder(book_title, default_first_page))

    chapters = [
        Chapter(title=b.title, blocks=list(b.blocks), first_page=b.first_page)
        for b in builders
    ]
    return chapters, block_to_chapter


def _place_footnotes(
    chapters: list[Chapter],
    footnotes: list[_FootnoteRef],
    block_to_chapter: dict[int, int],
    merged_into: dict[int, int],
) -> None:
    """Step 2 (placement): append each footnote at the end of its chapter."""
    for footnote in footnotes:
        chapter_index = 0
        anchor = footnote.anchor
        if anchor is not None:
            anchor_id = id(anchor)
            while anchor_id in merged_into:
                anchor_id = merged_into[anchor_id]
            chapter_index = block_to_chapter.get(anchor_id, 0)
        chapters[chapter_index].blocks.append(footnote.block)


def _apply_kinds(
    pages: list[PageText], images: Path | None, pictured: frozenset[int] | set[int] = frozenset()
) -> tuple[list[PageText], str]:
    """Turn covers and pictures into images, drop blank and contents pages, and
    keep title pages from starting chapters. Returns the pages and the cover."""
    cover = ""
    body_started = False
    in_contents = False
    # The book's name inside the book, as on a half title, is not a chapter.
    front_blocks = [b.text for p in pages if p.kind in ("cover", "title") for b in p.blocks]
    names = {_squeezed(text) for text in front_blocks} - {""}
    all_names = _squeezed(" ".join(front_blocks))
    result = []
    for page in pages:
        words = word_count(page)
        blocks = [replace(b) for b in page.blocks]
        picture_file = images / f"page-{page.page:04d}.jpg" if images else None
        source = str(picture_file) if picture_file and picture_file.is_file() else ""
        if page.kind == "blank":
            continue
        # Dropped only if it is titled "Contents" or continues such a page; a page
        # that was wrongly called contents stays in the book as text.
        # Without Ember nothing names a continuation, so there its lines decide.
        continues = in_contents and (
            looks_like_contents(page) or (page.kind == "contents" and words <= KEEP_TEXT_WORDS)
        )
        in_contents = (page.kind == "contents" and (has_contents_title(page) or continues)) or (
            page.engine == "glm" and page.kind == "text" and continues
        )
        if in_contents:
            continue
        if page.kind in ("cover", "image") and source:
            picture = Block("image", _describe(page), source=source)
            if page.kind == "cover" and not cover and not body_started:
                cover, picture = source, None
            # Only the few words of a cover are left to its picture. A picture page
            # keeps all its text: it may be a dedication with an ornament.
            drop = page.kind == "cover" and page.engine != "glm" and words <= KEEP_TEXT_WORDS
            kept = [b for b in blocks if b.type == "caption"] if drop else blocks
            blocks = ([picture] if picture else []) + [b for b in kept if b.text.strip() != "[…]"]
        if not body_started:
            front = page.kind in _FRONT_KINDS
            for b in blocks:
                if b.type == "heading" and (front or _is_book_name(b.text, names, all_names)):
                    b.type, b.level = "paragraph", 0
        if page.kind == "index":
            for b in blocks:  # the letters A, B, C are not chapters
                if b.type == "heading" and len(_normalize_key(b.text).replace(" ", "")) <= 3:
                    b.level = 3
        if page.kind == "text" and page.page in pictured and source:
            blocks.append(Block("image", f"PDF {page.page}", source=source))
        if page.kind == "text" and words > 100:
            body_started = True
        result.append(replace(page, blocks=blocks))
    return result, cover


def _level_numbered_headings(pages: list[PageText]) -> None:
    """Level a numbered level-1 heading like its numbered neighbours when
    most numbered headings in the book share that neighbour's level."""
    numbered: list[tuple[Block, int]] = []
    for page in pages:
        for block in page.blocks:
            if block.type != "heading":
                continue
            match = re.match(r"^\s*(\d{1,2})\s*[-–—.)]\s*\D", block.text)
            if match:
                numbered.append((block, int(match.group(1))))
    if not numbered:
        return
    while True:
        changed = False
        for index, (block, number) in enumerate(numbered):
            if block.level != 1:
                continue
            counts = Counter(item.level for item, _ in numbered)
            levels = []
            if index > 0 and numbered[index - 1][1] == number - 1:
                levels.append(numbered[index - 1][0].level)
            if index + 1 < len(numbered) and numbered[index + 1][1] == number + 1:
                levels.append(numbered[index + 1][0].level)
            for level in levels:
                if level > 1 and counts[level] * 2 > len(numbered):
                    block.level = level
                    changed = True
                    break
        if not changed:
            break


def _describe(page: PageText) -> str:
    captions = [b.text for b in page.blocks if b.type == "caption"]
    return " ".join(" ".join(captions or [page.text]).replace("[…]", "").split())[:200]


def assemble(
    pages: list[PageText],
    title: str,
    author: str,
    language: str,
    images: Path | None = None,
    pictured: frozenset[int] | set[int] = frozenset(),
) -> Book:
    """Turn per-page blocks into a book. Deterministic; no text is lost
    except dropped running headers, page numbers and duplicate titles
    (joined paragraphs merge their text into one block). `pictured` pages keep
    their text and get their picture after it. A page no engine could read
    leaves a note in its place."""
    pages = sorted(pages, key=lambda page: page.page)
    sorted_pages, cover = _apply_kinds(pages, images, pictured)
    for page in sorted_pages:
        if page.engine == "none":
            page.blocks = [_unread_note(page.page, language)]
    _level_numbered_headings(sorted_pages)
    is_number_of = _page_number_test(pages)
    pages_data = _drop_running_headers_and_page_numbers(sorted_pages, is_number_of)
    pages_data, footnotes = _extract_footnotes(pages_data)
    merged_into = _join_split_paragraphs(pages_data, _unbroken_runs(pages))
    items = [
        (page_number, block)
        for page_number, blocks in pages_data
        for block in blocks
    ]
    default_first_page = sorted_pages[0].page if sorted_pages else 1
    chapters, block_to_chapter = _build_chapters(
        items, title, language, default_first_page, is_number_of
    )
    _place_footnotes(chapters, footnotes, block_to_chapter, merged_into)
    return Book(title=title, author=author, language=language, chapters=chapters, cover=cover)
