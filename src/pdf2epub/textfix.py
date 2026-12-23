"""Small repairs of finished page texts. No AI: only code and the dictionary."""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass, replace

from .models import PageText
from .quality import Speller, _is_turkish, _lowercase

_NUMBER_RE = re.compile(r"(?<![^\W_])[0-9lIOo]+(?![^\W_])")
_AS_DIGIT = str.maketrans("lIOo", "1100")
_DOTS = {"ı": "ıi", "i": "ıi", "I": "Iİ", "İ": "Iİ"}
_DOTTED_WORD_RE = re.compile(r"(?<![\w'’])[^\W\d_]{4,}(?!\w)")
_WORD_RE = re.compile(r"[^\W\d_]+(?:1[^\W\d_]+)*(?:['’][^\W\d_]+(?:1[^\W\d_]+)*)?")
_APOSTROPHE_SUFFIX_RE = re.compile(r"['’][^\W_]+")
_APOSTROPHES = "'’"


@dataclass
class Fix:
    page: int
    before: str
    after: str


def _follows_capitalised_word(text: str, start: int) -> bool:
    match = re.search(r"([^\W\d_]+)\s$", text[max(0, start - 40) : start])
    return match is not None and match.group(1)[0].isupper()


def _number_fixes(text: str) -> list[tuple[int, int, str]]:
    edits = []
    for match in _NUMBER_RE.finditer(text):
        token = match.group()
        if sum(c.isdigit() for c in token) < 2:
            continue
        if token[-1] == "l" and sum(c.isdigit() for c in token) < 3:
            continue  # "10l" may be ten litres
        chars = list(token)
        for i in range(1, len(token) - 1):
            if token[i] in "lIOo" and token[i - 1].isdigit() and token[i + 1].isdigit():
                chars[i] = token[i].translate(_AS_DIGIT)
        whole = token.translate(_AS_DIGIT)
        if len(whole) == 4 and whole.isdigit() and 1000 <= int(whole) <= 2099 and not (
            token[0] == "I" and _follows_capitalised_word(text, match.start())
        ):
            chars = list(whole)
        fixed = "".join(chars)
        if fixed != token:
            edits.append((match.start(), match.end(), fixed))
    return edits


def _suspicious(stem: str) -> list[int]:
    found = []
    for i, char in enumerate(stem):
        if char == "I" and i > 0 and stem[i - 1].islower():
            found.append(i)
        elif char == "1" and 0 < i < len(stem) - 1 and stem[i - 1].isalpha() and stem[i + 1].isalpha():
            found.append(i)
        elif (
            char == "l"
            and 0 < i < len(stem) - 1
            and stem[i - 1].isupper()
            and stem[i + 1].isupper()
        ):
            found.append(i)
    return found


def _options(stem: str, index: int, turkish: bool) -> list[str]:
    if (
        0 < index < len(stem) - 1
        and stem[index - 1].isupper()
        and stem[index + 1].isupper()
    ):
        return ["I", "L", "İ"] if turkish else ["I", "L"]
    return ["l", "I", "ı"] if turkish else ["l", "I"]


def _candidates(stem: str, indices: list[int], turkish: bool) -> list[str]:
    choices = [_options(stem, i, turkish) for i in indices]
    result: list[str] = []
    for combo in itertools.product(*choices):
        chars = list(stem)
        for index, replacement in zip(indices, combo):
            chars[index] = replacement
        candidate = "".join(chars)
        if candidate not in result:
            result.append(candidate)
    return result


def _single_letter_tokens(text: str) -> list[tuple[int, int, str]]:
    tokens = []
    for i, char in enumerate(text):
        if not char.isalpha():
            continue
        if i > 0 and (text[i - 1].isalpha() or text[i - 1].isdigit()):
            continue
        if i + 1 < len(text) and (text[i + 1].isalpha() or text[i + 1].isdigit()):
            continue
        tokens.append((i, i + 1, char))
    return tokens


def _separator(text: str, left: tuple[int, int, str], right: tuple[int, int, str]) -> str:
    return text[left[1] : right[0]]


def _apostrophe_in(separator: str) -> str | None:
    for char in separator:
        if char in _APOSTROPHES:
            return char
    return None


def _chain_end(
    text: str, tokens: list[tuple[int, int, str]], start: int
) -> int:
    end = start + 1
    while end < len(tokens):
        separator = _separator(text, tokens[end - 1], tokens[end])
        if separator == " ":
            end += 1
            continue
        if (
            _apostrophe_in(separator) is not None
            and all(token[2].isupper() for token in tokens[start:end])
            and tokens[end][2].isupper()
            and set(separator) <= {" ", _apostrophe_in(separator) or ""}
        ):
            end += 1
            continue
        break
    return end


def _initial_prefix(text: str, start: int) -> tuple[int, str] | None:
    pos = start
    if pos > 0 and text[pos - 1] == " ":
        pos -= 1
    if pos <= 0 or text[pos - 1] != ".":
        return None
    pos -= 1
    if pos > 0 and text[pos - 1] == " ":
        pos -= 1
    if pos <= 0:
        return None
    initial = text[pos - 1]
    if not initial.isupper():
        return None
    if pos - 2 >= 0 and (text[pos - 2].isalpha() or text[pos - 2].isdigit()):
        return None
    return pos - 1, initial


def _capitalised(word: str, turkish: bool) -> str:
    if not word:
        return word
    lowered = _lowercase(word, "tr" if turkish else "en")
    first = lowered[0]
    if turkish and first == "i":
        first = "İ"
    elif turkish and first == "ı":
        first = "I"
    else:
        first = first.upper()
    return first + lowered[1:]


def _variants(joined: str, turkish: bool) -> list[str]:
    values = []
    for value in (_lowercase(joined, "tr" if turkish else "en"), joined, _capitalised(joined, turkish)):
        if value not in values:
            values.append(value)
    return values


def _is_known(word: str, unknown: set[str]) -> bool:
    checked = re.split(r"['’]", word, maxsplit=1)[0]
    if len(checked) < 2 or any(c.isdigit() for c in word):
        return False
    return word not in unknown and checked not in unknown


@dataclass
class _Occurrence:
    page_index: int
    block_index: int
    start: int
    end: int
    kind: str
    stem: str = ""
    suffix: str = ""
    candidates: list[str] | None = None
    variants: list[str] | None = None
    joined: str = ""
    prefix_start: int | None = None
    prefix_initial: str = ""


def _repair_dots(pages: list[PageText], speller: Speller) -> tuple[list[PageText], list[Fix]]:
    """Turkish ı/i in pages that only the local OCR read, where it is the usual mistake.

    Measured on 57 pages: 312 words mended, 7 spoiled. Pages that Ember read are
    left alone: there the image was already consulted. Circumflexes are not
    repaired, because the dictionary prefers the spelling without them.
    """
    words = {
        m.group()
        for p in pages
        if p.engine == "glm"
        for b in p.blocks
        for m in _DOTTED_WORD_RE.finditer(b.text)
        if 0 < sum(c in _DOTS for c in m.group()) <= 6
    }
    options = {
        w: ["".join(c) for c in itertools.product(*(_DOTS.get(c, c) for c in w)) if "".join(c) != w]
        for w in (speller.unknown(sorted(words)) if words else ())
    }
    unknown = speller.unknown(sorted({o for found in options.values() for o in found})) if options else set()
    known = {w: [o for o in found if o not in unknown] for w, found in options.items()}
    repair = {w: found[0] for w, found in known.items() if len(found) == 1}
    if not repair:
        return pages, []
    fixes: list[Fix] = []
    result = []
    for page in pages:
        if page.engine == "glm":

            def mend(m: re.Match[str], number: int = page.page) -> str:
                after = repair.get(m.group(), m.group())
                if after != m.group():
                    fixes.append(Fix(number, m.group(), after))
                return after

            page = replace(page, blocks=[replace(b, text=_DOTTED_WORD_RE.sub(mend, b.text)) for b in page.blocks])
        result.append(page)
    return result, fixes


def polish(
    pages: list[PageText], language: str, speller: Speller | None
) -> tuple[list[PageText], list[Fix]]:
    """Copies of `pages` with the repairs made, and what was repaired."""
    turkish = _is_turkish(language)
    available = speller is not None and getattr(speller, "available", True)

    occurrences: list[_Occurrence] = []
    originals: list[str] = []
    candidate_words: list[str] = []

    for page_index, page in enumerate(pages):
        for block_index, block in enumerate(page.blocks):
            text = block.text
            for start, end, replacement in _number_fixes(text):
                occurrences.append(
                    _Occurrence(page_index, block_index, start, end, "number", joined=replacement)
                )

            for match in _WORD_RE.finditer(text):
                if match.start() > 0 and (text[match.start() - 1].isalpha() or text[match.start() - 1].isdigit()):
                    continue
                token = match.group()
                apostrophe = next((i for i, c in enumerate(token) if c in _APOSTROPHES), None)
                stem = token[:apostrophe] if apostrophe is not None else token
                suffix = token[apostrophe:] if apostrophe is not None else ""
                if len(stem) < 3:
                    continue
                indices = _suspicious(stem)
                if not indices or len(indices) > 4 or not available:
                    continue
                candidates = _candidates(stem, indices, turkish)
                occurrences.append(
                    _Occurrence(
                        page_index,
                        block_index,
                        match.start(),
                        match.end(),
                        "word",
                        stem=stem,
                        suffix=suffix,
                        candidates=candidates,
                    )
                )
                if "1" not in stem and stem not in originals:
                    originals.append(stem)
                for candidate in candidates:
                    if candidate not in candidate_words:
                        candidate_words.append(candidate)

            tokens = _single_letter_tokens(text)
            index = 0
            while index < len(tokens):
                if not tokens[index][2].isupper():
                    index += 1
                    continue
                end_index = _chain_end(text, tokens, index)
                chain = tokens[index:end_index]
                if all(token[2].isupper() for token in chain):
                    if len(chain) >= 4:
                        joined_parts: list[str] = []
                        stem_parts: list[str] = []
                        seen_apostrophe = False
                        for pos, token in enumerate(chain):
                            if pos:
                                apostrophe = _apostrophe_in(
                                    _separator(text, chain[pos - 1], token)
                                )
                                if apostrophe:
                                    joined_parts.append(apostrophe)
                                    seen_apostrophe = True
                            joined_parts.append(token[2])
                            if not seen_apostrophe:
                                stem_parts.append(token[2])
                        joined = "".join(joined_parts)
                        stem = "".join(stem_parts)
                        variants: list[str] = []
                        for base in (stem, joined):
                            for variant in _variants(base, turkish):
                                if variant not in variants:
                                    variants.append(variant)
                        span_start, span_end = chain[0][0], chain[-1][1]
                        suffix = ""
                        suffix_match = _APOSTROPHE_SUFFIX_RE.match(text, span_end)
                        if suffix_match and not seen_apostrophe:
                            suffix = suffix_match.group()
                            span_end = suffix_match.end()
                        prefix = _initial_prefix(text, span_start)
                        occurrences.append(
                            _Occurrence(
                                page_index,
                                block_index,
                                span_start,
                                span_end,
                                "upper",
                                suffix=suffix,
                                variants=variants,
                                joined=joined,
                                prefix_start=prefix[0] if prefix else None,
                                prefix_initial=prefix[1] if prefix else "",
                            )
                        )
                        if available:
                            for variant in variants:
                                if variant not in candidate_words:
                                    candidate_words.append(variant)
                    index = end_index
                    continue
                pos = index
                while pos < end_index:
                    if not tokens[pos][2].isupper():
                        pos += 1
                        continue
                    word_end = pos + 1
                    while word_end < end_index and tokens[word_end][2].islower():
                        word_end += 1
                    if word_end - pos - 1 < 2:
                        pos += 1
                        continue
                    word_tokens = tokens[pos:word_end]
                    joined = "".join(token[2] for token in word_tokens)
                    span_start, span_end = word_tokens[0][0], word_tokens[-1][1]
                    suffix = ""
                    suffix_match = _APOSTROPHE_SUFFIX_RE.match(text, span_end)
                    if suffix_match:
                        suffix = suffix_match.group()
                        span_end = suffix_match.end()
                    prefix = _initial_prefix(text, span_start)
                    if len(word_tokens) >= 4:
                        occurrences.append(
                            _Occurrence(
                                page_index,
                                block_index,
                                span_start,
                                span_end,
                                "spaced",
                                suffix=suffix,
                                joined=joined,
                                prefix_start=prefix[0] if prefix else None,
                                prefix_initial=prefix[1] if prefix else "",
                            )
                        )
                    elif available:
                        variants = _variants(joined, turkish)
                        occurrences.append(
                            _Occurrence(
                                page_index,
                                block_index,
                                span_start,
                                span_end,
                                "upper",
                                suffix=suffix,
                                variants=variants,
                                joined=joined,
                                prefix_start=prefix[0] if prefix else None,
                                prefix_initial=prefix[1] if prefix else "",
                            )
                        )
                        for variant in variants:
                            if variant not in candidate_words:
                                candidate_words.append(variant)
                    pos = word_end
                index = end_index

    unknown_originals: set[str] = set()
    unknown_candidates: set[str] = set()
    if available and speller is not None:
        if originals:
            unknown_originals = set(speller.unknown(originals))
        if candidate_words:
            unknown_candidates = set(speller.unknown(candidate_words))

    edits_by_block: dict[tuple[int, int], list[tuple[int, int, str, str, str]]] = {}
    for occurrence in occurrences:
        page = pages[occurrence.page_index]
        start, end = occurrence.start, occurrence.end
        replacement = ""
        if occurrence.kind == "number":
            replacement = occurrence.joined
        elif occurrence.kind == "word":
            if "1" in occurrence.stem:
                is_unknown = True
            else:
                is_unknown = occurrence.stem in unknown_originals
            if not is_unknown or not occurrence.candidates:
                continue
            known = [c for c in occurrence.candidates if _is_known(c, unknown_candidates)]
            if len(known) != 1:
                continue
            replacement = known[0] + occurrence.suffix
        elif occurrence.kind == "upper":
            if not available or not occurrence.variants:
                continue
            if not any(_is_known(v, unknown_candidates) for v in occurrence.variants):
                continue
            replacement = occurrence.joined + occurrence.suffix
        else:
            replacement = occurrence.joined + occurrence.suffix
        if occurrence.prefix_start is not None:
            start = occurrence.prefix_start
            replacement = f"{occurrence.prefix_initial}. {replacement}"
        before = page.blocks[occurrence.block_index].text[start:end]
        edits_by_block.setdefault((occurrence.page_index, occurrence.block_index), []).append(
            (start, end, replacement, before, replacement)
        )

    fixes: list[Fix] = []
    new_pages: list[PageText] = []
    for page_index, page in enumerate(pages):
        new_blocks = []
        for block_index, block in enumerate(page.blocks):
            text = block.text
            edits = sorted(edits_by_block.get((page_index, block_index), []))
            pieces: list[str] = []
            cursor = 0
            for start, end, replacement, before, after in edits:
                if start < cursor:
                    continue
                pieces.append(text[cursor:start])
                pieces.append(replacement)
                cursor = end
                fixes.append(Fix(page.page, before, after))
            pieces.append(text[cursor:])
            new_blocks.append(replace(block, text="".join(pieces)))
        new_pages.append(replace(page, blocks=new_blocks))
    if turkish and available and speller is not None:
        new_pages, dots = _repair_dots(new_pages, speller)
        fixes = sorted(fixes + dots, key=lambda f: f.page)
    return new_pages, fixes
