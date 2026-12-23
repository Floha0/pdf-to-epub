"""What sort of page it is, and what that means for the book.

Ember names the kind while reading. This module makes sure that a wrong name
cannot lose text, and guesses the kind when Ember is not used.
"""

from __future__ import annotations

import re
from pathlib import Path

from PIL import Image

from .models import PageText
from .quality import Speller

# More words than this and the text is kept, whatever the kind.
KEEP_TEXT_WORDS = 40
_CONTENTS_LINE = re.compile(r"(?<![^\W_])(\d{1,4}|[ivxlc]{1,8})(\s*[-–]\s*\d{1,4})?\s*$", re.IGNORECASE)

_CONTENTS_TITLE = re.compile(r"(i|İ)(ç|Ç)(i|İ)ndek(i|İ)ler|İÇİNDEKİLER|(table of )?contents", re.IGNORECASE)


def word_count(page: PageText | None) -> int:
    return len(re.findall(r"[^\W_]{2,}", page.text)) if page else 0


def _paper(image: Path) -> tuple[float, float]:
    """Mean brightness (0-255) and the share of dark pixels, without the edges."""
    with Image.open(image) as im:
        im.draft("L", (400, 400))
        small = im.convert("L").resize((200, 280))
    w, h = small.size
    histogram = small.crop((w // 12, h // 12, w - w // 12, h - h // 12)).histogram()
    total = sum(histogram)
    return sum(i * n for i, n in enumerate(histogram)) / total, sum(histogram[:170]) / total


def looks_blank(image: Path) -> bool:
    """White paper with at most some specks."""
    brightness, dark = _paper(image)
    return brightness > 200 and dark < 0.001


def has_contents_title(page: PageText) -> bool:
    """An index also has lines that end in numbers, so the title must say it."""
    return any(_CONTENTS_TITLE.fullmatch(b.text.strip()) for b in page.blocks[:3])


def looks_like_contents(page: PageText) -> bool:
    lines = [line for b in page.blocks if b.type != "heading" for line in b.text.splitlines() if line.strip()]
    return len(lines) >= 3 and sum(bool(_CONTENTS_LINE.search(x)) for x in lines) / len(lines) >= 0.6


def pages_to_picture(pages: list[PageText], speller: Speller | None) -> set[int]:
    """Text pages whose picture belongs in the book as well: parts were
    unreadable, or the page reproduces a document in another language."""
    texts = [p for p in pages if p.kind == "text"]
    found = {p.page for p in texts if "[…]" in p.text}
    if speller is None or not speller.available:
        return found
    words = {p.page: re.findall(r"[^\W\d_]{3,}", p.text) for p in texts}
    unknown = speller.unknown(sorted({w for ws in words.values() for w in ws}))
    foreign = {n for n, ws in words.items() if len(ws) >= 40 and sum(w in unknown for w in ws) > 0.65 * len(ws)}
    # Many such pages mean another language or a wrong setting, not documents.
    return found | foreign if len(foreign) <= max(3, len(texts) // 10) else found


def is_part_number(page: PageText) -> bool:
    return any(b.type == "heading" and re.search(r"[^\W_]", b.text) for b in page.blocks)


def settle_kind(page: PageText, other: PageText | None, image: Path, *, by_model: bool, at_edge: bool) -> str:
    """The kind to act on. `at_edge`: first or last page of the PDF."""
    words = max(word_count(page), word_count(other))
    kind = page.kind
    if by_model and words == 0 and kind in ("text", "blank") and is_part_number(page):
        return "text"  # a page with only "I" or "2" on it opens a part of the book
    if not by_model:
        if words == 0:
            kind = "blank"
        elif at_edge and words <= KEEP_TEXT_WORDS and _paper(image)[0] <= 200:
            kind = "cover"
        elif words <= KEEP_TEXT_WORDS and _paper(image)[1] > 0.04:
            kind = "image"  # far more ink than so few words need
        else:
            kind = "contents" if has_contents_title(page) and looks_like_contents(page) else "text"
    if kind == "blank":
        if words:
            return "text"
        return "blank" if looks_blank(image) else "image"
    if kind == "text" and words == 0:
        return "blank" if looks_blank(image) else "image"
    return kind
