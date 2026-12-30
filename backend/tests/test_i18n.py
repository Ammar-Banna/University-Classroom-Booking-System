"""Every Arabic string must have an English version, on the pages and in the API."""

import json
import re
import string
from html.parser import HTMLParser
from pathlib import Path

from classroom_booking.i18n import ENGLISH

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
ARABIC = re.compile(r"[\u0600-\u06ff]")
PAGES = sorted(FRONTEND.glob("*.html"))
SCRIPTS = [p for p in sorted((FRONTEND / "js").glob("*.js")) if p.name != "i18n.js"]

_SOURCE = (FRONTEND / "js" / "i18n.js").read_text(encoding="utf-8")
EN = json.loads(re.search(r"/\* EN-BEGIN[^*]*\*/(.*)/\* EN-END \*/", _SOURCE, re.S).group(1))


class _PageText(HTMLParser):
    """Collect what translateDocument() in i18n.js looks up."""

    def __init__(self):
        super().__init__()
        self.found, self.in_title, self.skip_depth = set(), False, 0

    def _add(self, text):
        text = " ".join(text.split())
        if ARABIC.search(text):
            self.found.add(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "article" and "data-lang" in attrs:
            self.skip_depth = 1  # written in both languages
        self.in_title = tag == "title"
        for name in ("title", "aria-label", "placeholder", "alt", "content"):
            self._add(attrs.get(name) or "")

    def handle_endtag(self, tag):
        if tag == "article":
            self.skip_depth = 0
        self.in_title = False

    def handle_data(self, data):
        if not self.skip_depth:
            for part in data.split(" | ") if self.in_title else [data]:
                self._add(part)


def _page_strings():
    found = set()
    for page in PAGES:
        parser = _PageText()
        parser.feed(page.read_text(encoding="utf-8"))
        found |= parser.found
    return found


def _script_strings():
    found = set()
    for script in SCRIPTS:
        found |= set(re.findall(r"\bt\(\s*'([^']+)'", script.read_text(encoding="utf-8")))
    return found


def _placeholders(text):
    return {field for _, field, _, _ in string.Formatter().parse(text) if field}


def test_every_page_and_script_string_has_an_english_version():
    assert (_page_strings() | _script_strings()) - set(EN) == set()


def test_no_unused_translations():
    assert set(EN) - _page_strings() - _script_strings() == set()


def test_scripts_have_no_arabic_outside_t():
    allowed = {"٠-٩", "٠١٢٣٤٥٦٧٨٩", "العربية", "بعد"}  # digits, language name, server-message pattern
    for script in SCRIPTS:
        code = re.sub(r"/\*.*?\*/|(?m:^\s*//.*$)", "", script.read_text(encoding="utf-8"), flags=re.S)
        code = re.sub(r"\bt\(\s*'[^']+'", "", code)
        leftovers = {w for w in re.findall(r"[\u0600-\u06ff]+(?:-[\u0600-\u06ff]+)?", code)}
        assert leftovers <= allowed, f"{script.name}: {leftovers - allowed}"


def test_english_versions_are_english_and_keep_placeholders():
    for source, english in {**EN, **ENGLISH}.items():
        assert not ARABIC.search(english), english
        assert _placeholders(source) == _placeholders(english), source


def test_every_page_loads_i18n_before_other_scripts():
    for page in PAGES:
        scripts = re.findall(r'<script src="js/([\w-]+\.js)', page.read_text(encoding="utf-8"))
        assert scripts[0] == "i18n.js", page.name


def test_every_api_message_has_an_english_version():
    package = ROOT / "backend" / "classroom_booking"
    data_files = {"i18n.py", "scheduling.py", "seed_data.py"}  # hold Arabic that is not a message
    used = set()
    for path in package.rglob("*.py"):
        if path.name in data_files:
            continue
        name, source = path.name, path.read_text(encoding="utf-8")
        source = re.sub(r'"\n\s*"', "", source)  # join implicit string concatenation
        literals = {s for s in re.findall(r'"([^"\n]*)"', source) if ARABIC.search(s)}
        wrapped = set(re.findall(r'\b_\(\s*"([^"\n]*)"', source))
        assert literals <= wrapped, f"{name}: untranslated {literals - wrapped}"
        used |= literals
    assert used <= set(ENGLISH), used - set(ENGLISH)


def test_api_answers_in_the_requested_language(client, teacher_headers):
    def error(**headers):
        return client.post("/api/auth/login", json={}, headers=headers).get_json()["error"]

    assert error(**{"Accept-Language": "en"}) == "Enter your email and password"
    assert ARABIC.search(error(**{"Accept-Language": "ar"}))
    assert ARABIC.search(error())  # Arabic is the default
    assert ARABIC.search(error(**{"Accept-Language": "fr"}))

    week = client.get("/api/halls/1204/schedule", headers={**teacher_headers, "Accept-Language": "en"}).get_json()
    assert [d["name"] for d in week["days"]] == ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday"]
