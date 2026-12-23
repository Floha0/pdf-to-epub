"""Localhost-only HTTP server for the web front end."""

from __future__ import annotations

import argparse
import hmac
import json
import os
import re
import secrets
import sys
import traceback
import urllib.parse
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .. import secrets as app_secrets
from ..config import BOOKS_DIR
from .jobs import Busy, JobManager, ValidationError

_MAX_JSON = 1024 * 1024
_MAX_UPLOAD = 2 * 1024 * 1024 * 1024
_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
    "img-src 'self' data:; form-action 'none'; base-uri 'none'; frame-ancestors 'none'"
)
_SOCKET_TIMEOUT = 60
_SECRET = re.compile(r"[A-Za-z0-9_-]{43}")
_NO_ACCESS_PAGE = """<!doctype html>
<html lang="tr">
<head><meta charset="utf-8"><title>pdf2epub</title></head>
<body>
<p>Bu sayfayı terminalde yazan bağlantıyla açın.</p>
<p lang="en">Open this page with the link printed in the terminal.</p>
</body>
</html>
"""


class _HttpError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def _default_static_dir() -> Path:
    return Path(__file__).parent / "static"


def _write_private(path: Path, text: str) -> None:
    """Replace the file with one that only its owner can read, from the start."""
    path.unlink(missing_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)


def access_secret(folder: Path) -> str:
    """The secret a browser needs; kept in `folder`, so it survives restarts."""
    path = folder / "access-key"
    try:
        secret = path.read_text(encoding="utf-8", errors="replace").strip()
    except FileNotFoundError:
        secret = ""
    if _SECRET.fullmatch(secret):
        if path.stat().st_mode & 0o077:
            path.chmod(0o600)
        return secret
    secret = secrets.token_urlsafe(32)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    _write_private(path, secret)
    return secret


def _matches(supplied: str, expected: str) -> bool:
    return hmac.compare_digest(supplied.encode("utf-8", "replace"), expected.encode("utf-8"))


def make_server(manager: JobManager, port: int, static_dir: Path, access: str | None = None) -> ThreadingHTTPServer:
    token = uuid.uuid4().hex
    access = access or access_secret(manager.web_root)

    class Handler(BaseHTTPRequestHandler):
        server_version = "pdf2epub-web"
        timeout = _SOCKET_TIMEOUT  # for each read, so a slow upload goes on

        def log_message(self, format: str, *args: object) -> None:
            pass

        def send_error(self, code, message=None, explain=None):  # noqa: ANN001 - stdlib signature
            text = message or "İstek işlenemedi."
            try:
                self._send_json(int(code), {"error": str(text)})
            except Exception:
                pass

        @property
        def manager(self) -> JobManager:
            return self.server.manager  # type: ignore[attr-defined]

        @property
        def token(self) -> str:
            return self.server.token  # type: ignore[attr-defined]

        @property
        def static_dir(self) -> Path:
            return self.server.static_dir  # type: ignore[attr-defined]

        @property
        def port(self) -> int:
            return int(self.server.server_address[1])

        def _allowed_hosts(self) -> tuple[str, str]:
            return (f"127.0.0.1:{self.port}", f"localhost:{self.port}")

        def _check_host(self) -> bool:
            host = self.headers.get("Host")
            if host not in self._allowed_hosts():
                self.close_connection = True
                self._send_json(403, {"error": "Geçersiz Host başlığı."})
                return False
            return True

        def _check_post(self) -> bool:
            if not self._check_host():
                return False
            if not _matches(self.headers.get("X-Token") or "", self.token):
                self.close_connection = True
                self._send_json(403, {"error": "Sunucu yeniden başlatılmış; sayfayı yenileyin (F5)."})
                return False
            origin = self.headers.get("Origin")
            if origin is not None:
                allowed = {f"http://{host}" for host in self._allowed_hosts()}
                if origin not in allowed:
                    self.close_connection = True
                    self._send_json(403, {"error": "Geçersiz Origin başlığı."})
                    return False
            return True

        @property
        def cookie_name(self) -> str:
            return f"pdf2epub-{self.port}"

        def _check_site(self, top_level: bool = False) -> bool:
            """Other sites may only lead the browser to the page itself."""
            if self.headers.get("Sec-Fetch-Site") != "cross-site":
                return True
            if top_level and self.headers.get("Sec-Fetch-Dest") in (None, "document"):
                return True
            self.close_connection = True
            self._send_json(403, {"error": "Başka bir siteden gelen istek kabul edilmez."})
            return False

        def _has_cookie(self) -> bool:
            for header in self.headers.get_all("Cookie", []):
                for part in header.split(";"):
                    name, _, value = part.partition("=")
                    if name.strip() == self.cookie_name and _matches(value.strip(), self.server.access):  # type: ignore[attr-defined]
                        return True
            return False

        def _deny(self, page: bool = False) -> None:
            self.close_connection = True
            if page:
                self._send(403, _NO_ACCESS_PAGE.encode("utf-8"), "text/html; charset=utf-8")
            else:
                self._error(403, "Bu tarayıcının erişim izni yok; sayfayı terminalde yazan bağlantıyla açın.")

        def _sign_in(self, key: str) -> None:
            if not _matches(key, self.server.access):  # type: ignore[attr-defined]
                self._deny(page=True)
                return
            cookie = f"{self.cookie_name}={self.server.access}; Path=/; HttpOnly; SameSite=Lax; Max-Age=31536000"  # type: ignore[attr-defined]
            self._send(303, b"", "text/plain; charset=utf-8", {"Location": "/", "Set-Cookie": cookie})

        def _headers(self, status: int, content_type: str, length: int, extra: dict | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Content-Security-Policy", _CSP)
            if self.close_connection:
                self.send_header("Connection", "close")
            if extra:
                for key, value in extra.items():
                    self.send_header(key, value)
            self.end_headers()

        def _send(self, status: int, body: bytes, content_type: str, extra: dict | None = None) -> None:
            self._headers(status, content_type, len(body), extra)
            if body:
                self.wfile.write(body)

        def _send_json(self, status: int, data: object) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self._send(status, body, "application/json; charset=utf-8")

        def _error(self, status: int, message: str) -> None:
            self._send_json(status, {"error": message})

        def _read_json(self) -> dict:
            raw_length = self.headers.get("Content-Length")
            if raw_length is None:
                raise _HttpError(400, "İstek gövdesi gerekli.")
            try:
                length = int(raw_length)
            except ValueError:
                raise _HttpError(400, "İstek gövdesi boyutu geçersiz.") from None
            if length < 0:
                raise _HttpError(400, "İstek gövdesi boyutu geçersiz.")
            if length > _MAX_JSON:
                self.close_connection = True
                raise _HttpError(413, "İstek gövdesi çok büyük.")
            raw = self.rfile.read(length) if length else b""
            if len(raw) != length:
                raise _HttpError(400, "İstek gövdesi eksik.")
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                raise _HttpError(400, "İstek gövdesi geçerli JSON değil.") from None
            try:
                data = json.loads(text) if text.strip() else {}
            except ValueError:
                raise _HttpError(400, "İstek gövdesi geçerli JSON değil.") from None
            if not isinstance(data, dict):
                raise _HttpError(400, "İstek gövdesi bir JSON nesnesi olmalı.")
            return data

        def _query(self, parsed) -> dict[str, str]:  # noqa: ANN001
            values = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
            return {key: vals[0] for key, vals in values.items() if vals}

        def _query_int(self, query: dict[str, str], name: str, label: str) -> int:
            raw = query.get(name)
            if raw is None:
                raise _HttpError(400, f"{label} gerekli.")
            try:
                return int(raw)
            except ValueError:
                raise _HttpError(400, f"{label} geçersiz.") from None


        def do_GET(self) -> None:
            if not self._check_host():
                return
            try:
                parsed = urllib.parse.urlsplit(self.path)
                path = parsed.path
                query = self._query(parsed)
                if not self._check_site(top_level=path == "/"):
                    return
                if path == "/" and "key" in query:
                    self._sign_in(query["key"])
                    return
                if not self._has_cookie():
                    self._deny(page=path == "/")
                    return
                if path == "/":
                    self._static_file("index.html", replace_token=True)
                elif path == "/static/style.css":
                    self._static_file("style.css", "text/css; charset=utf-8")
                elif path in ("/static/app.js", "/static/i18n.js", "/static/server-en.js"):
                    self._static_file(path.rsplit("/", 1)[1], "text/javascript; charset=utf-8")
                elif path == "/api/state":
                    self._send_json(200, self.manager.state())
                elif path == "/api/job":
                    self._send_json(200, self.manager.get_job(query.get("id")))
                elif path == "/api/download":
                    self._download(query.get("id"))
                elif path == "/api/report":
                    self._report(query.get("id"), query.get("kind", ""))
                elif path == "/api/crop":
                    data = self.manager.crop(query.get("id"), self._query_int(query, "n", "Bulgu numarası"))
                    self._send(200, data, "image/jpeg")
                elif path == "/api/replace-crop":
                    page = self._query_int(query, "page", "Sayfa numarası")
                    self._send(200, self.manager.replace_crop(query.get("id"), page, query.get("find")), "image/jpeg")
                elif path == "/api/page":
                    image_path = self.manager.page_image(
                        query.get("id"), self._query_int(query, "page", "Sayfa numarası")
                    )
                    self._send(200, image_path.read_bytes(), "image/jpeg")
                elif path == "/api/review-prompt":
                    self._send_json(200, {"prompt": self.manager.review_prompt()})
                elif path == "/api/replacements":
                    self._send_json(200, self.manager.replacements(query.get("id")))
                else:
                    self._error(404, "Sayfa bulunamadı.")
            except _HttpError as exc:
                self._error(exc.status, exc.message)
            except KeyError:
                self._error(404, "Kitap bulunamadı.")
            except FileNotFoundError as exc:
                self._error(404, str(exc) or "Dosya bulunamadı.")
            except ValidationError as exc:
                self._error(400, str(exc))
            except ValueError as exc:
                self._error(400, str(exc))
            except Busy as exc:
                self._error(409, str(exc))
            except TimeoutError:
                raise  # the base class closes the connection quietly
            except Exception as exc:  # noqa: BLE001
                traceback.print_exc()
                self._error(500, f"Beklenmeyen hata: {type(exc).__name__}")

        def do_POST(self) -> None:
            if not self._check_post() or not self._check_site():
                return
            if not self._has_cookie():
                self._deny()
                return
            try:
                parsed = urllib.parse.urlsplit(self.path)
                path = parsed.path
                query = self._query(parsed)
                if path == "/api/upload":
                    self._upload(query.get("name", ""))
                    return
                body = self._read_json()
                if path == "/api/key":
                    try:
                        self.manager.store_key(body.get("key"))
                    except ValidationError:
                        raise
                    except RuntimeError as exc:
                        raise _HttpError(500, str(exc)) from None
                    self._send_json(200, {"key_saved": True})
                elif path == "/api/key-delete":
                    try:
                        self.manager.delete_key()
                    except RuntimeError as exc:
                        raise _HttpError(500, str(exc)) from None
                    self._send_json(200, {"key_saved": False})
                elif path == "/api/estimate":
                    result = self.manager.estimate(body.get("id"), body.get("mode"), body.get("lang"), body.get("pages"))
                    self._send_json(200, result)
                elif path == "/api/start":
                    result = self.manager.start_extract(
                        body.get("id"),
                        mode_value=body.get("mode"),
                        lang_value=body.get("lang"),
                        title_value=body.get("title"),
                        author_value=body.get("author"),
                        epub_name_value=body.get("epub_name"),
                        pages_value=body.get("pages"),
                        max_cost_value=body.get("max_cost"),
                    )
                    self._send_json(200, result)
                elif path == "/api/cancel":
                    self._send_json(200, self.manager.cancel(body.get("id")))
                elif path == "/api/review-estimate":
                    self._send_json(200, self.manager.review_estimate(body.get("id"), body.get("sample")))
                elif path == "/api/review":
                    result = self.manager.start_review(
                        body.get("id"),
                        sample_value=body.get("sample"),
                        max_cost_value=body.get("max_cost"),
                        confirm_upload_value=body.get("confirm_upload"),
                    )
                    self._send_json(200, result)
                elif path == "/api/decide":
                    self._send_json(
                        200,
                        self.manager.decide(
                            body.get("id"),
                            body.get("n"),
                            body.get("decision"),
                            body.get("replacement"),
                        ),
                    )
                elif path == "/api/rebuild":
                    self._send_json(200, self.manager.rebuild(body.get("id")))
                elif path == "/api/replace-preview":
                    self._send_json(200, self.manager.replace_preview(body.get("id"), body.get("find")))
                elif path == "/api/replace":
                    self._send_json(200, self.manager.replace(body.get("id"), body.get("items")))
                elif path == "/api/replace-undo":
                    self._send_json(200, self.manager.replace_undo(body.get("id"), body.get("items")))
                else:
                    self._error(404, "Sayfa bulunamadı.")
            except _HttpError as exc:
                self._error(exc.status, exc.message)
            except ValidationError as exc:
                self._error(400, str(exc))
            except ValueError as exc:
                self._error(400, str(exc))
            except Busy as exc:
                self._error(409, str(exc))
            except KeyError:
                self._error(404, "Kitap bulunamadı.")
            except FileNotFoundError as exc:
                self._error(404, str(exc) or "Dosya bulunamadı.")
            except RuntimeError as exc:
                self._error(500, str(exc) or "Beklenmeyen hata.")
            except TimeoutError:
                raise
            except Exception as exc:  # noqa: BLE001
                traceback.print_exc()
                self._error(500, f"Beklenmeyen hata: {type(exc).__name__}")

        def _static_file(self, filename: str, content_type: str = "text/html; charset=utf-8", replace_token: bool = False) -> None:
            path = self.static_dir / filename
            if not path.is_file():
                self._error(404, "Sayfa bulunamadı.")
                return
            if replace_token:
                body = path.read_text(encoding="utf-8").replace("{{TOKEN}}", self.token).encode("utf-8")
                self._send(200, body, content_type)
            else:
                self._send(200, path.read_bytes(), content_type)

        def _download(self, job_id: str | None) -> None:
            path = self.manager.download_path(job_id)
            job = self.manager.get_job(job_id)
            filename = f"{job.get('epub_name') or path.stem}.epub"
            encoded = urllib.parse.quote(filename, safe="")
            fallback = "".join(c if 32 <= ord(c) < 127 and c not in '"\\' else "_" for c in filename)
            disposition = f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{encoded}"
            size = path.stat().st_size
            self._headers(200, "application/epub+zip", size, {"Content-Disposition": disposition})
            with path.open("rb") as f:
                while chunk := f.read(1024 * 1024):
                    self.wfile.write(chunk)

        def _report(self, job_id: str | None, kind: str) -> None:
            path = self.manager.report_path(job_id, kind)
            self._send(200, path.read_bytes(), "text/plain; charset=utf-8")

        def _upload(self, name: str) -> None:
            if not name:
                self.close_connection = True
                self._error(400, "Dosya adı gerekli.")
                return
            raw_length = self.headers.get("Content-Length")
            if raw_length is None:
                self.close_connection = True
                self._error(400, "İçerik uzunluğu gerekli.")
                return
            try:
                length = int(raw_length)
            except ValueError:
                self.close_connection = True
                self._error(400, "İçerik uzunluğu geçersiz.")
                return
            if length < 0:
                self.close_connection = True
                self._error(400, "İçerik uzunluğu geçersiz.")
                return
            if length > _MAX_UPLOAD:
                self.close_connection = True
                self._error(413, "PDF çok büyük (en fazla 2 GB).")
                return
            try:
                job_id, tmp_path, final_path = self.manager.prepare_upload(name)
            except ValidationError as exc:
                self.close_connection = True
                self._error(400, str(exc))
                return
            try:
                remaining = length
                with tmp_path.open("wb") as out:
                    while remaining:
                        chunk = self.rfile.read(min(1024 * 1024, remaining))
                        if not chunk:
                            raise ValidationError("Yükleme eksik kaldı.")
                        out.write(chunk)
                        remaining -= len(chunk)
            except ValidationError as exc:
                self.manager.discard_upload(job_id)
                self._error(400, str(exc))
                return
            except OSError:  # a sender that stopped sending, a full disk
                self.manager.discard_upload(job_id)
                raise
            try:
                result = self.manager.finish_upload(job_id, tmp_path, final_path)
            except ValidationError as exc:
                self._error(400, str(exc))
                return
            except Exception as exc:  # noqa: BLE001
                self.manager.discard_upload(job_id)
                traceback.print_exc()
                self._error(500, f"Beklenmeyen hata: {type(exc).__name__}")
                return
            self._send_json(200, result)

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True  # type: ignore[attr-defined]
    server.manager = manager  # type: ignore[attr-defined]
    server.static_dir = Path(static_dir)  # type: ignore[attr-defined]
    server.token = token  # type: ignore[attr-defined]
    server.access = access  # type: ignore[attr-defined]
    return server


def _open_browser(folder: Path, url: str) -> None:
    """Through a private file: other users can read the arguments of the browser."""
    path = folder / "open.html"
    page = (
        f'<!doctype html>\n<meta charset="utf-8">\n<meta http-equiv="refresh" content="0; url={url}">\n'
        f'<a href="{url}">pdf2epub</a>\n'
    )
    try:
        _write_private(path, page)
    except OSError:
        return  # the link is printed
    webbrowser.open(path.resolve().as_uri())


def main(argv: list[str] | None = None) -> int:
    try:
        app_secrets.take_env_key()
    except app_secrets.MissingKey as exc:
        print(f"Durdu: {exc}", file=sys.stderr)
        return 1
    parser = argparse.ArgumentParser(prog="pdf2epub-web", description="pdf2epub web arayüzü (yalnız bu bilgisayarda).")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--work-dir", type=Path, default=Path("work"))
    parser.add_argument("--books-dir", type=Path, default=BOOKS_DIR, help="içinde pdf/ ve epub/ olan klasör")
    args = parser.parse_args(argv)
    manager = JobManager(args.work_dir, books_root=args.books_dir)
    server = make_server(manager, args.port, _default_static_dir())
    actual_port = int(server.server_address[1])
    url = f"http://127.0.0.1:{actual_port}/?key={server.access}"  # type: ignore[attr-defined]
    print(f"pdf2epub-web çalışıyor: {url}")
    if not args.no_browser:
        _open_browser(manager.web_root, url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
