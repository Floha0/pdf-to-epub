"""Accepted corrections from a review, plus locating a word on the page."""

from __future__ import annotations

import difflib
import html
import re
import subprocess
import unicodedata
from collections import Counter
from dataclasses import replace
from pathlib import Path

from .models import PageText

_QUOTES = str.maketrans(
    {
        "‘": "'",
        "’": "'",
        "‚": "'",
        "‛": "'",
        "`": "'",
        "´": "'",
        "ʼ": "'",
        "′": "'",
        "‹": "'",
        "›": "'",
        "“": '"',
        "”": '"',
        "„": '"',
        "«": '"',
        "»": '"',
    }
)

_APOSTROPHES = frozenset("'") | {chr(code) for code, value in _QUOTES.items() if value == "'"}
_APOS_CLASS = re.escape("".join(sorted(_APOSTROPHES)))
# Bounded runs: unbounded ones take quadratic time on a very long run of letters.
_SUFFIX_WORD_RE = re.compile(r"([^\W\d_]{1,60})([" + _APOS_CLASS + r"])([^\W\d_]{1,60})")
_SUFFIX_FOLD = str.maketrans(
    {"ı": "i", "i": "i", "u": "i", "ü": "i", "î": "i", "û": "i", "a": "e", "e": "e", "â": "e"}
)

_PAGE_RE = re.compile(r'<page\b[^>]*\bwidth="([^"]+)"[^>]*\bheight="([^"]+)"[^>]*>')
_WORD_RE = re.compile(r"<word\b([^>]*)>(.*?)</word>", re.DOTALL)


def _normalize(text: str) -> str:
    return " ".join(text.translate(_QUOTES).split())


def _is_word_char(char: str) -> bool:
    return char == "_" or char.isalnum()


def find(text: str, wrong: str) -> list[tuple[int, int]]:
    """Every occurrence of `wrong` in one text, as (start, end) spans."""
    if not isinstance(text, str) or not isinstance(wrong, str):
        return []
    needle = _normalize(wrong)
    if not needle:
        return []
    haystack = text.translate(_QUOTES)
    pattern = r"\s+".join(re.escape(part) for part in needle.split(" "))
    found: list[tuple[int, int]] = []
    for match in re.finditer(pattern, haystack):
        start, end = match.span()
        if _is_word_char(needle[0]) and start > 0 and _is_word_char(haystack[start - 1]):
            continue
        if _is_word_char(needle[-1]) and end < len(haystack) and _is_word_char(haystack[end]):
            continue
        found.append((start, end))
    return found


def places(page: PageText, wrong: str) -> int:
    """How many times `wrong` occurs in the blocks of one page."""
    if page is None:
        return 0
    return sum(len(find(block.text, wrong)) for block in page.blocks)


def _clean_item(raw: object) -> dict | None:
    if isinstance(raw, dict):
        page, wrong, replacement = raw.get("page"), raw.get("wrong"), raw.get("replacement")
    else:
        page = getattr(raw, "page", None)
        wrong = getattr(raw, "wrong", None)
        replacement = getattr(raw, "replacement", None)
    if isinstance(page, bool) or not isinstance(page, int) or not isinstance(wrong, str) or not wrong.strip():
        return None
    if not isinstance(replacement, str):
        return None
    return {"page": page, "wrong": wrong, "replacement": replacement}


def clean_items(data: object) -> list[dict]:
    """The valid correction items of a parsed corrections file."""
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        return []
    return [item for raw in data["items"] if (item := _clean_item(raw)) is not None]


def corrections_path(folder: Path, mode: str) -> Path:
    return Path(folder) / f"corrections-{mode}.json"


def replacements_path(folder: Path, mode: str) -> Path:
    return Path(folder) / f"replacements-{mode}.json"


def _clean_rule(raw: object) -> dict | None:
    if isinstance(raw, dict):
        find_text, replacement = raw.get("find"), raw.get("replace")
    else:
        find_text = getattr(raw, "find", None)
        replacement = getattr(raw, "replace", None)
    if not isinstance(find_text, str) or not isinstance(replacement, str):
        return None
    if not find_text.strip() or not replacement.strip():
        return None
    return {"find": find_text, "replace": replacement}


def clean_rules(data: object) -> list[dict]:
    """The valid rules of a parsed replacements file, in file order."""
    if not isinstance(data, dict) or not isinstance(data.get("rules"), list):
        return []
    return [rule for raw in data["rules"] if (rule := _clean_rule(raw)) is not None]


def _rules_of(rules: object) -> list[dict]:
    if isinstance(rules, dict):
        return clean_rules(rules)
    if isinstance(rules, (list, tuple)):
        return [rule for raw in rules if (rule := _clean_rule(raw)) is not None]
    return []


# Where rules must not change the text again: (page, block index) -> spans that
# accepted corrections wrote.
Kept = dict[tuple[int, int], list[tuple[int, int]]]


def _overlaps(spans: list[tuple[int, int]], start: int, end: int) -> bool:
    return any(first < end and start < last for first, last in spans)


def _splice(marks: list[tuple], start: int, end: int, length: int, owners: frozenset | None) -> tuple[list[tuple], list[int]]:
    """The marks of a block after text[start:end] became `length` characters.

    A mark is (start, end, owners): the rules that wrote the span, or None for
    a correction. Also returns the rules whose text a correction overwrote.
    """
    delta = length - (end - start)
    first, last = start, end
    result: list[tuple] = []
    overwritten: list[int] = []
    for mark_start, mark_end, mark_owners in marks:
        if mark_end <= start:
            result.append((mark_start, mark_end, mark_owners))
        elif mark_start >= end:
            result.append((mark_start + delta, mark_end + delta, mark_owners))
        else:
            first, last = min(first, mark_start), max(last, mark_end)
            if owners is None:
                overwritten.extend(mark_owners or ())
            else:
                owners |= mark_owners
    result.append((first, last + delta, owners))
    return result, overwritten


def _unchanged(old: str, new: str) -> tuple[int, int]:
    """Length of the whole words that start and end both texts; (0, 0) if they are
    equal, because then the user has confirmed the text as it stands."""
    if old == new:
        return 0, 0
    before, after = old.split(" "), new.split(" ")
    head = tail = 0
    limit = min(len(before), len(after)) - 1
    while head < limit and before[head] == after[head]:
        head += 1
    while tail < limit - head and before[-1 - tail] == after[-1 - tail]:
        tail += 1
    return sum(len(w) + 1 for w in before[:head]), sum(len(w) + 1 for w in before[len(before) - tail :])


def apply_marked(
    pages: list[PageText], items: object, rules: object
) -> tuple[list[PageText], list[dict], list[Counter], Kept]:
    """Corrections, then rules, then the corrections that matched nothing before the rules.

    A rule leaves alone what a correction wrote. Returns the copied pages, the
    corrections that never matched, how many places each rule changed per
    (page, block index), and the places the corrections wrote.
    """
    cleaned: list[dict] = []
    if isinstance(items, dict):
        cleaned = clean_items(items)
    elif isinstance(items, list):
        cleaned = [item for raw in items if (item := _clean_item(raw)) is not None]
    rule_list = _rules_of(rules)
    result = [replace(page, blocks=[replace(block) for block in page.blocks]) for page in pages]
    by_page: dict[int, list[PageText]] = {}
    for page in result:
        by_page.setdefault(page.page, []).append(page)
    counts: list[Counter] = [Counter() for _ in rule_list]
    marks: dict[tuple[int, int], list[tuple]] = {}

    def write(page: PageText, index: int, start: int, end: int, new: str, owners: frozenset | None) -> None:
        text = page.blocks[index].text
        key = (page.page, index)
        marks[key], overwritten = _splice(marks.get(key, []), start, end, len(new), owners)
        for rule in overwritten:
            counts[rule][key] -= 1
        page.blocks[index] = replace(page.blocks[index], text=text[:start] + new + text[end:])

    def correct(item: dict) -> bool:
        matched = False
        for page in by_page.get(item["page"], []):
            for index, block in enumerate(page.blocks):
                for start, end in reversed(find(block.text, item["wrong"])):
                    matched = True
                    head, tail = _unchanged(block.text[start:end], item["replacement"])
                    new = item["replacement"][head : len(item["replacement"]) - tail]
                    write(page, index, start + head, end - tail, new, None)
        return matched

    missed = [item for item in cleaned if not correct(item)]
    for number, rule in enumerate(rule_list):
        for page in result:
            for index, block in enumerate(page.blocks):
                for start, end in reversed(find(block.text, rule["find"])):
                    key = (page.page, index)
                    if _overlaps([mark[:2] for mark in marks.get(key, []) if mark[2] is None], start, end):
                        continue
                    replacement = rule["replace"]
                    apostrophe = next((char for char in block.text[start:end] if char in _APOSTROPHES), None)
                    if apostrophe is not None:
                        replacement = "".join(
                            apostrophe if char in _APOSTROPHES else char
                            for char in replacement
                        )
                    counts[number][key] += 1
                    write(page, index, start, end, replacement, frozenset((number,)))
    if rule_list:
        missed = [item for item in missed if not correct(item)]
    kept = {
        key: spans
        for key, block_marks in marks.items()
        if (spans := [mark[:2] for mark in block_marks if mark[2] is None])
    }
    return result, missed, counts, kept


def apply_reporting(pages: list[PageText], items: object) -> tuple[list[PageText], list[dict]]:
    """Copies of `pages` with every correction applied, in list order, plus the items that matched nothing."""
    return apply_all(pages, items, [])


def apply(pages: list[PageText], items: object) -> list[PageText]:
    """Copies of `pages` with every correction applied, in list order."""
    return apply_reporting(pages, items)[0]


def apply_rules(pages: list[PageText], rules: object) -> tuple[list[PageText], list[int]]:
    """Copies of `pages` with every rule applied in order, plus how many places each rule changed."""
    result, _missed, counts, _kept = apply_marked(pages, [], rules)
    return result, [sum(count.values()) for count in counts]


def apply_all(
    pages: list[PageText], items: object, rules: object
) -> tuple[list[PageText], list[dict]]:
    """Corrections, then rules, then the corrections that matched nothing before the rules."""
    result, missed, _counts, _kept = apply_marked(pages, items, rules)
    return result, missed


def search(pages: list[PageText], text: str, kept: Kept | None = None) -> dict:
    """How often `text` occurs in `pages`, where, and up to three places with context.

    Places that rules leave alone (`kept`) are not counted.
    """
    found_pages: set[int] = set()
    samples: list[dict] = []
    count = 0
    if not isinstance(text, str) or not text.strip():
        return {"count": 0, "pages": [], "samples": samples}
    for page in pages or []:
        for index, block in enumerate(page.blocks):
            for start, end in find(block.text, text):
                if kept and _overlaps(kept.get((page.page, index), []), start, end):
                    continue
                count += 1
                found_pages.add(page.page)
                if len(samples) < 3:
                    samples.append(
                        {
                            "page": page.page,
                            "before": block.text[max(0, start - 40) : start],
                            "match": block.text[start:end],
                            "after": block.text[end : end + 40],
                        }
                    )
    return {"count": count, "pages": sorted(found_pages), "samples": samples}


def _blocks_suffix_word(char: str) -> bool:
    return char == "_" or char.isalnum() or char in _APOSTROPHES


def suffix_groups(pages: list[PageText], kept: Kept | None = None) -> list[dict]:
    """Names whose suffix after the apostrophe is spelled in more than one way.

    Each group lists its spellings, the most frequent one first. Which one is
    right is for the user to say.
    """
    groups: dict[tuple[str, str], set[str]] = {}
    for page in pages or []:
        for index, block in enumerate(page.blocks):
            text = block.text
            for match in _SUFFIX_WORD_RE.finditer(text):
                start, end = match.span()
                if kept and _overlaps(kept.get((page.page, index), []), start, end):
                    continue
                if start > 0 and _blocks_suffix_word(text[start - 1]):
                    continue
                if end < len(text) and _blocks_suffix_word(text[end]):
                    continue
                name, suffix = match.group(1), match.group(3)
                if name[0].isupper() and suffix.islower():
                    groups.setdefault((name, suffix.translate(_SUFFIX_FOLD)), set()).add(f"{name}’{suffix}")
    result: list[dict] = []
    for spellings in groups.values():
        if len(spellings) > 1:
            found = [{"text": text, **search(pages, text, kept)} for text in sorted(spellings)]
            result.append({"spellings": sorted(found, key=lambda item: -item["count"])})
    result.sort(key=lambda group: (-sum(s["count"] for s in group["spellings"][1:]), group["spellings"][0]["text"]))
    return result


def _fold(text: str) -> str:
    lowered = text.lower().replace("ı", "i")
    decomposed = unicodedata.normalize("NFKD", lowered)
    return "".join(
        char
        for char in decomposed
        if not unicodedata.combining(char) and char.isalnum()
    )


def _fallback_box(page_text: object, wrong: str, printed: str) -> tuple[float, float, float, float]:
    text = getattr(page_text, "text", page_text)
    if not isinstance(text, str):
        text = ""
    position = None
    for target in (wrong, printed):
        if isinstance(target, str) and target:
            spans = find(text, target)
            if spans:
                position = spans[0][0]
                break
    if position is None or not text:
        ratio = 0.5
    else:
        ratio = min(1.0, max(0.0, position / len(text)))
    center = 0.08 + ratio * (0.92 - 0.08)
    return (0.0, max(0.0, center - 0.08), 1.0, min(1.0, center + 0.08))


def _attr(attrs: str, name: str) -> str | None:
    match = re.search(rf'\b{name}="([^"]*)"', attrs)
    return match.group(1) if match else None


def locate(
    pdf: Path, page: int, page_text: object, wrong: str, printed: str
) -> tuple[float, float, float, float]:
    """Where `wrong`/`printed` sits on the page, as fractions (x0, y0, x1, y1)."""
    try:
        resolved = Path(pdf).expanduser().resolve()
    except Exception:  # noqa: BLE001 - a bad path means the estimate below
        return _fallback_box(page_text, wrong, printed)
    args = [
        "pdftotext",
        "-bbox",
        "-f", str(page),
        "-l", str(page),
        str(resolved),
        "-",
    ]
    try:
        done = subprocess.run(args, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return _fallback_box(page_text, wrong, printed)
    if getattr(done, "returncode", 1) != 0:
        return _fallback_box(page_text, wrong, printed)
    output = done.stdout
    if isinstance(output, bytes):
        output = output.decode("utf-8", "replace")
    if not isinstance(output, str):
        return _fallback_box(page_text, wrong, printed)
    page_match = _PAGE_RE.search(output)
    if not page_match:
        return _fallback_box(page_text, wrong, printed)
    try:
        page_width, page_height = float(page_match.group(1)), float(page_match.group(2))
    except ValueError:
        return _fallback_box(page_text, wrong, printed)
    if page_width <= 0 or page_height <= 0:
        return _fallback_box(page_text, wrong, printed)

    words: list[dict] = []
    line_id = -1
    line_y = line_height = 0.0
    for word_match in _WORD_RE.finditer(output):
        attrs, raw_text = word_match.group(1), word_match.group(2)
        try:
            x0 = float(_attr(attrs, "xMin"))  # type: ignore[arg-type]
            y0 = float(_attr(attrs, "yMin"))  # type: ignore[arg-type]
            x1 = float(_attr(attrs, "xMax"))  # type: ignore[arg-type]
            y1 = float(_attr(attrs, "yMax"))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            continue
        folded = _fold(html.unescape(raw_text))
        if not folded:
            continue
        height = y1 - y0
        if line_id < 0 or abs(y0 - line_y) > 0.5 * max(height, line_height):
            line_id += 1
            line_y, line_height = y0, height
        words.append(
            {"x0": x0, "y0": y0, "x1": x1, "y1": y1, "folded": folded, "line": line_id}
        )
    if not words:
        return _fallback_box(page_text, wrong, printed)

    best_ratio = -1.0
    best_span: tuple[int, int] | None = None
    seen_targets: set[str] = set()
    for raw_target in (printed, wrong):
        if not isinstance(raw_target, str):
            continue
        target = _fold(raw_target)
        if not target or target in seen_targets:
            continue
        seen_targets.add(target)
        for start in range(len(words)):
            joined = ""
            for end in range(start, len(words)):
                joined += words[end]["folded"]
                if len(joined) >= len(target):
                    ratio = difflib.SequenceMatcher(None, joined, target).ratio()
                    if ratio > best_ratio:
                        best_ratio, best_span = ratio, (start, end)
                    break
    if best_span is None or best_ratio < 0.75:
        return _fallback_box(page_text, wrong, printed)

    start, end = best_span
    first_line = words[start]["line"]
    line_words = [w for w in words[start : end + 1] if w["line"] == first_line]
    x0 = min(w["x0"] for w in line_words) / page_width
    y0 = min(w["y0"] for w in line_words) / page_height
    x1 = max(w["x1"] for w in line_words) / page_width
    y1 = max(w["y1"] for w in line_words) / page_height
    pad_x = 0.12  # of the page: enough neighbouring words to find the place
    pad_y = 0.9 * (y1 - y0)
    return (
        min(1.0, max(0.0, x0 - pad_x)),
        min(1.0, max(0.0, y0 - pad_y)),
        min(1.0, max(0.0, x1 + pad_x)),
        min(1.0, max(0.0, y1 + pad_y)),
    )
