"""Tests for tools/pinax-provision.py."""

import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "pinax-provision.py"


def run(*args):
    return subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True)


def make_epub(path: Path) -> Path:
    """Minimal EPUB 3 with a title page, two chapters, and a footnote reference."""
    container = """<?xml version="1.0" encoding="utf-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="EPUB/content.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>"""
    opf = """<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:identifier id="uid">urn:uuid:0000</dc:identifier>
<dc:title>Sample Lore Book</dc:title>
<dc:creator>Sample Author</dc:creator>
<dc:language>en</dc:language>
</metadata>
<manifest>
<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
<item id="c1" href="ch1.xhtml" media-type="application/xhtml+xml"/>
<item id="c2" href="ch2.xhtml" media-type="application/xhtml+xml"/>
</manifest>
<spine>
<itemref idref="c1"/>
<itemref idref="c2"/>
</spine>
</package>"""
    ch1 = """<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>Chapter One</title><style>p{}</style></head>
<body><h1>Chapter One</h1><p>Sing, O muse<a epub:type="noteref" href="#n1"><sup>1</sup></a>, of the jar.</p><p>Hope stayed inside &amp; waited.</p></body></html>"""
    ch2 = """<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"><head><title>Chapter Two</title></head>
<body><h1>Chapter Two</h1><p>Καὶ δεύτερον — second chapter with UTF-8.</p></body></html>"""
    nav = """<html xmlns="http://www.w3.org/1999/xhtml"><body><nav><ol><li>x</li></ol></nav></body></html>"""
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", container)
        z.writestr("EPUB/content.opf", opf)
        z.writestr("EPUB/nav.xhtml", nav)
        z.writestr("EPUB/ch1.xhtml", ch1)
        z.writestr("EPUB/ch2.xhtml", ch2)
    return path


def test_prepare_epub_synthetic(tmp_path):
    epub = make_epub(tmp_path / "sample-lore-book.epub")
    out = tmp_path / "sample-lore-book.txt"
    r = run("--json", "prepare-epub", str(epub), "--out", str(out))
    assert r.returncode == 0, r.stderr
    info = json.loads(r.stdout)
    assert info["ok"] and info["chapters"] == 2
    meta = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
    assert meta["format"] == "pinax-book-v1"
    assert meta["title"] == "Sample Lore Book"
    assert meta["creator"] == "Sample Author"
    assert [c["title"] for c in meta["chapters"]] == ["Chapter One", "Chapter Two"]
    text = out.read_bytes()
    for c in meta["chapters"]:
        chunk = text[c["offset"]:c["offset"] + c["length"]].decode("utf-8")
        assert chunk.startswith(f"<<<CHAPTER {c['index']}>>>\n{c['title']}\n")
    last = meta["chapters"][-1]
    assert last["offset"] + last["length"] == len(text)
    body = text.decode("utf-8")
    assert "Hope stayed inside & waited." in body
    assert "<p>" not in body and "<sup>" not in body
    assert "muse1" not in body and "muse," in body
    assert "Καὶ δεύτερον" in body
    # heading is not duplicated under the chapter title line
    assert body.count("Chapter One") == 1


LORE = Path("/workspace/pinax-research/lore/homeric-hymns.epub")


@pytest.mark.skipif(not LORE.is_file(), reason="public lore EPUB not downloaded")
def test_prepare_epub_real_lore(tmp_path):
    out = tmp_path / "homeric-hymns.txt"
    r = run("prepare-epub", str(LORE), "--out", str(out))
    assert r.returncode == 0, r.stderr
    meta = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
    assert meta["title"] == "The Homeric Hymns"
    assert len(meta["chapters"]) >= 30
    text = out.read_bytes()
    assert all(text[c["offset"]:].startswith(b"<<<CHAPTER ") for c in meta["chapters"])


def test_prepare_epub_rejects_non_epub(tmp_path):
    bad = tmp_path / "bad.epub"
    bad.write_text("not a zip")
    r = run("--json", "prepare-epub", str(bad))
    assert r.returncode == 2
    assert json.loads(r.stdout)["ok"] is False


def test_config_dry_run_hides_password():
    r = run("--json", "config", "--ssid", "TestNet", "--password", "secretpw",
            "--hermes-url", "http://hermes.example.lan:9119", "--dry-run")
    assert r.returncode == 0, r.stderr
    data = json.loads(r.stdout)
    assert data["ok"] and data["dry_run"] and not data["sent"]
    assert data["config"]["password"] == "***"
    assert "secretpw" not in r.stdout
    assert data["serial_line"].startswith("PINAX_SET_CONFIG ")


def test_config_json_flag_after_subcommand(tmp_path):
    out = tmp_path / "pinax-config.json"
    r = run("config", "--ssid", "TestNet", "--hermes-url", "http://hermes.example.lan:9119",
            "--out", str(out), "--json")
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["written"] == str(out)
    saved = json.loads(out.read_text())
    assert saved["ssid"] == "TestNet" and saved["password"] == ""


@pytest.mark.parametrize("extra", [
    ["--hermes-url", "hermes.example.lan:9119"],
    ["--hermes-url", "ftp://hermes.example.lan"],
    ["--hermes-url", "http://user:pw@hermes.example.lan"],
    ["--hermes-url", "http://hermes.example.lan", "--ssid", ""],
    ["--hermes-url", "http://hermes.example.lan", "--password", "x" * 65],
])
def test_config_validation(extra):
    args = ["--json", "config", "--ssid", "TestNet", "--dry-run"]
    # later duplicate options override earlier ones
    r = run(*args, *extra)
    assert r.returncode == 2, r.stdout
    assert json.loads(r.stdout)["ok"] is False


def test_push_book_sd_primary_and_flash_fallback(tmp_path):
    epub = make_epub(tmp_path / "sample-lore-book.epub")
    out = tmp_path / "sample-lore-book.txt"
    assert run("prepare-epub", str(epub), "--out", str(out)).returncode == 0

    dest = tmp_path / "sd"
    r = run("--json", "push-book", str(out), "--dest", str(dest))
    assert r.returncode == 0, r.stderr
    data = json.loads(r.stdout)
    assert data["storage"] == "sd"
    assert data["device_dir"] == "/sdcard/books/sample-lore-book/"
    assert (dest / "books" / "sample-lore-book" / "sample-lore-book.txt").is_file()
    assert (dest / "books" / "sample-lore-book" / "sample-lore-book.json").is_file()

    r = run("--json", "push-book", str(out), "--storage", "flash", "--dry-run")
    data = json.loads(r.stdout)
    assert data["storage"] == "flash"
    assert data["device_dir"] == "/littlefs/books/sample-lore-book/"


def test_push_book_rejects_raw_epub(tmp_path):
    epub = make_epub(tmp_path / "sample.epub")
    r = run("--json", "push-book", str(epub))
    assert r.returncode == 2
    assert "prepare-epub" in json.loads(r.stdout)["error"]


def _forbidden():
    # Built from pieces so this test file does not itself contain the strings.
    names = ["ct" + "hugha", "bu" + "bo", "gl" + "aux", "ot" + "us", "ath" + "ena",
             "nyarl" + "athotep", "yog" + "-sothoth", "Pithos" + "-Music"]
    return names


def test_opsec_public_files():
    import re
    skip_dirs = {".git", ".pio", "build", "__pycache__"}
    home_re = re.compile(r"/home/(?!<user>)[A-Za-z0-9._-]+")
    ip_re = re.compile(r"\b(?:10\.\d+|192\.168\.(?!4\.1\b)\d+|172\.(?:1[6-9]|2\d|3[01])\.\d+|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d+)\.\d+\.\d+\b")
    problems = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or any(part in skip_dirs for part in path.parts):
            continue
        if path.suffix.lower() in {".png", ".jpg", ".epub", ".pdf", ".bin"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        # The public repository identity is allowed.
        text = text.replace("bu" + "bo.the.wise", "")
        low = text.lower()
        for name in _forbidden():
            if re.search(r"\b" + re.escape(name.lower()) + r"\b", low):
                problems.append(f"{path.relative_to(ROOT)}: forbidden name")
        if home_re.search(text):
            problems.append(f"{path.relative_to(ROOT)}: home path")
        if ip_re.search(text):
            problems.append(f"{path.relative_to(ROOT)}: private IP")
    assert not problems, problems
