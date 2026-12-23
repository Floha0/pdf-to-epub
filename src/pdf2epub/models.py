"""Data passed between pipeline stages. Everything round-trips through JSON."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

BLOCK_TYPES = (
    "heading",
    "paragraph",
    "quote",
    "verse",
    "list_item",
    "footnote",
    "caption",
    "table",
    "image",
)

PAGE_KINDS = ("text", "cover", "title", "copyright", "contents", "index", "image", "blank")


@dataclass
class Block:
    """One logical piece of a page, in reading order.

    Line breaks inside a paragraph are already removed; "verse" and "table"
    keep theirs as "\n". `level` is 1-3 for headings, else 0.
    """

    type: str
    text: str
    level: int = 0
    continues_previous: bool = False  # starts mid-sentence, from the previous page
    continues_next: bool = False  # runs on to the next page
    source: str = ""  # "image" blocks only: path of the picture; `text` describes it

    def __post_init__(self) -> None:
        if self.type not in BLOCK_TYPES:
            raise ValueError(f"unknown block type: {self.type!r}")

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Block:
        return cls(
            type=d["type"],
            text=d["text"],
            level=int(d.get("level") or 0),
            continues_previous=bool(d.get("continues_previous", False)),
            continues_next=bool(d.get("continues_next", False)),
            source=d.get("source") or "",
        )


@dataclass
class PageText:
    """One engine's reading of one page. `page` is the 1-based PDF page."""

    page: int
    engine: str  # "glm", "ember" or "arbiter"
    blocks: list[Block] = field(default_factory=list)
    header: str = ""  # running header, kept out of blocks
    footer: str = ""
    printed_page: str = ""  # page number as printed, e.g. "17" or "xiv"
    kind: str = "text"  # one of PAGE_KINDS
    printed_page_at_top: bool = False  # the GLM reader took printed_page from the top of the page

    @property
    def text(self) -> str:
        """Body text only: no header, footer or printed page number."""
        return "\n\n".join(b.text for b in self.blocks)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> PageText:
        return cls(
            page=int(d["page"]),
            engine=d["engine"],
            blocks=[Block.from_dict(b) for b in d.get("blocks", [])],
            header=d.get("header") or "",
            footer=d.get("footer") or "",
            printed_page=str(d.get("printed_page") or ""),
            kind=d.get("kind") or "text",
            printed_page_at_top=bool(d.get("printed_page_at_top", False)),
        )


@dataclass
class Issue:
    """A reason to distrust a page. `detail` is short and safe to show a model."""

    code: str  # e.g. "disagreement", "missing_text", "repetition", "empty"
    detail: str
    score: float = 0.0


@dataclass
class Usage:
    """Token counts. `input` excludes cache reads."""

    input: int = 0
    output: int = 0
    cache_read: int = 0

    def __add__(self, other: Usage) -> Usage:
        return Usage(
            self.input + other.input,
            self.output + other.output,
            self.cache_read + other.cache_read,
        )
