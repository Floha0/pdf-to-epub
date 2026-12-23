import json
import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "pdf2epub" / "web" / "static"
TURKISH = set("ığşçöüİĞŞÇÖÜ")
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
DYNAMIC_IDS = {
    "key-status", "ollama-status", "upload-summary", "settings-summary",
    "progress-summary", "result-summary", "review-summary", "upload-info",
    "estimate-loading", "estimate-pages-info", "estimate-summary", "estimate-fresh",
    "estimate-cached", "review-estimate-loading", "review-estimate-pages-info",
    "review-estimate-summary", "review-estimate-fresh", "review-estimate-cached",
    "progress-text", "progress-status", "review-progress-text", "review-progress-status",
    "correction-counter", "correction-weak-summary", "correction-marks-summary",
    "review-marks", "rebuild-button", "previous-count", "review-form-summary-text",
    "start-warning-text", "running-other-text", "outdated-text", "unapplied-text",
    "estimate-cost", "estimate-seconds", "estimate-input", "estimate-output",
    "estimate-cache", "review-estimate-cost", "review-estimate-seconds",
    "review-estimate-input", "review-estimate-output", "review-estimate-cache",
    "elapsed-time", "remaining-time", "token-input", "token-output", "token-cache",
    "running-cost", "review-elapsed-time", "review-remaining-time",
    "review-token-input", "review-token-output", "review-token-cache",
    "review-running-cost", "result-pages", "result-rechecked", "result-words",
    "result-doubtful", "result-cost", "result-total-cost", "review-checked",
    "review-clean", "review-page-rate", "review-word-rate", "review-possible-errors",
    "review-failed", "key-message", "copy-message", "ollama-warning",
}


def decode(raw):
    return json.loads('"' + raw + '"')


def en_entries():
    source = (STATIC / "i18n.js").read_text(encoding="utf-8")
    start = source.index("const EN = {")
    end = source.index("\n};", start)
    body = source[start:end]
    pairs = re.findall(r'"((?:[^"\\]|\\.)*)"\s*:\s*"((?:[^"\\]|\\.)*)"', body)
    entries = [(decode(k), decode(v)) for k, v in pairs]
    return entries


def collapse(text):
    return re.sub(r"\s+", " ", text).strip()


class Node:
    def __init__(self, tag, attrs, ancestors):
        self.tag = tag
        self.attrs = dict(attrs)
        self.ancestors = ancestors
        self.direct = []
        self.children = 0


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.nodes = []

    def handle_starttag(self, tag, attrs):
        ancestors = list(self.stack)
        node = Node(tag, attrs, ancestors)
        if self.stack:
            self.stack[-1].children += 1
        self.nodes.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID and self.stack and self.stack[-1].tag == tag:
            self.stack.pop()

    def handle_data(self, data):
        if self.stack:
            self.stack[-1].direct.append(data)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break


def parse_page():
    parser = PageParser()
    parser.feed((STATIC / "index.html").read_text(encoding="utf-8"))
    return parser.nodes


def is_exempt(node):
    chain = node.ancestors + [node]
    for item in chain:
        if "opened-as-file" in item.attrs.get("class", "").split():
            return True
        if item.attrs.get("id") in DYNAMIC_IDS:
            return True
    return node.tag in {"script", "style", "title", "textarea"}


def html_keys_and_problems():
    keys = set()
    problems = []
    for node in parse_page():
        attrs = node.attrs
        if "data-i18n" in attrs:
            if node.children:
                problems.append("data-i18n element has child elements: " + node.tag)
            key = collapse("".join(node.direct))
            if key:
                keys.add(key)
        if "data-i18n-attr" in attrs:
            for name in attrs["data-i18n-attr"].split():
                value = attrs.get(name, "")
                if not value:
                    problems.append("data-i18n-attr names a missing attribute: " + name)
                keys.add(collapse(value))
        for name in attrs:
            if name.startswith("on"):
                problems.append("inline handler attribute: " + name)
        if node.tag == "style":
            problems.append("inline style element")
        if node.tag == "script" and "src" not in attrs:
            problems.append("inline script element")
        if "data-i18n" not in attrs and not is_exempt(node):
            text = collapse("".join(node.direct))
            if any(char in TURKISH for char in text):
                problems.append("unmarked Turkish text in <%s id=%s>: %s" % (node.tag, attrs.get("id", ""), text))
    return keys, problems


def app_t_keys():
    source = (STATIC / "app.js").read_text(encoding="utf-8")
    found = re.findall(r'(?<![\w$])t\s*\(\s*"((?:[^"\\]|\\.)*)"', source)
    return {decode(item) for item in found}, source


def test_page_texts():
    entries = en_entries()
    keys = [key for key, _ in entries]
    assert len(keys) == len(set(keys)), "duplicate EN keys"
    en = dict(entries)
    html_keys, problems = html_keys_and_problems()
    assert not problems, "\n".join(problems)
    app_keys, source = app_t_keys()
    used = html_keys | app_keys
    assert used == set(en), "missing=%r unused=%r" % (sorted(used - set(en))[:20], sorted(set(en) - used)[:20])
    for key, value in entries:
        assert set(re.findall(r"\{(\w+)\}", key)) == set(re.findall(r"\{(\w+)\}", value)), key
    blanked = re.sub(r'(?<![\w$])t\s*\(\s*"(?:[^"\\]|\\.)*"', 't("")', source)
    outside = []
    for match in re.finditer(r"'((?:[^'\\\n]|\\.)*)'|\"((?:[^\"\\\n]|\\.)*)\"", blanked):
        content = match.group(1) if match.group(1) is not None else match.group(2)
        if any(char in TURKISH for char in content):
            outside.append(content)
    assert not outside, outside[:20]
