"""Command line: pdf2epub kitap.pdf --lang tr"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import BOOKS_DIR, LANGUAGES, MODES, Config
from .ember import EmberClient, EmberError
from .glm import GlmClient, GlmError
from .pipeline import BudgetExceeded, NothingRead, PageResult, run_book
from .quality import Speller
from .render import RenderError
from .secrets import MissingKey, load_ember_key, take_env_key


def parse_pages(text: str) -> list[int]:
    """"1-10,15" -> [1, ..., 10, 15]"""
    pages: set[int] = set()
    try:
        for part in text.split(","):
            first, dash, last = part.strip().partition("-")
            start, end = int(first), int(last if dash else first)
            if not 1 <= start <= end <= 100000:
                raise ValueError
            pages.update(range(start, end + 1))
    except ValueError:
        raise argparse.ArgumentTypeError(f"geçersiz sayfa aralığı: {text!r} (örnek: 1-10,15)") from None
    return sorted(pages)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="pdf2epub", description="Taranmış kitap PDF'ini EPUB'a çevirir.")
    p.add_argument("pdf", type=Path, help="dosya yolu ya da books/pdf içindeki adı")
    p.add_argument("--lang", required=True, choices=LANGUAGES, help="kitabın dili")
    p.add_argument(
        "--mode",
        choices=MODES,
        default="both",
        help="both: GLM-OCR + Ember; ember: yalnız Ember; local: yalnız GLM-OCR, hiçbir sayfa dışarı gitmez",
    )
    p.add_argument("--title", help="varsayılan: dosya adı")
    p.add_argument("--author", default="")
    p.add_argument("--out", type=Path, help="varsayılan: books/epub/<PDF adı>.epub")
    p.add_argument("--pages", type=parse_pages, help="örnek: 1-10,15")
    p.add_argument("--dpi", type=int, default=300)
    p.add_argument("--workers", type=int, default=8, help="paralel sayfa sayısı")
    p.add_argument("--max-cost", type=float, metavar="USD", help="bu çalıştırma için yaklaşık harcama sınırı")
    p.add_argument("--work-dir", type=Path, default=Path("work"))
    p.add_argument("--books-dir", type=Path, default=BOOKS_DIR, help="içinde pdf/ ve epub/ olan klasör")
    return p


def show_progress(done: int, total: int, result: PageResult) -> None:
    note = f"  sayfa {result.reading.page}: {', '.join(i.code for i in result.issues)}" if result.issues else ""
    print(f"[{done}/{total}]{note}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    try:
        take_env_key()
    except MissingKey as e:
        print(f"Durdu: {e}", file=sys.stderr)
        return 1
    args = build_parser().parse_args(argv)
    if not args.pdf.is_file() and (args.books_dir / "pdf" / args.pdf).is_file():
        args.pdf = args.books_dir / "pdf" / args.pdf
    if not args.pdf.is_file():
        print(f"PDF bulunamadı: {args.pdf}", file=sys.stderr)
        return 2
    config = Config(language=args.lang, mode=args.mode, dpi=args.dpi, ember_workers=args.workers)
    out = args.out or args.books_dir / "epub" / f"{args.pdf.stem}.epub"
    try:
        # In local mode the key is not even read, and no client that could upload exists.
        ember = EmberClient(config, load_ember_key()) if config.uses_ember else None
        speller = Speller(config.language)
        if not speller.available:
            print("Uyarı: hunspell sözlüğü yok, sözlük kontrolü atlanıyor.", file=sys.stderr)
        s = run_book(
            args.pdf,
            out,
            config,
            args.title or args.pdf.stem,
            args.author,
            work_root=args.work_dir,
            pages=args.pages,
            max_cost=args.max_cost,
            glm=GlmClient(config) if config.uses_glm else None,
            ember=ember,
            speller=speller,
            progress=show_progress,
        )
    except (MissingKey, EmberError, GlmError, RenderError, BudgetExceeded, NothingRead, ValueError) as e:
        print(f"Durdu: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Durduruldu; aynı komut kaldığı yerden sürer.", file=sys.stderr)
        return 130
    print(f"EPUB: {s.epub}\nRapor: {s.report}")
    print(f"Sayfa: {s.pages}, baştan okunan: {s.rechecked}, tek tek bakılan kelime: {s.words_checked}, şüpheli: {len(s.doubtful)}")
    for name, u, cost in (("Bu çalıştırma", s.usage, s.cost), ("Kitap toplamı", s.total_usage, s.total_cost)):
        print(f"{name}: input {u.input:,} | output {u.output:,} | cache okuma {u.cache_read:,} | tahmini ${cost:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
