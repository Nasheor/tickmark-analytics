"""Fixture read-out memo and README status (acceptance criterion 12)."""
import json

from tickmark_analytics import readme

MARKDOWN = ["README.md", "LICENCE_CHECK.md", "patches/README.md", "docs/metric_tree.md", "experiments/preregistration.md",
            "experiments/preregistration_amendment_1.md", "experiments/readout_template.md",
            "experiments/readout_fixture.md", "tests/fixtures/standins/README.md"]


def test_fixture_memo_is_labelled(repo_root):
    memo = (repo_root / "experiments" / "readout_fixture.md").read_text(encoding="utf-8")
    r = json.loads((repo_root / "results" / "readout_fixture.json").read_text(encoding="utf-8"))
    assert r["label"] == "fixture, not a live result"
    assert "fixture, not a live result" in memo.splitlines()[0]
    lo, hi = r["rci95_pp"]
    assert lo <= r["effect_pp"] <= hi
    assert r["decision"] in ("ship B", "keep A")
    if r["decision"] == "ship B":
        assert r["stop_reason"] == "efficacy boundary crossed" and r["z_cuped"] > 0


def test_readme_first_line_says_not_yet_run(repo_root):
    first = (repo_root / "README.md").read_text(encoding="utf-8").splitlines()[0]
    assert "not yet run" in first


def test_readme_is_generated_from_results(repo_root):
    text, _ = readme.render()
    assert (repo_root / "README.md").read_text(encoding="utf-8") == text


def test_no_semicolons_in_markdown(repo_root):
    bad = [m for m in MARKDOWN if ";" in (repo_root / m).read_text(encoding="utf-8")]
    assert not bad, bad


def test_ledger_spend_is_zero(repo_root):
    ledger = repo_root / "runs" / "spend.jsonl"
    total = 0.0
    if ledger.exists():
        total = sum(json.loads(x)["eur"] for x in ledger.read_text(encoding="utf-8").splitlines() if x.strip())
    assert total == 0.0
