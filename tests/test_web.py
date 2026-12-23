import hashlib
import http.client
import io
import json
import socket
import threading
import time
import urllib.parse
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from pdf2epub import corrections as corrections_module
from pdf2epub import secrets as app_secrets
from pdf2epub.config import Config, Prices
from pdf2epub.models import Block, PageText, Usage
from pdf2epub.pipeline import PageResult, book_dir
from pdf2epub.ember import EmberError, EmberFatal
from pdf2epub.glm import GlmError
from pdf2epub.pipeline import BudgetExceeded, NothingRead
from pdf2epub.render import RenderError
from pdf2epub.review import answer_path, finished_pages, mark_weak
from pdf2epub.secrets import MissingKey
from pdf2epub.web import jobs as jobs_module
from pdf2epub.web import server as server_module
from pdf2epub.web.estimate import estimate
from pdf2epub.web.jobs import JobManager, defaults_for, detect_language, user_message
from pdf2epub.web.server import make_server

PDF = b"%PDF-1.4 fake pdf content"
SECRET_VALUE = "gizli-anahtar-123"


class FakeLedger:
    def __init__(self, usage=None):
        self.run = usage or Usage(100, 20, 5)


def quick_book(pdf, out, config, title, author="", *, work_root=None, pages=None, max_cost=None, glm=None, ember=None, speller=None, progress=None, started=None):
    if started:
        started(FakeLedger())
    wanted = pages or [1]
    for done, page in enumerate(wanted, 1):
        if progress:
            progress(done, len(wanted), SimpleNamespace(page=page))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(b"fake epub bytes")
    report = out.with_suffix(".md")
    report.write_text("# Rapor\n", encoding="utf-8")
    usage = Usage(1000, 200, 10)
    return SimpleNamespace(
        epub=out,
        report=report,
        pages=len(wanted),
        rechecked=0,
        words_checked=3,
        doubtful=[wanted[0]] if wanted else [],
        usage=usage,
        cost=Prices().cost(usage),
    )


def blocking_book(release, entered):
    def run(pdf, out, config, title, author="", *, work_root=None, pages=None, max_cost=None, glm=None, ember=None, speller=None, progress=None, started=None):
        if started:
            started(FakeLedger())
        wanted = pages or [1]
        if progress:
            progress(1, len(wanted), SimpleNamespace(page=wanted[0]))
        entered.set()
        assert release.wait(10)
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"fake epub bytes")
        report = out.with_suffix(".md")
        report.write_text("# Rapor\n", encoding="utf-8")
        usage = Usage(10, 2, 0)
        return SimpleNamespace(epub=out, report=report, pages=len(wanted), rechecked=0, words_checked=0, doubtful=[], usage=usage, cost=Prices().cost(usage))

    return run


def cancelling_book(entered):
    def run(pdf, out, config, title, author="", *, work_root=None, pages=None, max_cost=None, glm=None, ember=None, speller=None, progress=None, started=None):
        if started:
            started(FakeLedger())
        while True:
            if progress:
                progress(1, 2, SimpleNamespace(page=1))
            entered.set()
            time.sleep(0.01)

    return run


def switchable_book(state, entered=None, release=None):
    def run(pdf, out, config, title, author="", *, work_root=None, pages=None, max_cost=None, glm=None, ember=None, speller=None, progress=None, started=None):
        if state.get("mode") == "fail":
            raise RuntimeError("boom")
        if state.get("mode") == "block":
            if started:
                started(FakeLedger())
            wanted = pages or [1]
            if progress:
                progress(1, len(wanted), SimpleNamespace(page=wanted[0]))
            if entered:
                entered.set()
            assert release.wait(10)
            out = Path(out)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(b"fake epub bytes")
            report = out.with_suffix(".md")
            report.write_text("# Rapor\n", encoding="utf-8")
            usage = Usage(10, 2, 0)
            return SimpleNamespace(epub=out, report=report, pages=len(wanted), rechecked=0, words_checked=0, doubtful=[], usage=usage, cost=Prices().cost(usage))
        if state.get("mode") == "cancel":
            if started:
                started(FakeLedger())
            while True:
                if progress:
                    progress(1, 2, SimpleNamespace(page=1))
                if entered:
                    entered.set()
                time.sleep(0.01)
        return quick_book(pdf, out, config, title, author, work_root=work_root, pages=pages, max_cost=max_cost, glm=glm, ember=ember, speller=speller, progress=progress, started=started)

    return run


def quick_review(pdf, config, ember, speller, *, work_root=None, pages, sample=0, max_cost=None, progress=None, started=None):
    if started:
        started(FakeLedger(Usage(500, 100, 0)))
    if progress:
        progress(1, 1, SimpleNamespace(page=1))
    report = Path(work_root) / "review-report.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("# Denetim\n", encoding="utf-8")
    usage = Usage(6500, 2000, 100)
    return SimpleNamespace(
        report=report,
        checked=1,
        clean=0,
        failed=[1],
        findings=[SimpleNamespace(page=1, wrong="yanlis", printed="doğru", kind="word")],
        page_rate=0.0,
        word_rate=0.5,
        usage=usage,
        cost=Prices().cost(usage),
    )


class Env:
    def __init__(self, manager, server, port, work, static_dir):
        self.manager = manager
        self.server = server
        self.port = port
        self.token = server.token
        self.access = server.access
        self.work = work
        self.static_dir = static_dir


@pytest.fixture
def make_env(tmp_path, monkeypatch):
    monkeypatch.delenv(app_secrets.ENV_VAR, raising=False)
    created = []

    def _make(book_runner=None, review_runner=None, **manager_kwargs):
        index = len(created)
        work = tmp_path / f"work-{index}"
        static_dir = tmp_path / f"static-{index}"
        static_dir.mkdir(parents=True)
        (static_dir / "index.html").write_text(
            '<html><head><meta name="token" content="{{TOKEN}}"></head><body>hi</body></html>',
            encoding="utf-8",
        )
        (static_dir / "style.css").write_text("body{}", encoding="utf-8")
        (static_dir / "app.js").write_text("console.log(1)", encoding="utf-8")
        defaults = {
            "ember_factory": lambda config, key: SimpleNamespace(stop=threading.Event()),
            "glm_factory": lambda config: object(),
            "speller_factory": lambda language: SimpleNamespace(available=False),
            "key_loader": lambda: object(),
            "page_count_func": lambda path: 3,
            "ollama_ready_func": lambda: False,
            "key_saved_func": lambda: True,
        }
        defaults.update(manager_kwargs)
        manager = JobManager(
            work,
            book_runner=book_runner or quick_book,
            review_runner=review_runner or quick_review,
            **defaults,
        )
        server = make_server(manager, 0, static_dir)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        env = Env(manager, server, server.server_address[1], work, static_dir)
        created.append((server, thread))
        return env

    yield _make
    for server, thread in created:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.fixture
def env(make_env):
    return make_env()


def cookie_of(env, value=None):
    return f"pdf2epub-{env.port}={value or env.access}"


def call(env, method, path, body=None, headers=None, token=True, raw=None, cookie=True):
    conn = http.client.HTTPConnection("127.0.0.1", env.port, timeout=10)
    hdrs = dict(headers or {})
    data = raw
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    if token is True:
        hdrs.setdefault("X-Token", env.token)
    if cookie:
        hdrs.setdefault("Cookie", cookie_of(env))
    conn.request(method, path, body=data, headers=hdrs)
    response = conn.getresponse()
    payload = response.read()
    result_headers = {k.lower(): v for k, v in response.getheaders()}
    conn.close()
    return response.status, result_headers, payload


def call_json(env, method, path, body=None, **kwargs):
    status, headers, payload = call(env, method, path, body=body, **kwargs)
    return status, headers, json.loads(payload.decode("utf-8"))


def upload(env, name="Yazar - Kitap.pdf", data=PDF):
    path = "/api/upload?" + urllib.parse.urlencode({"name": name})
    return call_json(env, "POST", path, raw=data)


def wait_for(env, job_id, predicate, timeout=5):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        status, _, job = call_json(env, "GET", f"/api/job?{urllib.parse.urlencode({'id': job_id})}", token=False)
        assert status == 200, job
        last = job
        if predicate(job):
            return job
        time.sleep(0.02)
    raise AssertionError(f"job did not reach expected state: {last}")


def start_body(job_id, **overrides):
    body = {
        "id": job_id,
        "mode": "local",
        "lang": "tr",
        "title": "Kitap",
        "author": "Yazar",
        "epub_name": "Kitap",
        "pages": "",
        "max_cost": None,
    }
    body.update(overrides)
    return body


def test_state_index_token_and_headers(make_env):
    env = make_env(key_saved_func=lambda: False)
    status, headers, payload = call(env, "GET", "/", token=False)
    assert status == 200
    assert env.token.encode() in payload
    assert b"{{TOKEN}}" not in payload
    assert headers["cache-control"] == "no-store"
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "no-referrer"
    assert headers["content-security-policy"].startswith("default-src 'none'")

    status, _, state = call_json(env, "GET", "/api/state", token=False)
    assert status == 200
    assert state == {"key_saved": False, "ollama_ready": False, "jobs": []}


def test_upload_defaults_and_bad_upload(env):
    status, _, result = upload(env, "Çınar - Uzun_Kitap.pdf")
    assert status == 200
    assert result["pages"] == 3
    assert result["defaults"] == {
        "title": "Uzun Kitap",
        "author": "Çınar",
        "epub_name": "Çınar - Uzun Kitap",
        "lang": "tr",
    }
    assert (env.work / "web" / result["id"]).is_dir()

    status, _, error = upload(env, "bozuk.pdf", data=b"not a pdf enough")
    assert status == 400
    assert error["error"]
    _, _, state = call_json(env, "GET", "/api/state", token=False)
    assert state["jobs"] == []  # listed once it was converted


def test_estimate_numbers_direct_and_cached(env):
    direct = estimate("ember", [1, 2, 3], 1).to_dict()
    assert (direct["input"], direct["output"], direct["cache_read"]) == (15200, 4000, 400)
    assert direct["cost"] == pytest.approx(Prices().cost(Usage(15200, 4000, 400)))
    assert direct["cost_low"] == pytest.approx(direct["cost"] * 0.65)
    assert direct["cost_high"] == pytest.approx(direct["cost"] * 1.4)
    assert direct["seconds"] == pytest.approx(2 * 2.0)

    _, _, uploaded = upload(env)
    job_id = uploaded["id"]
    pdf = next((env.work / "web" / job_id).glob("*.pdf"))
    folder = book_dir(env.work, pdf, Config("tr", "both"))
    final = folder / "final-both"
    final.mkdir(parents=True)
    (final / "0001.json").write_text("{}", encoding="utf-8")
    status, _, result = call_json(
        env,
        "POST",
        "/api/estimate",
        body={"id": job_id, "mode": "both", "lang": "tr", "pages": "1-3"},
    )
    assert status == 200
    assert result["pages"] == 3 and result["cached_pages"] == 1
    assert (result["input"], result["output"], result["cache_read"]) == (14000, 5200, 600)
    assert result["seconds"] == pytest.approx(2 * 5.3)


def test_start_progress_done_and_local_creates_no_ember(make_env):
    def forbidden_factory(config, key):
        raise AssertionError("local mode created an Ember client")

    def forbidden_key():
        raise AssertionError("local mode read the key")

    env = make_env(ember_factory=forbidden_factory, key_loader=forbidden_key)
    _, _, uploaded = upload(env)
    status, _, job = call_json(env, "POST", "/api/start", body=start_body(uploaded["id"]))
    assert status == 200
    assert job["extract"]["status"] == "running"
    done = wait_for(env, uploaded["id"], lambda j: j["extract"] and j["extract"]["status"] == "done")
    run = done["extract"]
    assert run["done"] == run["total"] == 3
    assert run["result"]["pages"] == 3
    assert run["result"]["epub_path"].endswith("Kitap.epub")
    assert run["usage"] == {"input": 1000, "output": 200, "cache_read": 10}
    assert (env.work / "epub" / "Kitap.epub").is_file()


def test_busy_conflict(make_env):
    release = threading.Event()
    entered = threading.Event()
    env = make_env(book_runner=blocking_book(release, entered))
    _, _, uploaded = upload(env)
    status, _, _ = call_json(env, "POST", "/api/start", body=start_body(uploaded["id"]))
    assert status == 200
    assert entered.wait(5)
    status, _, error = call_json(env, "POST", "/api/start", body=start_body(uploaded["id"]))
    assert status == 409
    assert error["error"]
    release.set()
    wait_for(env, uploaded["id"], lambda j: j["extract"]["status"] == "done")


def test_cancel(make_env):
    entered = threading.Event()
    env = make_env(book_runner=cancelling_book(entered))
    _, _, uploaded = upload(env)
    call_json(env, "POST", "/api/start", body=start_body(uploaded["id"]))
    assert entered.wait(5)
    status, _, job = call_json(env, "POST", "/api/cancel", body={"id": uploaded["id"]})
    assert status == 200
    assert job["extract"]["status"] in ("cancelling", "cancelled")
    done = wait_for(env, uploaded["id"], lambda j: j["extract"]["status"] == "cancelled")
    assert done["extract"]["error"] is None


def test_wrong_host_missing_token_and_foreign_origin(env):
    status, _, _ = call(env, "GET", "/", headers={"Host": "evil.example:1234"}, token=False)
    assert status == 403

    status, _, _ = call(env, "POST", "/api/key", body={"key": "x"}, token=False)
    assert status == 403

    status, _, _ = call(
        env,
        "POST",
        "/api/key",
        body={"key": "x"},
        headers={"Origin": "http://evil.example"},
    )
    assert status == 403


def test_path_traversal_in_upload_name_and_epub_name(env):
    status, _, result = upload(env, "../gizli-disi.pdf")
    assert status == 200
    assert result["name"] == "gizli-disi.pdf"
    assert not (env.work / "gizli-disi.pdf").exists()
    assert (env.work / "web" / result["id"] / "gizli-disi.pdf").is_file()

    status, _, error = call_json(
        env,
        "POST",
        "/api/start",
        body=start_body(result["id"], epub_name="../kacis"),
    )
    assert status == 400
    assert error["error"]
    assert not (env.work / "kacis.epub").exists()


def test_key_storing_uses_stdin_and_never_leaks(make_env, monkeypatch):
    saved = {"value": False}
    captured = []

    def fake_run(cmd, input=None, **kwargs):
        captured.append((list(cmd), input))
        if cmd[1:2] == ["store"]:
            saved["value"] = True
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        if cmd[1:2] == ["lookup"]:
            return SimpleNamespace(returncode=0 if saved["value"] else 1, stdout="x" if saved["value"] else "", stderr="")
        if cmd[1:2] == ["clear"]:
            saved["value"] = False
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        raise AssertionError(cmd)

    monkeypatch.setattr(app_secrets.subprocess, "run", fake_run)
    env = make_env(key_saved_func=app_secrets.has_ember_key)

    status, _, state = call_json(env, "GET", "/api/state", token=False)
    assert state["key_saved"] is False

    status, _, payload = call(env, "POST", "/api/key", body={"key": f"  {SECRET_VALUE}  "})
    assert status == 200
    assert json.loads(payload) == {"key_saved": True}
    assert SECRET_VALUE.encode() not in payload
    store_calls = [c for c in captured if c[0][1:2] == ["store"]]
    assert store_calls and store_calls[0][1] == SECRET_VALUE
    assert all(SECRET_VALUE not in arg for arg in store_calls[0][0])

    _, _, state = call_json(env, "GET", "/api/state", token=False)
    assert state["key_saved"] is True

    status, _, payload = call(env, "POST", "/api/key", raw=b"{bozuk", headers={"Content-Type": "application/json"})
    assert status == 400
    assert SECRET_VALUE.encode() not in payload

    bad_key = "kötü anahtar"
    status, _, payload = call(env, "POST", "/api/key", body={"key": bad_key})
    assert status == 400
    assert bad_key.encode() not in payload

    status, _, payload = call(env, "POST", "/api/key-delete", body={})
    assert status == 200
    assert json.loads(payload) == {"key_saved": False}
    assert SECRET_VALUE.encode() not in payload


def test_local_review_needs_confirmation(make_env):
    ember_configs = []

    def ember_factory(config, key):
        ember_configs.append(config.mode)
        return SimpleNamespace(stop=threading.Event())

    env = make_env(ember_factory=ember_factory)
    _, _, uploaded = upload(env)
    call_json(env, "POST", "/api/start", body=start_body(uploaded["id"]))
    wait_for(env, uploaded["id"], lambda j: j["extract"]["status"] == "done")
    assert ember_configs == []
    pdf = next((env.work / "web" / uploaded["id"]).glob("*.pdf"))
    config = Config(start_body("")["lang"], start_body("")["mode"])
    final = book_dir(env.work, pdf, config) / f"final-{config.mode}"
    final.mkdir(parents=True)
    reading = PageText(2, "glm", [Block("paragraph", "Bir sayfa.")])
    (final / "0002.json").write_text(json.dumps(PageResult(reading).to_dict()), encoding="utf-8")

    status, _, error = call_json(
        env,
        "POST",
        "/api/review",
        body={"id": uploaded["id"], "sample": 0, "max_cost": None, "confirm_upload": False},
    )
    assert status == 400
    assert "Meta" in error["error"]

    status, _, job = call_json(
        env,
        "POST",
        "/api/review",
        body={"id": uploaded["id"], "sample": 0, "max_cost": None, "confirm_upload": True},
    )
    assert status == 200
    assert job["review"]["status"] == "running" and job["review"]["total"] == 1
    done = wait_for(env, uploaded["id"], lambda j: j["review"] and j["review"]["status"] == "done")
    assert ember_configs == ["both"]
    assert done["review"]["result"]["findings"][0]["printed"] == "doğru"


def test_restart_reloads_running_job_as_failed(env):
    _, _, uploaded = upload(env)
    job_file = env.work / "web" / uploaded["id"] / "job.json"
    data = json.loads(job_file.read_text(encoding="utf-8"))
    data["extract"] = {
        "status": "running",
        "done": 1,
        "total": 3,
        "elapsed": None,
        "started_at": 123.0,
        "usage": {"input": 0, "output": 0, "cache_read": 0},
        "cost": 0.0,
        "error": None,
        "result": None,
    }
    job_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    manager = JobManager(
        env.work,
        page_count_func=lambda p: 3,
        ollama_ready_func=lambda: False,
        key_saved_func=lambda: False,
        speller_factory=lambda lang: SimpleNamespace(available=False),
    )
    job = manager.get_job(uploaded["id"])
    assert job["extract"]["status"] == "failed"
    assert "yarıda kaldı" in job["extract"]["error"]


def test_download_headers(env):
    _, _, uploaded = upload(env)
    call_json(env, "POST", "/api/start", body=start_body(uploaded["id"], epub_name="Çınar Kitabı"))
    wait_for(env, uploaded["id"], lambda j: j["extract"]["status"] == "done")
    status, headers, payload = call(
        env,
        "GET",
        f"/api/download?{urllib.parse.urlencode({'id': uploaded['id']})}",
        token=False,
    )
    assert status == 200
    assert headers["content-type"] == "application/epub+zip"
    assert "filename*=UTF-8''" in headers["content-disposition"]
    assert urllib.parse.quote("Çınar Kitabı.epub", safe="") in headers["content-disposition"]
    assert payload == b"fake epub bytes"
    assert headers["cache-control"] == "no-store"


def _write_web_finals(env, job_id, texts):
    pdf = next((env.work / "web" / job_id).glob("*.pdf"))
    config = Config("tr", "local")
    folder = book_dir(env.work, pdf, config)
    final = folder / "final-local"
    final.mkdir(parents=True, exist_ok=True)
    for page_number, text in texts.items():
        reading = PageText(page_number, "glm", [Block("paragraph", text)])
        (final / f"{page_number:04d}.json").write_text(
            json.dumps(PageResult(reading).to_dict(), ensure_ascii=False), encoding="utf-8"
        )
    return folder


def _reviewed_job(env, texts=None, findings=None):
    _, _, uploaded = upload(env)
    job_id = uploaded["id"]
    texts = texts or {
        1: "yanlis bir cümle ve yanlis ikinci kez burada.",
        2: "İkinci sayfanın sıradan metni burada duruyor.",
        3: "Üçüncü sayfanın da sıradan bir metni var burada.",
    }
    folder = _write_web_finals(env, job_id, texts)
    call_json(env, "POST", "/api/start", body=start_body(job_id))
    wait_for(env, job_id, lambda j: j["extract"] and j["extract"]["status"] == "done")
    status, _, job = call_json(
        env,
        "POST",
        "/api/review",
        body={"id": job_id, "sample": 0, "max_cost": None, "confirm_upload": True},
    )
    assert status == 200, job
    done = wait_for(env, job_id, lambda j: j["review"] and j["review"]["status"] == "done")
    return job_id, folder, done


def _corrections_file(folder):
    path = folder / "corrections-local.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"items": []}


def test_review_findings_get_decision_fields(env):
    _, _, done = _reviewed_job(env)
    finding = done["review"]["result"]["findings"][0]
    assert finding["decision"] is None
    assert finding["replacement"] is None
    assert finding["places"] == 2
    assert done["epub_outdated"] is False


def test_decide_fixed_skipped_and_undo(env):
    job_id, folder, _ = _reviewed_job(env)

    status, _, error = call_json(
        env, "POST", "/api/decide",
        body={"id": job_id, "n": 0, "decision": "fixed", "replacement": "   "},
    )
    assert status == 400
    status, _, error = call_json(
        env, "POST", "/api/decide",
        body={"id": job_id, "n": 0, "decision": "fixed", "replacement": "doğru\nsatır"},
    )
    assert status == 400
    status, _, error = call_json(
        env, "POST", "/api/decide",
        body={"id": job_id, "n": 0, "decision": "fixed", "replacement": "x" * 501},
    )
    assert status == 400
    status, _, error = call_json(
        env, "POST", "/api/decide",
        body={"id": job_id, "n": "sıfır", "decision": "fixed", "replacement": "doğru"},
    )
    assert status == 400

    status, _, job = call_json(
        env, "POST", "/api/decide",
        body={"id": job_id, "n": 0, "decision": "fixed", "replacement": "  doğru  "},
    )
    assert status == 200, job
    finding = job["review"]["result"]["findings"][0]
    assert finding == {**finding, "decision": "fixed", "replacement": "doğru", "places": 2}
    assert job["epub_outdated"] is True
    assert _corrections_file(folder) == {
        "items": [{"page": 1, "wrong": "yanlis", "replacement": "doğru"}]
    }

    status, _, job = call_json(
        env, "POST", "/api/decide",
        body={"id": job_id, "n": 0, "decision": "skipped", "replacement": None},
    )
    assert status == 200
    finding = job["review"]["result"]["findings"][0]
    assert finding["decision"] == "skipped" and finding["replacement"] is None
    assert finding["places"] == 2
    assert _corrections_file(folder) == {"items": []}
    assert job["epub_outdated"] is True

    status, _, job = call_json(
        env, "POST", "/api/decide",
        body={"id": job_id, "n": 0, "decision": None, "replacement": None},
    )
    assert status == 200
    finding = job["review"]["result"]["findings"][0]
    assert finding["decision"] is None and finding["replacement"] is None and finding["places"] == 2


def test_decide_rejects_uncountable_finding(make_env):
    def review_two(pdf, config, ember, speller, *, work_root=None, pages, sample=0, max_cost=None, progress=None, started=None):
        if started:
            started(FakeLedger())
        usage = Usage(10, 2, 0)
        return SimpleNamespace(
            report=Path(work_root) / "r.md", checked=1, clean=0, failed=[],
            findings=[
                SimpleNamespace(page=1, wrong="yanlis", printed="doğru", kind="word"),
                SimpleNamespace(page=1, wrong="olmayan", printed="yok", kind="word"),
            ],
            page_rate=0.0, word_rate=0.5, usage=usage, cost=Prices().cost(usage),
        )

    env = make_env(review_runner=review_two)
    job_id, _, done = _reviewed_job(env)
    findings = done["review"]["result"]["findings"]
    assert [f["places"] for f in findings] == [2, 0]
    status, _, error = call_json(
        env, "POST", "/api/decide",
        body={"id": job_id, "n": 1, "decision": "fixed", "replacement": "yok"},
    )
    assert status == 400
    status, _, job = call_json(
        env, "POST", "/api/decide",
        body={"id": job_id, "n": 1, "decision": "skipped", "replacement": None},
    )
    assert status == 200
    assert job["review"]["result"]["findings"][1]["decision"] == "skipped"


def test_decide_keeps_foreign_corrections_and_survives_restart(env):
    job_id, folder, _ = _reviewed_job(env)
    (folder / "corrections-local.json").write_text(
        json.dumps(
            {"items": [{"page": 2, "wrong": "eski", "replacement": "yeni"}]},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    status, _, job = call_json(
        env, "POST", "/api/decide",
        body={"id": job_id, "n": 0, "decision": "fixed", "replacement": "doğru"},
    )
    assert status == 200, job
    items = _corrections_file(folder)["items"]
    assert {"page": 2, "wrong": "eski", "replacement": "yeni"} in items
    assert {"page": 1, "wrong": "yanlis", "replacement": "doğru"} in items

    manager = JobManager(
        env.work,
        page_count_func=lambda p: 3,
        ollama_ready_func=lambda: False,
        key_saved_func=lambda: False,
        speller_factory=lambda lang: SimpleNamespace(available=False),
    )
    reloaded = manager.get_job(job_id)
    finding = reloaded["review"]["result"]["findings"][0]
    assert finding["decision"] == "fixed"
    assert finding["replacement"] == "doğru"
    assert finding["places"] == 2  # not recounted after the correction was applied
    assert reloaded["epub_outdated"] is True


def test_old_job_file_without_finding_fields_is_filled(env):
    job_id, _, _ = _reviewed_job(env)
    job_file = env.work / "web" / job_id / "job.json"
    data = json.loads(job_file.read_text(encoding="utf-8"))
    for finding in data["review"]["result"]["findings"]:
        for key in ("decision", "replacement", "places"):
            finding.pop(key, None)
    data["review"]["result"]["findings"].append("bozuk")
    data.pop("epub_outdated", None)
    job_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    manager = JobManager(
        env.work,
        page_count_func=lambda p: 3,
        ollama_ready_func=lambda: False,
        key_saved_func=lambda: False,
        speller_factory=lambda lang: SimpleNamespace(available=False),
    )
    job = manager.get_job(job_id)
    finding = job["review"]["result"]["findings"][0]
    assert finding["decision"] is None
    assert finding["replacement"] is None
    assert finding["places"] == 2
    assert job["epub_outdated"] is False
    stored = json.loads(job_file.read_text(encoding="utf-8"))
    assert stored["review"]["result"]["findings"][0]["places"] == 2


def test_estimate_fresh_fields():
    result = estimate("ember", [1, 2, 3], 1).to_dict()
    fresh_cost = Prices().cost(Usage(22800, 6000, 600))
    assert result["fresh_cost_low"] == pytest.approx(fresh_cost * 0.65)
    assert result["fresh_cost_high"] == pytest.approx(fresh_cost * 1.4)
    assert result["fresh_seconds"] == pytest.approx(3 * 2.0)
    assert estimate("ember", [1, 2, 3], 3).to_dict()["cost"] == 0


def _page_picture(folder, page_number=1):
    pictures = folder / "pages"
    pictures.mkdir(parents=True, exist_ok=True)
    path = pictures / f"page-{page_number:04d}.jpg"
    Image.new("RGB", (600, 800), "white").save(path, format="JPEG")
    return path


def test_crop_and_page_routes(env, monkeypatch):
    job_id, folder, _ = _reviewed_job(env)
    picture = _page_picture(folder)

    def fake_bbox(args, **kwargs):
        output = (
            '<html><body><page width="600" height="800">'
            '<word xMin="100" yMin="300" xMax="160" yMax="330">doğru</word>'
            "</page></body></html>"
        )
        return SimpleNamespace(returncode=0, stdout=output, stderr="")

    monkeypatch.setattr(corrections_module.subprocess, "run", fake_bbox)
    query = urllib.parse.urlencode({"id": job_id, "n": 0})
    status, headers, payload = call(env, "GET", f"/api/crop?{query}", token=False)
    assert status == 200
    assert headers["content-type"] == "image/jpeg"
    with Image.open(io.BytesIO(payload)) as cropped:
        assert cropped.format == "JPEG"
        assert cropped.size[1] <= 160 and cropped.size[0] <= 900

    monkeypatch.setattr(
        corrections_module.subprocess,
        "run",
        lambda *a, **k: SimpleNamespace(returncode=1, stdout="", stderr="yok"),
    )
    status, headers, payload = call(env, "GET", f"/api/crop?{query}", token=False)
    assert status == 200 and headers["content-type"] == "image/jpeg"
    with Image.open(io.BytesIO(payload)) as cropped:
        assert cropped.size[1] <= 160

    for bad in ("abc", "99"):
        status, _, _ = call(
            env, "GET", f"/api/crop?{urllib.parse.urlencode({'id': job_id, 'n': bad})}", token=False
        )
        assert status == 400

    query = urllib.parse.urlencode({"id": job_id, "page": 1})
    status, headers, payload = call(env, "GET", f"/api/page?{query}", token=False)
    assert status == 200
    assert headers["content-type"] == "image/jpeg"
    assert payload == picture.read_bytes()
    for bad in ("abc", "999", "0"):
        status, _, _ = call(
            env, "GET", f"/api/page?{urllib.parse.urlencode({'id': job_id, 'page': bad})}", token=False
        )
        assert status == 400


def test_rebuild_route_writes_corrected_epub(env):
    job_id, folder, _ = _reviewed_job(env)
    status, _, job = call_json(
        env, "POST", "/api/decide",
        body={"id": job_id, "n": 0, "decision": "fixed", "replacement": "doğru"},
    )
    assert status == 200 and job["epub_outdated"] is True
    epub_path = env.work / "epub" / "Kitap.epub"
    assert epub_path.read_bytes() == b"fake epub bytes"

    status, _, job = call_json(env, "POST", "/api/rebuild", body={"id": job_id})
    assert status == 200, job
    assert job["epub_outdated"] is False
    with zipfile.ZipFile(epub_path) as archive:
        text = "\n".join(
            archive.read(name).decode("utf-8")
            for name in archive.namelist()
            if "chap-" in name
        )
    assert "doğru bir cümle ve doğru ikinci kez" in text
    assert "yanlis" not in text


def test_decide_and_rebuild_are_busy_while_extract_runs(make_env):
    release = threading.Event()
    entered = threading.Event()
    env = make_env(book_runner=blocking_book(release, entered))
    release.set()
    job_id, _, _ = _reviewed_job(env)
    release.clear()
    entered.clear()
    status, _, _ = call_json(env, "POST", "/api/start", body=start_body(job_id))
    assert status == 200
    assert entered.wait(5)
    status, _, _ = call_json(
        env, "POST", "/api/decide",
        body={"id": job_id, "n": 0, "decision": "skipped", "replacement": None},
    )
    assert status == 409
    status, _, _ = call_json(env, "POST", "/api/rebuild", body={"id": job_id})
    assert status == 409
    release.set()
    wait_for(env, job_id, lambda j: j["extract"] and j["extract"]["status"] == "done")



def _review_of(*pairs):
    """A reviewer whose n-th run reports the n-th (wrong, printed) list; None fails."""
    runs = list(pairs)

    def run(pdf, config, ember, speller, *, work_root=None, pages, sample=0, max_cost=None, progress=None, started=None):
        found = runs.pop(0)
        if found is None:
            raise EmberFatal("bakiye yok")
        summary = quick_review(pdf, config, ember, speller, work_root=work_root, pages=pages, sample=sample, max_cost=max_cost, progress=progress, started=started)
        summary.findings = [SimpleNamespace(page=1, wrong=w, printed=p, kind="word") for w, p in found]
        return summary

    return run


def _review_again(env, job_id, status="done"):
    code, _, job = call_json(env, "POST", "/api/review", body={"id": job_id, "sample": 0, "max_cost": None, "confirm_upload": True})
    assert code == 200, job
    return wait_for(env, job_id, lambda j: j["review"]["status"] == status)


def _decide(env, job_id, n, decision, replacement=None):
    code, _, job = call_json(env, "POST", "/api/decide", body={"id": job_id, "n": n, "decision": decision, "replacement": replacement})
    assert code == 200, job
    return job


def test_a_later_correction_can_undo_an_earlier_one(make_env):
    env = make_env(review_runner=_review_of([("yanlis", "dogru")], [("dogru", "yanlis")]))
    job_id, folder, _ = _reviewed_job(env)
    _decide(env, job_id, 0, "fixed", "dogru")
    again = _review_again(env, job_id)
    assert again["review"]["result"]["findings"][0]["places"] == 2  # counted in the corrected text
    _decide(env, job_id, 0, "fixed", "yanlis")
    assert [i["wrong"] for i in _corrections_file(folder)["items"]] == ["yanlis", "dogru"]
    pages = finished_pages(folder, "local", "tr", None)
    assert pages[1].text.startswith("yanlis bir cümle ve yanlis")


def test_jobs_of_the_same_pdf_share_corrections(env):
    first, folder, _ = _reviewed_job(env)
    second, same_folder, _ = _reviewed_job(env)
    assert folder == same_folder and first != second
    _decide(env, second, 0, "fixed", "doğru")
    other = call_json(env, "GET", f"/api/job?id={first}")[2]
    assert other["epub_outdated"] is True
    assert other["review"]["result"]["findings"][0]["decision"] == "fixed"
    _decide(env, first, 0, "fixed", "doğru")  # the same again loses nothing
    assert len(_corrections_file(folder)["items"]) == 1


def test_a_failed_second_review_keeps_the_first(make_env):
    env = make_env(review_runner=_review_of([("yanlis", "doğru")], None, [("yanlis", "doğru")]))
    job_id, folder, _ = _reviewed_job(env)
    _decide(env, job_id, 0, "skipped")
    failed = _review_again(env, job_id, "failed")["review"]
    assert failed["result_kept"] is True
    assert "bakiye" in failed["error"]
    assert failed["result"]["findings"][0]["decision"] == "skipped"
    _decide(env, job_id, 0, "fixed", "doğru")  # still usable
    _decide(env, job_id, 0, "skipped")
    done = _review_again(env, job_id)["review"]
    assert done["result_kept"] is False
    assert done["result"]["findings"][0]["decision"] == "skipped"  # carried over


def test_a_failed_second_conversion_keeps_the_book_and_its_pages(make_env):
    state = {}
    env = make_env(book_runner=switchable_book(state))
    job_id, _, _ = _reviewed_job(env)
    state["mode"] = "fail"
    code, _, job = call_json(env, "POST", "/api/start", body=start_body(job_id, pages="1"))
    assert code == 200, job
    failed = wait_for(env, job_id, lambda j: j["extract"]["status"] == "failed")
    assert failed["extract"]["result_kept"] is True
    assert failed["review"]["result"]["findings"]
    assert call(env, "GET", f"/api/download?id={job_id}")[0] == 200
    # The kept EPUB has 3 pages, although the failed run asked for one.
    assert env.manager._review_pages(env.manager._jobs[job_id])[1] == [1, 2, 3]
    state["mode"] = None
    call_json(env, "POST", "/api/start", body=start_body(job_id))
    done = wait_for(env, job_id, lambda j: j["extract"]["status"] == "done")
    assert done["review"]["result"]["findings"]  # the same pages: the review stays


def test_another_language_of_a_finished_book_is_a_new_job(env):
    job_id, _, _ = _reviewed_job(env)
    code, _, job = call_json(env, "POST", "/api/start", body=start_body(job_id, lang="en"))
    assert code == 200, job
    assert job["id"] != job_id and job["lang"] == "en" and job["review"] is None and job["page_count"] == 3
    wait_for(env, job["id"], lambda j: j["extract"]["status"] == "done")
    old = call_json(env, "GET", f"/api/job?id={job_id}")[2]
    assert old["lang"] == "tr" and old["review"]["result"] and old["extract"]["result"]


def test_review_estimate_counts_only_answers_for_the_present_text(env):
    job_id, folder, _ = _reviewed_job(env)
    ask = {"id": job_id, "sample": 0}
    for number, page in finished_pages(folder, "local", "tr", None).items():
        target = answer_path(folder, number, page.text)
        target.parent.mkdir(exist_ok=True)
        target.write_text("[]", encoding="utf-8")
    assert call_json(env, "POST", "/api/review-estimate", body=ask)[2]["cached_pages"] == 3
    _decide(env, job_id, 0, "fixed", "doğru")
    assert call_json(env, "POST", "/api/review-estimate", body=ask)[2]["cached_pages"] == 2


def test_no_key_changes_nothing(make_env):
    saved = [True]
    env = make_env(key_saved_func=lambda: saved[0])
    job_id, _, _ = _reviewed_job(env)
    saved[0] = False
    for path, body in (
        ("/api/review", {"id": job_id, "sample": 0, "max_cost": None, "confirm_upload": True}),
        ("/api/start", start_body(job_id, mode="both")),
    ):
        code, _, error = call_json(env, "POST", path, body=body)
        assert code == 400 and "anahtarı kayıtlı değil" in error["error"]
    job = call_json(env, "GET", f"/api/job?id={job_id}")[2]
    assert job["mode"] == "local" and job["review"]["status"] == "done"


def test_remaining_time_ignores_pages_that_were_ready(env):
    job_id, _, _ = _reviewed_job(env)
    job = env.manager._jobs[job_id]
    run = job["extract"]
    run.update(status="running", total=82, done=42, cached=40, started_at=time.time() - 20)
    assert env.manager._public_run(job, "extract")["remaining"] is None
    run["done"] = 50
    assert env.manager._public_run(job, "extract")["remaining"] == pytest.approx(64, abs=1)


def test_language_is_read_from_the_text_layer():
    def layer(text):
        return lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=text.encode())

    assert detect_language("k.pdf", runner=layer("The boys walked down the long road. " * 40)) == "en"
    assert detect_language("k.pdf", runner=layer("Çocuk yağmurda koşarak eve döndü. " * 40)) == "tr"
    assert detect_language("k.pdf", runner=layer("")) == "tr"


def test_messages_are_turkish():
    assert "Harcama sınırına" in user_message(BudgetExceeded("spending limit"))
    assert "Ollama" in user_message(GlmError("refused"))
    assert "anahtar" in user_message(EmberFatal("401"))
    assert "anahtarı kayıtlı değil" in user_message(MissingKey("no key"))


def test_weak_suggestions():
    class Words:
        available = True

        def unknown(self, words):
            return {w for w in words if w in {"tanmmış", "yatığını", "bışlığını"}}

    findings = [
        {"wrong": "tanımış", "printed": "tanmmış", "kind": "word"},
        {"wrong": "yatığını", "printed": "yattığını", "kind": "word"},
        {"wrong": "söyle", "printed": "şöyle", "kind": "word"},
        {"wrong": "", "printed": "20", "kind": "missing"},
    ]
    mark_weak(findings, Words())
    assert [f["weak"] for f in findings] == [True, False, False, False]
    mark_weak(findings, None)
    assert not any(f["weak"] for f in findings)


def test_books_folder(make_env, tmp_path):
    books = tmp_path / "books"
    env = make_env(books_root=books)
    job_id = upload(env)[2]["id"]
    upload(env)  # the same book again
    upload(env, data=PDF + b"2")  # another book with the same name
    assert sorted(p.name for p in (books / "pdf").iterdir()) == ["Yazar - Kitap (2).pdf", "Yazar - Kitap.pdf"]
    call_json(env, "POST", "/api/start", body=start_body(job_id))
    wait_for(env, job_id, lambda j: j["extract"]["status"] == "done")
    assert (books / "epub" / "Kitap.epub").is_file()
    assert call(env, "GET", f"/api/download?id={job_id}")[0] == 200


def test_command_uses_the_books_folder(tmp_path, monkeypatch):
    from pdf2epub import cli

    (tmp_path / "books/pdf").mkdir(parents=True)
    (tmp_path / "books/pdf/k.pdf").write_bytes(PDF)
    monkeypatch.chdir(tmp_path)
    seen = []

    def stop(pdf, out, *args, **kwargs):
        seen.extend([pdf.as_posix(), out.as_posix()])
        raise ValueError("dur")

    monkeypatch.setattr(cli, "run_book", stop)
    assert cli.main(["k.pdf", "--lang", "tr", "--mode", "local"]) == 1
    assert seen == ["books/pdf/k.pdf", "books/epub/k.epub"]


def test_suggested_spending_limit():
    book = estimate("both", list(range(1, 307)), 0)
    assert 3 * book.cost <= book.suggested_max_cost < 3 * book.cost + 0.05
    assert book.suggested_max_cost > 2 * book.cost_high
    assert estimate("both", [1, 2], 0).suggested_max_cost == 0.10
    assert estimate("both", [1, 2], 2).suggested_max_cost == 0.10
    assert estimate("local", [1, 2], 0).suggested_max_cost is None
    assert estimate("review", list(range(1, 307)), 0).suggested_max_cost > 0.5


def test_a_run_knows_its_estimate_and_limit(env):
    job_id = upload(env)[2]["id"]
    call_json(env, "POST", "/api/start", body=start_body(job_id, mode="both", max_cost=0.35))
    run = wait_for(env, job_id, lambda j: j["extract"]["status"] == "done")["extract"]
    assert run["max_cost"] == 0.35
    assert run["estimated_cost"] == pytest.approx(estimate("both", [1, 2, 3], 0).cost)
    del env.manager._jobs[job_id]["extract"]["estimated_cost"]  # a job of an earlier version
    assert call_json(env, "GET", f"/api/job?id={job_id}")[2]["extract"]["estimated_cost"] is None


def test_projected_total_counts_finished_pages_only(make_env):
    entered, release = threading.Event(), threading.Event()
    price = Prices().cost(Usage(1000, 1000, 0))

    def book(pdf, out, config, title, author="", *, progress, started, pages, **kwargs):
        ledger = FakeLedger()
        ledger.by_page = {n: Usage(1000, 1000, 0) for n in range(11, 18)}  # 11-17 paid, 15-17 still in progress
        started(ledger)
        for done, page in enumerate([*range(1, 11), 11, 12], 1):  # 1-10 were ready
            progress(done, len(pages), SimpleNamespace(reading=SimpleNamespace(page=page)))
        entered.set()
        assert release.wait(10)
        for done, page in enumerate((13, 14), 13):
            progress(done, len(pages), SimpleNamespace(reading=SimpleNamespace(page=page)))
        raise ValueError("dur")

    env = make_env(book_runner=book, page_count_func=lambda path: 40)
    job_id = upload(env)[2]["id"]
    _write_ready(env, job_id, "local", range(1, 11))
    call_json(env, "POST", "/api/start", body=start_body(job_id))
    assert entered.wait(5)
    job = env.manager._jobs[job_id]
    assert job["extract"]["cached"] == 10
    assert env.manager.get_job(job_id)["extract"]["projected_cost"] is None  # 2 pages are too few
    job["extract"]["_paid"] = [3, 3 * price]
    assert env.manager.get_job(job_id)["extract"]["projected_cost"] == pytest.approx(30 * price)
    job["extract"]["_paid"] = [2, 2 * price]
    release.set()
    done = wait_for(env, job_id, lambda j: j["extract"]["status"] == "failed")["extract"]
    assert done["projected_cost"] is None
    assert job["extract"]["_paid"] == [4, pytest.approx(4 * price)]


def _write_ready(env, job_id, mode, pages):
    pdf = next((env.work / "web" / job_id).glob("*.pdf"))
    final = book_dir(env.work, pdf, Config("tr", mode)) / f"final-{mode}"
    final.mkdir(parents=True)
    for page in pages:
        (final / f"{page:04d}.json").write_text("{}", encoding="utf-8")


def _paid_book(limits, script):
    """Each run takes the next (pages finished, usage per page, error) of the script."""

    def book(pdf, out, config, title, author="", *, progress, started, pages, max_cost, **kwargs):
        limits.append(max_cost)
        finished, per_page, error = script.pop(0)
        ledger = FakeLedger(Usage())
        ledger.by_page = {}
        started(ledger)
        for done, page in enumerate(finished, 1):
            ledger.by_page[page] = per_page
            ledger.run = ledger.run + per_page
            progress(done, len(pages), SimpleNamespace(reading=SimpleNamespace(page=page)))
        if error:
            raise error
        summary = quick_book(pdf, out, config, title, author, pages=pages)
        summary.usage, summary.cost = ledger.run, Prices().cost(ledger.run)
        return summary

    return book


def test_a_continued_run_keeps_cost_tokens_limit_and_projection(make_env):
    page = Usage(100_000, 0, 0)  # $0.007
    limits = []
    script = [(range(1, 11), page, BudgetExceeded("limit")), (range(11, 16), page, ValueError("dur")), (range(16, 41), page, None)]
    env = make_env(book_runner=_paid_book(limits, script), page_count_func=lambda path: 40)
    job_id = upload(env)[2]["id"]
    body = start_body(job_id, mode="both", max_cost=0.5)
    call_json(env, "POST", "/api/start", body=body)
    first = wait_for(env, job_id, lambda j: j["extract"]["status"] == "failed")["extract"]
    assert first["cost"] == pytest.approx(0.07) and first["usage"]["input"] == 1_000_000

    ask = {"id": job_id, "mode": "both", "lang": "tr", "pages": ""}
    suggested = call_json(env, "POST", "/api/estimate", body=ask)[2]["suggested_max_cost"]
    assert suggested >= estimate("both", list(range(40)), 0).suggested_max_cost + 0.07 - 1e-9
    code, _, error = call_json(env, "POST", "/api/start", body={**body, "max_cost": 0.1})
    assert code == 400 and "$0.07" in error["error"]
    assert env.manager.get_job(job_id)["extract"]["cost"] == pytest.approx(0.07)  # a refusal changes nothing

    call_json(env, "POST", "/api/start", body=body)
    second = wait_for(env, job_id, lambda j: j["extract"]["error"] == "dur")["extract"]
    assert second["cost"] == pytest.approx(0.105) and second["usage"]["input"] == 1_500_000
    assert second["estimated_cost"] == first["estimated_cost"] and second["max_cost"] == 0.5
    assert jobs_module._projected_cost(env.manager._jobs[job_id]["extract"], 40, 0, 0.105) == pytest.approx(0.28)

    call_json(env, "POST", "/api/start", body=body)
    done = wait_for(env, job_id, lambda j: j["extract"]["status"] == "done")["extract"]
    assert done["cost"] == pytest.approx(0.28)
    assert limits == [0.5, pytest.approx(0.43), pytest.approx(0.395)]

    script.append(([1], page, None))  # a finished book converted again is a new job
    call_json(env, "POST", "/api/start", body=body)
    again = wait_for(env, job_id, lambda j: j["extract"]["status"] == "done" and j["extract"]["cost"] < 0.01)
    assert again["extract"]["cost"] == pytest.approx(0.007)


def test_other_pages_do_not_inherit_the_cost(make_env):
    script = [([1, 2], Usage(100_000, 0, 0), ValueError("dur")), ([1], Usage(), None)]
    env = make_env(book_runner=_paid_book([], script))
    job_id = upload(env)[2]["id"]
    call_json(env, "POST", "/api/start", body=start_body(job_id))
    wait_for(env, job_id, lambda j: j["extract"]["status"] == "failed")
    call_json(env, "POST", "/api/start", body=start_body(job_id, pages="1"))
    assert wait_for(env, job_id, lambda j: j["extract"]["status"] == "done")["extract"]["cost"] == 0


def test_a_killed_server_keeps_the_cost(env):
    job_id = upload(env)[2]["id"]
    manager = env.manager
    job = manager._jobs[job_id]
    job["extract"] = {**jobs_module._new_run(3, "local", "tr"), "_wanted": [1, 2, 3], "started_at": time.time() - 5}
    manager._active, manager._current_ledger = (job_id, "extract"), FakeLedger(Usage(100_000, 0, 0))
    manager._callbacks(job_id, "extract")[0](1, 3)
    after = JobManager(env.work, key_saved_func=lambda: True).get_job(job_id)["extract"]
    manager._active = manager._current_ledger = None
    assert after["status"] == "failed" and after["cost"] == pytest.approx(0.007) and after["elapsed"] >= 5


def test_projection_counts_pages_finished_without_cost(make_env):
    """After an Ember-only run many pages of a both run need no paid request."""
    page = Usage(100_000, 0, 0)  # $0.007
    entered, release = threading.Event(), threading.Event()

    def book(pdf, out, config, title, author="", *, progress, started, pages, **kwargs):
        ledger = FakeLedger(Usage())
        ledger.by_page = {}
        started(ledger)
        for done, number in enumerate(pages[:6], 1):
            if done > 3:
                ledger.by_page[number] = page
                ledger.run = ledger.run + page
            progress(done, len(pages), SimpleNamespace(reading=SimpleNamespace(page=number)))
        entered.set()
        assert release.wait(10)
        raise ValueError("dur")

    env = make_env(book_runner=book, page_count_func=lambda path: 12)
    job_id = upload(env)[2]["id"]
    call_json(env, "POST", "/api/start", body=start_body(job_id, mode="both"))
    assert entered.wait(5)
    run = env.manager.get_job(job_id)["extract"]
    release.set()
    assert run["projected_cost"] == pytest.approx(3 * 0.007 / 6 * 12)


def _raw_get(env, path, **headers):
    return call(env, "GET", path, headers=headers, token=False, cookie=False)


def test_nothing_is_served_without_the_cookie(env):
    status, headers, payload = _raw_get(env, "/")
    assert status == 403 and headers["content-type"].startswith("text/html")
    assert "Bu sayfayı terminalde yazan bağlantıyla açın.".encode() in payload
    assert b"Open this page with the link printed in the terminal." in payload
    assert b"<script" not in payload and b"style" not in payload
    assert env.token.encode() not in payload and env.access.encode() not in payload
    for path in ("/api/state", "/static/app.js", "/static/style.css", "/api/job?id=x", "/nothing"):
        status, _, payload = _raw_get(env, path)
        assert status == 403, path
        assert json.loads(payload)["error"].startswith("Bu tarayıcının erişim izni yok")
    for cookie in (cookie_of(env, "yanlis"), f"other={env.access}", f"pdf2epub-1={env.access}", ';;=;"ğ'.encode().decode("latin-1")):
        assert _raw_get(env, "/api/state", Cookie=cookie)[0] == 403, cookie
    assert _raw_get(env, "/api/state", Cookie=f'a=1; "bozuk; {cookie_of(env)}; b=2')[0] == 200
    status, _, _ = call(env, "POST", "/api/key-delete", body={}, cookie=False)
    assert status == 403


def test_the_link_gives_the_cookie(env):
    status, _, payload = _raw_get(env, "/?key=yanlis")
    assert status == 403 and b"<p>" in payload
    assert _raw_get(env, "/?key=")[0] == 403
    status, headers, _ = _raw_get(env, f"/?key={env.access}")
    assert status == 303 and headers["location"] == "/"
    assert headers["set-cookie"] == f"{cookie_of(env)}; Path=/; HttpOnly; SameSite=Lax; Max-Age=31536000"
    status, _, payload = _raw_get(env, "/", Cookie=headers["set-cookie"].split(";")[0])
    assert status == 200 and env.token.encode() in payload


def test_the_cookie_does_not_replace_the_token(env):
    status, _, error = call_json(env, "POST", "/api/key-delete", body={}, token=False)
    assert status == 403 and "F5" in error["error"]


def test_other_sites_are_refused(env):
    def get(path, **extra):
        return call(env, "GET", path, headers={"Sec-Fetch-Site": "cross-site", **extra}, token=False)

    assert get("/")[0] == 200
    assert get("/", **{"Sec-Fetch-Dest": "document"})[0] == 200
    assert get("/", **{"Sec-Fetch-Dest": "iframe"})[0] == 403
    assert get("/api/state")[0] == 403
    assert get("/static/app.js")[0] == 403
    assert call(env, "POST", "/api/key-delete", body={}, headers={"Sec-Fetch-Site": "cross-site"})[0] == 403
    for path in ("/", "/api/state", "/static/app.js"):
        assert call(env, "GET", path)[1]["cross-origin-resource-policy"] == "same-origin"
    assert _raw_get(env, "/api/state")[1]["cross-origin-resource-policy"] == "same-origin"


def test_the_secret_is_private_and_kept(env, tmp_path):
    folder = env.work / "web"
    path = folder / "access-key"
    assert path.read_text(encoding="utf-8") == env.access and len(env.access) == 43
    assert path.stat().st_mode & 0o777 == 0o600
    assert server_module.access_secret(folder) == env.access
    path.chmod(0o644)
    assert server_module.access_secret(folder) == env.access
    assert path.stat().st_mode & 0o777 == 0o600

    second = make_server(env.manager, 0, env.static_dir)
    second.server_close()
    assert second.access == env.access

    path.write_text("kisa", encoding="utf-8")
    assert server_module.access_secret(folder) != "kisa"
    new = tmp_path / "yeni"
    server_module.access_secret(new)
    assert new.stat().st_mode & 0o777 == 0o700


def _run_main(tmp_path, monkeypatch, *args):
    calls, opened = [], []
    monkeypatch.setattr(app_secrets, "take_env_key", lambda: calls.append(1), raising=False)
    monkeypatch.setattr(server_module.ThreadingHTTPServer, "serve_forever", lambda self: None)
    monkeypatch.setattr(server_module.webbrowser, "open", opened.append)
    assert server_module.main(["--port", "0", "--work-dir", str(tmp_path / "w"), "--books-dir", str(tmp_path / "b"), *args]) == 0
    return calls, opened


def test_main_opens_the_browser_without_the_key_in_its_arguments(tmp_path, monkeypatch, capsys):
    for _ in range(2):  # the file of the earlier start is replaced
        calls, opened = _run_main(tmp_path, monkeypatch)
    web = tmp_path / "w" / "web"
    secret = (web / "access-key").read_text(encoding="utf-8")
    assert calls == [1]
    assert f"/?key={secret}" in capsys.readouterr().out
    assert opened == [(web / "open.html").resolve().as_uri()] and secret not in opened[0]
    assert (web / "open.html").stat().st_mode & 0o777 == 0o600
    page = (web / "open.html").read_text(encoding="utf-8")
    assert 'http-equiv="refresh"' in page and f'<a href="http://127.0.0.1:' in page and secret in page
    assert _run_main(tmp_path, monkeypatch, "--no-browser")[1] == []


def test_main_only_prints_when_the_page_cannot_be_written(tmp_path, monkeypatch, capsys):
    (tmp_path / "w" / "web" / "open.html").mkdir(parents=True)
    assert _run_main(tmp_path, monkeypatch)[1] == []
    assert "/?key=" in capsys.readouterr().out


def _upload_socket(env, length):
    sock = socket.create_connection(("127.0.0.1", env.port), timeout=5)
    head = (
        f"POST /api/upload?name=k.pdf HTTP/1.1\r\nHost: 127.0.0.1:{env.port}\r\nX-Token: {env.token}\r\n"
        f"Cookie: {cookie_of(env)}\r\nContent-Length: {length}\r\nConnection: close\r\n\r\n"
    )
    sock.sendall(head.encode())
    return sock


def test_idle_connections_are_closed_quietly(env, capfd):
    assert env.server.RequestHandlerClass.timeout == 60
    env.server.RequestHandlerClass.timeout = 0.3
    with socket.create_connection(("127.0.0.1", env.port), timeout=5) as sock:
        assert sock.recv(100) == b""
    with _upload_socket(env, 1000) as sock:
        sock.sendall(b"%PDF-")
        assert sock.recv(100) == b""
    assert not [p for p in (env.work / "web").iterdir() if p.is_dir()]
    with socket.create_connection(("127.0.0.1", env.port), timeout=5) as sock:
        sock.sendall(f"POST /api/cancel HTTP/1.1\r\nHost: 127.0.0.1:{env.port}\r\nX-Token: {env.token}\r\nCookie: {cookie_of(env)}\r\nContent-Length: 50\r\n\r\n".encode())
        assert sock.recv(100) == b""
    assert "Traceback" not in capfd.readouterr().err


def test_a_slow_upload_is_not_cut(env):
    env.server.RequestHandlerClass.timeout = 0.5
    parts = [PDF, *[b"x" * 10] * 6]
    with _upload_socket(env, sum(map(len, parts))) as sock:
        for part in parts:
            sock.sendall(part)
            time.sleep(0.15)  # longer than the timeout in all
        assert sock.recv(100).startswith(b"HTTP/1.0 200")


def _replace_texts():
    return {
        1: "yanlis bir cümle ve yanlis ikinci kez burada. Agnes’in geldi. " + " ".join(["Agnes’ın"] * 9) + ".",
        2: "İkinci sayfada yanlis yine ve Agnes’in yine burada duruyor.",
        3: "Üçüncü sayfanın sıradan bir metni burada.",
    }


def _rules_file(folder):
    path = folder / "replacements-local.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def _get_replacements(env, job_id, **kwargs):
    return call_json(
        env,
        "GET",
        f"/api/replacements?{urllib.parse.urlencode({'id': job_id})}",
        token=False,
        **kwargs,
    )


def test_replacements_list_and_preview(env):
    job_id, folder, _ = _reviewed_job(env, texts=_replace_texts())
    status, _, listing = _get_replacements(env, job_id)
    assert status == 200, listing
    assert listing["rules"] == []
    assert len(listing["suggestions"]) == 1
    usual, rare = listing["suggestions"][0]["spellings"]
    assert (usual["text"], usual["count"]) == ("Agnes’ın", 9)
    assert (rare["text"], rare["count"], rare["pages"]) == ("Agnes’in", 2, [1, 2])

    status, _, preview = call_json(
        env, "POST", "/api/replace-preview", body={"id": job_id, "find": " yanlis "}
    )
    assert status == 200, preview
    assert preview["count"] == 3
    assert preview["pages"] == [1, 2]
    assert [sample["match"] for sample in preview["samples"]] == ["yanlis"] * 3
    assert preview["samples"][1]["before"].endswith("cümle ve ")
    assert _rules_file(folder) is None


def test_replace_several_rules_and_undo(env):
    job_id, folder, _ = _reviewed_job(env, texts=_replace_texts())
    status, _, result = call_json(
        env,
        "POST",
        "/api/replace",
        body={
            "id": job_id,
            "items": [
                {"find": "Agnes'in", "replace": "Agnes'ın"},
                {"find": " yanlis ", "replace": " doğru "},
            ],
        },
    )
    assert status == 200, result
    assert result["job"]["epub_outdated"] is True
    assert result["list"]["suggestions"] == []
    assert result["list"]["rules"] == [
        {"find": "Agnes'in", "replace": "Agnes'ın", "count": 2},
        {"find": "yanlis", "replace": "doğru", "count": 3},
    ]
    assert _rules_file(folder) == {
        "rules": [
            {"find": "Agnes'in", "replace": "Agnes'ın"},
            {"find": "yanlis", "replace": "doğru"},
        ]
    }

    status, _, again = call_json(
        env,
        "POST",
        "/api/replace",
        body={"id": job_id, "items": [{"find": "yanlis", "replace": "doğru"}]},
    )
    assert status == 200, again
    assert len(_rules_file(folder)["rules"]) == 2

    status, _, undone = call_json(
        env,
        "POST",
        "/api/replace-undo",
        body={
            "id": job_id,
            "items": [
                {"find": "yanlis", "replace": "doğru"},
                {"find": "olmayan", "replace": "yok"},
            ],
        },
    )
    assert status == 200, undone
    assert undone["list"]["rules"] == [
        {"find": "Agnes'in", "replace": "Agnes'ın", "count": 2}
    ]
    before = _rules_file(folder)
    status, _, result = call_json(
        env,
        "POST",
        "/api/replace-undo",
        body={"id": job_id, "items": [{"find": "olmayan", "replace": "yok"}]},
    )
    assert status == 200, result
    assert _rules_file(folder) == before


def test_replace_error_texts_and_nothing_written(env):
    job_id, folder, _ = _reviewed_job(env, texts=_replace_texts())
    preview_cases = [
        ({}, "Aranacak metin gerekli."),
        ({"find": "   "}, "Aranacak metin gerekli."),
        ({"find": "x" * 201}, "Aranacak metin en fazla 200 karakter olabilir."),
        ({"find": "a\nb"}, "Metin denetim karakteri içeremez."),
        ({"find": "a\tb"}, "Metin denetim karakteri içeremez."),
    ]
    for extra, message in preview_cases:
        status, _, error = call_json(
            env, "POST", "/api/replace-preview", body={"id": job_id, **extra}
        )
        assert (status, error) == (400, {"error": message}), extra
    replace_cases = [
        ("yanlis", "Değiştirme listesi geçersiz."),
        ([], "Değiştirme listesi geçersiz."),
        (["bozuk"], "Değiştirme listesi geçersiz."),
        ([{}], "Aranacak metin gerekli."),
        ([{"find": "yanlis"}], "Yeni metin gerekli."),
        ([{"find": "yanlis", "replace": "  "}], "Yeni metin gerekli."),
        ([{"find": "x" * 201, "replace": "y"}], "Aranacak metin en fazla 200 karakter olabilir."),
        ([{"find": "yanlis", "replace": "x" * 201}], "Yeni metin en fazla 200 karakter olabilir."),
        ([{"find": "yanlis", "replace": "a\nb"}], "Metin denetim karakteri içeremez."),
        ([{"find": "aks", "replace": "a\tb"}], "Metin denetim karakteri içeremez."),
        ([{"find": " yanlis ", "replace": "yanlis"}], "Aranan metin ile yeni metin aynı."),
        ([{"find": "olmayan", "replace": "yok"}], "Aranan metin kitapta bulunamadı."),
        (
            [
                {"find": "yanlis", "replace": "doğru"},
                {"find": "olmayan", "replace": "yok"},
            ],
            "Aranan metin kitapta bulunamadı.",
        ),
        (
            [{"find": "yanlis", "replace": "doğru"}, {"find": "aks"}],
            "Yeni metin gerekli.",
        ),
    ]
    for items, message in replace_cases:
        status, _, error = call_json(
            env, "POST", "/api/replace", body={"id": job_id, "items": items}
        )
        assert (status, error) == (400, {"error": message}), items
    assert _rules_file(folder) is None
    status, _, listing = _get_replacements(env, job_id)
    assert status == 200 and listing["rules"] == []


def test_replacements_need_a_finished_book_and_a_token(env):
    _, _, uploaded = upload(env)
    job_id = uploaded["id"]
    status, _, listing = _get_replacements(env, job_id)
    assert (status, listing) == (400, {"error": "Önce kitabın dönüştürülmesi gerekir."})
    for path, body in [
        ("/api/replace-preview", {"id": job_id, "find": "yanlis"}),
        ("/api/replace", {"id": job_id, "items": [{"find": "yanlis", "replace": "doğru"}]}),
        ("/api/replace-undo", {"id": job_id, "items": [{"find": "yanlis", "replace": "doğru"}]}),
    ]:
        status, _, error = call_json(env, "POST", path, body=body)
        assert (status, error) == (400, {"error": "Önce kitabın dönüştürülmesi gerekir."}), path

    job_id, _folder, _done = _reviewed_job(env)
    for path, body in [
        ("/api/replace-preview", {"id": job_id, "find": "yanlis"}),
        ("/api/replace", {"id": job_id, "items": [{"find": "yanlis", "replace": "doğru"}]}),
        ("/api/replace-undo", {"id": job_id, "items": [{"find": "yanlis", "replace": "doğru"}]}),
    ]:
        status, _, _payload = call(env, "POST", path, body=body, token=False)
        assert status == 403, path


def test_replace_busy_while_running(make_env):
    release = threading.Event()
    entered = threading.Event()
    env = make_env(book_runner=blocking_book(release, entered))
    release.set()
    job_id, _folder, _done = _reviewed_job(env)
    release.clear()
    entered.clear()
    status, _, _ = call_json(env, "POST", "/api/start", body=start_body(job_id))
    assert status == 200
    assert entered.wait(5)
    message = "Bir iş çalışırken karar verilemez; bitmeden yeni iş başlatılamaz."
    status, _, listing = _get_replacements(env, job_id)
    assert (status, listing) == (409, {"error": message})
    for path, body in [
        ("/api/replace-preview", {"id": job_id, "find": "yanlis"}),
        ("/api/replace", {"id": job_id, "items": [{"find": "yanlis", "replace": "doğru"}]}),
        ("/api/replace-undo", {"id": job_id, "items": [{"find": "yanlis", "replace": "doğru"}]}),
    ]:
        status, _, error = call_json(env, "POST", path, body=body)
        assert (status, error) == (409, {"error": message}), path
    release.set()
    wait_for(env, job_id, lambda j: j["extract"] and j["extract"]["status"] == "done")


def test_replace_rules_shared_between_jobs_of_the_same_pdf(env):
    first, _folder, _done = _reviewed_job(env)
    second, _same, _done2 = _reviewed_job(env)
    status, _, result = call_json(
        env,
        "POST",
        "/api/replace",
        body={"id": second, "items": [{"find": "yanlis", "replace": "doğru"}]},
    )
    assert status == 200, result
    status, _, other = call_json(env, "GET", f"/api/job?{urllib.parse.urlencode({'id': first})}")
    assert status == 200 and other["epub_outdated"] is True
    status, _, listing = _get_replacements(env, first)
    assert listing["rules"] == [{"find": "yanlis", "replace": "doğru", "count": 2}]

    status, _, _result = call_json(
        env,
        "POST",
        "/api/replace-undo",
        body={"id": first, "items": [{"find": "yanlis", "replace": "doğru"}]},
    )
    assert status == 200
    status, _, listing = _get_replacements(env, second)
    assert listing["rules"] == []


def test_finding_places_stays_when_a_rule_covers_its_text(env):
    job_id, _folder, done = _reviewed_job(
        env,
        texts={
            1: "yanlis bir kez burada duruyor.",
            2: "İkinci sayfanın sıradan metni burada.",
            3: "Üçüncü sayfanın sıradan metni burada.",
        },
    )
    assert done["review"]["result"]["findings"][0]["places"] == 1
    status, _, _result = call_json(
        env,
        "POST",
        "/api/replace",
        body={"id": job_id, "items": [{"find": "yanlis", "replace": "doğru"}]},
    )
    assert status == 200
    with env.manager._lock:
        env.manager._jobs[job_id]["review"]["result"]["findings"][0].pop("places", None)
    status, _, job = call_json(env, "GET", f"/api/job?{urllib.parse.urlencode({'id': job_id})}")
    assert status == 200, job
    assert job["review"]["result"]["findings"][0]["places"] == 1
    status, _, job = call_json(
        env,
        "POST",
        "/api/decide",
        body={"id": job_id, "n": 0, "decision": "fixed", "replacement": "düzgün"},
    )
    assert status == 200, job


def test_rebuild_route_writes_rules_into_the_epub(env):
    job_id, _folder, _done = _reviewed_job(env)
    status, _, _result = call_json(
        env,
        "POST",
        "/api/replace",
        body={"id": job_id, "items": [{"find": "yanlis", "replace": "doğru"}]},
    )
    assert status == 200
    status, _, job = call_json(env, "POST", "/api/rebuild", body={"id": job_id})
    assert status == 200, job
    assert job["epub_outdated"] is False
    epub_path = env.work / "epub" / "Kitap.epub"
    with zipfile.ZipFile(epub_path) as archive:
        text = "\n".join(
            archive.read(name).decode("utf-8")
            for name in archive.namelist()
            if "chap-" in name
        )
    assert "doğru bir cümle ve doğru ikinci kez" in text
    assert "yanlis" not in text


def test_example_picture_shows_the_asked_place(env, monkeypatch):
    texts = {1: "Agnes’ın evi ve Agnes’in küçük bahçesi burada duruyor."}
    job_id, folder, _ = _reviewed_job(env, texts=texts)
    _page_picture(folder)
    asked = []

    def locate(pdf, page, page_text, wrong, printed):
        asked.append((page, wrong))
        return (0.1, 0.1, 0.6, 0.2)

    monkeypatch.setattr("pdf2epub.web.jobs.locate_word", locate)
    query = urllib.parse.urlencode({"id": job_id, "page": 1, "find": "Agnes'in"})
    status, headers, data = call(env, "GET", f"/api/replace-crop?{query}", token=False)
    assert status == 200 and data[:2] == b"\xff\xd8"
    assert asked == [(1, "Agnes’in küçük bahçesi")]
    for bad in ({"id": job_id, "page": 1, "find": ""}, {"id": job_id, "page": "x", "find": "a"}, {"id": job_id, "page": 999, "find": "a"}):
        assert call(env, "GET", f"/api/replace-crop?{urllib.parse.urlencode(bad)}", token=False)[0] == 400


def test_the_same_change_works_again_after_its_reverse(env):
    job_id, folder, _ = _reviewed_job(env, texts=_replace_texts())
    there = {"find": "yanlis", "replace": "doğru"}
    back = {"find": "doğru", "replace": "yanlis"}
    for item in (there, back, there):
        status, _, result = call_json(env, "POST", "/api/replace", body={"id": job_id, "items": [item]})
        assert status == 200, result
    assert _rules_file(folder) == {"rules": [back, there]}
    assert result["list"]["rules"][-1]["count"] == 3


def test_findings_with_the_same_word_share_one_correction(make_env):
    env = make_env(review_runner=_review_of([("yanlis", "doğru"), ("yanlis", "düzgün")]))
    job_id, folder, _ = _reviewed_job(env)
    job = _decide(env, job_id, 0, "fixed", "doğru")
    findings = job["review"]["result"]["findings"]
    assert [(f["decision"], f["replacement"]) for f in findings] == [("fixed", "doğru")] * 2
    job = _decide(env, job_id, 1, "fixed", "düzgün")
    assert [f["replacement"] for f in job["review"]["result"]["findings"]] == ["düzgün"] * 2
    for decision in ("skipped", None):
        job = _decide(env, job_id, 1, decision)
        assert [f["decision"] for f in job["review"]["result"]["findings"]] == ["fixed", decision]
        assert _corrections_file(folder)["items"] == [{"page": 1, "wrong": "yanlis", "replacement": "düzgün"}]
    _decide(env, job_id, 0, "skipped")
    assert _corrections_file(folder)["items"] == []


def test_decide_is_busy_while_another_job_of_the_book_runs(make_env):
    release, entered = threading.Event(), threading.Event()
    release.set()
    env = make_env(book_runner=blocking_book(release, entered))
    first, _folder, _ = _reviewed_job(env)
    second, _same, _ = _reviewed_job(env)
    release.clear()
    entered.clear()
    status, _, _ = call_json(env, "POST", "/api/start", body=start_body(second))
    assert status == 200 and entered.wait(5)
    status, _, error = call_json(env, "POST", "/api/decide", body={"id": first, "n": 0, "decision": "skipped", "replacement": None})
    release.set()
    assert status == 409, error
    wait_for(env, second, lambda j: j["extract"]["status"] == "done")


def test_search_covers_exactly_what_goes_into_the_epub(env):
    job_id, folder, _ = _reviewed_job(env)
    pdf = next((env.work / "web" / job_id).glob("*.pdf"))
    assert book_dir(env.work, pdf, Config("tr", "local")) == folder
    pages = {
        # Wrongly called contents, without the title: it stays in the book.
        1: PageText(1, "glm", [Block("paragraph", "zambak burada kalır.")], kind="contents"),
        2: PageText(2, "glm", [Block("heading", "İçindekiler", 1), Block("paragraph", "zambak 5")], kind="contents"),
        3: PageText(3, "glm", [Block("paragraph", "zambak seçilmeyen sayfada.")]),
    }
    for number, reading in pages.items():
        (folder / "final-local" / f"{number:04d}.json").write_text(
            json.dumps(PageResult(reading).to_dict(), ensure_ascii=False), encoding="utf-8"
        )
    with env.manager._lock:
        env.manager._jobs[job_id]["extract"]["_wanted"] = [1, 2]
        env.manager._jobs[job_id]["extract"].pop("_result_wanted", None)
    status, _, preview = call_json(env, "POST", "/api/replace-preview", body={"id": job_id, "find": "zambak"})
    assert status == 200, preview
    assert (preview["count"], preview["pages"]) == (1, [1])
    status, _, result = call_json(env, "POST", "/api/replace", body={"id": job_id, "items": [{"find": "zambak", "replace": "sümbül"}]})
    assert status == 200, result
    assert result["list"]["rules"][0]["count"] == 1


def test_rule_count_and_search_skip_corrected_places(env):
    job_id, _folder, _ = _reviewed_job(env)
    _decide(env, job_id, 0, "fixed", "doğru")
    status, _, result = call_json(env, "POST", "/api/replace", body={"id": job_id, "items": [{"find": "sıradan", "replace": "olağan"}]})
    assert status == 200, result
    status, _, error = call_json(env, "POST", "/api/replace", body={"id": job_id, "items": [{"find": "doğru", "replace": "düz"}]})
    assert status == 400, error


def test_more_than_200_rules_at_once(env):
    job_id, folder, _ = _reviewed_job(env)
    items = [{"find": "yanlis", "replace": f"doğru{number}"} for number in range(201)]
    status, _, result = call_json(env, "POST", "/api/replace", body={"id": job_id, "items": items})
    assert status == 200, result
    assert len(_rules_file(folder)["rules"]) == 201


def test_a_bad_environment_key_stops_the_start(monkeypatch, capsys):
    from pdf2epub import secrets as app_secrets
    from pdf2epub.web import server

    monkeypatch.setattr(app_secrets, "_env_key", None)
    monkeypatch.setenv(app_secrets.ENV_VAR, "FAKE key with spaces")
    assert server.main(["--no-browser"]) == 1
    shown = capsys.readouterr()
    assert "Durdu" in shown.err and "FAKE" not in shown.err + shown.out
