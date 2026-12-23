"""Render PDF pages to JPEG images with the poppler command line tools."""

from __future__ import annotations

import base64
import io
import os
import re
import subprocess
import threading
import uuid
from pathlib import Path

from PIL import Image

_MAX_PAGES = 20000
_MAX_SIDE_PX = 6000  # a page picture larger than this is scaled down


class RenderError(RuntimeError):
    """Raised when a poppler tool fails or produces no usable output."""


def _resolve(pdf: Path) -> Path:
    # An absolute path cannot be mistaken for a command line option,
    # even when the file name starts with "-" or contains spaces.
    return Path(pdf).expanduser().resolve()


def page_count(pdf: Path) -> int:
    """Return the number of pages in *pdf* using ``pdfinfo``."""
    resolved = _resolve(pdf)
    env = {**os.environ, "LC_ALL": "C"}
    try:
        done = subprocess.run(
            ["pdfinfo", str(resolved)],
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RenderError(f"pdfinfo failed for {resolved}: {exc}") from exc
    stdout = done.stdout.decode("utf-8", "replace") if isinstance(done.stdout, bytes) else (done.stdout or "")
    stderr = done.stderr.decode("utf-8", "replace") if isinstance(done.stderr, bytes) else (done.stderr or "")
    if done.returncode != 0:
        detail = (stderr or stdout).strip()
        suffix = f": {detail}" if detail else ""
        raise RenderError(f"pdfinfo failed for {resolved}{suffix}")
    # The title is printed first and may hold line breaks of its own kind:
    # split at "\n" only and trust the last match.
    counts = [m.group(1) for line in stdout.split("\n") if (m := re.match(r"Pages:\s*(\d+)\s*$", line.strip()))]
    if not counts:
        raise RenderError(f"pdfinfo output for {resolved} did not contain a page count")
    count = int(counts[-1])
    if not 1 <= count <= _MAX_PAGES:
        raise RenderError(f"{resolved} reports {count} pages; 1 to {_MAX_PAGES} are supported")
    return count


def _longer_side(resolved: Path, page: int) -> float:
    """The longer side of a page in points, 0 if pdfinfo does not tell."""
    try:
        done = subprocess.run(
            ["pdfinfo", "-f", str(page), "-l", str(page), "-box", str(resolved)],
            capture_output=True,
            text=True,
            errors="replace",
            env={**os.environ, "LC_ALL": "C"},
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired):
        return 0.0
    if done.returncode != 0:
        return 0.0
    sides = {"size": 0.0, "MediaBox": 0.0}  # pdftoppm draws the MediaBox
    for line in done.stdout.split("\n"):
        if m := re.match(rf"Page\s+{page}\s+(size|MediaBox):\s*(.*)", line):
            try:
                if m.group(1) == "size":
                    width, _, height = m.group(2).split()[:3]
                    sides["size"] = max(float(width), float(height))
                else:
                    x0, y0, x1, y1 = map(float, m.group(2).split())
                    sides["MediaBox"] = max(abs(x1 - x0), abs(y1 - y0))
            except ValueError:
                continue
    return max(sides.values())


def render_page(pdf: Path, page: int, out_dir: Path, dpi: int) -> Path:
    """Render one 1-based *page* to ``out_dir/page-NNNN.jpg``.

    An existing non-empty file is reused. Rendering happens under a
    unique temporary name inside *out_dir* and is moved into place with
    :func:`os.replace`, so an interrupted run never leaves a half file
    under the final name and concurrent calls for different pages do
    not clash.
    """
    if page < 1:
        raise ValueError("page must be >= 1")
    if dpi < 1:
        raise ValueError("dpi must be >= 1")
    resolved = _resolve(pdf)
    out_dir = Path(out_dir)
    final = out_dir / f"page-{page:04d}.jpg"
    try:
        if final.is_file() and final.stat().st_size > 0:
            return final
    except OSError:
        pass

    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_prefix = out_dir / (
        f".{final.stem}.{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex}.tmp"
    )
    tmp_jpg = Path(f"{tmp_prefix}.jpg")
    too_large = _longer_side(resolved, page) * dpi / 72 > _MAX_SIDE_PX
    args = [
        "pdftoppm",
        "-f", str(page),
        "-l", str(page),
        *(("-scale-to", str(_MAX_SIDE_PX)) if too_large else ("-r", str(dpi))),
        "-jpeg",
        "-jpegopt", "quality=90",
        "-singlefile",
        str(resolved),
        str(tmp_prefix),
    ]
    replaced = False
    try:
        try:
            done = subprocess.run(args, capture_output=True, text=True, timeout=180)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise RenderError(f"pdftoppm failed for {resolved}: {exc}") from exc
        if done.returncode != 0:
            detail = (done.stderr or done.stdout or "").strip()
            suffix = f": {detail}" if detail else ""
            raise RenderError(f"pdftoppm failed for {resolved}{suffix}")
        if not tmp_jpg.is_file() or tmp_jpg.stat().st_size == 0:
            raise RenderError(f"pdftoppm produced no image for {resolved} page {page}")
        os.replace(tmp_jpg, final)
        replaced = True
    except RenderError:
        raise
    except OSError as exc:
        raise RenderError(f"could not save rendered page {page} of {resolved}: {exc}") from exc
    finally:
        if not replaced:
            try:
                tmp_jpg.unlink(missing_ok=True)
            except OSError:
                pass
    return final


def _as_jpeg_ready(image: Image.Image) -> Image.Image:
    """Return an image in a mode the JPEG encoder accepts.

    Transparency is flattened onto white. The caller owns the result
    only when it is not the input image.
    """
    if image.mode in ("L", "RGB"):
        return image
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        background.alpha_composite(rgba)
        rgba.close()
        rgb = background.convert("RGB")
        background.close()
        return rgb
    return image.convert("RGB")


def _open(path: Path) -> Image.Image:
    try:
        return Image.open(path)
    except Image.DecompressionBombError as exc:
        raise RenderError(f"page picture is too large: {path.name}: {exc}") from exc


def encode_image(path: Path, max_side: int = 2000) -> tuple[str, str]:
    """Return ``(base64_text, media_type)`` for the image at *path*.

    The image is downscaled with LANCZOS only when its longer side
    exceeds *max_side*. Output is always JPEG; a JPEG that already fits
    and needs no mode conversion is passed through unchanged.
    """
    if max_side < 1:
        raise ValueError("max_side must be >= 1")
    path = Path(path)
    with _open(path) as image:
        image.load()
        if (
            image.format == "JPEG"
            and max(image.size) <= max_side
            and image.mode in ("L", "RGB")
        ):
            return base64.b64encode(path.read_bytes()).decode("ascii"), "image/jpeg"
        if max(image.size) > max_side:
            image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        converted = _as_jpeg_ready(image)
        try:
            buffer = io.BytesIO()
            converted.save(buffer, format="JPEG", quality=90)
            data = buffer.getvalue()
        finally:
            if converted is not image:
                converted.close()
    return base64.b64encode(data).decode("ascii"), "image/jpeg"


def jpeg_bytes(path: Path, max_side: int, quality: int) -> bytes:
    """A smaller copy of a page picture for the book itself."""
    with _open(Path(path)) as image:
        image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        _as_jpeg_ready(image).save(buffer, format="JPEG", quality=quality)
    return buffer.getvalue()
