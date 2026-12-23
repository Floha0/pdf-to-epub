import base64
import io
import json

import httpx
import pytest
from PIL import Image

from pdf2epub.config import Config
from pdf2epub.glm import GlmClient, GlmError, parse_blocks
from pdf2epub.models import Block, PageText


def _image(tmp_path):
    path = tmp_path / "page-0001.jpg"
    Image.new("RGB", (24, 18), (180, 160, 140)).save(path, format="JPEG")
    return path


def _client(tmp_path, handler, config=None, sleeps=None):
    cfg = config or Config("tr")
    sleeps = sleeps if sleeps is not None else []
    http = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://test")
    return GlmClient(cfg, http=http, sleep=sleeps.append), sleeps


def _tags_handler(models):
    def handler(request):
        assert request.url.path == "/api/tags"
        return httpx.Response(200, json={"models": [{"name": n} for n in models]})
    return handler


# --- check() ------------------------------------------------------------


def test_check_passes_with_tag_suffix(tmp_path):
    client, _ = _client(tmp_path, _tags_handler(["glm-ocr:latest", "llama3"]))
    client.check()  # must not raise


def test_check_missing_model_tells_how_to_pull(tmp_path):
    client, _ = _client(tmp_path, _tags_handler(["llama3:latest"]))
    with pytest.raises(GlmError, match=r"ollama pull glm-ocr"):
        client.check()


def test_check_custom_model(tmp_path):
    cfg = Config("en", glm_model="custom-ocr")
    ok, _ = _client(tmp_path, _tags_handler(["custom-ocr:v2"]), config=cfg)
    ok.check()
    missing, _ = _client(tmp_path, _tags_handler([]), config=cfg)
    with pytest.raises(GlmError, match=r"ollama pull custom-ocr"):
        missing.check()


def test_check_unreachable(tmp_path):
    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    client, _ = _client(tmp_path, handler)
    with pytest.raises(GlmError, match="Ollama"):
        client.check()


def test_check_non_200_and_bad_json(tmp_path):
    def status_handler(request):
        return httpx.Response(503, text="down")

    client, _ = _client(tmp_path, status_handler)
    with pytest.raises(GlmError):
        client.check()

    def bad_json(request):
        return httpx.Response(200, content="<html>", headers={"content-type": "text/html"})

    client, _ = _client(tmp_path, bad_json)
    with pytest.raises(GlmError):
        client.check()


# --- read_page() --------------------------------------------------------


def _chat_handler(content, seen=None):
    def handler(request):
        if seen is not None:
            seen.append(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": content}})

    return handler


def test_read_page_sends_expected_payload_and_parses(tmp_path):
    seen = []
    client, sleeps = _client(
        tmp_path, _chat_handler("# Birinci Bölüm\n\nIşık söndü.", seen)
    )
    page = client.read_page(_image(tmp_path), page=5)

    assert page.page == 5
    assert page.engine == "glm"
    assert page.blocks == [
        Block("heading", "Birinci Bölüm", 1),
        Block("paragraph", "Işık söndü."),
    ]
    assert page.printed_page == ""
    assert sleeps == []

    payload = seen[0]
    assert payload["model"] == "glm-ocr"
    assert payload["stream"] is False
    assert payload["options"] == {"temperature": 0, "num_ctx": 8192, "num_predict": 4096}
    message = payload["messages"][0]
    assert message["role"] == "user"
    assert message["content"] == "Text Recognition:"
    with Image.open(io.BytesIO(base64.b64decode(message["images"][0]))) as sent:
        assert sent.format == "JPEG"


def test_read_page_retries_transport_error_once(tmp_path):
    attempts = {"n": 0}

    def handler(request):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise httpx.ConnectError("blip", request=request)
        return httpx.Response(200, json={"message": {"content": "Tamam."}})

    client, sleeps = _client(tmp_path, handler)
    page = client.read_page(_image(tmp_path), page=1)
    assert page.text == "Tamam."
    assert attempts["n"] == 2
    assert sleeps == [0.5]


def test_read_page_retries_5xx_once(tmp_path):
    attempts = {"n": 0}

    def handler(request):
        attempts["n"] += 1
        if attempts["n"] == 1:
            return httpx.Response(503, text="busy")
        return httpx.Response(200, json={"message": {"content": "Oldu."}})

    client, sleeps = _client(tmp_path, handler)
    assert client.read_page(_image(tmp_path), page=1).text == "Oldu."
    assert attempts["n"] == 2
    assert sleeps == [0.5]


def test_read_page_gives_up_after_three_5xx(tmp_path):
    attempts = {"n": 0}

    def handler(request):
        attempts["n"] += 1
        return httpx.Response(500, text="boom")

    client, sleeps = _client(tmp_path, handler)
    with pytest.raises(GlmError, match="500"):
        client.read_page(_image(tmp_path), page=1)
    assert attempts["n"] == 3
    assert sleeps == [0.5, 1.0]


def test_read_page_gives_up_after_three_transport_errors(tmp_path):
    attempts = {"n": 0}

    def handler(request):
        attempts["n"] += 1
        raise httpx.ReadTimeout("slow", request=request)

    client, sleeps = _client(tmp_path, handler)
    with pytest.raises(GlmError):
        client.read_page(_image(tmp_path), page=1)
    assert attempts["n"] == 3
    assert sleeps == [0.5, 1.0]


def test_read_page_4xx_raises_at_once(tmp_path):
    attempts = {"n": 0}

    def handler(request):
        attempts["n"] += 1
        return httpx.Response(400, text="bad image")

    client, sleeps = _client(tmp_path, handler)
    with pytest.raises(GlmError, match="400"):
        client.read_page(_image(tmp_path), page=1)
    assert attempts["n"] == 1
    assert sleeps == []


def test_read_page_malformed_response_raises(tmp_path):
    client, _ = _client(tmp_path, lambda req: httpx.Response(200, json={"nope": 1}))
    with pytest.raises(GlmError, match="malformed"):
        client.read_page(_image(tmp_path), page=1)


def test_read_page_only_a_number(tmp_path):
    client, _ = _client(tmp_path, _chat_handler("17"))
    page = client.read_page(_image(tmp_path), page=20)
    assert page.blocks == []
    assert page.printed_page == "17"


def test_read_page_first_block_page_number(tmp_path):
    client, _ = _client(tmp_path, _chat_handler("xiv\n\nÖnsöz metni burada."))
    page = client.read_page(_image(tmp_path), page=2)
    assert page.printed_page == "xiv"
    assert page.blocks == [Block("paragraph", "Önsöz metni burada.")]


def test_read_page_last_block_page_number(tmp_path):
    client, _ = _client(tmp_path, _chat_handler("Son cümle.\n\n23"))
    page = client.read_page(_image(tmp_path), page=9)
    assert page.printed_page == "23"
    assert page.blocks == [Block("paragraph", "Son cümle.")]


def test_read_page_numbers_at_both_ends_keep_the_first(tmp_path):
    client, _ = _client(tmp_path, _chat_handler("3\n\nBölüm metni.\n\n41"))
    page = client.read_page(_image(tmp_path), page=9)
    assert page.printed_page == "41"
    assert [b.text for b in page.blocks] == ["3", "Bölüm metni."]


def test_read_page_marks_truncated_output(tmp_path):
    def handler(request):
        return httpx.Response(200, json={"message": {"content": "Yarım kalan"}, "done_reason": "length"})

    client, _ = _client(tmp_path, handler)
    assert client.read_page(_image(tmp_path), page=1).text == "Yarım kalan\n\n[…]"


def test_read_page_middle_number_stays_in_blocks(tmp_path):
    client, _ = _client(tmp_path, _chat_handler("Bir.\n\n17\n\nİki."))
    page = client.read_page(_image(tmp_path), page=9)
    assert page.printed_page == ""
    assert [b.text for b in page.blocks] == ["Bir.", "17", "İki."]


def test_read_page_heading_number_is_not_printed_page(tmp_path):
    # A chapter heading that happens to be a number is content, not furniture.
    client, _ = _client(tmp_path, _chat_handler("# 17\n\nBölüm metni."))
    page = client.read_page(_image(tmp_path), page=9)
    assert page.printed_page == ""
    assert page.blocks[0] == Block("heading", "17", 1)


# --- parse_blocks() -----------------------------------------------------


def test_parse_plain_paragraphs_join_lines():
    blocks = parse_blocks("Birinci satır\nikinci satır.\n\nYeni paragraf.")
    assert blocks == [
        Block("paragraph", "Birinci satır ikinci satır."),
        Block("paragraph", "Yeni paragraf."),
    ]


def test_parse_empty_and_blank():
    assert parse_blocks("") == []
    assert parse_blocks("  \n\n \n") == []


def test_parse_strips_wrapping_fence():
    blocks = parse_blocks("```markdown\n# Başlık\n\nMetin.\n```")
    assert blocks == [Block("heading", "Başlık", 1), Block("paragraph", "Metin.")]
    blocks = parse_blocks("```\nMetin.\n```")
    assert blocks == [Block("paragraph", "Metin.")]


def test_parse_heading_levels_capped_at_3():
    blocks = parse_blocks("# Bir\n\n## İki\n\n### Üç\n\n#### Dört\n\n##### Beş")
    assert [(b.type, b.level, b.text) for b in blocks] == [
        ("heading", 1, "Bir"),
        ("heading", 2, "İki"),
        ("heading", 3, "Üç"),
        ("heading", 3, "Dört"),
        ("heading", 3, "Beş"),
    ]


def test_parse_heading_interrupts_paragraph():
    blocks = parse_blocks("Önsöz metni\n# Bölüm\nDevamı")
    assert blocks == [
        Block("paragraph", "Önsöz metni"),
        Block("heading", "Bölüm", 1),
        Block("paragraph", "Devamı"),
    ]


def test_parse_hyphenation_turkish_lowercase():
    assert parse_blocks("kar-\nşılaşma")[0].text == "karşılaşma"
    assert parse_blocks("I-\nşık söndü")[0].text == "Işık söndü"
    assert parse_blocks("sö\u00ad\nğüt")[0].text == "söğüt"
    assert parse_blocks("dağ¬\ncılık")[0].text == "dağcılık"


def test_parse_hyphen_before_uppercase_keeps_compound():
    assert parse_blocks("New-\nYork")[0].text == "New-York"


def test_parse_hyphen_not_joined_when_next_is_digit():
    # Digit after a hyphen: plain space join, hyphen kept (e.g. ranges).
    assert parse_blocks("2019-\n2020 arası")[0].text == "2019- 2020 arası"


def test_parse_list_items():
    blocks = parse_blocks("- elma\n- armut\n- çilek\n\n• bir\n• iki\n\n* yıldız")
    assert [(b.type, b.text) for b in blocks] == [
        ("list_item", "elma"),
        ("list_item", "armut"),
        ("list_item", "çilek"),
        ("list_item", "bir"),
        ("list_item", "iki"),
        ("list_item", "yıldız"),
    ]


def test_parse_list_item_wrapped_line_joins():
    blocks = parse_blocks("• uzun bir\n  devam cümlesi\n• ikinci")
    assert blocks == [
        Block("list_item", "uzun bir devam cümlesi"),
        Block("list_item", "ikinci"),
    ]


def test_parse_dialogue_em_dash_is_paragraph_not_list():
    blocks = parse_blocks("— Merhaba.\n— Nasılsın, iyi misin?")
    assert blocks == [
        Block("paragraph", "— Merhaba."),
        Block("paragraph", "— Nasılsın, iyi misin?"),
    ]


def test_parse_dialogue_en_dash():
    blocks = parse_blocks("– Günaydın.\n\nAnlatıcı konuştu.")
    assert blocks == [
        Block("paragraph", "– Günaydın."),
        Block("paragraph", "Anlatıcı konuştu."),
    ]


def test_parse_dialogue_continuation_line_joins():
    blocks = parse_blocks("— Uzun bir\ncümle kurdu.")
    assert blocks == [Block("paragraph", "— Uzun bir cümle kurdu.")]


def test_parse_table_with_pipes():
    raw = "| Adı | Yılı |\n| --- | --- |\n| İstanbul | 1923 |"
    blocks = parse_blocks(raw)
    assert len(blocks) == 1
    assert blocks[0].type == "table"
    assert blocks[0].text == "| Adı | Yılı |\n| --- | --- |\n| İstanbul | 1923 |"


def test_parse_table_without_leading_pipe():
    blocks = parse_blocks("Adı | Yılı\nİstanbul | 1923")
    assert blocks == [Block("table", "Adı | Yılı\nİstanbul | 1923")]


def test_parse_table_separated_from_paragraph():
    blocks = parse_blocks("Tablo:\n| A | B |\n| 1 | 2 |\n\nSon not.")
    assert [b.type for b in blocks] == ["paragraph", "table", "paragraph"]


def test_parse_emphasis_paired_removed():
    blocks = parse_blocks("Bu **çok** *önemli* bir **gün**.")
    assert blocks[0].text == "Bu çok önemli bir gün."
    blocks = parse_blocks("## **Bölüm** başlığı")
    assert blocks[0].text == "Bölüm başlığı"


def test_parse_emphasis_unpaired_kept():
    assert parse_blocks("*yarım kaldı")[0].text == "*yarım kaldı"
    assert parse_blocks("2 * 3 demek")[0].text == "2 * 3 demek"
    assert parse_blocks("tek * yıldız")[0].text == "tek * yıldız"
    # Space inside the markers means it is not clearly emphasis.
    assert parse_blocks("** kalın değil **")[0].text == "** kalın değil **"


def test_parse_emphasis_across_joined_lines():
    blocks = parse_blocks("Bu **çok\nönemli** bir satır.")
    assert blocks[0].text == "Bu çok önemli bir satır."


def test_parse_turkish_letters_survive():
    blocks = parse_blocks("# Iğdır İli\n\nŞğçıöü harfleri ı İ ile.")
    assert blocks[0].text == "Iğdır İli"
    assert blocks[1].text == "Şğçıöü harfleri ı İ ile."


def test_read_page_replaces_lone_surrogates(tmp_path):
    body = '{"message": {"content": "Sa\\ud835bah oldu."}}'
    client, _ = _client(
        tmp_path, lambda request: httpx.Response(200, content=body, headers={"content-type": "application/json"})
    )
    page = client.read_page(_image(tmp_path), page=1)
    assert page.blocks == [Block("paragraph", "Sa\ufffdbah oldu.")]


def test_read_page_only_a_roman_numeral_is_a_heading(tmp_path):
    client, _ = _client(tmp_path, _chat_handler("I"))
    page = client.read_page(_image(tmp_path), page=5)
    assert page.blocks == [Block("heading", "I", 1)]
    assert page.printed_page == ""


def test_read_page_top_number_is_marked(tmp_path):
    client, _ = _client(tmp_path, _chat_handler("7\n\nBölüm metni burada."))
    page = client.read_page(_image(tmp_path), page=5)
    assert page.printed_page == "7"
    assert page.printed_page_at_top
    assert page.blocks == [Block("paragraph", "Bölüm metni burada.")]


def test_read_page_bottom_number_is_not_marked_as_top(tmp_path):
    client, _ = _client(tmp_path, _chat_handler("Son cümle.\n\n23"))
    assert not client.read_page(_image(tmp_path), page=9).printed_page_at_top


def test_printed_page_flag_survives_json_and_old_files_load():
    page = PageText(3, "glm", [Block("paragraph", "x")], printed_page="7", printed_page_at_top=True)
    assert PageText.from_dict(page.to_dict()) == page
    old = page.to_dict()
    del old["printed_page_at_top"]
    assert PageText.from_dict(old).printed_page_at_top is False


def test_single_dash_line_is_dialogue_with_its_dash():
    assert parse_blocks("- Nereye gidiyorsun?") == [Block("paragraph", "- Nereye gidiyorsun?")]


def test_two_dash_lines_are_dialogue():
    assert parse_blocks("- Gel.\n- Gelmem.") == [
        Block("paragraph", "- Gel."),
        Block("paragraph", "- Gelmem."),
    ]


def test_three_dash_lines_ending_in_punctuation_are_dialogue():
    blocks = parse_blocks("- Gel.\n- Gelmem!\n- Neden?")
    assert [b.type for b in blocks] == ["paragraph", "paragraph", "paragraph"]
