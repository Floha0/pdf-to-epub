"""Finds missing and doubled scans from printed page numbers. No AI.

PDF page minus printed number stays constant through a book. When it drops,
printed pages are missing from the scan; when it grows, pages were scanned
twice or unnumbered pages (plates) were bound in.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field, replace
from itertools import groupby

from .models import Block, PageText

_MIN_SUPPORT = 3  # numbers that must agree before an offset is believed
_NEAR = 10  # a lone number this close to its neighbours may be a real jump, not a misreading


@dataclass
class Jump:
    after: int  # PDF pages between which the numbering jumps
    before: int
    pages: int  # > 0: this many printed pages are missing; < 0: extra pages


@dataclass
class Numbering:
    jumps: list[Jump] = field(default_factory=list)
    ignored: list[tuple[int, str]] = field(default_factory=list)  # (PDF page, number read)
    suspects: list[tuple[int, str, int]] = field(default_factory=list)  # page, number, pages as in Jump
    first_page: int | None = None  # PDF page of printed page 1
    status: str = "none"  # "ok", "irregular" or "none" (no usable numbers)
    fitting: set[int] = field(default_factory=set)  # PDF pages whose arabic number agrees with the book


def check_numbering(numbers: list[tuple[int, str]]) -> Numbering:
    """`numbers`: (PDF page, printed number as read) for every page that was read.

    Roman front matter is left alone: only arabic numbers are compared.
    """
    found = sorted((p, n.strip()) for p, n in numbers if n.strip())
    arabic = [(p, int(n)) for p, n in found if re.fullmatch(r"[0-9]{1,4}", n)]
    support = Counter(p - n for p, n in arabic)
    good = [(p, p - n) for p, n in arabic if support[p - n] >= _MIN_SUPPORT]
    result = Numbering()
    if not good or 2 * len(good) < len(arabic):
        result.status = "irregular" if len(arabic) >= 5 else "none"
        return result

    result.status = "ok"
    used = {p for p, _ in good}
    result.fitting = used
    roman = re.compile(r"[ivxlcdm]+", re.IGNORECASE)
    first_good = good[0][0]
    result.ignored = [
        (p, n) for p, n in found if p not in used and not (p < first_good and roman.fullmatch(n))
    ]
    runs = [(offset, [p for p, _ in group]) for offset, group in groupby(good, key=lambda g: g[1])]
    for (old, before), (new, after) in zip(runs, runs[1:]):
        result.jumps.append(Jump(before[-1], after[0], old - new))
    for p, n in arabic:
        if p in used:
            continue
        before = [offset for page, offset in good if page < p]
        pages = before[-1] - (p - n) if before else (p - n) - good[0][1]
        if 1 <= abs(pages) <= _NEAR:
            result.suspects.append((p, str(n), pages))
    first = runs[0][0] + 1
    result.first_page = first if first >= 1 else None
    return result


def restore_chapter_numbers(pages: list[PageText]) -> list[PageText]:
    """Copies of `pages` where a GLM page's number at the top is a chapter number.

    Such a number does not fit the book's numbering, so it goes back in front
    of the page as a level-1 heading. Roman numbers only count as page numbers
    before printed page 1. Without a settled numbering nothing changes.
    """
    numbering = check_numbering([(p.page, p.printed_page) for p in pages])
    if numbering.status != "ok":
        return list(pages)
    roman = re.compile(r"[ivxlcdm]+", re.IGNORECASE)
    result = []
    for page in pages:
        number = page.printed_page
        if page.engine != "glm" or not page.printed_page_at_top or not number:
            result.append(page)
            continue
        if re.fullmatch(r"[0-9]{1,4}", number):
            chapter = page.page not in numbering.fitting
        elif roman.fullmatch(number):
            chapter = numbering.first_page is not None and page.page >= numbering.first_page
        else:
            chapter = False
        if chapter:
            page = replace(
                page,
                blocks=[Block("heading", number, level=1), *page.blocks],
                printed_page="",
                printed_page_at_top=False,
            )
        result.append(page)
    return result


def describe(n: Numbering) -> list[str]:
    """Report lines, in Turkish like the rest of the report."""
    if n.status == "none":
        return ["Sayfa numarası bulunamadı; eksik sayfa kontrolü yapılamadı."]
    if n.status == "irregular":
        return ["Sayfa numaraları düzensiz (iki sayfalı tarama olabilir); eksik sayfa kontrolü yapılamadı."]
    lines = []
    if n.first_page:
        lines.append(f"Basılı 1. sayfa, PDF'in {n.first_page}. sayfası.")
    for j in n.jumps:
        where = f"PDF {j.after} ile {j.before} arasında"
        if j.pages > 0:
            lines.append(f"**{where} {j.pages} basılı sayfa eksik görünüyor.**")
        else:
            lines.append(f"{where} {-j.pages} fazla sayfa var: çift tarama veya numarasız sayfa.")
    for p, number, pages in n.suspects:
        what = f"{pages} sayfa eksik" if pages > 0 else f"{-pages} fazla sayfa"
        lines.append(f"**PDF {p} çevresine bakın:** okunan numara “{number}”; {what} olabilir ya da numara yanlış okunmuştur.")
    if not n.jumps and not n.suspects:
        lines.append("Numaralarda atlama yok.")
    listed = {p for p, _, _ in n.suspects}
    if ignored := [(p, t) for p, t in n.ignored if p not in listed]:
        lines.append("Uymadığı için yok sayılan numaralar: " + ", ".join(f"PDF {p}: “{t}”" for p, t in ignored))
    return lines
