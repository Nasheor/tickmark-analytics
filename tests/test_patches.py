"""Site patches (acceptance criteria 1 and 2).

The generator runs on stand-in files here. The committed patches are checked against the live files only
when TICKMARK_CRUSHER_CHECK=1 is set on Avinash's machine, so a test run never opens them by default.
"""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tickmark_analytics import patches

STANDINS = Path(__file__).parent / "fixtures" / "standins"
ALLOWED = {
    "e:/bots/tradingbots/crusher/public_dashboard/deploy/caddyfile",
    "e:/bots/tradingbots/crusher/public_dashboard/web/index.html",
    "e:/bots/tradingbots/crusher/public_dashboard/publisher.py",
}


def _patch_exe() -> str | None:
    for c in (shutil.which("patch"), r"C:\Program Files\Git\usr\bin\patch.exe"):
        if c and Path(c).exists():
            return c
    return None


def _apply(patch_file: Path, root: Path, dry: bool) -> subprocess.CompletedProcess:
    exe = _patch_exe()
    if exe is None:
        pytest.skip("GNU patch not found")
    args = [exe, "-p1", "--binary", "--forward", "--batch", "-d", str(root), "-i", str(patch_file)]
    if dry:
        args.insert(1, "--dry-run")
    return subprocess.run(args, capture_output=True, text=True)


def _copy_standins(tmp: Path, crlf: bool = False, no_final_newline: bool = False) -> Path:
    root = tmp / "public_dashboard"
    for rel in ("deploy/Caddyfile", "web/index.html"):
        text = (STANDINS / rel).read_bytes().decode("utf-8")
        if crlf:
            text = text.replace("\n", "\r\n")
        if no_final_newline:
            text = text.rstrip("\r\n")
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(text.encode("utf-8"))
    return root


@pytest.mark.parametrize("crlf,no_nl", [(False, False), (True, False), (False, True)])
def test_generated_patches_apply_cleanly_to_standins(tmp_path, crlf, no_nl):
    root = _copy_standins(tmp_path, crlf, no_nl)
    out = tmp_path / "out"
    patches.write(out, root / "deploy" / "Caddyfile", root / "web" / "index.html")
    for name in ("Caddyfile.patch", "index.html.patch"):
        r = _apply(out / name, root, dry=True)
        assert r.returncode == 0, r.stdout + r.stderr
        assert "FAILED" not in r.stdout and "offset" not in r.stdout.lower() and "fuzz" not in r.stdout.lower()
    for name in ("Caddyfile.patch", "index.html.patch"):
        assert _apply(out / name, root, dry=False).returncode == 0
    caddy = (root / "deploy" / "Caddyfile").read_bytes().decode("utf-8")
    html = (root / "web" / "index.html").read_bytes().decode("utf-8")
    assert "script-src 'self' https://static.cloudflareinsights.com;" in caddy
    assert "connect-src 'self' https://cloudflareinsights.com;" in caddy
    head = html.split("</head>")[0]
    assert patches.BEACON_TAG in head
    assert ("\r\n" in html) == crlf


def test_patch_text_policy_names_both_hosts(tmp_path):
    root = _copy_standins(tmp_path)
    parts = patches.build(root / "deploy" / "Caddyfile", root / "web" / "index.html")
    added = [ln for ln in parts["Caddyfile.patch"].splitlines() if ln.startswith("+") and not ln.startswith("+++")]
    policy = [ln for ln in added if "Content-Security-Policy" in ln]
    assert policy and all(patches.SCRIPT_HOST in ln and patches.REPORT_HOST in ln for ln in policy)
    assert patches.TOKEN_PLACEHOLDER in parts["index.html.patch"]


def test_generator_refuses_unexpected_shapes():
    with pytest.raises(patches.PatchError):
        patches.add_beacon("<html><body></body></html>")
    with pytest.raises(patches.PatchError):
        patches.add_csp_hosts('h {\n header Content-Security-Policy "default-src \'self\'"\n}\n')
    with pytest.raises(patches.PatchError):
        patches.add_beacon(patches.add_beacon("<html>\n<head>\n</head>\n</html>\n"))


def test_committed_patches_name_both_hosts(repo_root):
    p = repo_root / "patches" / "Caddyfile.patch"
    if not p.exists():
        pytest.skip("patches not generated yet (see patches/README.md)")
    added = [ln for ln in p.read_text(encoding="utf-8").splitlines() if ln.startswith("+") and "Content-Security-Policy" in ln]
    assert added and all(patches.SCRIPT_HOST in ln and patches.REPORT_HOST in ln for ln in added)


@pytest.mark.skipif(os.environ.get("TICKMARK_CRUSHER_CHECK") != "1", reason="live-file check runs only with TICKMARK_CRUSHER_CHECK=1")
def test_committed_patches_apply_to_the_live_files(repo_root, tmp_path):
    if not (patches.CADDYFILE.exists() and patches.INDEX_HTML.exists()):
        pytest.skip("drive with the site files not available")
    root = tmp_path / "public_dashboard"
    for src, rel in ((patches.CADDYFILE, "deploy/Caddyfile"), (patches.INDEX_HTML, "web/index.html")):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(src.read_bytes())
    for name in ("Caddyfile.patch", "index.html.patch"):
        r = _apply(repo_root / "patches" / name, root, dry=True)
        assert r.returncode == 0, r.stdout + r.stderr


def test_source_names_only_the_three_allowed_files(repo_root):
    pat = re.compile(r"[Ee]:(?:\\\\|\\|/)+Bots[^\s\"')\]]*")
    bad = []
    for folder in ("src", "tests"):
        for f in (repo_root / folder).rglob("*.py"):
            for m in pat.finditer(f.read_text(encoding="utf-8")):
                norm = re.sub(r"[\\/]+", "/", m.group(0)).lower()
                if norm not in ALLOWED:
                    bad.append(f"{f.name}: {m.group(0)}")
    assert not bad, bad


def test_nothing_writes_under_the_drive(repo_root):
    text = (repo_root / "src" / "tickmark_analytics" / "patches.py").read_text(encoding="utf-8")
    assert "CADDYFILE.write" not in text and "INDEX_HTML.write" not in text
    assert "out_dir: Path = PATCH_DIR" in text
