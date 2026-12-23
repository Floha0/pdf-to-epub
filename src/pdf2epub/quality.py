"""Automatic page-quality checks, with no AI.

Two engines read each page independently. Where they disagree, at least
one is wrong, so disagreement (and a few other cheap signals) decides
which pages get a second look.
"""

from __future__ import annotations

import difflib
import os
import re
import shutil
import subprocess
import threading
import unicodedata
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path

from .models import Block, Issue, PageText

_APOSTROPHES = "‘’‚‛ʻʼ′`´"
_QUOTES = "“”«»„″‹›"
_DASHES = "‐‑‒–—―−﹘－"
_TRANSLATION = {}
_TRANSLATION.update({ord(c): "'" for c in _APOSTROPHES})
_TRANSLATION.update({ord(c): '"' for c in _QUOTES})
_TRANSLATION.update({ord(c): "-" for c in _DASHES})
_APOSTROPHE_TRANSLATION = {ord(c): "'" for c in _APOSTROPHES}

_WORD_RE = re.compile(r"[^\W_]+(?:'[^\W_]+)*")
_HYPHEN_LINE_RE = re.compile(r"(?<=[^\W_])-[ \t]*\r?\n[ \t]*(?=[^\W_])")
_BRACKET_MARKER_RE = re.compile(
    r"\[\s*(?:…|\.{2,})\s*\]"
    r"|\[\s*(?:illegible|unreadable|unclear|blank)\b[^\]]*\]",
    re.IGNORECASE,
)

# Letter ranges outside the Latin script. Latin Extended (0100-024F and
# 1E00-1EFF, which covers Turkish) is deliberately not listed.
_NON_LATIN_RANGES = (
    (0x0370, 0x03FF),  # Greek
    (0x0400, 0x052F),  # Cyrillic
    (0x0530, 0x058F),  # Armenian
    (0x0590, 0x05FF),  # Hebrew
    (0x0600, 0x06FF),  # Arabic
    (0x0750, 0x077F),  # Arabic Supplement
    (0x08A0, 0x08FF),  # Arabic Extended-A
    (0x0900, 0x0FFF),  # Indic and Southeast Asian scripts
    (0x10A0, 0x10FF),  # Georgian
    (0x1200, 0x137F),  # Ethiopic
    (0x1780, 0x17FF),  # Khmer
    (0x1800, 0x18AF),  # Mongolian
    (0x1F00, 0x1FFF),  # Greek Extended
    (0x2C80, 0x2CFF),  # Coptic
    (0x3040, 0x30FF),  # Hiragana and Katakana
    (0x3400, 0x4DBF),  # CJK Extension A
    (0x4E00, 0x9FFF),  # CJK
    (0xAC00, 0xD7AF),  # Hangul
    (0xF900, 0xFAFF),  # CJK Compatibility Ideographs
    (0xFB1D, 0xFB4F),  # Hebrew presentation forms
    (0xFB50, 0xFDFF),  # Arabic presentation forms-A
    (0xFE70, 0xFEFF),  # Arabic presentation forms-B
    (0x20000, 0x2FA1F),  # CJK Extension B and beyond
)


def _is_turkish(language: str) -> bool:
    return bool(language) and language.lower().startswith("tr")


def _lowercase(text: str, language: str) -> str:
    if _is_turkish(language):
        # Python lowercases "I" to "i" and "İ" to "i" + combining dot;
        # Turkish wants "ı" and "i", so map those two first.
        text = text.replace("I", "ı").replace("İ", "i")
    return text.lower().replace("i̇", "i")


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def _shorten(phrase: str, limit: int = 80) -> str:
    if len(phrase) <= limit:
        return phrase
    return phrase[: limit - 3] + "..."


def normalize_words(text: str, language: str = "en") -> list[str]:
    """Normalise text to comparable words.

    NFC, Turkish-aware lowercasing, unified quotes/apostrophes/dashes,
    words hyphenated at a line end rejoined. The result holds runs of
    letters/digits with inner apostrophes kept ("ankara'nın");
    all other punctuation is ignored.
    """
    return _split_words(_lowercase(unicodedata.normalize("NFC", text), language))


def _split_words(text: str) -> list[str]:
    """Words in their original case, as the spelling check needs them."""
    text = unicodedata.normalize("NFC", text).translate(_TRANSLATION)
    text = text.replace("­", "")  # soft hyphen (U+00AD)
    while True:
        joined = _HYPHEN_LINE_RE.sub("", text)
        if joined == text:
            break
        text = joined
    return _WORD_RE.findall(text)


def _fold(word: str) -> str:
    """Without accents, dots and apostrophes: what GLM often gets wrong."""
    decomposed = unicodedata.normalize("NFKD", word.replace("ı", "i"))
    return "".join(c for c in decomposed if c.isalnum())


def _replaced_text(first: list[str], second: list[str]) -> tuple[int, str]:
    """The longest stretch where each reading has words that the other has nowhere.

    Returns the number of such words (the smaller side) and the first reading's
    stretch. Spelling, spacing and another order of blocks do not count.
    """
    a, b = [_fold(w) for w in first], [_fold(w) for w in second]
    matcher = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    stretches: list[list[int]] = []  # [i1, i2, j1, j2]
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        # A few words in common, such as "ve", do not end a stretch.
        if stretches and i1 - stretches[-1][1] <= 2:
            stretches[-1][1], stretches[-1][3] = i2, j2
        else:
            stretches.append([i1, i2, j1, j2])

    def absent(words: list[str], others: set[str], joined: str) -> int:
        return sum(w not in others and not (len(w) >= 4 and w in joined) for w in words)

    words_a, words_b, joined_a, joined_b = set(a), set(b), "".join(a), "".join(b)
    best, phrase = 0, ""
    for i1, i2, j1, j2 in stretches:
        count = min(absent(a[i1:i2], words_b, joined_b), absent(b[j1:j2], words_a, joined_a))
        if count <= best:
            continue
        letters = difflib.SequenceMatcher(a="".join(a[i1:i2]), b="".join(b[j1:j2]), autojunk=False)
        if letters.ratio() < 0.6:  # else the same words, badly spelled
            best, phrase = count, " ".join(first[i1:i2])
    return best, phrase


@dataclass
class Doubt:
    """A spot where the readings differ and the dictionary cannot decide.

    `start`/`end` index into the text of block number `block` of the first
    reading. An empty `ours` or `theirs` means that reading has nothing there.
    """

    block: int
    start: int
    end: int
    ours: str
    theirs: str
    answer: str | None = None  # set if no look at the image is needed


def _letters(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKC", text) if c.isalnum())


@dataclass
class _Token:
    key: str  # what is compared
    block: int
    start: int
    end: int


def _tokens(page: PageText, language: str) -> list[_Token]:
    found = []
    for n, block in enumerate(page.blocks):
        for m in _WORD_RE.finditer(block.text.translate(_TRANSLATION)):
            key = _lowercase(unicodedata.normalize("NFKC", m.group()), language)
            found.append(_Token(key, n, m.start(), m.end()))
    return found


def _span(page: PageText, tokens: list[_Token]) -> str:
    """The original text covered by neighbouring tokens."""
    if not tokens:
        return ""
    first, last = tokens[0], tokens[-1]
    if first.block == last.block:
        return page.blocks[first.block].text[first.start : last.end]
    return " ".join(page.blocks[t.block].text[t.start : t.end] for t in tokens)


def _at_block_borders(ours: list[_Token], theirs: list[_Token]) -> list[tuple[list[_Token], list[_Token]]]:
    """Split a differing run that goes over several of our blocks, giving each
    part the share of their words that resembles it most."""
    cut = next((i for i in range(1, len(ours)) if ours[i].block != ours[i - 1].block), None)
    if cut is None:
        return [(ours, theirs)]

    def alike(a: list[_Token], b: list[_Token]) -> float:
        return difflib.SequenceMatcher(a="".join(t.key for t in a), b="".join(t.key for t in b)).ratio()

    k = max(range(len(theirs) + 1), key=lambda k: alike(ours[:cut], theirs[:k]) + alike(ours[cut:], theirs[k:]))
    return [(ours[:cut], theirs[:k]), *_at_block_borders(ours[cut:], theirs[k:])]


def _footnote_numbers(page: PageText) -> set[str]:
    found = (re.match(r"\W*(\d{1,3})(?!\d)", b.text) for b in page.blocks if b.type == "footnote")
    return {m.group(1) for m in found if m}


def _is_note_marker(page: PageText, token: _Token, notes: set[str]) -> bool:
    if not re.fullmatch(r"\d{1,3}", token.key):
        return False
    before = page.blocks[token.block].text[: token.start]
    return token.key in notes or bool(before) and not before[-1].isspace()


def find_doubts(
    page: PageText, other: PageText | None, language: str, speller: Speller | None
) -> list[Doubt]:
    """Words worth a closer look at the image.

    With two readings: the places where they differ, unless only ours consists
    of dictionary words. With one reading: the words the dictionary lacks.
    """
    knows = speller is not None and speller.available
    ours = _tokens(page, language)
    if other is None:
        if not knows:
            return []
        words = [page.blocks[t.block].text[t.start : t.end] for t in ours]
        unknown = speller.unknown(words)
        return [Doubt(t.block, t.start, t.end, w, "") for t, w in zip(ours, words) if w in unknown]

    theirs = _tokens(other, language)
    furniture = set(_meta_words(page, language) + _meta_words(other, language))
    notes = _footnote_numbers(page) | _footnote_numbers(other)
    doubts: list[Doubt] = []
    matcher = difflib.SequenceMatcher(a=[t.key for t in ours], b=[t.key for t in theirs], autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        a, b = ours[i1:i2], theirs[j1:j2]
        if tag == "equal" or max(len(a), len(b)) > 8:
            continue
        if tag == "replace" and len(a) == len(b):
            pairs = [([x], [y]) for x, y in zip(a, b) if x.key != y.key]
        else:
            pairs = _at_block_borders(a, b)
        for x, y in pairs:
            if not x and all(t.key in furniture or _is_note_marker(other, t, notes) for t in y):
                continue  # running header, page number or note marker
            mine, yours = _span(page, x), _span(other, y)
            if _letters(mine) == _letters(yours):
                # Same letters, different spacing: usually a word split at a line end.
                # Theirs is taken only if it mends a word that ours broke.
                whole = knows and speller.unknown(_split_words(mine)) and not speller.unknown(_split_words(yours))
                if whole:
                    doubts.append(Doubt(x[0].block, x[0].start, x[-1].end, mine, yours, answer=yours))
                continue
            if knows and x and y:
                mine_unknown = speller.unknown(_split_words(mine))
                if not mine_unknown and speller.unknown(_split_words(yours)):
                    continue
            if x:
                doubts.append(Doubt(x[0].block, x[0].start, x[-1].end, mine, yours))
                continue
            # Something only they have. It goes before our next word if it starts
            # a paragraph there, otherwise after our previous word.
            opens = (
                j2 < len(theirs)
                and theirs[j2].block == theirs[j1].block
                and (j1 == 0 or theirs[j1 - 1].block != theirs[j1].block)
            )
            if opens and i1 < len(ours) and (i1 == 0 or ours[i1].block != ours[i1 - 1].block):
                after = ours[i1]
                doubts.append(Doubt(after.block, after.start, after.start, "", yours))
            elif i1 > 0:
                before = ours[i1 - 1]
                doubts.append(Doubt(before.block, before.end, before.end, "", yours))
    return doubts


def apply_answers(page: PageText, doubts: list[Doubt], answers: dict[int, str]) -> PageText:
    """A copy of `page` with the settled words put in. Unusable answers are ignored."""
    blocks = [Block(b.type, b.text, b.level, b.continues_previous, b.continues_next) for b in page.blocks]
    for n, doubt in sorted(enumerate(doubts), key=lambda d: (d[1].block, d[1].start), reverse=True):
        answer = doubt.answer if doubt.answer is not None else answers.get(n)
        if answer is None:
            continue
        answer = " ".join(answer.split())
        options = [o for o in (doubt.ours, doubt.theirs)]
        close = max(difflib.SequenceMatcher(a=answer.lower(), b=o.lower()).ratio() for o in options if o)
        if doubt.answer is None and _letters(answer) == _letters(doubt.ours) and answer.count(" ") >= doubt.ours.count(" "):
            continue  # only spacing or punctuation differs, such as "A T A T Ü R K"
        if answer not in options and (not answer or close < 0.6):
            continue
        text = blocks[doubt.block].text
        if not doubt.ours and answer:
            # The place is either the end of a word or the start of one.
            answer = answer + " " if text[doubt.start : doubt.start + 1].isalnum() else " " + answer
        start = doubt.start
        if not answer:  # a word that is not on the page: take its space along
            while start > 0 and text[start - 1] == " ":
                start -= 1
        blocks[doubt.block].text = text[:start] + answer + text[doubt.end :]
    for block in blocks:  # only now: the places above count from the original start
        block.text = block.text.strip()
    kept = [b for b in blocks if b.text]
    return replace(page, blocks=kept)


@dataclass
class Comparison:
    """Word-level comparison of two readings of one page."""

    agreement: float = 1.0  # 0..1, SequenceMatcher ratio on words
    only_first: list[str] = field(default_factory=list)
    only_second: list[str] = field(default_factory=list)
    longest_gap: int = 0


@dataclass(frozen=True)
class Thresholds:
    """Tuning knobs for check_page; all values to be tuned in a pilot."""

    min_agreement: float = 0.80  # below this the page is read again; single words are settled by find_doubts
    max_gap: int = 6
    max_replaced: int = 8
    max_unknown: float = 0.12
    min_words: int = 20


@dataclass
class _Analysis:
    comparison: Comparison
    differing_words: int
    word_count_first: int
    word_count_second: int
    gap_in_first: bool | None  # None when there is no gap
    gap_phrase: str
    replaced: int = 0
    replaced_phrase: str = ""


def _page_words(page: PageText, language: str) -> list[str]:
    return normalize_words(page.text, language)


def _meta_words(page: PageText, language: str) -> list[str]:
    return normalize_words(" ".join([page.header, page.footer, page.printed_page]), language)


def _filter_meta(words: list[str], meta: Counter[str]) -> list[str]:
    kept: list[str] = []
    remaining = Counter(meta)
    for word in words:
        if remaining[word] > 0:
            remaining[word] -= 1
        else:
            kept.append(word)
    return kept


def _filtered_pair(
    first: list[str],
    second: list[str],
    first_meta: list[str],
    second_meta: list[str],
) -> tuple[list[str], list[str]]:
    """Drop words that only appear because one engine folds the running
    header/footer/page number into its body text.

    Only differing runs are filtered: a header word that also occurs
    legitimately in both bodies sits in an "equal" run and is kept.
    """
    second_meta_counter = Counter(second_meta)
    first_meta_counter = Counter(first_meta)
    matcher = difflib.SequenceMatcher(a=first, b=second, autojunk=False)
    out_first: list[str] = []
    out_second: list[str] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            out_first.extend(first[i1:i2])
            out_second.extend(second[j1:j2])
        elif tag == "delete":
            out_first.extend(_filter_meta(first[i1:i2], second_meta_counter))
            # _filter_meta copies the counter, so consume it properly:
            second_meta_counter = _consume(second_meta_counter, first[i1:i2])
        elif tag == "insert":
            out_second.extend(_filter_meta(second[j1:j2], first_meta_counter))
            first_meta_counter = _consume(first_meta_counter, second[j1:j2])
        else:  # replace
            out_first.extend(_filter_meta(first[i1:i2], second_meta_counter))
            second_meta_counter = _consume(second_meta_counter, first[i1:i2])
            out_second.extend(_filter_meta(second[j1:j2], first_meta_counter))
            first_meta_counter = _consume(first_meta_counter, second[j1:j2])
    return out_first, out_second


def _consume(counter: Counter[str], words: list[str]) -> Counter[str]:
    remaining = Counter(counter)
    for word in words:
        if remaining[word] > 0:
            remaining[word] -= 1
    return remaining


def _analyze_words(
    first: list[str],
    second: list[str],
    first_meta: list[str],
    second_meta: list[str],
) -> _Analysis:
    first, second = _filtered_pair(first, second, first_meta, second_meta)
    if not first and not second:
        return _Analysis(Comparison(1.0, [], [], 0), 0, 0, 0, None, "")

    matcher = difflib.SequenceMatcher(a=first, b=second, autojunk=False)
    only_first: list[str] = []
    only_second: list[str] = []
    differing = 0
    longest_gap = 0
    gap_in_first: bool | None = None
    gap_phrase = ""

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        first_run = first[i1:i2]
        second_run = second[j1:j2]
        differing += len(first_run) + len(second_run)
        if first_run:
            only_first.append(" ".join(first_run))
        if second_run:
            only_second.append(" ".join(second_run))
        if tag == "delete":
            gap, in_first, phrase_words = len(first_run), True, first_run
        elif tag == "insert":
            gap, in_first, phrase_words = len(second_run), False, second_run
        else:  # replace: only the excess over the other side is a gap
            gap = abs(len(first_run) - len(second_run))
            in_first = len(first_run) > len(second_run)
            phrase_words = first_run if in_first else second_run
        if gap > longest_gap:
            longest_gap = gap
            gap_in_first = in_first
            gap_phrase = " ".join(phrase_words)

    comparison = Comparison(
        agreement=matcher.ratio(),
        only_first=only_first,
        only_second=only_second,
        longest_gap=longest_gap,
    )
    return _Analysis(
        comparison, differing, len(first), len(second), gap_in_first, gap_phrase,
        *_replaced_text(first, second),
    )


def _analyze_pages(first: PageText, second: PageText, language: str) -> _Analysis:
    return _analyze_words(
        _page_words(first, language),
        _page_words(second, language),
        _meta_words(first, language),
        _meta_words(second, language),
    )


def compare(first: PageText, second: PageText, language: str = "en") -> Comparison:
    """Compare two readings of a page, word by word.

    Words matching the other reading's header, footer or printed page
    number are ignored: the local engine folds those into its body
    text while the other separates them. Footnote ordering may differ
    between engines and is not solved here; it lowers agreement,
    which is acceptable because a false alarm is cheap and a missed
    error is not.
    """
    return _analyze_pages(first, second, language).comparison


def lost_words(reading: PageText, other: PageText, language: str) -> int:
    """Longest run of words that `other` has and `reading` lacks."""
    ours, theirs = _filtered_pair(
        _page_words(reading, language),
        _page_words(other, language),
        _meta_words(reading, language),
        _meta_words(other, language),
    )
    matcher = difflib.SequenceMatcher(a=ours, b=theirs, autojunk=False)
    return max(
        ((j2 - j1) - (i2 - i1) for tag, i1, i2, j1, j2 in matcher.get_opcodes() if tag != "equal"),
        default=0,
    )


def _checked_word(word: str, language: str) -> str:
    word = word.strip().translate(_APOSTROPHE_TRANSLATION)
    if _is_turkish(language):
        word = word.split("'", 1)[0]
    return word.strip("'")


def _hunspell_env() -> dict[str, str]:
    env = dict(os.environ)
    env["LC_ALL"] = "C.UTF-8"
    return env


def _find_dictionary(name: str) -> str | None:
    """Path without ".dic", so hunspell finds it wherever it is."""
    candidates: list[Path] = []
    if "/" in name or "\\" in name:
        candidates.append(Path(f"{name}.dic"))
    dirs: list[str] = []
    dicpath = os.environ.get("DICPATH", "")
    if dicpath:
        dirs.extend(d for d in dicpath.split(os.pathsep) if d)
    dirs.extend(
        [
            "/usr/share/hunspell",
            "/usr/share/myspell/dicts",
            "/usr/local/share/hunspell",
            str(Path.home() / ".local" / "share" / "hunspell"),
        ]
    )
    candidates.extend(Path(d, f"{name}.dic") for d in dirs)
    return next((str(p.with_suffix("")) for p in candidates if p.is_file()), None)


class Speller:
    """Misspelling check via the `hunspell` command-line tool.

    Availability (binary plus dictionary) is checked once, at
    construction. Results are cached per checked word and the class
    is safe to use from several threads.
    """

    def __init__(self, language: str, dictionary: str | None = None) -> None:
        self.language = language
        if dictionary is not None:
            self.dictionary = dictionary
        elif _is_turkish(language):
            self.dictionary = "tr_TR"
        else:
            self.dictionary = "en_US"
        self._cache: dict[str, bool] = {}
        self._lock = threading.Lock()
        self.available = False
        if shutil.which("hunspell") is None:
            return
        self.dictionary = _find_dictionary(self.dictionary) or self.dictionary
        try:
            done = subprocess.run(
                self._command(),
                input="",
                capture_output=True,
                text=True,
                env=_hunspell_env(),
                timeout=30,
            )
        except (OSError, subprocess.SubprocessError):
            return
        self.available = getattr(done, "returncode", 1) == 0

    def _command(self) -> list[str]:
        return ["hunspell", "-l", "-i", "utf-8", "-d", self.dictionary]

    def unknown(self, words: list[str]) -> set[str]:
        """Subset of `words` that hunspell does not know.

        Words with digits and single letters are skipped. For Turkish
        only the part before an apostrophe is checked ("Ankara'nın"
        is checked as "Ankara"). Words are sent in their original
        case so proper nouns are judged fairly.
        """
        if not self.available or not words:
            return set()

        originals: dict[str, list[str]] = {}
        for word in words:
            if not word or any(c.isdigit() for c in word):
                continue
            checked = _checked_word(word, self.language)
            if len(checked) < 2:
                continue
            bucket = originals.setdefault(checked, [])
            if word not in bucket:
                bucket.append(word)
        if not originals:
            return set()

        with self._lock:
            if not self.available:
                return set()
            to_check = [w for w in originals if w not in self._cache]
            if to_check:
                try:
                    done = subprocess.run(
                        self._command(),
                        input="\n".join(to_check) + "\n",
                        capture_output=True,
                        text=True,
                        env=_hunspell_env(),
                        timeout=30,
                    )
                except (OSError, subprocess.SubprocessError):
                    self.available = False
                    return set()
                if getattr(done, "returncode", 1) != 0:
                    self.available = False
                    return set()
                misspelled = {
                    line.strip()
                    for line in (getattr(done, "stdout", "") or "").splitlines()
                    if line.strip()
                }
                for checked in to_check:
                    self._cache[checked] = checked in misspelled
            result: set[str] = set()
            for checked, variants in originals.items():
                if self._cache.get(checked):
                    result.update(variants)
            return result


def unknown_word_ratio(text: str | PageText, speller: Speller | None) -> float:
    """Fraction of words in `text` that the speller does not know."""
    if speller is None or not getattr(speller, "available", True):
        return 0.0
    body = text.text if isinstance(text, PageText) else text
    words = _split_words(body)
    if not words:
        return 0.0
    unknown = speller.unknown(words)
    return sum(w in unknown for w in words) / len(words)


def _first_repeated(segments: list[tuple[str, ...]]) -> str | None:
    counts = Counter(seg for seg in segments if len(seg) >= 5)
    for seg in segments:
        if len(seg) >= 5 and counts[seg] >= 4:
            return " ".join(seg)
    return None


def _repetition(text: str, language: str) -> str | None:
    words = normalize_words(text, language)
    n = len(words)
    # Same phrase of 3+ words repeated 4+ times in a row means the word
    # sequence has period L over a run of 4L words, for some L >= 3.
    for length in range(3, n // 4 + 1):
        run_start: int | None = None
        for i in range(length, n):
            if words[i] == words[i - length]:
                if run_start is None:
                    run_start = i
                if i - run_start + 1 >= 3 * length:
                    start = run_start - length
                    return " ".join(words[start : start + length])
            else:
                run_start = None

    lines = [tuple(normalize_words(line, language)) for line in text.splitlines()]
    phrase = _first_repeated(lines)
    if phrase is not None:
        return phrase

    sentences = [
        tuple(normalize_words(seg, language))
        for seg in re.split(r"(?<=[.!?])\s+", text.strip())
        if seg.strip()
    ]
    return _first_repeated(sentences)


def repetition(text: str) -> str | None:
    """Return a phrase the text seems stuck repeating, or None.

    Fires when a phrase of 3+ words repeats 4+ times in a row, or a
    line/sentence of 5+ words occurs 4+ times. Short refrains such as
    "Hayır, hayır, hayır" stay below both thresholds.
    """
    if not text or not text.strip():
        return None
    language = "tr" if any(c in text for c in "ıİşğ") else "en"
    return _repetition(text, language)


def _is_non_latin_letter(char: str) -> bool:
    code = ord(char)
    return any(lo <= code <= hi for lo, hi in _NON_LATIN_RANGES)


def _suspicious_issues(text: str) -> list[Issue]:
    issues = []
    if "\ufffd" in text or _BRACKET_MARKER_RE.search(text):
        issues.append(Issue("unreadable", "part of the text could not be read", 0.8))
    odd = [c for c in text if unicodedata.category(c).startswith("L") and _is_non_latin_letter(c)]
    if odd:
        examples = " ".join(dict.fromkeys(odd[:8]))
        issues.append(Issue("suspicious_characters", f"non-Latin letters: {examples}", 0.8))
    return issues


def _engine_label(role: str, engine: str) -> str:
    return f"{role} ({engine})" if engine else role


def check_page(
    primary: PageText,
    other: PageText | None,
    language: str,
    speller: Speller | None = None,
    thresholds: Thresholds = Thresholds(),
) -> list[Issue]:
    """Quality issues for one reading; an empty list means the page passes."""
    issues: list[Issue] = []
    primary_words = _page_words(primary, language)

    if other is not None:
        analysis = _analyze_pages(primary, other, language)
        comparison = analysis.comparison
        small_page = (
            max(analysis.word_count_first, analysis.word_count_second)
            < thresholds.min_words
        )
        if small_page:
            disagree = analysis.differing_words > 2
        else:
            disagree = comparison.agreement < thresholds.min_agreement
        if disagree:
            parts = [f"agreement {comparison.agreement:.3f}"]
            if comparison.only_first:
                phrases = " | ".join(_shorten(p) for p in comparison.only_first[:12])
                parts.append(f"only in {_engine_label('primary', primary.engine)}: {phrases}")
            if comparison.only_second:
                phrases = " | ".join(_shorten(p) for p in comparison.only_second[:12])
                parts.append(f"only in {_engine_label('other', other.engine)}: {phrases}")
            total = analysis.word_count_first + analysis.word_count_second
            score = _clamp01(analysis.differing_words / total) if total else 1.0
            issues.append(Issue("disagreement", "; ".join(parts), score))

        if comparison.longest_gap > thresholds.max_gap and analysis.gap_in_first is not None:
            if analysis.gap_in_first:
                lacking = _engine_label("other", other.engine)
            else:
                lacking = _engine_label("primary", primary.engine)
            quote = _shorten(analysis.gap_phrase)
            detail = (
                f"{lacking} is missing {comparison.longest_gap} words "
                f"starting with {quote!r}"
            )
            if thresholds.max_gap > 0:
                score = _clamp01(comparison.longest_gap / (2 * thresholds.max_gap))
            else:
                score = 1.0
            issues.append(Issue("missing_text", detail, score))

        if analysis.replaced > thresholds.max_replaced:
            detail = (
                f"{_engine_label('primary', primary.engine)} and {_engine_label('other', other.engine)} "
                f"have different text where the former reads {_shorten(analysis.replaced_phrase)!r}"
            )
            score = _clamp01(analysis.replaced / (2 * max(thresholds.max_replaced, 1)))
            issues.append(Issue("replaced_text", detail, score))

    if speller is not None and getattr(speller, "available", True) is not False:
        if len(primary_words) >= thresholds.min_words:
            words = _split_words(primary.text)
            unknown = speller.unknown(words)
            ratio = sum(w in unknown for w in words) / len(words)
            if ratio > thresholds.max_unknown:
                listed = list(dict.fromkeys(w for w in words if w in unknown))
                detail = f"{ratio:.1%} of words are unknown: {', '.join(listed[:15])}"
                if thresholds.max_unknown > 0:
                    score = _clamp01(ratio / (2 * thresholds.max_unknown))
                else:
                    score = _clamp01(ratio)
                issues.append(Issue("unknown_words", detail, score))

    phrase = _repetition(primary.text, language) if primary.text.strip() else None
    if phrase is not None:
        detail = f"repeated phrase: {_shorten(phrase)}"
        issues.append(Issue("repetition", detail, 0.9))

    if not primary_words and other is not None:
        other_count = len(_page_words(other, language))
        if other_count >= 5:
            detail = (
                f"{_engine_label('primary', primary.engine)} is empty but "
                f"{_engine_label('other', other.engine)} has {other_count} words"
            )
            issues.append(Issue("empty", detail, 1.0))

    issues += _suspicious_issues(primary.text)
    return issues


def best_reading(readings: list[tuple[PageText, list[Issue]]]) -> PageText:
    """Reading with the lowest total issue score; ties go to the later one."""
    if not readings:
        raise ValueError("best_reading needs at least one reading")
    best_page, best_issues = readings[0]
    best_score = sum(issue.score for issue in best_issues)
    for page, issues in readings[1:]:
        score = sum(issue.score for issue in issues)
        if score <= best_score:
            best_page, best_score = page, score
    return best_page
