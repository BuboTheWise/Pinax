#!/usr/bin/env python3
"""pinax-provision: zero-cloud USB-C provisioning and book preparation for Pinax.

Standard library only. pyserial is optional and needed only to write to a serial port.

Commands:
  config        Build the zero-cloud device configuration and send it over USB-C serial
                as one line: PINAX_SET_CONFIG {json}
  prepare-epub  Strip an EPUB 3 (or EPUB 2) into a chapter-indexed UTF-8 text file plus
                a pinax-book-v1 JSON sidecar.
  push-book     Stage a prepared book (or .txt/.md) in the device library layout:
                books/<slug>/ under microSD (primary) or internal flash (fallback).

Add --json before or after the command for machine-readable output.
Secrets are never printed.
"""

from __future__ import annotations

import argparse
import html
import json
import posixpath
import re
import shutil
import sys
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse
from xml.etree import ElementTree

SERIAL_PREFIX = "PINAX_SET_CONFIG "
DEFAULT_BAUD = 115200
SD_BOOKS_DIR = "/sdcard/books"
FLASH_BOOKS_DIR = "/littlefs/books"
PREPARED_FORMAT = "pinax-book-v1"


class ProvisionError(Exception):
    pass


# ---------------------------------------------------------------- config

def build_config(ssid, password, hermes_url, api_url=None, device_name=None, timezone=None):
    if not ssid or not ssid.strip():
        raise ProvisionError("ssid is required")
    if len(ssid.encode("utf-8")) > 32:
        raise ProvisionError("ssid must be at most 32 bytes")
    if password is not None and len(password) > 64:
        raise ProvisionError("password must be at most 64 characters")
    for label, url in (("hermes-url", hermes_url), ("api-url", api_url)):
        if url is None:
            continue
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ProvisionError(f"{label} must be an http:// or https:// URL")
        if parsed.username or parsed.password:
            raise ProvisionError(f"{label} must not embed credentials")
    if not hermes_url:
        raise ProvisionError("hermes-url is required")
    cfg = {"ssid": ssid, "password": password or "", "hermes_url": hermes_url.rstrip("/")}
    if api_url:
        cfg["api_url"] = api_url.rstrip("/")
    if device_name:
        cfg["device_name"] = device_name
    if timezone:
        cfg["timezone"] = timezone
    return cfg


def redacted(cfg):
    out = dict(cfg)
    if out.get("password"):
        out["password"] = "***"
    return out


def serial_line(cfg):
    return SERIAL_PREFIX + json.dumps(cfg, separators=(",", ":"), ensure_ascii=False)


def send_serial(port, line, baud=DEFAULT_BAUD, timeout=5.0):
    try:
        import serial  # type: ignore
    except ImportError as exc:
        raise ProvisionError("pyserial is not installed; use --dry-run or --out to write pinax-config.json") from exc
    with serial.Serial(port, baud, timeout=timeout) as ser:
        ser.write((line + "\n").encode("utf-8"))
        ser.flush()
        reply = ser.readline().decode("utf-8", "replace").strip()
    return reply


def cmd_config(args):
    cfg = build_config(args.ssid, args.password, args.hermes_url, args.api_url, args.device_name, args.timezone)
    line = serial_line(cfg)
    result = {"ok": True, "command": "config", "config": redacted(cfg), "sent": False}
    if args.out:
        Path(args.out).write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        result["written"] = str(args.out)
    if args.dry_run or not args.port:
        result["dry_run"] = True
        result["serial_line"] = SERIAL_PREFIX + json.dumps(redacted(cfg), separators=(",", ":"), ensure_ascii=False)
        if not args.port and not args.out and not args.dry_run:
            result["note"] = "no --port given; nothing sent"
    else:
        reply = send_serial(args.port, line, args.baud)
        result["sent"] = True
        result["port"] = args.port
        result["reply"] = reply
        result["ok"] = reply.startswith("PINAX_OK")
    emit(result, args.json, human_config)
    return 0 if result["ok"] else 1


def human_config(r):
    print("Pinax configuration (zero-cloud):")
    for k, v in r["config"].items():
        print(f"  {k}: {v}")
    if r.get("written"):
        print(f"Wrote {r['written']} (copy to microSD root as pinax-config.json to import)")
    if r.get("sent"):
        print(f"Sent over {r['port']}; device replied: {r.get('reply') or '(no reply)'}")
    else:
        print("Not sent. Serial line that would be sent (password hidden):")
        print("  " + r["serial_line"])
        if r.get("note"):
            print("  " + r["note"])


# ---------------------------------------------------------------- epub

CONTAINER_NS = {"c": "urn:oasis:names:tc:opendocument:xmlns:container"}
OPF_NS = {"o": "http://www.idpf.org/2007/opf", "dc": "http://purl.org/dc/elements/1.1/"}
BLOCK_TAGS = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "pre",
              "section", "article", "tr", "br", "hr", "header", "footer", "figure"}
SKIP_TAGS = {"script", "style", "head", "svg"}


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip = 0
        self.skip_note = 0
        self.title = None
        self.heading = None
        self._in_title = False
        self._in_heading = False
        self._heading_buf = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in SKIP_TAGS:
            self.skip += 1
            return
        epub_type = (a.get("epub:type") or "")
        cls = a.get("class") or ""
        if tag == "a" and ("noteref" in epub_type or "noteref" in cls.split()):
            self.skip_note += 1
            return
        if tag == "title":
            self._in_title = True
        if tag in ("h1", "h2", "h3") and self.heading is None:
            self._in_heading = True
            self._heading_buf = []
        if tag in BLOCK_TAGS:
            self.parts.append("\n")
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS:
            self.skip = max(0, self.skip - 1)
            return
        if tag == "a" and self.skip_note:
            self.skip_note -= 1
            return
        if tag == "title":
            self._in_title = False
        if tag in ("h1", "h2", "h3") and self._in_heading:
            self._in_heading = False
            self.heading = _clean_inline("".join(self._heading_buf))
        if tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_startendtag(self, tag, attrs):
        if tag in ("br", "hr"):
            self.parts.append("\n")

    def handle_data(self, data):
        if self.skip or self.skip_note:
            return
        if self._in_title and self.title is None:
            t = _clean_inline(data)
            if t:
                self.title = t
        if self._in_heading:
            self._heading_buf.append(data)
        self.parts.append(data)


def _clean_inline(s):
    return re.sub(r"\s+", " ", s.replace("\u00a0", " ")).strip()


def html_to_text(markup):
    p = _TextExtractor()
    p.feed(markup)
    p.close()
    text = html.unescape("".join(p.parts)).replace("\u00a0", " ")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.split("\n")]
    out = []
    for ln in lines:
        if ln:
            out.append(ln)
        elif out and out[-1] != "":
            out.append("")
    body = "\n\n".join(x for x in "\n".join(out).split("\n") if x is not None)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    body = re.sub(r" +([,.;:!?])", r"\1", body)
    title = p.heading or p.title
    # The chapter title is written as its own line by build_prepared; drop the
    # duplicate heading at the top of the body.
    if title and body.split("\n", 1)[0].strip() == title:
        body = body.split("\n", 1)[1].strip() if "\n" in body else ""
    return body, title


def slugify(name):
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return s[:48] or "book"


def _opf_path(z):
    try:
        root = ElementTree.fromstring(z.read("META-INF/container.xml"))
    except KeyError as exc:
        raise ProvisionError("not an EPUB: META-INF/container.xml missing") from exc
    rf = root.find(".//c:rootfile", CONTAINER_NS)
    if rf is None or not rf.get("full-path"):
        raise ProvisionError("EPUB container has no rootfile")
    return rf.get("full-path")


def read_epub(path):
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, FileNotFoundError) as exc:
        raise ProvisionError(f"cannot read EPUB: {exc}") from exc
    with z:
        opf_path = _opf_path(z)
        opf = ElementTree.fromstring(z.read(opf_path))
        base = posixpath.dirname(opf_path)

        def meta(tag):
            el = opf.find(f"o:metadata/dc:{tag}", OPF_NS)
            return _clean_inline(el.text) if el is not None and el.text else ""

        manifest = {}
        for item in opf.findall("o:manifest/o:item", OPF_NS):
            manifest[item.get("id")] = item
        spine = []
        for ref in opf.findall("o:spine/o:itemref", OPF_NS):
            item = manifest.get(ref.get("idref"))
            if item is None:
                continue
            if ref.get("linear", "yes") == "no":
                continue
            mt = item.get("media-type", "")
            if "html" not in mt:
                continue
            href = item.get("href", "").split("#")[0]
            spine.append(posixpath.normpath(posixpath.join(base, href)))
        if not spine:
            raise ProvisionError("EPUB spine has no readable documents")
        chapters = []
        for doc in spine:
            try:
                markup = z.read(doc).decode("utf-8", "replace")
            except KeyError:
                continue
            body, heading = html_to_text(markup)
            if not body:
                continue
            chapters.append({"title": heading or posixpath.basename(doc), "text": body, "source": doc})
        return {
            "title": meta("title") or Path(path).stem,
            "creator": meta("creator"),
            "language": meta("language"),
            "chapters": chapters,
        }


def build_prepared(book, slug):
    pieces = []
    chapters = []
    offset = 0
    for n, ch in enumerate(book["chapters"]):
        block = f"<<<CHAPTER {n}>>>\n{ch['title']}\n\n{ch['text']}\n\n"
        data = block.encode("utf-8")
        chapters.append({"index": n, "title": ch["title"], "offset": offset, "length": len(data)})
        pieces.append(data)
        offset += len(data)
    text = b"".join(pieces)
    # length excludes the trailing separator so chapters tile the file exactly
    if chapters:
        chapters[-1]["length"] = len(text) - chapters[-1]["offset"]
    meta = {
        "format": PREPARED_FORMAT,
        "slug": slug,
        "title": book["title"],
        "creator": book["creator"],
        "language": book["language"],
        "text_file": f"{slug}.txt",
        "chapters": chapters,
    }
    return text, meta


def cmd_prepare_epub(args):
    src = Path(args.epub)
    slug = args.slug or slugify(src.stem)
    book = read_epub(src)
    text, meta = build_prepared(book, slug)
    out = Path(args.out) if args.out else src.with_suffix(".txt")
    if out.suffix.lower() != ".txt":
        out.mkdir(parents=True, exist_ok=True)
        out = out / f"{slug}.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    meta["text_file"] = out.name
    sidecar = out.with_suffix(".json")
    out.write_bytes(text)
    sidecar.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    result = {"ok": True, "command": "prepare-epub", "title": meta["title"], "slug": slug,
              "chapters": len(meta["chapters"]), "bytes": len(text),
              "text": str(out), "metadata": str(sidecar)}
    emit(result, args.json, lambda r: print(
        f"Prepared \"{r['title']}\": {r['chapters']} chapters, {r['bytes']} bytes\n  {r['text']}\n  {r['metadata']}"))
    return 0


# ---------------------------------------------------------------- push-book

def cmd_push_book(args):
    src = Path(args.book)
    if not src.is_file():
        raise ProvisionError(f"book not found: {src}")
    suffix = src.suffix.lower()
    files = []
    if suffix == ".epub":
        raise ProvisionError("prepare the EPUB first: pinax-provision.py prepare-epub <book.epub>")
    if suffix not in (".txt", ".md"):
        raise ProvisionError("book must be a prepared .txt, a .txt, or a .md file")
    sidecar = src.with_suffix(".json")
    slug = args.slug or slugify(src.stem)
    files.append(src)
    if sidecar.is_file():
        try:
            meta = json.loads(sidecar.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ProvisionError(f"invalid sidecar JSON: {exc}") from exc
        if meta.get("format") != PREPARED_FORMAT:
            raise ProvisionError(f"sidecar is not {PREPARED_FORMAT}")
        slug = args.slug or meta.get("slug") or slug
        files.append(sidecar)
    volume_dir = SD_BOOKS_DIR if args.storage == "sd" else FLASH_BOOKS_DIR
    device_dir = f"{volume_dir}/{slug}/"
    result = {"ok": True, "command": "push-book", "slug": slug, "storage": args.storage,
              "device_dir": device_dir, "files": [f.name for f in files], "staged": None}
    if args.dest:
        target = Path(args.dest) / "books" / slug
        if not args.dry_run:
            target.mkdir(parents=True, exist_ok=True)
            for f in files:
                shutil.copyfile(f, target / f.name)
        result["staged"] = str(target)
    if args.port and not args.dry_run:
        # Serial file transfer to the device is implemented with the firmware
        # provisioning handler; until then stage with --dest and copy to the card.
        raise ProvisionError("serial book transfer is not implemented yet; use --dest to stage files for the card")
    emit(result, args.json, lambda r: print(
        f"Book \"{r['slug']}\" -> {r['device_dir']} ({r['storage']} storage)\n"
        + (f"  staged at {r['staged']}\n" if r["staged"] else "")
        + "  files: " + ", ".join(r["files"])))
    return 0


# ---------------------------------------------------------------- cli

def emit(result, as_json, human):
    if as_json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        human(result)


def build_parser():
    parser = argparse.ArgumentParser(prog="pinax-provision.py", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--json", action="store_true", help="machine-readable JSON output")
    sub = parser.add_subparsers(dest="command", required=True)

    c = sub.add_parser("config", help="configure Wi-Fi and Hermes host over USB-C serial")
    c.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
    c.add_argument("--ssid", required=True)
    c.add_argument("--password", default="")
    c.add_argument("--hermes-url", required=True, help="e.g. http://<hermes-host>:9119")
    c.add_argument("--api-url", help="Hermes API server URL, e.g. http://<hermes-host>:8642")
    c.add_argument("--device-name")
    c.add_argument("--timezone")
    c.add_argument("--port", help="USB-C serial port, e.g. /dev/ttyACM0")
    c.add_argument("--baud", type=int, default=DEFAULT_BAUD)
    c.add_argument("--out", help="also write pinax-config.json to this path")
    c.add_argument("--dry-run", action="store_true", help="validate and print; do not open the serial port")
    c.set_defaults(func=cmd_config)

    e = sub.add_parser("prepare-epub", help="strip an EPUB into chapter-indexed text + JSON")
    e.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
    e.add_argument("epub")
    e.add_argument("--out", help="output .txt path, or a directory")
    e.add_argument("--slug", help="book slug (default: from file name)")
    e.set_defaults(func=cmd_prepare_epub)

    b = sub.add_parser("push-book", help="stage a book for /sdcard/books/ (or flash fallback)")
    b.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
    b.add_argument("book")
    b.add_argument("--storage", choices=("sd", "flash"), default="sd",
                   help="sd = /sdcard/books/ (primary, default); flash = /littlefs/books/ (fallback)")
    b.add_argument("--dest", help="stage into <dest>/books/<slug>/ on this computer")
    b.add_argument("--slug")
    b.add_argument("--port", help="USB-C serial port (serial transfer not implemented yet)")
    b.add_argument("--dry-run", action="store_true")
    b.set_defaults(func=cmd_push_book)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "json"):
        args.json = False
    try:
        return args.func(args)
    except ProvisionError as exc:
        if args.json:
            print(json.dumps({"ok": False, "command": args.command, "error": str(exc)}))
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
