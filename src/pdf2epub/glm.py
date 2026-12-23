"""Read page images with GLM-OCR served by a local Ollama instance."""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from pathlib import Path

import httpx

from .config import Config
from .models import Block, PageText
from .render import encode_image

_TIMEOUT = 300
_MAX_ATTEMPTS = 3

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$")
_LIST_RE = re.compile(r"^([-*•])\s+(.+)$")
_HYPHENS = ("-", "\u00ad", "\u00ac", "\u2010", "\u2011")
_ROMAN_RE = re.compile(
    r"(?i)(?:m{0,3})(?:cm|cd|d?c{0,3})(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3})"
)


class GlmError(RuntimeError):
    """Raised when Ollama or the GLM model cannot serve a request."""


def _strip_fence(raw: str) -> str:
    """Remove a wrapping ``` fence, with or without a language tag."""
    lines = raw.splitlines()
    first = next((i for i, line in enumerate(lines) if line.strip()), None)
    if first is None or not lines[first].strip().startswith("```"):
        return raw
    last = max(i for i, line in enumerate(lines) if line.strip())
    if last > first and lines[last].strip().startswith("```"):
        return "\n".join(lines[first + 1 : last])
    return "\n".join(lines[first + 1 :])


def _clean_emphasis(text: str) -> str:
    """Drop paired ``**``/``*`` markers; leave unmatched ones alone."""

    def keep(m: re.Match[str]) -> str:
        inner = m.group(1)
        # Clearly paired: non-empty and no space touching the markers.
        if inner and inner == inner.strip() and "*" not in inner:
            return inner
        return m.group(0)

    if "*" not in text:
        return text
    text = re.sub(r"\*\*\*(.+?)\*\*\*", keep, text)
    text = re.sub(r"\*\*(.+?)\*\*", keep, text)
    text = re.sub(r"\*([^\s*](?:[^*]*[^\s*])?)\*", r"\1", text)
    return text


def _join_two(left: str, right: str) -> str:
    """Join two lines of one paragraph, undoing end-of-line hyphenation."""
    if left and right and left[-1] in _HYPHENS:
        if right[0].islower():
            # Word split across lines: "ka-" + "şı" -> "kaşı".
            # A space before the hyphen (rare) is kept by the slice.
            return left[:-1] + right
        if right[0].isupper():
            # Compound word split across lines: keep a plain hyphen.
            if left[-1] == "-":
                return left + right
            return left[:-1] + right
        if left[-1] != "-":
            # Soft hyphen / misread hyphen before a digit or quote.
            return left[:-1] + right
    return f"{left} {right}" if left else right


def _join_lines(lines: list[str]) -> str:
    result = lines[0].strip()
    for line in lines[1:]:
        stripped = line.strip()
        if stripped:
            result = _join_two(result, stripped)
    return result


def _table_line_flags(lines: list[str]) -> list[bool]:
    """Mark runs of pipe lines: 2+ in a row, or one starting with ``|``."""
    flags = [False] * len(lines)
    i = 0
    while i < len(lines):
        if not lines[i].strip() or "|" not in lines[i]:
            i += 1
            continue
        j = i
        while j < len(lines) and lines[j].strip() and "|" in lines[j]:
            j += 1
        if j - i >= 2 or lines[i].strip().startswith("|"):
            for k in range(i, j):
                flags[k] = True
        i = j
    return flags


def _is_horizontal_rule(stripped: str) -> bool:
    compact = stripped.replace(" ", "").replace("\t", "")
    return bool(re.fullmatch(r"([-*_])\1{2,}", compact)) or stripped in ("—", "–")


def _is_dialogue(stripped: str) -> bool:
    # Turkish novels open each utterance with an em/en dash; those are
    # paragraphs with the dash kept, not list items.
    return (
        len(stripped) > 1
        and stripped[0] in ("—", "\u2013")
        and not stripped.startswith(("——", "\u2013\u2013", "---"))
    )


def _hyphen_list_lines(lines: list[str], table_flags: list[bool]) -> set[int]:
    """Line numbers of "- item" lines that form a list.

    A single dash line is dialogue in Turkish books. Only three or more such
    lines in a row, none ending a sentence, are a list.
    """
    marked = [
        not table_flags[i] and bool(m := _LIST_RE.match(line.strip())) and m.group(1) == "-"
        for i, line in enumerate(lines)
    ]
    found: set[int] = set()
    i = 0
    while i < len(lines):
        if not marked[i]:
            i += 1
            continue
        end = i
        while end < len(lines) and marked[end]:
            end += 1
        items = [_LIST_RE.match(lines[k].strip()).group(2).strip() for k in range(i, end)]
        if end - i >= 3 and not any(item.endswith((".", "?", "!", "…")) for item in items):
            found.update(range(i, end))
        i = end
    return found


def parse_blocks(raw: str) -> list[Block]:
    """Parse GLM-OCR plain text / light Markdown into blocks."""
    if not raw or not raw.strip():
        return []
    lines = _strip_fence(raw).splitlines()
    table_flags = _table_line_flags(lines)
    blocks: list[Block] = []
    para_lines: list[str] = []
    table_lines: list[str] = []
    list_block: Block | None = None
    list_lines = _hyphen_list_lines(lines, table_flags)

    def flush_paragraph() -> None:
        if para_lines:
            text = _clean_emphasis(_join_lines(para_lines)).strip()
            if text:
                blocks.append(Block("paragraph", text))
            para_lines.clear()

    def flush_table() -> None:
        if table_lines:
            blocks.append(Block("table", "\n".join(table_lines)))
            table_lines.clear()

    for index, raw_line in enumerate(lines):
        line = raw_line.strip()
        if not line:
            flush_paragraph()
            flush_table()
            list_block = None
            continue
        if _is_horizontal_rule(line) or line.startswith("```"):
            flush_paragraph()
            flush_table()
            list_block = None
            continue
        if table_flags[index]:
            flush_paragraph()
            list_block = None
            table_lines.append(line)
            continue
        heading = _HEADING_RE.match(line)
        if heading:
            flush_paragraph()
            flush_table()
            list_block = None
            title = re.sub(r"\s+#+\s*$", "", heading.group(2).strip())
            title = _clean_emphasis(title).strip()
            if title:
                blocks.append(
                    Block("heading", title, level=min(len(heading.group(1)), 3))
                )
            continue
        flush_table()
        item = _LIST_RE.match(line)
        if _is_dialogue(line) or (item and item.group(1) == "-" and index not in list_lines):
            flush_paragraph()
            list_block = None
            para_lines.append(line)
            continue
        if item:
            flush_paragraph()
            text = _clean_emphasis(item.group(2).strip()).strip()
            if text:
                list_block = Block("list_item", text)
                blocks.append(list_block)
            else:
                list_block = None
            continue
        if list_block is not None and not para_lines:
            # Wrapped continuation of the current list item.
            list_block.text = _clean_emphasis(_join_two(list_block.text, line)).strip()
            continue
        para_lines.append(line)

    flush_paragraph()
    flush_table()
    return blocks


def _page_number_token(text: str) -> str | None:
    """Return the printed page number if *text* is just one, else None."""
    core = text.strip().strip("-–—·.[]() ")
    if not core:
        return None
    if re.fullmatch(r"\d+", core):
        return core
    if _ROMAN_RE.fullmatch(core):
        return core
    return None


def _split_printed_page(blocks: list[Block]) -> tuple[list[Block], str, bool]:
    """Move a standalone first/last page-number block out of the blocks.

    Returns the blocks, the number and whether it came from the top. A page
    whose only content is a roman numeral keeps it as a chapter heading.
    """

    def token(block: Block) -> str | None:
        return _page_number_token(block.text) if block.type == "paragraph" else None

    if len(blocks) == 1 and (number := token(blocks[0])) and not number.isdigit():
        return [Block("heading", number, level=1)], "", False
    # At most one is removed: with numbers at both ends, the top one may be a
    # chapter number and must stay in the text.
    if blocks and (number := token(blocks[-1])):
        return blocks[:-1], number, False
    if blocks and (number := token(blocks[0])):
        return blocks[1:], number, True
    return blocks, "", False


class GlmClient:
    """Client for a local Ollama server running ``glm-ocr``."""

    def __init__(
        self,
        config: Config,
        http: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.config = config
        self._owns_http = http is None
        self.http = http if http is not None else httpx.Client(trust_env=False)
        self._sleep = sleep

    def __enter__(self) -> GlmClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        if self._owns_http:
            self.http.close()

    def _base_url(self) -> str:
        return self.config.ollama_url.rstrip("/")

    def check(self) -> None:
        """Raise :class:`GlmError` unless Ollama serves the GLM model."""
        base = self._base_url()
        try:
            response = self.http.get(f"{base}/api/tags", timeout=10)
        except httpx.HTTPError as exc:
            raise GlmError(
                f"Cannot reach Ollama at {base} ({exc}). "
                "Start Ollama (for example `ollama serve`) and try again."
            ) from exc
        if response.status_code != 200:
            raise GlmError(
                f"Ollama at {base} answered HTTP {response.status_code} for "
                f"/api/tags. Run `ollama pull {self.config.glm_model}` once "
                "Ollama is running."
            )
        try:
            data = response.json()
        except ValueError as exc:
            raise GlmError(f"Ollama at {base} returned invalid JSON for /api/tags.") from exc
        models = data.get("models", []) if isinstance(data, dict) else []
        installed: list[str] = []
        if isinstance(models, list):
            for entry in models:
                if isinstance(entry, dict) and entry.get("name"):
                    installed.append(str(entry["name"]).split(":", 1)[0])
        wanted = str(self.config.glm_model).split(":", 1)[0]
        if wanted not in installed:
            detail = ", ".join(installed) if installed else "none"
            raise GlmError(
                f"Model {self.config.glm_model!r} is not installed in Ollama at "
                f"{base} (installed: {detail}). "
                f"Run `ollama pull {self.config.glm_model}`."
            )

    def read_page(self, image: Path, page: int) -> PageText:
        """OCR one page image; transport errors and 5xx are retried."""
        encoded, _media_type = encode_image(Path(image))
        payload = {
            "model": self.config.glm_model,
            "stream": False,
            "messages": [
                {
                    "role": "user",
                    "content": "Text Recognition:",
                    "images": [encoded],
                }
            ],
            "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 4096},
        }
        url = f"{self._base_url()}/api/chat"
        content: str | None = None
        for attempt in range(_MAX_ATTEMPTS):
            try:
                response = self.http.post(url, json=payload, timeout=_TIMEOUT)
            except httpx.HTTPError as exc:
                if attempt == _MAX_ATTEMPTS - 1:
                    raise GlmError(
                        f"Ollama request failed after {_MAX_ATTEMPTS} attempts: {exc}"
                    ) from exc
                self._sleep(0.5 * (2**attempt))
                continue
            status = response.status_code
            if 200 <= status < 300:
                try:
                    data = response.json()
                    text = data["message"]["content"]
                except (ValueError, KeyError, TypeError, AttributeError) as exc:
                    raise GlmError("Ollama returned a malformed response.") from exc
                if not isinstance(text, str):
                    raise GlmError("Ollama returned a malformed response.")
                content = re.sub("[\ud800-\udfff]", "\ufffd", text)  # lone surrogates
                if data.get("done_reason") == "length":
                    # Cut off at num_predict: leave a gap marker for the checks.
                    content += "\n\n[…]"
                break
            if 400 <= status < 500:
                snippet = (getattr(response, "text", "") or "").strip()[:300]
                hint = (
                    f" Run `ollama pull {self.config.glm_model}`."
                    if status == 404
                    else ""
                )
                detail = f": {snippet}" if snippet else ""
                raise GlmError(
                    f"Ollama rejected the request (HTTP {status}){detail}.{hint}".strip()
                )
            if status >= 500:
                if attempt == _MAX_ATTEMPTS - 1:
                    raise GlmError(
                        f"Ollama failed with HTTP {status} after "
                        f"{_MAX_ATTEMPTS} attempts."
                    )
                self._sleep(0.5 * (2**attempt))
                continue
            raise GlmError(f"Ollama answered with unexpected HTTP {status}.")
        if content is None:  # pragma: no cover - loop always breaks or raises
            raise GlmError("Ollama request failed.")
        blocks, printed_page, at_top = _split_printed_page(parse_blocks(content))
        return PageText(
            page=page,
            engine="glm",
            blocks=blocks,
            printed_page=printed_page,
            printed_page_at_top=at_top,
        )
