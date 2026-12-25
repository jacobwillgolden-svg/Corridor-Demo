"""What the server sends of the built page: small, kept as long as it's true, and nothing that wasn't built."""

import base64
import gzip
import hashlib

import pytest
from fastapi.testclient import TestClient

from app import main

MODEL = b"glTF" * 5000
CODE = 'console.log("first")'


@pytest.fixture
def page(tmp_path, monkeypatch):
    assets = tmp_path / "dist" / "assets"
    assets.mkdir(parents=True)
    (tmp_path / "dist" / "index.html").write_text(f'<p>page</p><script type="module">{CODE}</script><script src="/assets/a.js"></script>')
    (assets / "globe-1a2b.glb").write_bytes(MODEL)
    (assets / "globe-1a2b.glb.br").write_bytes(b"smallest")
    (assets / "globe-1a2b.glb.gz").write_bytes(gzip.compress(MODEL))
    (assets / "text-3c4d.woff2").write_bytes(b"letters")
    monkeypatch.setattr(main, "FRONTEND_DIST", tmp_path / "dist")
    return TestClient(main.create_app())


def test_files_go_out_as_small_as_the_browser_takes_them(page):
    small = page.get("/assets/globe-1a2b.glb", headers={"Accept-Encoding": "gzip"})
    assert small.headers["content-encoding"] == "gzip" and int(small.headers["content-length"]) < 1000
    assert small.content == MODEL and small.headers["content-type"] == "model/gltf-binary"
    with page.stream("GET", "/assets/globe-1a2b.glb", headers={"Accept-Encoding": "gzip, deflate, br"}) as smallest:
        assert smallest.headers["content-encoding"] == "br" and b"".join(smallest.iter_raw()) == b"smallest"
    refused = page.get("/assets/globe-1a2b.glb", headers={"Accept-Encoding": "br;q=0, GZIP;q=0.5"})
    assert refused.headers["content-encoding"] == "gzip"
    plain = page.get("/assets/globe-1a2b.glb", headers={"Accept-Encoding": "identity"})
    assert "content-encoding" not in plain.headers and plain.content == MODEL
    assert {one.headers["vary"] for one in (small, smallest, plain)} == {"Accept-Encoding"}
    assert "'wasm-unsafe-eval'" in small.headers["content-security-policy"], "the models' decoder is WebAssembly"


def test_the_squeezed_copies_have_no_address_of_their_own(page):
    assert page.get("/assets/globe-1a2b.glb.br").status_code == 404
    assert page.get("/assets/globe-1a2b.glb.gz").status_code == 404


def test_a_file_with_a_hash_in_its_name_is_kept_for_a_year(page):
    for name in ("globe-1a2b.glb", "text-3c4d.woff2"):
        assert page.get(f"/assets/{name}").headers["cache-control"] == "public, max-age=31536000, immutable"
    assert page.get("/assets/text-3c4d.woff2").headers["content-type"] == "font/woff2"


def test_the_page_is_asked_for_each_time_and_sent_only_when_it_changed(page):
    first = page.get("/")
    assert first.headers["cache-control"] == "no-cache"
    again = page.get("/", headers={"If-None-Match": first.headers["etag"]})
    assert again.status_code == 304 and again.content == b""
    assert again.headers["etag"] == first.headers["etag"] and again.headers["cache-control"] == "no-cache"
    assert page.get("/any/page", headers={"If-None-Match": 'W/"another"'}).text == first.text


def test_the_page_s_own_first_lines_of_script_may_run_and_no_others(page):
    policy = page.get("/").headers["content-security-policy"]
    scripts = next(part for part in policy.split(";") if part.strip().startswith("script-src"))
    assert f"'sha256-{base64.b64encode(hashlib.sha256(CODE.encode()).digest()).decode()}'" in scripts
    assert scripts.count("'sha256-") == 1 and "'unsafe-inline'" not in scripts
