"""Every user-facing server text that can reach the page is in server-en.js."""

import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS_PATH = ROOT / "src" / "pdf2epub" / "web" / "static" / "server-en.js"
JOBS = ROOT / "src" / "pdf2epub" / "web" / "jobs.py"
SERVER = ROOT / "src" / "pdf2epub" / "web" / "server.py"
SECRETS = ROOT / "src" / "pdf2epub" / "secrets.py"

TURKISH_LETTERS = "çğıöşüÇĞİÖŞÜâîû"

EXCLUDED = {
    "No Ember API key found. Store it with:\n  ": "internal English MissingKey text, replaced by _MISSING_KEY_MESSAGE in user_message before it reaches the page",
    "a Secret cannot be serialized": "programming error, never sent",
}


def _visit(node, found, where):
    if isinstance(node, ast.JoinedStr):
        parts = [v.value for v in node.values if isinstance(v, ast.Constant) and isinstance(v.value, str)]
        found.append(("fstring", max(parts, key=len) if parts else "", where))
        for value in node.values:
            if isinstance(value, ast.FormattedValue):
                _visit(value.value, found, where)
        return
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        found.append(("plain", node.value, where))
        return
    for child in ast.iter_child_nodes(node):
        _visit(child, found, where)


def _collected():
    found = []
    for path in (JOBS, SERVER, SECRETS):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in ("_INTERRUPTED", "_MISSING_KEY_MESSAGE") for t in node.targets):
                _visit(node.value, found, f"{path.name}:{node.lineno}")
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id in ("_INTERRUPTED", "_MISSING_KEY_MESSAGE"):
                _visit(node.value, found, f"{path.name}:{node.lineno}")
        for node in ast.walk(tree):
            if isinstance(node, ast.Raise) and node.exc is not None:
                _visit(node.exc, found, f"{path.name}:{node.lineno}")
            if path == SERVER and isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "_error":
                for arg in node.args:
                    _visit(arg, found, f"{path.name}:{node.lineno}")
            if path == SERVER and isinstance(node, ast.Dict):
                for key, value in zip(node.keys, node.values):
                    if isinstance(key, ast.Constant) and key.value == "error":
                        _visit(value, found, f"{path.name}:{node.lineno}")
            if path == JOBS and isinstance(node, ast.FunctionDef) and node.name == "user_message":
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Return) and sub.value is not None:
                        _visit(sub.value, found, f"{path.name}:{sub.lineno}")
    seen = {}
    for kind, text, where in found:
        seen.setdefault((kind, text), where)
    return [(kind, text, where) for (kind, text), where in seen.items()]


def _js_literals(text):
    literals = []
    i = 0
    while i < len(text):
        if text[i] != '"':
            i += 1
            continue
        j = i + 1
        while j < len(text):
            if text[j] == "\\":
                j += 2
                continue
            if text[j] == '"':
                break
            j += 1
        if j >= len(text):
            break
        try:
            literals.append(json.loads(text[i : j + 1]))
        except ValueError:
            pass
        i = j + 1
    return literals


def test_server_texts_present_in_server_en():
    text = JS_PATH.read_text(encoding="utf-8")
    literals = _js_literals(text)
    literal_set = set(literals)
    unescaped = text.replace("\\", "")
    missing = []
    for kind, value, where in _collected():
        if value in EXCLUDED:
            continue
        if " " not in value and not any(c in TURKISH_LETTERS for c in value):
            continue
        if kind == "plain":
            if value not in literal_set:
                missing.append(value)
        elif value not in unescaped:
            missing.append(value)
    assert not missing, "Texts missing from server-en.js: " + repr(missing)
