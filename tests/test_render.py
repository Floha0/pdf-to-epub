import base64
import io
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from PIL import Image

from pdf2epub import render
from pdf2epub.render import RenderError, encode_image, page_count, render_page


def _completed(args, returncode=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(args, returncode, stdout=stdout, stderr=stderr)


def _decoded(payload):
    return Image.open(io.BytesIO(base64.b64decode(payload)))


# --- page_count ---------------------------------------------------------


def test_page_count_parses_pages_line(tmp_path, monkeypatch):
    pdf = tmp_path / "kitap.pdf"
    pdf.write_bytes(b"%PDF-fake")
    seen = {}

    def fake_run(args, **kwargs):
        seen["args"] = args
        seen["kwargs"] = kwargs
        return _completed(args, stdout="Title: Kitap\nPages:          42\nPage size: A4\n")

    monkeypatch.setattr(render.subprocess, "run", fake_run)
    assert page_count(pdf) == 42
    assert seen["args"] == ["pdfinfo", str(pdf.resolve())]
    assert seen["kwargs"]["env"]["LC_ALL"] == "C"
    assert "shell" not in seen["kwargs"]


def test_page_count_handles_spaces_turkish_and_leading_dash(tmp_path, monkeypatch):
    pdf = tmp_path / "-ı ş ğ.pdf"
    pdf.write_bytes(b"%PDF-fake")
    seen = {}

    def fake_run(args, **kwargs):
        seen["args"] = args
        return _completed(args, stdout="Pages: 3\n")

    monkeypatch.setattr(render.subprocess, "run", fake_run)
    assert page_count(pdf) == 3
    assert seen["args"][1] == str(pdf.resolve())
    assert not seen["args"][1].startswith("-")


def test_page_count_nonzero_exit_raises(tmp_path, monkeypatch):
    monkeypatch.setattr(
        render.subprocess,
        "run",
        lambda args, **kw: _completed(args, returncode=1, stderr="bad pdf"),
    )
    with pytest.raises(RenderError, match="bad pdf"):
        page_count(tmp_path / "x.pdf")


def test_page_count_missing_pages_line_raises(tmp_path, monkeypatch):
    monkeypatch.setattr(
        render.subprocess,
        "run",
        lambda args, **kw: _completed(args, stdout="Title: nope\n"),
    )
    with pytest.raises(RenderError):
        page_count(tmp_path / "x.pdf")


def test_page_count_missing_tool_raises(tmp_path, monkeypatch):
    def fake_run(args, **kwargs):
        raise FileNotFoundError("pdfinfo")

    monkeypatch.setattr(render.subprocess, "run", fake_run)
    with pytest.raises(RenderError):
        page_count(tmp_path / "x.pdf")


# --- render_page --------------------------------------------------------


def _pdftoppm_fake(seen, content=b"\xff\xd8fake-jpeg", fail=False, create=True):
    def fake_run(args, **kwargs):
        if args[0] == "pdfinfo":
            return _completed(args)
        seen.append((list(args), dict(kwargs)))
        if fail:
            return _completed(args, returncode=1, stderr="render blew up")
        if create:
            # pdftoppm appends ".jpg" to the given prefix with -singlefile.
            Path(str(args[-1]) + ".jpg").write_bytes(content)
        return _completed(args)

    return fake_run


def test_render_page_command_and_result(tmp_path, monkeypatch):
    pdf = tmp_path / "-ş ğ kitabı.pdf"
    pdf.write_bytes(b"%PDF-fake")
    out = tmp_path / "pages"
    seen = []
    monkeypatch.setattr(render.subprocess, "run", _pdftoppm_fake(seen))

    result = render_page(pdf, 2, out, dpi=300)

    assert result == out / "page-0002.jpg"
    assert result.read_bytes() == b"\xff\xd8fake-jpeg"
    args, kwargs = seen[0]
    assert args[:10] == [
        "pdftoppm", "-f", "2", "-l", "2", "-r", "300",
        "-jpeg", "-jpegopt", "quality=90",
    ]
    assert args[10] == "-singlefile"
    assert args[11] == str(pdf.resolve())
    # Rendered under a temporary name inside out_dir, not the final name.
    assert Path(args[12]).parent == out.resolve() or Path(args[12]).parent == out
    assert Path(args[12]).name != "page-0002"
    assert "shell" not in kwargs
    # No temporary leftovers.
    assert [p.name for p in out.iterdir()] == ["page-0002.jpg"]


def test_render_page_reuses_existing_file(tmp_path, monkeypatch):
    pdf = tmp_path / "book.pdf"
    out = tmp_path / "pages"
    out.mkdir()
    existing = out / "page-0001.jpg"
    existing.write_bytes(b"already here")

    def forbidden(args, **kwargs):
        raise AssertionError("must not render")

    monkeypatch.setattr(render.subprocess, "run", forbidden)
    assert render_page(pdf, 1, out, dpi=200) == existing
    assert existing.read_bytes() == b"already here"


def test_render_page_empty_existing_file_is_rerendered(tmp_path, monkeypatch):
    pdf = tmp_path / "book.pdf"
    out = tmp_path / "pages"
    out.mkdir()
    (out / "page-0001.jpg").write_bytes(b"")  # half-written leftover counts as missing
    seen = []
    monkeypatch.setattr(render.subprocess, "run", _pdftoppm_fake(seen))
    result = render_page(pdf, 1, out, dpi=200)
    assert result.read_bytes() == b"\xff\xd8fake-jpeg"


def test_render_page_failure_leaves_no_file(tmp_path, monkeypatch):
    pdf = tmp_path / "book.pdf"
    out = tmp_path / "pages"
    seen = []
    monkeypatch.setattr(render.subprocess, "run", _pdftoppm_fake(seen, fail=True))
    with pytest.raises(RenderError, match="render blew up"):
        render_page(pdf, 1, out, dpi=200)
    assert not (out / "page-0001.jpg").exists()
    assert list(out.iterdir()) == []


def test_render_page_success_without_output_raises(tmp_path, monkeypatch):
    pdf = tmp_path / "book.pdf"
    out = tmp_path / "pages"
    seen = []
    monkeypatch.setattr(render.subprocess, "run", _pdftoppm_fake(seen, create=False))
    with pytest.raises(RenderError):
        render_page(pdf, 1, out, dpi=200)
    assert list(out.iterdir()) == []


def test_render_page_rejects_bad_page_and_dpi(tmp_path):
    with pytest.raises(ValueError):
        render_page(tmp_path / "b.pdf", 0, tmp_path, dpi=200)
    with pytest.raises(ValueError):
        render_page(tmp_path / "b.pdf", 1, tmp_path, dpi=0)


def test_render_page_concurrent_different_pages(tmp_path, monkeypatch):
    pdf = tmp_path / "book.pdf"
    pdf.write_bytes(b"%PDF-fake")
    out = tmp_path / "pages"
    barrier = threading.Barrier(4)

    def fake_run(args, **kwargs):
        if args[0] == "pdfinfo":
            return _completed(args)
        prefix = Path(args[-1])
        page = int(args[2])
        barrier.wait(timeout=10)  # force the four renders to overlap
        Path(str(prefix) + ".jpg").write_bytes(f"page{page}".encode())
        return _completed(args)

    monkeypatch.setattr(render.subprocess, "run", fake_run)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda p: render_page(pdf, p, out, dpi=150), [1, 2, 3, 4]))
    assert [r.read_bytes() for r in results] == [b"page1", b"page2", b"page3", b"page4"]
    assert sorted(p.name for p in out.iterdir()) == [
        "page-0001.jpg", "page-0002.jpg", "page-0003.jpg", "page-0004.jpg",
    ]


def test_render_page_numbering_is_four_digits(tmp_path, monkeypatch):
    pdf = tmp_path / "book.pdf"
    out = tmp_path / "pages"
    seen = []
    monkeypatch.setattr(render.subprocess, "run", _pdftoppm_fake(seen))
    assert render_page(pdf, 7, out, dpi=72).name == "page-0007.jpg"
    assert render_page(pdf, 12345, out, dpi=72).name == "page-12345.jpg"


# --- encode_image -------------------------------------------------------


def _save(tmp_path, name, image, **kwargs):
    path = tmp_path / name
    image.save(path, **kwargs)
    return path


def test_encode_image_small_png_becomes_jpeg(tmp_path):
    path = _save(tmp_path, "a.png", Image.new("RGB", (40, 30), (200, 30, 30)))
    encoded, media = encode_image(path)
    assert media == "image/jpeg"
    with _decoded(encoded) as image:
        assert image.format == "JPEG"
        assert image.size == (40, 30)
        assert image.mode == "RGB"


def test_encode_image_downscales_only_oversized(tmp_path):
    big = _save(tmp_path, "big.png", Image.new("RGB", (3000, 1000), (10, 20, 30)))
    encoded, _ = encode_image(big, max_side=2000)
    with _decoded(encoded) as image:
        assert max(image.size) == 2000
        assert image.size[1] < image.size[0]

    exact = _save(tmp_path, "exact.png", Image.new("RGB", (2000, 10), (10, 20, 30)))
    encoded, _ = encode_image(exact, max_side=2000)
    with _decoded(encoded) as image:
        assert image.size == (2000, 10)


def test_encode_image_default_max_side_is_2000(tmp_path):
    path = _save(tmp_path, "tall.png", Image.new("RGB", (100, 2500), (1, 2, 3)))
    encoded, _ = encode_image(path)
    with _decoded(encoded) as image:
        assert image.size == (80, 2000)


def test_encode_image_rgba_and_palette_become_rgb(tmp_path):
    rgba = Image.new("RGBA", (20, 20), (255, 0, 0, 128))
    encoded, media = encode_image(_save(tmp_path, "r.png", rgba))
    assert media == "image/jpeg"
    with _decoded(encoded) as image:
        assert image.mode == "RGB"
        # Semi-transparent red flattened on white stays reddish, not black.
        assert image.getpixel((10, 10))[0] > 200

    palette = Image.new("P", (20, 20), 1)
    palette.putpalette([0, 0, 0] + [0, 255, 0] + [0] * 762)
    encoded, _ = encode_image(_save(tmp_path, "p.png", palette))
    with _decoded(encoded) as image:
        assert image.mode == "RGB"


def test_encode_image_grayscale_jpeg_ok(tmp_path):
    path = _save(tmp_path, "g.jpg", Image.new("L", (30, 30), 128), format="JPEG")
    encoded, media = encode_image(path)
    assert media == "image/jpeg"
    with _decoded(encoded) as image:
        assert image.format == "JPEG"
        assert image.size == (30, 30)


def test_encode_image_rejects_bad_max_side_and_missing_file(tmp_path):
    path = _save(tmp_path, "a.png", Image.new("RGB", (5, 5)))
    with pytest.raises(ValueError):
        encode_image(path, max_side=0)
    with pytest.raises(OSError):
        encode_image(tmp_path / "missing.png")


def test_page_count_is_not_fooled_by_the_title(tmp_path, monkeypatch):
    title = "Title: Kitap\u2028Pages: 9999999999\u0085Pages: 7\x1ePages: 8\nPages: 6\n"
    monkeypatch.setattr(render.subprocess, "run", lambda args, **kw: _completed(args, stdout=title + "Pages: 42\n"))
    assert page_count(tmp_path / "x.pdf") == 42


@pytest.mark.parametrize("count", [0, 20001])
def test_page_count_out_of_range_raises(tmp_path, monkeypatch, count):
    monkeypatch.setattr(render.subprocess, "run", lambda args, **kw: _completed(args, stdout=f"Pages: {count}\n"))
    with pytest.raises(RenderError):
        page_count(tmp_path / "x.pdf")


@pytest.mark.parametrize(
    "info, wanted",
    [
        ("Page    3 size: 612 x 792 pts (letter)\n", ["-r", "300"]),
        ("Page    3 size: 1440 x 100 pts\n", ["-r", "300"]),  # exactly 6000 px
        ("Page    3 size: 100 x 1441 pts\n", ["-scale-to", "6000"]),
        ("Page    3 size: 100 x 50 pts\nPage    3 MediaBox:  0.00  0.00  2000.00  1000.00\n", ["-scale-to", "6000"]),
        ("Title: nothing\n", ["-r", "300"]),
    ],
)
def test_render_page_scales_down_a_very_large_page(tmp_path, monkeypatch, info, wanted):
    seen = []
    draw = _pdftoppm_fake(seen)
    monkeypatch.setattr(
        render.subprocess,
        "run",
        lambda args, **kw: _completed(args, stdout=info) if args[0] == "pdfinfo" else draw(args, **kw),
    )
    render_page(tmp_path / "b.pdf", 3, tmp_path / "pages", dpi=300)
    assert seen[0][0][5:7] == wanted
    assert seen[0][0][7] == "-jpeg"


def test_a_picture_too_large_for_pillow_is_a_render_error(tmp_path, monkeypatch):
    path = _save(tmp_path, "a.jpg", Image.new("RGB", (30, 30)))
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100)
    with pytest.raises(RenderError):
        encode_image(path)
    with pytest.raises(RenderError):
        render.jpeg_bytes(path, 10, 80)
