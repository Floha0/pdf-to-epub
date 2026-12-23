"""Uploads, persisted jobs and the single background worker."""

from __future__ import annotations

import argparse
import filecmp
import io
import math
import os
import shutil
import subprocess
import threading
import time
import traceback
import urllib.request
import uuid
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from PIL import Image

from .. import secrets as app_secrets
from .. import cli
from ..config import MODES, LANGUAGES, Config, Prices
from ..corrections import corrections_path, replacements_path, suffix_groups
from ..corrections import clean_items as correction_items
from ..corrections import clean_rules
from ..corrections import find as find_text
from ..corrections import locate as locate_word
from ..corrections import places as correction_places
from ..corrections import search as search_pages
from ..ember import EmberClient, EmberError, EmberFatal
from ..glm import GlmClient, GlmError
from ..models import PageText, Usage
from ..pipeline import BudgetExceeded, NothingRead, PageResult, book_dir, read_json, rebuild_book, run_book, write_json
from ..quality import Speller
from ..render import RenderError, page_count, render_page
from ..review import mark_weak
from ..secrets import MissingKey, load_ember_key
from .estimate import estimate as _estimate

_KNOWN_ERRORS = (MissingKey, EmberError, GlmError, RenderError, BudgetExceeded, NothingRead, ValueError)
_INTERRUPTED = "Sunucu kapandığı için yarıda kaldı; yeniden başlatınca kaldığı yerden sürer."
_TURKISH_LETTERS = "çğıöşüÇĞİÖŞÜ"
_DETECT_TURKISH = "ığşçöüİĞŞÇÖÜ"
_MISSING_KEY_MESSAGE = "API anahtarı kayıtlı değil; sayfanın üstündeki alandan kaydedin."


def user_message(exc: BaseException) -> str:
    """The Turkish text shown to the user for a failed run."""
    if isinstance(exc, MissingKey):
        return _MISSING_KEY_MESSAGE
    if isinstance(exc, BudgetExceeded):
        return "Harcama sınırına ulaşıldı. Biten sayfalar kayıtlı; devam ederseniz kaldığı yerden sürer."
    if isinstance(exc, EmberFatal):
        return f"Ember isteği kabul etmedi (anahtar veya bakiye sorunu olabilir). Ayrıntı: {exc}"
    if isinstance(exc, EmberError):
        return f"Ember hatası: {exc}"
    if isinstance(exc, GlmError):
        return f"GLM-OCR çalışmadı. Ollama açık mı? Ayrıntı: {exc}"
    if isinstance(exc, RenderError):
        return f"Sayfa görüntüsü üretilemedi: {exc}"
    if isinstance(exc, NothingRead):
        return f"Hiçbir sayfa okunamadı. Ayrıntı: {exc}"
    if isinstance(exc, ValueError):
        return str(exc)
    return f"Beklenmeyen hata: {type(exc).__name__}"


def detect_language(pdf: object, name: object = None, runner: Callable | None = None) -> str:
    """Guess the book language from its text layer; Turkish when there is none."""
    try:
        resolved = Path(str(pdf)).expanduser().resolve()
        done = (runner or subprocess.run)(
            ["pdftotext", "-l", "40", str(resolved), "-"], capture_output=True, timeout=20
        )
    except Exception:  # noqa: BLE001 - no usable text layer means the default below
        return "tr"
    if getattr(done, "returncode", 1) != 0:
        return "tr"
    output = getattr(done, "stdout", "")
    if isinstance(output, bytes):
        text = output.decode("utf-8", "replace")
    elif isinstance(output, str):
        text = output
    else:
        return "tr"
    letters = [c for c in text if c.isalpha()]
    if len(letters) < 500:
        return "tr"
    turkish = sum(c in _DETECT_TURKISH for c in letters)
    return "tr" if turkish / len(letters) > 0.015 else "en"


def _cost_value(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value)
    return result if math.isfinite(result) else None


def _unapplied_list(missed: object) -> list[dict]:
    """Missed corrections as the job shows them: page and wrong only."""
    result: list[dict] = []
    if not isinstance(missed, (list, tuple)):
        return result
    for item in missed:
        if isinstance(item, dict):
            page, wrong = item.get("page"), item.get("wrong")
        else:
            page, wrong = getattr(item, "page", None), getattr(item, "wrong", None)
        if isinstance(page, bool) or not isinstance(page, int) or not isinstance(wrong, str):
            continue
        result.append({"page": page, "wrong": wrong})
    return result


def _carry_of(run: object) -> dict | None:
    """What an unfinished run hands on to the run that continues it."""
    if not isinstance(run, dict) or run.get("status") not in ("cancelled", "failed"):
        return None
    before = run.get("_carry") or {}
    usage = Usage(**_usage_dict(Usage(**(run.get("usage") or {})))) + Usage(**before.get("usage", {}))
    return {
        "usage": _usage_dict(usage),
        "cost": float(run.get("cost") or 0.0) + before.get("cost", 0.0),
        "elapsed": float(run.get("elapsed") or 0.0) + before.get("elapsed", 0.0),
        "paid": run.get("_paid"),  # already includes the earlier runs
        "cached": before.get("cached", run.get("cached") or 0),
        "estimated_cost": before.get("estimated_cost", run.get("estimated_cost")),
    }


def _continue_run(run: dict, carry: dict | None) -> None:
    if carry is not None:
        run["_carry"] = carry
        run["_paid"] = carry["paid"]
        if carry["estimated_cost"] is not None:
            run["estimated_cost"] = carry["estimated_cost"]


def _limit_left(max_cost: float | None, carry: dict | None) -> float | None:
    """The limit covers a job from its start, however often it was stopped."""
    if max_cost is None or carry is None:
        return max_cost
    if max_cost - carry["cost"] < 0.05:
        raise ValidationError(f"Harcama sınırı, bu iş için şimdiye kadar harcanandan (${carry['cost']:.2f}) en az 5 sent yüksek olmalı.")
    return max_cost - carry["cost"]


def _with_spent(estimate: dict, carry: dict | None) -> dict:
    if carry is not None and estimate["suggested_max_cost"] is not None:
        estimate["suggested_max_cost"] = math.ceil((estimate["suggested_max_cost"] + carry["cost"]) * 100) / 100
    return estimate


def _projected_cost(run: dict, total: int, cached: int, cost: float) -> float | None:
    """The whole run at the cost per page so far, once a tenth of the pages is done."""
    pages, paid = run.get("_paid") or (0, 0.0)
    todo = total - cached
    if pages < max(3, math.ceil(todo / 10)):
        return None
    return max(cost, paid / pages * todo)


def _previous_of(run: object) -> dict | None:
    """The kept fields of a finished run, without nesting an older run."""
    if not isinstance(run, dict) or not isinstance(run.get("result"), dict):
        return None
    kept = {key: run.get(key) for key in ("result", "_report", "_epub", "elapsed", "cost", "usage")}
    return kept | {"_wanted": _result_pages(run)}


def _result_pages(run: dict) -> list | None:
    """The pages that `result` is about; a later run that failed may have asked for others."""
    return run.get("_result_wanted") or run.get("_wanted")


def _restore_previous(run: dict) -> None:
    """Give an unfinished run the result of the finished one before it."""
    previous = run.get("_previous")
    kept = isinstance(previous, dict) and isinstance(previous.get("result"), dict)
    run["result_kept"] = kept
    run["result"] = previous["result"] if kept else None
    if kept:
        run["_report"], run["_epub"] = previous.get("_report"), previous.get("_epub")
        run["_result_wanted"] = previous.get("_wanted")


class Busy(RuntimeError):
    """Another job is already running."""


class ValidationError(ValueError):
    """A request field is invalid; the message is shown to the user."""


class _Cancelled(Exception):
    pass


def _ollama_ready() -> bool:
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=1) as response:
            return response.status == 200
    except Exception:
        return False


def sanitize_pdf_name(original: str) -> str:
    name = str(original).replace("\\", "/").rstrip("/").split("/")[-1].strip()
    if not name or name in (".", ".."):
        raise ValidationError("Dosya adı gerekli.")
    if name.lower().endswith(".pdf"):
        stem = name[:-4]
    else:
        stem = name
    stem = "".join("_" if (ord(c) < 32 or ord(c) == 127 or c in "/\\") else c for c in stem)
    leading = len(stem) - len(stem.lstrip("."))
    stem = "_" * leading + stem.lstrip(".")
    if not stem.strip():
        stem = "kitap"
    return f"{stem}.pdf"


def defaults_for(name: str) -> dict:
    stem = Path(name).stem
    author = ""
    title = stem.replace("_", " ").strip()
    if " - " in stem:
        left, right = stem.split(" - ", 1)
        if left.strip() and right.strip():
            author = left.strip().replace("_", " ").strip()
            title = right.strip().replace("_", " ").strip()
    if not title:
        title = stem or "Kitap"
    epub_name = f"{author} - {title}" if author else title
    epub_name = epub_name.strip().rstrip(".")
    if len(epub_name) > 120:
        epub_name = epub_name[:120].strip().rstrip(".")
    return {"title": title, "author": author, "epub_name": epub_name, "lang": "tr"}


def sanitize_epub_name(value: object) -> str:
    if not isinstance(value, str):
        raise ValidationError("EPUB adı gerekli.")
    name = value.strip()
    if name.lower().endswith(".epub"):
        name = name[:-5].strip()
    if not name:
        raise ValidationError("EPUB adı boş olamaz.")
    if len(name) > 120:
        raise ValidationError("EPUB adı en fazla 120 karakter olabilir.")
    if "/" in name or "\\" in name or any(ord(c) < 32 or ord(c) == 127 for c in name):
        raise ValidationError("EPUB adı yol ayracı veya denetim karakteri içeremez.")
    if name.startswith("."):
        raise ValidationError("EPUB adı nokta ile başlayamaz.")
    return name


def _validate_mode(value: object) -> str:
    if value not in MODES:
        raise ValidationError("Mod both, ember veya local olmalı.")
    return str(value)


def _validate_lang(value: object) -> str:
    if value not in LANGUAGES:
        raise ValidationError("Dil tr veya en olmalı.")
    return str(value)


def _validate_title(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError("Başlık gerekli.")
    title = value.strip()
    if len(title) > 300:
        raise ValidationError("Başlık en fazla 300 karakter olabilir.")
    return title


def _validate_author(value: object) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValidationError("Yazar adı metin olmalı.")
    return value.strip()


def _validate_max_cost(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError("Harcama sınırı sayı veya null olmalı.")
    result = float(value)
    if not math.isfinite(result) or result <= 0:
        raise ValidationError("Harcama sınırı sıfırdan büyük olmalı.")
    return result


def _clean_search_text(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError("Aranacak metin gerekli.")
    text = value.strip()
    if len(text) > 200:
        raise ValidationError("Aranacak metin en fazla 200 karakter olabilir.")
    if any(ord(char) < 32 or ord(char) == 127 for char in text):
        raise ValidationError("Metin denetim karakteri içeremez.")
    return text


def _clean_replacement_text(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError("Yeni metin gerekli.")
    text = value.strip()
    if len(text) > 200:
        raise ValidationError("Yeni metin en fazla 200 karakter olabilir.")
    if any(ord(char) < 32 or ord(char) == 127 for char in text):
        raise ValidationError("Metin denetim karakteri içeremez.")
    return text


def _clean_rule_items(items: object) -> list[dict]:
    if not isinstance(items, list) or not items or len(items) > 2000:
        raise ValidationError("Değiştirme listesi geçersiz.")
    cleaned: list[dict] = []
    for raw in items:
        if not isinstance(raw, dict):
            raise ValidationError("Değiştirme listesi geçersiz.")
        find_text = _clean_search_text(raw.get("find"))
        replacement = _clean_replacement_text(raw.get("replace"))
        if find_text == replacement:
            raise ValidationError("Aranan metin ile yeni metin aynı.")
        cleaned.append({"find": find_text, "replace": replacement})
    return cleaned


def _validate_sample(value: object) -> int:
    if isinstance(value, bool):
        raise ValidationError("Örneklem sayfa sayısı olmalı.")
    if isinstance(value, float):
        if not value.is_integer():
            raise ValidationError("Örneklem sayfa sayısı olmalı.")
        value = int(value)
    if not isinstance(value, int) or value < 0:
        raise ValidationError("Örneklem sayısı 0 veya pozitif bir tam sayı olmalı.")
    return value


def _parse_pages(value: object, total: int) -> list[int]:
    if value is None or (isinstance(value, str) and not value.strip()):
        return list(range(1, total + 1))
    if isinstance(value, list):
        pages: list[int] = []
        for item in value:
            if isinstance(item, bool) or not isinstance(item, int):
                raise ValidationError("Sayfalar geçersiz.")
            pages.append(item)
        wanted = sorted(set(pages))
    elif isinstance(value, str):
        try:
            wanted = cli.parse_pages(value)
        except (argparse.ArgumentTypeError, ValueError) as exc:
            raise ValidationError(str(exc)) from None
    else:
        raise ValidationError('Sayfalar metin olmalı (örnek: "1-10,15").')
    if bad := [n for n in wanted if not 1 <= n <= total]:
        raise ValidationError(f"Kitapta {total} sayfa var; {bad[0]}. sayfa aralık dışında.")
    if not wanted:
        raise ValidationError("En az bir sayfa seçin.")
    return wanted


def _usage_dict(usage: object) -> dict:
    if isinstance(usage, dict):
        return {
            "input": int(usage.get("input", 0) or 0),
            "output": int(usage.get("output", 0) or 0),
            "cache_read": int(usage.get("cache_read", 0) or 0),
        }
    return {
        "input": int(getattr(usage, "input", 0) or 0),
        "output": int(getattr(usage, "output", 0) or 0),
        "cache_read": int(getattr(usage, "cache_read", 0) or 0),
    }


def _new_run(total: int, config_mode: str, config_lang: str) -> dict:
    return {
        "status": "running",
        "done": 0,
        "total": total,
        "elapsed": None,
        "started_at": time.time(),
        "usage": {"input": 0, "output": 0, "cache_read": 0},
        "cost": 0.0,
        "error": None,
        "result": None,
        "result_kept": False,
        "cached": 0,
        "sample": None,
        "max_cost": None,
        "estimated_cost": None,
        "_report": None,
        "_epub": None,
        "_previous": None,
        "_config": {"mode": config_mode, "lang": config_lang},
        "_wanted": None,
        "_max_cost": None,
        "_sample": None,
        "_title": "",
        "_author": "",
        "_epub_name": "",
    }


class JobManager:
    def __init__(
        self,
        work_root: Path,
        *,
        books_root: Path | None = None,
        book_runner: Callable | None = None,
        review_runner: Callable | None = None,
        rebuild_runner: Callable | None = None,
        ember_factory: Callable | None = None,
        glm_factory: Callable | None = None,
        speller_factory: Callable | None = None,
        key_loader: Callable | None = None,
        page_count_func: Callable | None = None,
        ollama_ready_func: Callable | None = None,
        key_saved_func: Callable | None = None,
        detect_language_func: Callable | None = None,
    ) -> None:
        self.work_root = Path(work_root).resolve()
        self.web_root = self.work_root / "web"
        books = Path(books_root).resolve() if books_root else self.work_root
        self.pdf_root = books / "pdf"
        self.epub_root = books / "epub"
        self._book_runner = book_runner
        self._review_runner_injected = review_runner
        self._rebuild_runner = rebuild_runner
        self._ember_factory = ember_factory
        self._glm_factory = glm_factory
        self._speller_factory = speller_factory
        self._key_loader = key_loader
        self._page_count = page_count_func
        self._ollama_ready = ollama_ready_func
        self._key_saved = key_saved_func
        self._detect_language_func = detect_language_func or detect_language
        self._lock = threading.RLock()
        self._jobs: dict[str, dict] = {}
        self._book_folders: dict[tuple[str, str, str], Path] = {}
        self._spellers: dict[str, object] = {}
        self._active: tuple[str, str] | None = None
        self._current_ember: object | None = None
        self._current_ledger: object | None = None
        self._cancel_requested = False
        self._thread: threading.Thread | None = None
        self._load_jobs()

    def _load_jobs(self) -> None:
        if not self.web_root.is_dir():
            return
        for folder in sorted(self.web_root.iterdir()):
            data = read_json(folder / "job.json") if folder.is_dir() else None  # access-key and open.html lie here too
            if not data or not isinstance(data.get("id"), str):
                continue
            changed = False
            for kind in ("extract", "review"):
                run = data.get(kind)
                if isinstance(run, dict) and run.get("status") in ("running", "cancelling"):
                    run["status"] = "failed"
                    run["error"] = _INTERRUPTED
                    if run.get("elapsed") is None:
                        run["elapsed"] = 0.0
                    run["_cancelled"] = False
                    _restore_previous(run)
                    changed = True
            try:
                if self._ensure_finding_fields(data):
                    changed = True
            except Exception:  # noqa: BLE001 - odd old files must still load
                pass
            self._jobs[data["id"]] = data
            if changed:
                write_json(folder / "job.json", data)

    def _job_folder(self, job_id: str) -> Path:
        return self.web_root / job_id

    def _pdf_path(self, job: dict) -> Path:
        return self._job_folder(job["id"]) / job["pdf_name"]

    def _speller(self, language: str) -> object:
        language = str(language)
        if language not in self._spellers:
            self._spellers[language] = (self._speller_factory or Speller)(language)
        return self._spellers[language]

    def _detect_language(self, pdf_path: Path, name: str) -> str:
        detected = self._detect_language_func(pdf_path, name)
        return detected if detected in LANGUAGES else "tr"

    def _key_is_saved(self) -> bool:
        return bool((self._key_saved or app_secrets.has_ember_key)())

    def _require_key(self) -> None:
        if not self._key_is_saved():
            raise ValidationError(_MISSING_KEY_MESSAGE)

    def _persist(self, job: dict) -> None:
        write_json(self._job_folder(job["id"]) / "job.json", job)

    def _get(self, job_id: object) -> dict:
        if not isinstance(job_id, str) or job_id not in self._jobs:
            raise KeyError("Kitap bulunamadı.")
        return self._jobs[job_id]

    def _public_run(self, job: dict, kind: str) -> dict | None:
        run = job.get(kind)
        if not isinstance(run, dict):
            return None
        usage = dict(run.get("usage") or {"input": 0, "output": 0, "cache_read": 0})
        cost = float(run.get("cost") or 0.0)
        status = str(run.get("status") or "")
        done = int(run.get("done") or 0)
        total = int(run.get("total") or 0)
        if (
            self._active == (job["id"], kind)
            and self._current_ledger is not None
            and status in ("running", "cancelling")
        ):
            live = getattr(self._current_ledger, "run", None)
            if live is not None:
                usage = _usage_dict(live)
                cost = Prices().cost(Usage(**usage))
        cached_raw = run.get("cached")
        cached = cached_raw if isinstance(cached_raw, int) and not isinstance(cached_raw, bool) and cached_raw >= 0 else 0
        if status in ("running", "cancelling"):
            started_at = run.get("started_at")
            elapsed = max(0.0, time.time() - float(started_at)) if started_at else float(run.get("elapsed") or 0.0)
            if total > 0 and done >= total:
                remaining = 0.0
            elif done - cached >= 3 and total > done:
                remaining = elapsed / (done - cached) * (total - done)
            else:
                remaining = None
        elif status == "done":
            elapsed = float(run.get("elapsed") or 0.0)
            remaining = 0.0
        else:
            elapsed = float(run.get("elapsed") or 0.0)
            remaining = None
        carry = run.get("_carry") or {}
        if carry:
            usage = _usage_dict(Usage(**usage) + Usage(**carry["usage"]))
            cost += carry["cost"]
            elapsed += carry["elapsed"]
        sample = run.get("sample", run.get("_sample"))
        if isinstance(sample, bool) or not isinstance(sample, int) or sample < 0:
            sample = None
        max_cost = _cost_value(run.get("max_cost", run.get("_max_cost")))
        return {
            "status": status,
            "done": done,
            "total": total,
            "elapsed": elapsed,
            "remaining": remaining,
            "usage": {"input": int(usage.get("input", 0)), "output": int(usage.get("output", 0)), "cache_read": int(usage.get("cache_read", 0))},
            "cost": float(cost),
            "error": run.get("error"),
            "result": run.get("result"),
            "result_kept": bool(run.get("result_kept", False)),
            "cached": cached,
            "sample": sample,
            "max_cost": max_cost,
            "estimated_cost": _cost_value(run.get("estimated_cost")),
            "projected_cost": _projected_cost(run, total, carry.get("cached", cached), cost) if status in ("running", "cancelling") else None,
        }

    def public_job(self, job: dict) -> dict:
        with self._lock:
            try:
                if self._ensure_finding_fields(job):
                    self._persist(job)
            except Exception:  # noqa: BLE001 - showing a job must not fail on odd data
                pass
            return {
                "id": job["id"],
                "name": job["name"],
                "title": job.get("title", ""),
                "author": job.get("author", ""),
                "epub_name": job.get("epub_name", ""),
                "mode": job.get("mode", "both"),
                "lang": job.get("lang", "en"),
                "created": job.get("created", ""),
                "epub_outdated": bool(job.get("epub_outdated", False)),
                "page_count": int(job.get("pages_count") or 0),
                "pages": job.get("pages") if isinstance(job.get("pages"), str) else "",
                "max_cost": _cost_value(job.get("max_cost")),
                "unapplied": _unapplied_list(job.get("unapplied")),
                "extract": self._public_run(job, "extract"),
                "review": self._public_run(job, "review"),
            }

    def get_job(self, job_id: object) -> dict:
        with self._lock:
            return self.public_job(self._get(job_id))

    def list_jobs(self) -> list[dict]:
        with self._lock:
            jobs = sorted((j for j in self._jobs.values() if j.get("extract")), key=lambda j: (str(j.get("created", "")), j.get("id", "")), reverse=True)
            return [self.public_job(j) for j in jobs]

    def state(self) -> dict:
        return {
            "key_saved": bool((self._key_saved or app_secrets.has_ember_key)()),
            "ollama_ready": bool((self._ollama_ready or _ollama_ready)()),
            "jobs": self.list_jobs(),
        }

    def store_key(self, value: object) -> None:
        if not isinstance(value, str):
            raise ValidationError("API anahtarı gerekli.")
        try:
            app_secrets.store_ember_key(value)
        except ValueError as exc:
            raise ValidationError(str(exc)) from None

    def delete_key(self) -> None:
        app_secrets.delete_ember_key()

    def review_prompt(self) -> str:
        from ..review import review_prompt

        return review_prompt()

    def prepare_upload(self, original_name: str) -> tuple[str, Path, Path]:
        stored_name = sanitize_pdf_name(original_name)
        job_id = uuid.uuid4().hex
        folder = self._job_folder(job_id)
        folder.mkdir(parents=True, exist_ok=False)
        final_path = folder / stored_name
        tmp_path = folder / f".upload-{uuid.uuid4().hex}.tmp"
        return job_id, tmp_path, final_path

    def discard_upload(self, job_id: str) -> None:
        shutil.rmtree(self._job_folder(job_id), ignore_errors=True)
        with self._lock:
            self._jobs.pop(job_id, None)

    def finish_upload(self, job_id: str, tmp_path: Path, final_path: Path) -> dict:
        folder = self._job_folder(job_id)
        try:
            with tmp_path.open("rb") as f:
                header = f.read(5)
            if header != b"%PDF-":
                raise ValidationError("Yüklenen dosya bir PDF değil.")
            try:
                pages = int((self._page_count or page_count)(final_path if final_path.is_file() else tmp_path))
            except Exception:
                raise ValidationError("PDF'in sayfa sayısı okunamadı.") from None
            if pages < 1:
                raise ValidationError("PDF'in sayfa sayısı okunamadı.")
        except ValidationError:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        tmp_path.replace(final_path)
        stored_name = final_path.name
        try:
            self._add_to_books(final_path)
        except OSError:
            traceback.print_exc()  # the job has its own copy and works without it
        defaults = defaults_for(stored_name)
        defaults["lang"] = self._detect_language(final_path, stored_name)
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        job = {
            "id": job_id,
            "name": stored_name,
            "pdf_name": stored_name,
            "pages_count": pages,
            "title": defaults["title"],
            "author": defaults["author"],
            "epub_name": defaults["epub_name"],
            "mode": "both",
            "lang": defaults["lang"],
            "created": now,
            "epub_outdated": False,
            "pages": "",
            "max_cost": None,
            "unapplied": [],
            "extract": None,
            "review": None,
        }
        with self._lock:
            self._jobs[job_id] = job
            self._persist(job)
        return {"id": job_id, "name": stored_name, "pages": pages, "defaults": defaults}

    def _add_to_books(self, pdf: Path) -> None:
        """Show an uploaded PDF among the user's books, unless it is there already."""
        self.pdf_root.mkdir(parents=True, exist_ok=True)
        size = pdf.stat().st_size
        for known in self.pdf_root.iterdir():
            if known.is_file() and known.stat().st_size == size and filecmp.cmp(known, pdf, shallow=False):
                return
        target, number = self.pdf_root / pdf.name, 2
        while target.exists():
            target, number = self.pdf_root / f"{pdf.stem} ({number}){pdf.suffix}", number + 1
        shutil.copy2(pdf, target)  # not a link: a changed book must not change the job

    def _conversion_config(self, job: dict) -> Config:
        return Config(language=job.get("lang", "en"), mode=job.get("mode", "both"))

    def _folder_for(self, job: dict, language: str, mode: str) -> Path:
        key = (str(job.get("id", "")), str(language), str(mode))
        folder = self._book_folders.get(key)
        if folder is None:
            folder = book_dir(
                self.work_root,
                self._pdf_path(job),
                Config(language=str(language), mode=str(mode)),
            )
            self._book_folders[key] = folder
        return folder

    def _book_folder(self, job: dict) -> Path:
        return self._folder_for(job, str(job.get("lang", "en")), str(job.get("mode", "both")))

    def _corrections_items(self, job: dict) -> list[dict]:
        folder = self._book_folder(job)
        mode = str(job.get("mode", "both"))
        data = read_json(corrections_path(folder, mode))
        return correction_items(data) if data is not None else []

    def _pages_for_places(self, job: dict, *, rules: bool = False) -> dict:
        """The text with corrections but, unless `rules`, without the find-and-replace rules."""
        from ..review import finished_pages

        config = self._conversion_config(job)
        return finished_pages(
            self._book_folder(job),
            config.mode,
            config.language,
            self._speller(config.language),
            rules=rules,
        )

    @staticmethod
    def _places_in(pages: dict, finding: dict) -> int:
        page_number, wrong = finding.get("page"), finding.get("wrong")
        page = pages.get(page_number) if isinstance(page_number, int) and not isinstance(page_number, bool) else None
        return correction_places(page, wrong) if page is not None and isinstance(wrong, str) else 0

    def _require_converted(self, job: dict) -> None:
        extract = job.get("extract") if isinstance(job.get("extract"), dict) else None
        if extract is None or not isinstance(extract.get("result"), dict):
            raise ValidationError("Önce kitabın dönüştürülmesi gerekir.")

    def _check_book_busy(self, job: dict, folder: Path, mode: str) -> None:
        if self._active is None:
            return
        if self._active[0] == job.get("id"):
            raise Busy("Bir iş çalışırken karar verilemez; bitmeden yeni iş başlatılamaz.")
        active_job = self._jobs.get(self._active[0])
        if active_job is None:
            return
        try:
            if str(active_job.get("mode", "both")) == mode and self._book_folder(active_job) == folder:
                raise Busy("Bir iş çalışırken karar verilemez; bitmeden yeni iş başlatılamaz.")
        except Busy:
            raise
        except Exception:  # noqa: BLE001 - an unreadable other job is left alone
            return

    def _siblings(self, job: dict, folder: Path, mode: str) -> list[dict]:
        result: list[dict] = []
        for other in list(self._jobs.values()):
            if str(other.get("mode", "both")) != mode:
                continue
            try:
                if self._book_folder(other) != folder:
                    continue
            except Exception:  # noqa: BLE001 - an unreadable other job is left alone
                continue
            result.append(other)
        return result

    def _mark_outdated(self, job: dict, folder: Path, mode: str, changed: bool) -> None:
        if not changed:
            return
        for other in self._siblings(job, folder, mode):
            if other is job:
                other["epub_outdated"] = True
            elif isinstance(other.get("extract"), dict) and isinstance(other["extract"].get("result"), dict):
                other["epub_outdated"] = True
                self._persist(other)

    def _rule_snapshot(self, job_id: object) -> tuple[str, Path, str, str, list[int] | None]:
        with self._lock:
            job = self._get(job_id)
            folder = self._book_folder(job)
            mode = str(job.get("mode", "both"))
            lang = str(job.get("lang", "en"))
            self._check_book_busy(job, folder, mode)
            self._require_converted(job)
            wanted = _result_pages(job["extract"])
            pages = [p for p in wanted if isinstance(p, int)] if isinstance(wanted, list) else []
            return str(job["id"]), folder, mode, lang, pages or None

    def _current_rules(self, folder: Path, mode: str) -> list[dict]:
        data = read_json(replacements_path(folder, mode))
        return clean_rules(data) if data is not None else []

    def _rule_texts(self, folder: Path, mode: str, lang: str, wanted: list[int] | None):
        """The present rules and the text of this job's EPUB with them applied."""
        from ..review import epub_pages

        rules = self._current_rules(folder, mode)
        current, counts, kept = epub_pages(folder, mode, lang, self._speller(lang), rules, wanted)
        return rules, current, counts, kept

    def _replacements_payload(self, folder: Path, mode: str, lang: str, wanted: list[int] | None) -> dict:
        rules, current, counts, kept = self._rule_texts(folder, mode, lang, wanted)
        return {
            "suggestions": suffix_groups(current, kept),
            "rules": [
                {"find": rule["find"], "replace": rule["replace"], "count": counts[index]}
                for index, rule in enumerate(rules)
            ],
        }

    def _ensure_finding_fields(self, job: dict) -> bool:
        """Fill decision/replacement/places of old findings once; odd entries are left alone."""
        run = job.get("review")
        if not isinstance(run, dict):
            return False
        result = run.get("result")
        if not isinstance(result, dict) or not isinstance(result.get("findings"), list):
            return False
        findings = result["findings"]
        changed = False
        pages: dict | None = None
        pages_with_rules: dict | None = None
        for finding in findings:
            if not isinstance(finding, dict):
                continue
            if "decision" not in finding:
                finding["decision"] = None
                changed = True
            elif finding["decision"] not in (None, "fixed", "skipped"):
                finding["decision"] = None
                changed = True
            if "replacement" not in finding:
                finding["replacement"] = None
                changed = True
            elif finding["decision"] == "fixed":
                replacement = finding["replacement"]
                if not isinstance(replacement, str) or not replacement.strip():
                    finding["decision"] = None
                    finding["replacement"] = None
                    changed = True
            elif finding["replacement"] is not None:
                finding["replacement"] = None
                changed = True
            places_value = finding.get("places")
            if not isinstance(places_value, int) or isinstance(places_value, bool) or places_value < 0:
                if pages is None:
                    try:
                        pages = self._pages_for_places(job)
                    except Exception:  # noqa: BLE001 - odd jobs still get a count of 0
                        pages = {}
                count = self._places_in(pages, finding)
                if count == 0:
                    if pages_with_rules is None:
                        try:
                            pages_with_rules = self._pages_for_places(job, rules=True)
                        except Exception:  # noqa: BLE001 - odd jobs still get a count of 0
                            pages_with_rules = {}
                    count = self._places_in(pages_with_rules, finding)
                finding["places"] = count
                changed = True
        if any(isinstance(f, dict) and "weak" not in f for f in findings):
            mark_weak(findings, self._speller(str(job.get("lang", "en"))))
            changed = True
        return changed

    def _ready_pages(self, job: dict, config: Config, mode: str, wanted: list[int]) -> list[int]:
        folder = self._folder_for(job, config.language, mode)
        final_dir = folder / f"final-{mode}"
        return [p for p in wanted if (final_dir / f"{p:04d}.json").is_file()]

    def _cached_extract(self, job: dict, config: Config, mode: str, wanted: list[int]) -> int:
        return len(self._ready_pages(job, config, mode, wanted))

    def estimate(self, job_id: object, mode_value: object, lang_value: object, pages_value: object) -> dict:
        job = self._get(job_id)
        mode = _validate_mode(mode_value)
        lang = _validate_lang(lang_value)
        wanted = _parse_pages(pages_value, int(job["pages_count"]))
        config = Config(language=lang, mode=mode)
        cached = self._cached_extract(job, config, mode, wanted)
        return _with_spent(_estimate(mode, wanted, cached).to_dict(), self._extract_carry(job, mode, lang, wanted))

    def _review_pages(self, job: dict) -> tuple[Path, list[int], dict]:
        from ..review import finished_pages

        config = self._conversion_config(job)
        folder = self._book_folder(job)
        available = finished_pages(folder, config.mode, config.language, self._speller(config.language))
        extract = job.get("extract") if isinstance(job.get("extract"), dict) else {}
        wanted = _result_pages(extract)
        chosen = set(wanted) if isinstance(wanted, list) and wanted else None
        base = [p for p in sorted(available) if chosen is None or p in chosen]
        return folder, base, available

    def _review_cached(self, folder: Path, wanted: list[int], finished: dict) -> int:
        from ..review import answer_path

        return sum(1 for p in wanted if p in finished and answer_path(folder, p, finished[p].text).exists())

    def review_estimate(self, job_id: object, sample_value: object) -> dict:
        from ..review import choose_pages

        job = self._get(job_id)
        sample = _validate_sample(sample_value)
        folder, base_pages, finished = self._review_pages(job)
        wanted = choose_pages(base_pages, sample)
        cached = self._review_cached(folder, wanted, finished)
        return _with_spent(_estimate("review", wanted, cached).to_dict(), self._review_carry(job, sample, wanted))

    @staticmethod
    def _extract_carry(job: dict, mode: str, lang: str, wanted: list[int]) -> dict | None:
        run = job.get("extract")
        same = isinstance(run, dict) and run.get("_config") == {"mode": mode, "lang": lang} and set(run.get("_wanted") or ()) == set(wanted)
        return _carry_of(run) if same else None

    @staticmethod
    def _review_carry(job: dict, sample: int, wanted: list[int]) -> dict | None:
        run = job.get("review")
        same = isinstance(run, dict) and run.get("_sample") == sample and run.get("total") == len(wanted)
        return _carry_of(run) if same else None

    def _unique_epub_name(self, job: dict, candidate: str) -> str:
        own = str(job["epub_name"]) if job.get("extract") else ""
        others = {
            str(other.get("epub_name") or "")
            for other in self._jobs.values()
            if other.get("id") != job.get("id") and other.get("extract")
        }
        result = candidate
        number = 2
        while True:
            path = self.epub_root / f"{result}.epub"
            if result not in others and (result == own or not path.exists()):
                return result
            suffix = f" ({number})"
            base = candidate
            if len(base) + len(suffix) > 120:
                base = base[: 120 - len(suffix)].rstrip()
            result = f"{base}{suffix}"
            number += 1

    def _check_busy(self) -> None:
        if self._active is not None:
            raise Busy("Başka bir iş çalışıyor; bitmeden yeni iş başlatılamaz.")

    def start_extract(
        self,
        job_id: object,
        *,
        mode_value: object,
        lang_value: object,
        title_value: object,
        author_value: object,
        epub_name_value: object,
        pages_value: object,
        max_cost_value: object,
    ) -> dict:
        with self._lock:
            total_pages = int(self._get(job_id)["pages_count"])
        mode = _validate_mode(mode_value)
        lang = _validate_lang(lang_value)
        title = _validate_title(title_value)
        author = _validate_author(author_value)
        epub_name = sanitize_epub_name(epub_name_value)
        wanted = _parse_pages(pages_value, total_pages)
        max_cost = _validate_max_cost(max_cost_value)
        if isinstance(pages_value, str):
            pages_stored = pages_value
        elif pages_value is None:
            pages_stored = ""
        elif isinstance(pages_value, list):
            pages_stored = ",".join(str(p) for p in pages_value)
        else:
            pages_stored = str(pages_value)
        if mode != "local":
            self._require_key()
        with self._lock:
            job = self._get(job_id)
            self._check_busy()
            config = Config(language=lang, mode=mode)
            previous_extract = job.get("extract") if isinstance(job.get("extract"), dict) else None
            has_result = previous_extract is not None and isinstance(previous_extract.get("result"), dict)
            different = has_result and (
                mode != str(job.get("mode", "both")) or lang != str(job.get("lang", "en"))
            )
            carry = None if different else self._extract_carry(job, mode, lang, wanted)
            limit_left = _limit_left(max_cost, carry)
            if different:
                new_id = uuid.uuid4().hex
                folder = self._job_folder(new_id)
                folder.mkdir(parents=True, exist_ok=False)
                stored_name = str(job.get("pdf_name") or job.get("name") or "kitap.pdf")
                source = self._pdf_path(job)
                linked = folder / stored_name
                try:
                    os.link(source, linked)
                except OSError:
                    shutil.copy2(source, linked)
                target: dict = {
                    "id": new_id,
                    "name": stored_name,
                    "pdf_name": stored_name,
                    "pages_count": job.get("pages_count"),
                    "title": title,
                    "author": author,
                    "epub_name": epub_name,
                    "mode": mode,
                    "lang": lang,
                    "created": datetime.now().astimezone().isoformat(timespec="seconds"),
                    "epub_outdated": False,
                    "pages": pages_stored,
                    "max_cost": max_cost,
                    "unapplied": [],
                    "extract": None,
                    "review": None,
                }
                target["epub_name"] = self._unique_epub_name(target, epub_name)
                epub_name = str(target["epub_name"])
                run = _new_run(len(wanted), mode, lang)
                run["_wanted"] = wanted
                run["_max_cost"] = max_cost
                run["max_cost"] = max_cost
                run["_title"] = title
                run["_author"] = author
                run["_epub_name"] = epub_name
                run["_ready"] = self._ready_pages(target, config, mode, wanted)
                run["cached"] = len(run["_ready"])
                run["estimated_cost"] = _estimate(mode, wanted, run["cached"]).cost
                target["extract"] = run
                self._jobs[new_id] = target
                self._persist(target)
                job = target
            else:
                old_mode = str(job.get("mode", "both"))
                old_lang = str(job.get("lang", "en"))
                previous_wanted = _result_pages(previous_extract) if previous_extract else None
                if isinstance(previous_wanted, list) and previous_wanted:
                    wanted_before = {p for p in previous_wanted if isinstance(p, int) and not isinstance(p, bool)}
                else:
                    wanted_before = set(range(1, total_pages + 1))
                previous_config = previous_extract.get("_config") if previous_extract else None
                if isinstance(previous_config, dict):
                    old_mode = str(previous_config.get("mode", old_mode))
                    old_lang = str(previous_config.get("lang", old_lang))
                keep_review = bool(
                    has_result and old_mode == mode and old_lang == lang and wanted_before == set(wanted)
                )
                epub_name = self._unique_epub_name(job, epub_name)
                job["mode"] = mode
                job["lang"] = lang
                job["title"] = title
                job["author"] = author
                job["epub_name"] = epub_name
                job["pages"] = pages_stored
                job["max_cost"] = max_cost
                run = _new_run(len(wanted), mode, lang)
                run["_previous"] = _previous_of(previous_extract)
                run["_keep_review"] = keep_review
                run["_wanted"] = wanted
                run["_max_cost"] = max_cost
                run["max_cost"] = max_cost
                run["_title"] = title
                run["_author"] = author
                run["_epub_name"] = epub_name
                run["_ready"] = self._ready_pages(job, config, mode, wanted)
                run["cached"] = len(run["_ready"])
                run["estimated_cost"] = _estimate(mode, wanted, run["cached"]).cost
                _continue_run(run, carry)
                job["extract"] = run
                self._persist(job)
            self._active = (job["id"], "extract")
            self._cancel_requested = False
            self._current_ember = None
            self._current_ledger = None
            params = {
                "mode": mode,
                "lang": lang,
                "title": title,
                "author": author,
                "epub_name": epub_name,
                "wanted": list(wanted),
                "max_cost": limit_left,
            }
            thread = threading.Thread(target=self._extract_worker, args=(job["id"], params), daemon=True)
            self._thread = thread
            thread.start()
            return self.public_job(job)

    def start_review(
        self,
        job_id: object,
        *,
        sample_value: object,
        max_cost_value: object,
        confirm_upload_value: object,
    ) -> dict:
        sample = _validate_sample(sample_value)
        max_cost = _validate_max_cost(max_cost_value)
        with self._lock:
            self._get(job_id)
        self._require_key()
        with self._lock:
            job = self._get(job_id)
            if job.get("mode") == "local" and confirm_upload_value is not True:
                raise ValidationError(
                    "Yerel modda çıkarılan sayfalar Ember ile denetlenirse Meta'ya gönderilir; "
                    "devam etmek için gönderimi onaylayın."
                )
            self._check_busy()
            from ..review import choose_pages

            folder, chosen, finished = self._review_pages(job)
            if not chosen:
                raise ValidationError("Önce kitabın dönüştürülmesi gerekir.")
            sampled = choose_pages(chosen, sample)
            cached = self._review_cached(folder, sampled, finished)
            carry = self._review_carry(job, sample, sampled)
            limit_left = _limit_left(max_cost, carry)
            lang = str(job.get("lang", "en"))
            mode = str(job.get("mode", "both"))
            previous_review = job.get("review") if isinstance(job.get("review"), dict) else None
            skipped: list[tuple[int, str, str]] = []
            previous_result = previous_review.get("result") if previous_review else None
            if isinstance(previous_result, dict) and isinstance(previous_result.get("findings"), list):
                for finding in previous_result["findings"]:
                    if (
                        isinstance(finding, dict)
                        and finding.get("decision") == "skipped"
                        and isinstance(finding.get("page"), int)
                        and not isinstance(finding.get("page"), bool)
                        and isinstance(finding.get("wrong"), str)
                        and isinstance(finding.get("printed"), str)
                    ):
                        skipped.append((finding["page"], finding["wrong"], finding["printed"]))
            run = _new_run(len(sampled), mode, lang)
            run["_previous"] = _previous_of(previous_review)
            run["cached"] = cached
            run["estimated_cost"] = _estimate("review", sampled, cached).cost
            run["sample"] = sample
            run["max_cost"] = max_cost
            run["_sample"] = sample
            run["_max_cost"] = max_cost
            _continue_run(run, carry)
            job["review"] = run
            self._persist(job)
            self._active = (job["id"], "review")
            self._cancel_requested = False
            self._current_ember = None
            self._current_ledger = None
            params = {
                "pages": chosen,
                "sample": sample,
                "max_cost": limit_left,
                "lang": lang,
                "mode": mode,
                "skipped": skipped,
            }
            thread = threading.Thread(target=self._review_worker, args=(job["id"], params), daemon=True)
            self._thread = thread
            thread.start()
            return self.public_job(job)

    def cancel(self, job_id: object) -> dict:
        with self._lock:
            job = self._get(job_id)
            if self._active is not None and self._active[0] == job["id"]:
                self._cancel_requested = True
                kind = self._active[1]
                run = job.get(kind)
                if isinstance(run, dict):
                    run["status"] = "cancelling"
                ember = self._current_ember
                if ember is not None:
                    stop = getattr(ember, "stop", None)
                    if stop is not None:
                        try:
                            stop.set()
                        except Exception:
                            pass
                self._persist(job)
            return self.public_job(job)

    @staticmethod
    def _finding_index(value: object, findings: list) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValidationError("Bulgu numarası geçersiz.")
        if not 0 <= value < len(findings):
            raise ValidationError("Bulgu bulunamadı.")
        return value

    def decide(self, job_id: object, n: object, decision: object, replacement: object) -> dict:
        with self._lock:
            job = self._get(job_id)
            folder = self._book_folder(job)
            mode = str(job.get("mode", "both"))
            self._check_book_busy(job, folder, mode)
            run = job.get("review")
            if not isinstance(run, dict):
                raise ValidationError("Karar vermek için önce denetimin bitmesi gerekir.")
            result = run.get("result")
            findings = result.get("findings") if isinstance(result, dict) else None
            if not isinstance(findings, list):
                raise ValidationError("Karar vermek için önce denetimin bitmesi gerekir.")
            try:
                if self._ensure_finding_fields(job):
                    self._persist(job)
            except Exception:  # noqa: BLE001 - validation below reports real problems
                pass
            index = self._finding_index(n, findings)
            finding = findings[index]
            if not isinstance(finding, dict):
                raise ValidationError("Bulgu bulunamadı.")
            if decision not in (None, "fixed", "skipped"):
                raise ValidationError("Karar fixed, skipped veya null olmalı.")
            places_value = finding.get("places")
            if not isinstance(places_value, int) or isinstance(places_value, bool) or places_value < 0:
                places_value = 0

            clean_replacement: str | None = None
            page_number, wrong = finding.get("page"), finding.get("wrong")
            if not isinstance(page_number, int) or isinstance(page_number, bool) or not isinstance(wrong, str) or not wrong:
                raise ValidationError("Bulgu bulunamadı.")
            if decision == "fixed":
                if not isinstance(replacement, str):
                    raise ValidationError("Düzeltme metni gerekli.")
                clean_replacement = replacement.strip()
                if not clean_replacement:
                    raise ValidationError("Düzeltme metni boş olamaz.")
                if len(clean_replacement) > 500:
                    raise ValidationError("Düzeltme metni en fazla 500 karakter olabilir.")
                if any(ord(c) < 32 or ord(c) == 127 for c in clean_replacement):
                    raise ValidationError("Düzeltme metni denetim karakteri içeremez.")
                if places_value <= 0:
                    raise ValidationError("Bu bulgu sayfa metninde bulunamadığı için düzeltilemez.")

            finding["decision"] = decision
            finding["replacement"] = clean_replacement if decision == "fixed" else None

            # A correction changes every `wrong` on its page, so findings with
            # the same page and `wrong` have one correction between them.
            alike = [
                f for f in findings
                if isinstance(f, dict) and f is not finding and f.get("page") == page_number and f.get("wrong") == wrong
            ]
            if decision == "fixed":
                for other_finding in alike:
                    other_finding["decision"] = decision
                    other_finding["replacement"] = clean_replacement
            elif any(f.get("decision") == "fixed" for f in alike):
                self._persist(job)
                return self.public_job(job)

            old_items = self._corrections_items(job)
            target = (page_number, wrong)
            new_items = [item for item in old_items if (item["page"], item["wrong"]) != target]
            if decision == "fixed":
                new_items.append(
                    {"page": page_number, "wrong": wrong, "replacement": clean_replacement}
                )
            changed = new_items != old_items
            write_json(corrections_path(folder, mode), {"items": new_items})
            for other in self._siblings(job, folder, mode):
                if other is job:
                    continue
                dirty = False
                other_run = other.get("review") if isinstance(other.get("review"), dict) else None
                other_result = other_run.get("result") if other_run else None
                other_findings = other_result.get("findings") if isinstance(other_result, dict) else None
                if isinstance(other_findings, list):
                    for other_finding in other_findings:
                        if (
                            isinstance(other_finding, dict)
                            and other_finding.get("page") == page_number
                            and other_finding.get("wrong") == wrong
                        ):
                            other_finding["decision"] = decision
                            other_finding["replacement"] = (
                                clean_replacement if decision == "fixed" else None
                            )
                            dirty = True
                if dirty:
                    self._persist(other)
            self._mark_outdated(job, folder, mode, changed)
            self._persist(job)
            return self.public_job(job)

    def replacements(self, job_id: object) -> dict:
        _job_id, *book = self._rule_snapshot(job_id)
        return self._replacements_payload(*book)

    def replace_preview(self, job_id: object, find: object) -> dict:
        _job_id, *book = self._rule_snapshot(job_id)
        find_text = _clean_search_text(find)
        _rules, current, _counts, kept = self._rule_texts(*book)
        return search_pages(current, find_text, kept)

    def replace(self, job_id: object, items: object) -> dict:
        job_key, *book = self._rule_snapshot(job_id)
        cleaned = _clean_rule_items(items)
        existing, current, _counts, kept = self._rule_texts(*book)
        seen = {(rule["find"], rule["replace"]) for rule in existing}
        accepted: list[dict] = []
        for item in cleaned:
            key = (item["find"], item["replace"])
            if search_pages(current, item["find"], kept)["count"] == 0:
                if key in seen:
                    continue
                raise ValidationError("Aranan metin kitapta bulunamadı.")
            accepted.append(item)
            seen.add(key)
        with self._lock:
            job = self._get(job_key)
            live_folder = self._book_folder(job)
            live_mode = str(job.get("mode", "both"))
            self._check_book_busy(job, live_folder, live_mode)
            self._require_converted(job)
            live_rules = self._current_rules(live_folder, live_mode)
            final_rules = [rule for rule in live_rules if rule not in accepted] + accepted
            if final_rules != live_rules:
                write_json(replacements_path(live_folder, live_mode), {"rules": final_rules})
                self._mark_outdated(job, live_folder, live_mode, True)
                self._persist(job)
        return {"job": self.get_job(job_key), "list": self.replacements(job_key)}

    def replace_undo(self, job_id: object, items: object) -> dict:
        job_key, *_book = self._rule_snapshot(job_id)
        cleaned = _clean_rule_items(items)
        with self._lock:
            job = self._get(job_key)
            live_folder = self._book_folder(job)
            live_mode = str(job.get("mode", "both"))
            self._check_book_busy(job, live_folder, live_mode)
            self._require_converted(job)
            existing = self._current_rules(live_folder, live_mode)
            remove = {(item["find"], item["replace"]) for item in cleaned}
            final_rules = [
                rule for rule in existing if (rule["find"], rule["replace"]) not in remove
            ]
            if final_rules != existing:
                write_json(replacements_path(live_folder, live_mode), {"rules": final_rules})
                self._mark_outdated(job, live_folder, live_mode, True)
                self._persist(job)
        return {"job": self.get_job(job_key), "list": self.replacements(job_key)}

    def rebuild(self, job_id: object) -> dict:
        with self._lock:
            job = self._get(job_id)
            if self._active is not None:
                raise Busy("Başka bir iş çalışıyor; bitmeden yeni iş başlatılamaz.")
            extract = job.get("extract")
            if not isinstance(extract, dict) or not isinstance(extract.get("result"), dict):
                raise ValidationError("Önce kitabın dönüştürülmesi gerekir.")
            wanted = _result_pages(extract)
            pages = None
            if isinstance(wanted, list) and wanted:
                pages = [
                    p
                    for p in wanted
                    if isinstance(p, int) and not isinstance(p, bool)
                ] or None
            config = self._conversion_config(job)
            pdf_path = self._pdf_path(job)
            out = self.epub_root / f"{job.get('epub_name', '')}.epub"
            title = str(job.get("title", ""))
            author = str(job.get("author", ""))
            self._active = (job["id"], "rebuild")
            self._cancel_requested = False
            self._current_ember = None
            self._current_ledger = None
        try:
            speller = self._speller(config.language)
            missed = (self._rebuild_runner or rebuild_book)(
                pdf_path,
                out,
                config,
                title,
                author,
                work_root=self.work_root,
                pages=pages,
                speller=speller,
            )
        finally:
            self._clear_active(job["id"], "rebuild")
        with self._lock:
            current = self._jobs.get(job["id"])
            if current is not None:
                current["epub_outdated"] = False
                current["unapplied"] = _unapplied_list(missed or [])
                current_extract = current.get("extract")
                if isinstance(current_extract, dict):
                    current_extract["_epub"] = str(out)
                    current_result = current_extract.get("result")
                    if isinstance(current_result, dict):
                        current_result["epub_path"] = str(out)
                self._persist(current)
                return self.public_job(current)
        raise KeyError("Kitap bulunamadı.")

    def _total_pages(self, job: dict) -> int:
        raw = job.get("pages_count")
        if isinstance(raw, int) and not isinstance(raw, bool) and raw > 0:
            return raw
        try:
            total = int((self._page_count or page_count)(self._pdf_path(job)))
        except Exception:
            raise ValidationError("Sayfa sayısı okunamadı.") from None
        if total < 1:
            raise ValidationError("Sayfa sayısı okunamadı.")
        return total

    def page_image(self, job_id: object, page: object) -> Path:
        with self._lock:
            job = self._get(job_id)
            if isinstance(page, bool) or not isinstance(page, int):
                raise ValidationError("Sayfa numarası geçersiz.")
            total = self._total_pages(job)
            if not 1 <= page <= total:
                raise ValidationError(f"Kitapta {total} sayfa var; {page}. sayfa aralık dışında.")
            config = self._conversion_config(job)
            folder = self._book_folder(job)
            pdf_path = self._pdf_path(job)
        return render_page(pdf_path, page, folder / "pages", config.dpi)

    def crop(self, job_id: object, n: object) -> bytes:
        with self._lock:
            job = self._get(job_id)
            try:
                if self._ensure_finding_fields(job):
                    self._persist(job)
            except Exception:  # noqa: BLE001 - validation below reports real problems
                pass
            run = job.get("review")
            result = run.get("result") if isinstance(run, dict) else None
            findings = result.get("findings") if isinstance(result, dict) else None
            if not isinstance(findings, list):
                raise ValidationError("Kırpılacak bulgu bulunamadı.")
            index = self._finding_index(n, findings)
            finding = findings[index]
            if not isinstance(finding, dict):
                raise ValidationError("Bulgu bulunamadı.")
            page_number = finding.get("page")
            wrong = finding.get("wrong")
            printed = finding.get("printed")
            if (
                isinstance(page_number, bool)
                or not isinstance(page_number, int)
                or not isinstance(wrong, str)
                or not isinstance(printed, str)
            ):
                raise ValidationError("Bulgu bulunamadı.")
        return self._cut(job, page_number, wrong, printed)

    def replace_crop(self, job_id: object, page_number: object, find: object) -> bytes:
        """The first place of `find` on a page, cut out of the page picture."""
        with self._lock:
            job = self._get(job_id)
        text = _clean_search_text(find)
        if isinstance(page_number, bool) or not isinstance(page_number, int):
            raise ValidationError("Sayfa numarası geçersiz.")
        page = self._saved_page(job, page_number)
        phrase = text
        for block in page.blocks if page is not None else []:
            if spans := find_text(block.text, text):
                # The words after it tell this place from others that look alike.
                phrase = " ".join(block.text[spans[0][0] :].split()[: len(text.split()) + 2])
                break
        return self._cut(job, page_number, phrase, phrase, full_width=True)

    def _saved_page(self, job: dict, page_number: int) -> PageText | None:
        folder, mode = self._book_folder(job), str(job.get("mode", "both"))
        name = f"{page_number:04d}.json"
        try:
            data = read_json(folder / f"final-{mode}" / name) or read_json(folder / f"partial-{mode}" / name) or {}
            return PageResult.from_dict(data).reading
        except (AttributeError, KeyError, TypeError, ValueError):
            return None  # only the estimated place needs it

    def _cut(self, job: dict, page_number: int, wrong: str, printed: str, *, full_width: bool = False) -> bytes:
        """JPEG of the lines around a word; full width also shows a word broken over two lines."""
        page_text = self._saved_page(job, page_number)
        image_path = self.page_image(job["id"], page_number)
        box = locate_word(self._pdf_path(job), page_number, page_text or "", wrong, printed)
        max_width, max_height = 900, 160
        if full_width:
            box = (0.0, box[1], 1.0, box[3] + (box[3] - box[1]) * 0.15)
            max_width, max_height = 1400, 260
        with Image.open(image_path) as image:
            image.load()
            width, height = image.size
            x0 = int(max(0.0, min(1.0, box[0])) * width)
            y0 = int(max(0.0, min(1.0, box[1])) * height)
            x1 = int(max(0.0, min(1.0, box[2])) * width)
            y1 = int(max(0.0, min(1.0, box[3])) * height)
            x0, y0 = min(x0, width - 1), min(y0, height - 1)
            x1, y1 = max(x0 + 1, min(x1, width)), max(y0 + 1, min(y1, height))
            cropped = image.crop((x0, y0, x1, y1))
            try:
                crop_w, crop_h = cropped.size
                scale = min(1.0, max_height / crop_h if crop_h else 1.0, max_width / crop_w if crop_w else 1.0)
                if scale < 1.0:
                    cropped = cropped.resize(
                        (max(1, round(crop_w * scale)), max(1, round(crop_h * scale))),
                        Image.Resampling.LANCZOS,
                    )
                converted = cropped if cropped.mode in ("RGB", "L") else cropped.convert("RGB")
                try:
                    buffer = io.BytesIO()
                    converted.save(buffer, format="JPEG", quality=85)
                    return buffer.getvalue()
                finally:
                    if converted is not cropped:
                        converted.close()
            finally:
                cropped.close()

    def report_path(self, job_id: object, kind: str) -> Path:
        with self._lock:
            job = self._get(job_id)
        if kind not in ("extract", "review"):
            raise ValidationError("Rapor türü extract veya review olmalı.")
        run = job.get(kind)
        candidates: list[Path] = []
        if isinstance(run, dict) and run.get("_report"):
            candidates.append(Path(str(run["_report"])))
        if kind == "extract":
            folder = self._book_folder(job)
            candidates.append(folder / f"report-{job.get('mode', 'both')}.md")
        for candidate in candidates:
            if candidate.is_file():
                return candidate
        raise FileNotFoundError("Rapor bulunamadı.")

    def download_path(self, job_id: object) -> Path:
        with self._lock:
            job = self._get(job_id)
        run = job.get("extract")
        if isinstance(run, dict):
            result = run.get("result") or {}
            stored = result.get("epub_path") if isinstance(result, dict) else None
            if stored and Path(str(stored)).is_file():
                return Path(str(stored))
        primary = self.epub_root / f"{job.get('epub_name', '')}.epub"
        if primary.is_file():
            return primary
        if isinstance(run, dict) and run.get("_epub") and Path(str(run["_epub"])).is_file():
            return Path(str(run["_epub"]))
        raise FileNotFoundError("EPUB bulunamadı.")

    def _fail_run(self, job_id: str, kind: str, exc: BaseException) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            run = job.get(kind)
            if not isinstance(run, dict):
                return
            elapsed = 0.0
            if run.get("started_at"):
                elapsed = max(0.0, time.time() - float(run["started_at"]))
            if self._cancel_requested or isinstance(exc, _Cancelled):
                run["status"] = "cancelled"
                run["error"] = None
            elif isinstance(exc, _KNOWN_ERRORS):
                run["status"] = "failed"
                run["error"] = user_message(exc)
            else:
                traceback.print_exc()
                run["status"] = "failed"
                run["error"] = user_message(exc)
            run["elapsed"] = elapsed
            ledger = self._current_ledger if self._active == (job_id, kind) else None
            if ledger is not None and getattr(ledger, "run", None) is not None:
                run["usage"] = _usage_dict(ledger.run)
                run["cost"] = Prices().cost(Usage(**run["usage"]))
            _restore_previous(run)
            self._note_total(job)
            self._persist(job)

    def _note_total(self, job: dict) -> None:
        """Everything spent on the book so far, reviews included."""
        total = getattr(self._current_ledger, "total", None)
        result = (job.get("extract") or {}).get("result")
        if total is not None and isinstance(result, dict):
            result["total_cost"] = Prices().cost(Usage(**_usage_dict(total)))

    def _finish_run(self, job_id: str, kind: str, result: dict, report: object, epub: object, usage: object, cost: object, unapplied: object = None) -> None:
        with self._lock:
            job = self._jobs[job_id]
            run = job[kind]
            elapsed = 0.0
            if run.get("started_at"):
                elapsed = max(0.0, time.time() - float(run["started_at"]))
            run["elapsed"] = elapsed
            run["usage"] = _usage_dict(usage)
            run["cost"] = float(cost or 0.0)
            run["_report"] = str(report) if report else None
            run["_epub"] = str(epub) if epub else None
            run["status"] = "done"
            run["error"] = None
            run["result"] = result
            run["result_kept"] = False
            run.pop("_previous", None)
            run.pop("_result_wanted", None)
            run["done"] = int(run.get("total") or run.get("done") or 0)
            if kind == "extract":
                job["epub_outdated"] = False
                if unapplied is not None:
                    job["unapplied"] = _unapplied_list(unapplied)
                if not run.get("_keep_review"):
                    job["review"] = None
            self._note_total(job)
            self._persist(job)

    def _callbacks(self, job_id: str, kind: str):
        def started(ledger: object) -> None:
            with self._lock:
                self._current_ledger = ledger
                job = self._jobs.get(job_id)
                if job is not None and isinstance(job.get(kind), dict):
                    self._persist(job)

        def progress(done: int, total: int, *args: object) -> None:
            with self._lock:
                job = self._jobs.get(job_id)
                if job is not None and isinstance(job.get(kind), dict):
                    job[kind]["done"] = int(done)
                    job[kind]["total"] = int(total)
                    self._count_paid(job[kind], args[0] if args else None)
                    self._note_spent(job[kind])
                    self._persist(job)
                cancelled = self._cancel_requested
            if cancelled:
                raise _Cancelled()

        return progress, started

    def _note_spent(self, run: dict) -> None:
        """Kept on disk with every page, so that it survives a killed server."""
        spent = getattr(self._current_ledger, "run", None)
        if spent is not None:
            run["usage"] = _usage_dict(spent)
            run["cost"] = Prices().cost(spent)
        if run.get("started_at"):
            run["elapsed"] = max(0.0, time.time() - float(run["started_at"]))

    def _count_paid(self, run: dict, result: object) -> None:
        """Pages finished in this run that were not ready at its start, and what
        they cost, which may be nothing (saved readings). Requests for pages still
        in progress are left out, or the projection would be high."""
        page = getattr(getattr(result, "reading", result), "page", None)
        if page is not None and page not in run.get("_ready", ()):
            usage = getattr(self._current_ledger, "by_page", {}).get(page, Usage())
            pages, cost = run.get("_paid") or (0, 0.0)
            run["_paid"] = [pages + 1, cost + Prices().cost(usage)]

    def _clear_active(self, job_id: str, kind: str) -> None:
        with self._lock:
            if self._active == (job_id, kind):
                self._active = None
                self._current_ember = None
                self._current_ledger = None
                self._cancel_requested = False

    def _extract_worker(self, job_id: str, params: dict) -> None:
        kind = "extract"
        try:
            with self._lock:
                job = self._jobs[job_id]
                pdf_path = self._pdf_path(job)
            config = Config(language=params["lang"], mode=params["mode"])
            ember = None
            if config.uses_ember:
                ember = (self._ember_factory or EmberClient)(config, (self._key_loader or load_ember_key)())
                with self._lock:
                    self._current_ember = ember
            glm = (self._glm_factory or GlmClient)(config) if config.uses_glm else None
            speller = self._speller(config.language)
            out = self.epub_root / f"{params['epub_name']}.epub"
            progress, started = self._callbacks(job_id, kind)
            summary = (self._book_runner or run_book)(
                pdf_path,
                out,
                config,
                params["title"],
                params["author"],
                work_root=self.work_root,
                pages=params["wanted"],
                max_cost=params["max_cost"],
                glm=glm,
                ember=ember,
                speller=speller,
                progress=progress,
                started=started,
            )
            result = {
                "pages": int(summary.pages),
                "rechecked": int(summary.rechecked),
                "words_checked": int(summary.words_checked),
                "doubtful": [int(p) for p in summary.doubtful],
                "epub_path": str(summary.epub),
            }
            total_cost = getattr(summary, "total_cost", None)
            if total_cost is not None:
                result["total_cost"] = float(total_cost)
            missed = getattr(summary, "missed", None) or []
            self._finish_run(job_id, kind, result, summary.report, summary.epub, summary.usage, summary.cost, unapplied=missed)
        except BaseException as exc:  # noqa: BLE001 - worker must record every failure
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise
            self._fail_run(job_id, kind, exc)
        finally:
            self._clear_active(job_id, kind)

    def _review_runner(self) -> Callable:
        if self._review_runner_injected is not None:
            return self._review_runner_injected
        from ..review import run_review

        return run_review

    def _review_worker(self, job_id: str, params: dict) -> None:
        kind = "review"
        try:
            with self._lock:
                job = self._jobs[job_id]
                pdf_path = self._pdf_path(job)
            conversion_config = Config(language=params["lang"], mode=params["mode"])
            ember_config = Config(language=params["lang"], mode="both")
            ember = (self._ember_factory or EmberClient)(ember_config, (self._key_loader or load_ember_key)())
            with self._lock:
                self._current_ember = ember
            speller = self._speller(conversion_config.language)
            progress, started = self._callbacks(job_id, kind)
            summary = self._review_runner()(
                pdf_path,
                conversion_config,
                ember,
                speller,
                work_root=self.work_root,
                pages=params["pages"],
                sample=params["sample"],
                max_cost=params["max_cost"],
                progress=progress,
                started=started,
            )
            findings = []
            for finding in summary.findings:
                if isinstance(finding, dict):
                    findings.append(
                        {
                            "page": int(finding.get("page", 0)),
                            "wrong": str(finding.get("wrong", "")),
                            "printed": str(finding.get("printed", "")),
                            "kind": str(finding.get("kind", "")),
                        }
                    )
                else:
                    findings.append(
                        {
                            "page": int(getattr(finding, "page", 0)),
                            "wrong": str(getattr(finding, "wrong", "")),
                            "printed": str(getattr(finding, "printed", "")),
                            "kind": str(getattr(finding, "kind", "")),
                        }
                    )
            try:
                with self._lock:
                    current_job = self._jobs.get(job_id)
                    snapshot = dict(current_job) if current_job else None
                pages_for_places = self._pages_for_places(snapshot) if snapshot else {}
            except Exception:  # noqa: BLE001 - findings still finish with places 0
                pages_for_places = {}
                snapshot = None
            pages_with_rules: dict | None = None
            carried = {
                tuple(item) for item in (params.get("skipped") or []) if isinstance(item, (list, tuple))
            }
            for finding in findings:
                finding["decision"] = (
                    "skipped"
                    if (finding["page"], finding["wrong"], finding["printed"]) in carried
                    else None
                )
                finding["replacement"] = None
                count = self._places_in(pages_for_places, finding)
                if count == 0 and snapshot is not None:
                    if pages_with_rules is None:
                        try:
                            pages_with_rules = self._pages_for_places(snapshot, rules=True)
                        except Exception:  # noqa: BLE001 - findings still finish with places 0
                            pages_with_rules = {}
                    count = self._places_in(pages_with_rules, finding)
                finding["places"] = count
            mark_weak(findings, speller)
            result = {
                "checked": int(summary.checked),
                "clean": int(summary.clean),
                "failed": [int(p) for p in summary.failed],
                "page_rate": float(summary.page_rate),
                "word_rate": float(summary.word_rate),
                "findings": findings,
            }
            self._finish_run(job_id, kind, result, summary.report, None, summary.usage, summary.cost)
        except BaseException as exc:  # noqa: BLE001
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise
            self._fail_run(job_id, kind, exc)
        finally:
            self._clear_active(job_id, kind)
