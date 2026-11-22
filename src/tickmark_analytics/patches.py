"""Generate the two site patches: the Cloudflare Web Analytics beacon in the page head, and the
Content-Security-Policy hosts the beacon needs.

The patches are unified diffs against the files as they are on disk when this runs. The files are only
read, never written, and never copied into this repository. ``python -m tickmark_analytics patches``
writes ``patches/index.html.patch``, ``patches/Caddyfile.patch`` and ``patches/sources.json`` (the
sha256 of each file the diffs were made against). Apply them from the ``public_dashboard`` folder with
``patch -p1 --binary`` (``--binary`` keeps the file's own line endings on Windows).
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATCH_DIR = ROOT / "patches"

# The only two files this module opens. Both read-only.
CADDYFILE = Path(r"E:\Bots\TradingBots\Crusher\public_dashboard\deploy\Caddyfile")
INDEX_HTML = Path(r"E:\Bots\TradingBots\Crusher\public_dashboard\web\index.html")
REL = {"caddyfile": "deploy/Caddyfile", "index_html": "web/index.html"}

SCRIPT_HOST = "https://static.cloudflareinsights.com"
REPORT_HOST = "https://cloudflareinsights.com"
TOKEN_PLACEHOLDER = "CF_BEACON_TOKEN_PLACEHOLDER"
BEACON_TAG = (
    f'<script defer src="{SCRIPT_HOST}/beacon.min.js" '
    f"data-cf-beacon='{{\"token\": \"{TOKEN_PLACEHOLDER}\"}}'></script>"
)


class PatchError(RuntimeError):
    """The file does not have the shape the patch expects. Nothing is written."""


def _eol(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def add_beacon(html: str) -> str:
    """Insert the beacon tag on its own line just before ``</head>``, indented like the line above it."""
    if "cloudflareinsights.com/beacon.min.js" in html:
        raise PatchError("index.html already carries the beacon")
    lines = html.splitlines(keepends=True)
    idx = [i for i, ln in enumerate(lines) if "</head>" in ln.lower()]
    if len(idx) != 1:
        raise PatchError(f"expected exactly one </head>, found {len(idx)}")
    i = idx[0]
    if lines[i].strip().lower() != "</head>":
        raise PatchError("</head> shares its line with other markup, edit by hand")
    eol = _eol(html)
    above = lines[i - 1] if i > 0 else lines[i]
    indent = re.match(r"[ \t]*", above).group(0)
    lines.insert(i, f"{indent}{BEACON_TAG}{eol}")
    return "".join(lines)


def _add_host(policy_line: str, directive: str, host: str) -> str:
    pat = re.compile(rf"({directive}\s+'self')")
    if not pat.search(policy_line):
        raise PatchError(f"no \"{directive} 'self'\" in the policy line")
    return pat.sub(rf"\1 {host}", policy_line, count=1)


def add_csp_hosts(caddy: str) -> str:
    """Add the script host to ``script-src`` and the reporting host to ``connect-src`` on every policy line."""
    lines = caddy.splitlines(keepends=True)
    hits = 0
    for i, ln in enumerate(lines):
        if "content-security-policy" not in ln.lower():
            continue
        if SCRIPT_HOST in ln or REPORT_HOST in ln:
            raise PatchError("the policy already names a Cloudflare host")
        ln = _add_host(ln, "script-src", SCRIPT_HOST)
        ln = _add_host(ln, "connect-src", REPORT_HOST)
        lines[i] = ln
        hits += 1
    if hits == 0:
        raise PatchError("no Content-Security-Policy line found")
    return "".join(lines)


def unified_diff(before: str, after: str, rel: str) -> str:
    """Unified diff with a/ and b/ prefixes, keeping the file's own line endings."""
    a = before.splitlines(keepends=True)
    b = after.splitlines(keepends=True)
    out = []
    for line in difflib.unified_diff(a, b, fromfile=f"a/{rel}", tofile=f"b/{rel}", n=3):
        if line.startswith(("---", "+++", "@@")):
            out.append(line.rstrip("\r\n") + "\n")
        elif line.endswith("\n"):
            out.append(line)
        else:
            out.append(line + "\n\\ No newline at end of file\n")
    return "".join(out)


def _read(path: Path) -> str:
    with path.open("r", encoding="utf-8", newline="") as f:
        return f.read()


def build(caddyfile: Path = CADDYFILE, index_html: Path = INDEX_HTML) -> dict[str, str]:
    """Return the two diffs and the sha256 of the files they were made against."""
    caddy = _read(caddyfile)
    html = _read(index_html)
    return {
        "Caddyfile.patch": unified_diff(caddy, add_csp_hosts(caddy), REL["caddyfile"]),
        "index.html.patch": unified_diff(html, add_beacon(html), REL["index_html"]),
        "sources": json.dumps({
            REL["caddyfile"]: hashlib.sha256(caddy.encode("utf-8")).hexdigest(),
            REL["index_html"]: hashlib.sha256(html.encode("utf-8")).hexdigest(),
        }, indent=2) + "\n",
    }


def write(out_dir: Path = PATCH_DIR, caddyfile: Path = CADDYFILE, index_html: Path = INDEX_HTML) -> list[Path]:
    parts = build(caddyfile, index_html)
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, text in (("Caddyfile.patch", parts["Caddyfile.patch"]), ("index.html.patch", parts["index.html.patch"]),
                       ("sources.json", parts["sources"])):
        p = out_dir / name
        with p.open("w", encoding="utf-8", newline="") as f:
            f.write(text)
        written.append(p)
    return written
