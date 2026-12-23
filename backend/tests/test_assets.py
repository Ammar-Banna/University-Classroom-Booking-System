"""Frontend asset links must carry a content hash, so a deploy reaches phones at once."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _stamper():
    spec = importlib.util.spec_from_file_location("stamp_assets", ROOT / "tools" / "stamp_assets.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_css_and_js_link_is_stamped_with_current_hash():
    stamper = _stamper()
    assert stamper.stale_pages() == [], "run: python tools/stamp_assets.py"


def test_every_local_asset_link_has_a_stamp():
    stamper = _stamper()
    for page in (ROOT / "frontend").glob("*.html"):
        text = page.read_text(encoding="utf-8")
        for match in stamper.ASSET_RE.finditer(text):
            assert "?v=" in match.group(0), f"{page.name}: {match.group(0)}"


def test_stamped_url_is_served(client):
    stamper = _stamper()
    response = client.get(f"/css/style.css?v={stamper.version('css/style.css')}")
    assert response.status_code == 200
    assert b".table-scroll" in response.data
