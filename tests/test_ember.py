import json
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from pdf2epub.config import Config
from pdf2epub.ember import EmberClient, EmberError, EmberFatal
from pdf2epub.models import Block, Issue, PageText, Usage
from pdf2epub.quality import Doubt
from pdf2epub.secrets import Secret

KEY_VALUE = "sk-test-secret-12345"
SAMPLE = {
    "blocks": [
        {
            "type": "heading",
            "text": "Birinci Bölüm",
            "level": 1,
            "continues_previous": False,
            "continues_next": False,
        },
        {
            "type": "paragraph",
            "text": "Işık söndü; İstanbul hâlâ uyuyordu. İyi günler, şğçöü.",
            "level": 0,
            "continues_previous": False,
            "continues_next": False,
        },
    ],
    "header": "KİTABIN ADI",
    "footer": "",
    "printed_page": "17",
}


def make(handler, *, language="tr", mode="both", url="https://api.meta.ai", follow_redirects=False):
    delays: list[float] = []
    requests: list[httpx.Request] = []

    def recording(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return handler(request)

    http = httpx.Client(
        transport=httpx.MockTransport(recording), follow_redirects=follow_redirects
    )
    client = EmberClient(
        Config(language, mode=mode, ember_url=url),
        Secret(KEY_VALUE),
        http=http,
        sleep=delays.append,
    )
    return client, requests, delays


def ok_payload(text_or_obj=SAMPLE, usage=None, stop_reason="end_turn", extra_content=None):
    text = (
        text_or_obj
        if isinstance(text_or_obj, str)
        else json.dumps(text_or_obj, ensure_ascii=False)
    )
    if usage is None:
        usage = {
            "input_tokens": 10,
            "output_tokens": 5,
            "cache_creation_input_tokens": 2,
            "cache_read_input_tokens": 3,
        }
    content = list(extra_content or []) + [{"type": "text", "text": text}]
    return {"content": content, "stop_reason": stop_reason, "usage": usage}


def ok_response(*args, **kwargs) -> httpx.Response:
    return httpx.Response(200, json=ok_payload(*args, **kwargs))


def request_body(request: httpx.Request) -> dict:
    return json.loads(request.content)


def user_text(request: httpx.Request) -> str:
    return request_body(request)["messages"][0]["content"][1]["text"]


def test_local_mode_rejected():
    with pytest.raises(ValueError):
        EmberClient(Config("tr", mode="local"), Secret(KEY_VALUE))


@pytest.mark.parametrize(
    "url", ["http://example.com", "http://api.meta.ai", "ftp://127.0.0.1"]
)
def test_non_https_refused(url):
    with pytest.raises(ValueError):
        EmberClient(Config("tr", ember_url=url), Secret(KEY_VALUE))


@pytest.mark.parametrize(
    "url", ["http://127.0.0.1:8080", "http://localhost:8080", "https://api.meta.ai"]
)
def test_allowed_urls(url):
    client, requests, _ = make(lambda req: ok_response(), url=url)
    client.read_page("aGVsbG8=", "image/png", 1)
    assert str(requests[0].url) == url.rstrip("/") + "/v1/messages"


def test_read_page_success_and_request_shape():
    thinking = [{"type": "thinking", "thinking": "ignore me"}]
    client, requests, delays = make(lambda req: ok_response(extra_content=thinking))
    page, usage = client.read_page("aGVsbG8=", "image/png", 3)

    assert page.page == 3
    assert page.engine == "ember"
    assert page.blocks[0] == Block("heading", "Birinci Bölüm", 1)
    assert "Işık söndü" in page.blocks[1].text
    assert page.header == "KİTABIN ADI"
    assert page.printed_page == "17"
    assert usage == Usage(input=12, output=5, cache_read=3)
    assert delays == []

    assert len(requests) == 1
    request = requests[0]
    assert request.method == "POST"
    assert str(request.url) == "https://api.meta.ai/v1/messages"
    assert request.headers["authorization"] == f"Bearer {KEY_VALUE}"
    assert request.headers["anthropic-version"] == "2023-06-01"

    body = request_body(request)
    assert body["model"] == "muse-ember-1.1"
    assert body["max_tokens"] == 32000
    assert body["output_config"] == {"effort": "low"}
    assert isinstance(body["system"], str)
    assert "[…]" in body["system"]
    assert "continues_previous" in body["system"]
    content = body["messages"][0]["content"]
    assert [block["type"] for block in content] == ["image", "text"]
    assert content[0]["source"] == {
        "type": "base64",
        "media_type": "image/png",
        "data": "aGVsbG8=",
    }

    # A second call reuses the identical system prompt.
    client.read_page("aGVsbG8=", "image/png", 4)
    assert request_body(requests[1])["system"] == body["system"]


def test_tolerant_parsing_fence_prose_and_clamping():
    obj = {
        "blocks": [
            {"type": "scrawl", "text": "bilinmeyen tür şeker", "level": 7},
            {"type": "heading", "text": "Derin Başlık İğ", "level": 9},
            {"type": "heading", "text": "Seviyesiz Başlık"},
            {"type": "paragraph", "text": "   "},
            {"type": "paragraph", "text": None},
            {"type": "quote", "text": "Alıntı ı İ ş ğ ç ö ü â î û", "level": 3},
            "not a block",
        ],
        "header": None,
        "footer": None,
        "printed_page": 23,
    }
    text = "Here is the page:\n```json\n" + json.dumps(obj, ensure_ascii=False) + "\n```\nDone."
    client, _, _ = make(lambda req: ok_response(text))
    page, _ = client.read_page("AA==", "image/png", 1)

    assert page.blocks == [
        Block("paragraph", "bilinmeyen tür şeker", 0),
        Block("heading", "Derin Başlık İğ", 3),
        Block("heading", "Seviyesiz Başlık", 1),
        Block("quote", "Alıntı ı İ ş ğ ç ö ü â î û", 0),
    ]
    assert page.header == ""
    assert page.footer == ""
    assert page.printed_page == "23"


def test_blank_page_and_null_usage_fields():
    obj = {"blocks": [], "header": None, "footer": None, "printed_page": None}
    usage = {"input_tokens": None, "output_tokens": None, "cache_read_input_tokens": None}
    client, requests, _ = make(lambda req: ok_response(obj, usage=usage))
    page, total = client.read_page("AA==", "image/png", 9)
    assert page.blocks == []
    assert total == Usage(0, 0, 0)
    assert len(requests) == 1


def test_invalid_json_retried_then_succeeds_and_usage_summed():
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        if calls["n"] == 1:
            return ok_response("not json at all", usage={"input_tokens": 1, "output_tokens": 1})
        return ok_response(usage={"input_tokens": 2, "output_tokens": 3})

    client, requests, _ = make(handler)
    page, usage = client.read_page("AA==", "image/png", 1)
    assert page.engine == "ember"
    assert usage == Usage(input=3, output=4, cache_read=0)
    assert len(requests) == 2


def test_invalid_json_exhausted():
    client, requests, _ = make(
        lambda req: ok_response("still not json", usage={"input_tokens": 4})
    )
    with pytest.raises(EmberError) as excinfo:
        client.read_page("AA==", "image/png", 1)
    assert not isinstance(excinfo.value, EmberFatal)
    assert excinfo.value.usage == Usage(input=12)
    assert len(requests) == 3


def test_max_tokens_retried_then_succeeds():
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        if calls["n"] == 1:
            return ok_response(stop_reason="max_tokens", usage={"input_tokens": 1})
        return ok_response(usage={"input_tokens": 2})

    client, requests, _ = make(handler)
    _, usage = client.read_page("AA==", "image/png", 1)
    assert len(requests) == 2
    assert usage.input == 3


def test_max_tokens_exhausted():
    client, requests, _ = make(
        lambda req: ok_response(stop_reason="max_tokens", usage={"input_tokens": 2})
    )
    with pytest.raises(EmberError) as excinfo:
        client.read_page("AA==", "image/png", 1)
    assert excinfo.value.usage.input == 6
    assert len(requests) == 3


def test_refusal_not_retried():
    client, requests, _ = make(
        lambda req: ok_response("", stop_reason="refusal", usage={"input_tokens": 7})
    )
    with pytest.raises(EmberError) as excinfo:
        client.read_page("AA==", "image/png", 1)
    assert not isinstance(excinfo.value, EmberFatal)
    assert excinfo.value.usage.input == 7
    assert len(requests) == 1


def test_429_retry_after_honoured_and_usage_summed():
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(
                429,
                json={"error": {"message": "slow down"}, "usage": {"input_tokens": 3}},
                headers={"Retry-After": "2"},
            )
        return ok_response(usage={"input_tokens": 10, "output_tokens": 5})

    client, requests, delays = make(handler)
    _, usage = client.read_page("AA==", "image/png", 1)
    assert delays == [2.0]
    assert usage == Usage(input=13, output=5)
    assert len(requests) == 2


def test_retry_after_capped_at_60():
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(503, text="busy", headers={"Retry-After": "3600"})
        return ok_response()

    client, _, delays = make(handler)
    client.read_page("AA==", "image/png", 1)
    assert delays == [60.0]


def test_529_retried():
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(529, text="overloaded")
        return ok_response()

    client, requests, delays = make(handler)
    client.read_page("AA==", "image/png", 1)
    assert len(requests) == 2
    assert len(delays) == 1
    assert delays[0] <= 60


def test_5xx_exhaustion_usage_and_backoff():
    def handler(req):
        return httpx.Response(
            500,
            json={"error": {"message": "boom"}, "usage": {"input_tokens": 1}},
        )

    client, requests, delays = make(handler)
    with pytest.raises(EmberError) as excinfo:
        client.read_page("AA==", "image/png", 1)
    assert len(requests) == 5
    assert excinfo.value.usage == Usage(input=5)
    assert len(delays) == 4
    assert all(0 < d <= 60 for d in delays)
    assert delays == sorted(delays)


def test_transport_error_retried_then_succeeds():
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        if calls["n"] < 3:
            raise httpx.ConnectError("connection refused", request=req)
        return ok_response()

    client, requests, delays = make(handler)
    page, _ = client.read_page("AA==", "image/png", 1)
    assert page.engine == "ember"
    assert len(requests) == 3
    assert len(delays) == 2


@pytest.mark.parametrize("status", [401, 402, 403, 404])
def test_fatal_statuses_not_retried(status):
    client, requests, delays = make(
        lambda req: httpx.Response(status, json={"error": {"message": "nope"}})
    )
    with pytest.raises(EmberFatal):
        client.read_page("AA==", "image/png", 1)
    assert len(requests) == 1
    assert delays == []


def test_billing_refusal_is_fatal():
    client, requests, _ = make(
        lambda req: httpx.Response(
            400,
            json={"error": {"type": "billing_error", "message": "billing: insufficient credit"}},
        )
    )
    with pytest.raises(EmberFatal):
        client.read_page("AA==", "image/png", 1)
    assert len(requests) == 1


def test_other_400_not_fatal_not_retried():
    client, requests, delays = make(
        lambda req: httpx.Response(400, json={"error": {"message": "bad image"}})
    )
    with pytest.raises(EmberError) as excinfo:
        client.read_page("AA==", "image/png", 1)
    assert not isinstance(excinfo.value, EmberFatal)
    assert len(requests) == 1
    assert delays == []


def test_key_redacted_from_error_body():
    def handler(req):
        auth = req.headers["authorization"]
        return httpx.Response(400, text=f"echo {auth} " + "x" * 500 + "TAILMARKER")

    client, _, _ = make(handler)
    with pytest.raises(EmberError) as excinfo:
        client.read_page("AA==", "image/png", 1)
    message = str(excinfo.value)
    assert KEY_VALUE not in message
    assert "***" in message
    assert "TAILMARKER" not in message
    assert excinfo.value.__cause__ is None
    assert excinfo.value.__suppress_context__


def test_key_redacted_from_transport_error():
    def handler(req):
        raise httpx.ConnectError(
            f"dial failed for {req.headers['authorization']}", request=req
        )

    client, requests, delays = make(handler)
    with pytest.raises(EmberError) as excinfo:
        client.read_page("AA==", "image/png", 1)
    assert KEY_VALUE not in str(excinfo.value)
    assert len(requests) == 5
    assert len(delays) == 4


def test_redirect_not_followed():
    def handler(req):
        if "evil.example" in str(req.url):
            return ok_response()
        return httpx.Response(
            302, text="redirecting", headers={"Location": "https://evil.example/steal"}
        )

    client, requests, _ = make(handler, follow_redirects=True)
    with pytest.raises(EmberError):
        client.read_page("AA==", "image/png", 1)
    assert len(requests) == 1


def test_arbitrate_with_both_readings():
    first = PageText(5, "ember", [Block("paragraph", "ALPHA ışık söndü.")])
    second = PageText(5, "glm", [Block("paragraph", "BETA şeker sönmedi.")])
    issues = [Issue("disagreement", "söndü ile sönmedi çelişiyor ğü", 1.5)]
    client, requests, _ = make(lambda req: ok_response())
    page, usage = client.arbitrate("AA==", "image/png", 5, first, second, issues)

    assert page.engine == "arbiter"
    assert page.page == 5
    assert usage.input == 12
    text = user_text(requests[0])
    assert "ALPHA ışık söndü." in text
    assert "BETA şeker sönmedi." in text
    assert "disagreement" in text
    assert "söndü ile sönmedi çelişiyor ğü" in text
    assert "only authority" in text
    assert "may both be wrong" in text
    body = request_body(requests[0])
    assert [b["type"] for b in body["messages"][0]["content"]] == ["image", "text"]


def test_arbitrate_with_single_reading():
    first = PageText(5, "ember", [Block("paragraph", "ALPHA ışık söndü.")])
    issues = [Issue("missing_text", "şeker eksik", 0.5)]
    client, requests, _ = make(lambda req: ok_response())
    page, _ = client.arbitrate("AA==", "image/png", 5, first, None, issues)
    assert page.engine == "arbiter"
    text = user_text(requests[0])
    assert "ALPHA ışık söndü." in text
    assert "BETA" not in text
    assert "Second reading" not in text
    assert "missing_text" in text


def test_system_prompt_language_specific():
    tr_client, tr_requests, _ = make(lambda req: ok_response(), language="tr")
    en_client, en_requests, _ = make(lambda req: ok_response(), language="en")
    tr_client.read_page("AA==", "image/png", 1)
    en_client.read_page("AA==", "image/png", 1)
    tr_system = request_body(tr_requests[0])["system"]
    en_system = request_body(en_requests[0])["system"]
    assert tr_system != en_system
    assert "â î û" in tr_system
    assert "ı from i" in tr_system
    assert "[…]" in tr_system
    assert "[…]" in en_system


def test_concurrent_calls_are_independent():
    client, requests, _ = make(lambda req: ok_response())
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(
            pool.map(lambda p: client.read_page("AA==", "image/png", p), range(1, 17))
        )
    assert [page.page for page, _ in results] == list(range(1, 17))
    assert all(usage == Usage(input=12, output=5, cache_read=3) for _, usage in results)
    assert len(requests) == 16


def test_resolve_asks_about_marked_places_only():
    page = PageText(5, "ember", [Block("paragraph", "Yanında Agnes'in kovanı vardı.")])
    client, requests, _ = make(lambda req: ok_response({"answers": [{"n": 1, "text": "Agnes'ın"}, {"n": "x"}]}))
    answers, usage = client.resolve("AA==", "image/png", page, [Doubt(0, 8, 16, "Agnes'in", "Agnes'ın")])
    assert answers == {0: "Agnes'ın"}
    assert usage.input == 12
    text = user_text(requests[0])
    assert "Yanında ⟦?⟧ kovanı vardı." in text
    assert "Agnes'in" in text and "Agnes'ın" in text


def test_lone_surrogates_in_an_answer_are_replaced():
    answer = '{"blocks": [{"type": "paragraph", "text": "Ay\\ud835 ışık \\ud835\\udc00"}], "header": "\\udc00"}'
    client, _, _ = make(lambda req: ok_response(answer))
    page, _ = client.read_page("AA==", "image/png", 1)
    assert page.blocks[0].text == "Ay\ufffd ışık \U0001d400"
    assert page.header == "\ufffd"
    json.dumps(page.to_dict(), ensure_ascii=False).encode("utf-8")


def test_lone_surrogate_written_raw_in_the_response_is_replaced():
    body = json.dumps(ok_payload('{"errors": [{"wrong": "a\ud835", "printed": "a", "kind": "word"}]}'))
    client, _, _ = make(lambda req: httpx.Response(200, content=body, headers={"content-type": "application/json"}))
    errors, _ = client.review("AA==", "image/png", 1, "metin")
    assert errors[0]["wrong"] == "a\ufffd"


def test_refused_repeat_stops_with_the_usage_so_far():
    client, requests, _ = make(lambda req: ok_response("not json", usage={"input_tokens": 7, "output_tokens": 9}))
    asked = []

    def may_retry(usage):
        asked.append(usage)
        return len(asked) < 2

    with pytest.raises(EmberError) as caught:
        client.read_page("AA==", "image/png", 1, may_retry=may_retry)
    assert len(requests) == 2
    assert asked == [Usage(7, 9), Usage(14, 18)]
    assert caught.value.usage == Usage(14, 18)
