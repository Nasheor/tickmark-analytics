"""Pre-registration (acceptance criterion 3): the committed hashes match the files, and the commits that
registered them precede every commit of the archive read-out code."""
import hashlib
import json
import subprocess

import pytest


def _git(repo_root, *args):
    r = subprocess.run(["git", *args], cwd=repo_root, capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip("not a git checkout")
    return r.stdout


def test_hashes_match_the_files(repo_root):
    h = json.loads((repo_root / "results" / "preregistration_hash.json").read_text(encoding="utf-8"))
    assert hashlib.sha256((repo_root / h["file"]).read_bytes()).hexdigest() == h["sha256"]
    for a in h["amendments"]:
        assert hashlib.sha256((repo_root / a["file"]).read_bytes()).hexdigest() == a["sha256"]


def test_registration_precedes_the_readout_code(repo_root):
    order = _git(repo_root, "log", "--reverse", "--format=%H").split()
    first_hash = _git(repo_root, "log", "--reverse", "--format=%H", "--", "results/preregistration_hash.json").split()
    first_v1 = _git(repo_root, "log", "--reverse", "--format=%H", "--", "experiments/preregistration.md").split()
    first_a1 = _git(repo_root, "log", "--reverse", "--format=%H", "--", "experiments/preregistration_amendment_1.md").split()
    code = _git(repo_root, "log", "--reverse", "--format=%H", "--", "src/tickmark_analytics/upworthy.py").split()
    assert first_hash and first_v1 and first_a1 and code
    reg = max(order.index(first_v1[0]), order.index(first_a1[0]))
    assert all(order.index(c) > reg for c in code)
    assert order.index(first_hash[0]) <= order.index(first_v1[0])


def test_version_1_never_edited(repo_root):
    commits = _git(repo_root, "log", "--format=%H", "--", "experiments/preregistration.md").split()
    assert len(commits) == 1
