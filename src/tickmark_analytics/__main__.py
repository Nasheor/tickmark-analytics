"""Command line entry point.

    python -m tickmark_analytics smoke        fixtures, metrics, dashboard, boundary, a 200-test archive sample
                                              with 200 replicates, the fixture read-out, and the README (under 10 minutes)
    python -m tickmark_analytics full         the archive proof on every eligible test with 2,000 replicates
    python -m tickmark_analytics readout --fixture
    python -m tickmark_analytics traffic      read-only analytics API, writes results/traffic.json
    python -m tickmark_analytics dashboard --fixture | --docs-dir <folder>
    python -m tickmark_analytics patches      reads the two site files (read-only) and writes patches/
    python -m tickmark_analytics readme       regenerate README.md from results/

The smoke run writes ``results/smoke.json`` and ``results/readme_numbers.json``. No file it writes carries
a timestamp, so a smoke run leaves a clean tree.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results"


def _dump(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(obj, indent=2, ensure_ascii=False) + "\n")


def design() -> dict:
    from . import power

    d = power.design(power.P0_PLANNING).to_dict()
    d["p0_note"] = "planning value, replaced by the 14-day beacon measurement before the test starts"
    d["metric"] = "share of visits that reach the trades view"
    _dump(RESULTS / "design.json", d)
    return d


def metric_tree() -> dict:
    import datetime as dt

    from . import fixtures, metrics

    docs = fixtures.load()
    now = dt.datetime.fromisoformat(fixtures.NOW.replace("Z", "+00:00"))
    rows = metrics.evaluate(docs, "all", metrics.SINCE_LIVE, now, None)
    out = {"source": "fixture documents, synthetic, all book since live_since", "metrics_yaml_sha256": metrics.definitions_sha256(),
           "metrics": rows}
    _dump(RESULTS / "metric_tree.json", out)
    return out


def full(out_dir: Path = RESULTS, sample: int | None = None, reps: int = 2000) -> dict:
    from . import upworthy

    res = upworthy.run_all(upworthy.Settings(sample_tests=sample, calibration_reps=reps, power_reps=reps))
    for name, obj in res.items():
        _dump(out_dir / f"{name}.json", obj)
    return res


def smoke() -> int:
    from . import boundary, dashboard, fixtures, readme, readout

    fixtures.write()
    b = boundary.lan_demets_obf(5, 0.05)
    design()
    metric_tree()
    dashboard.run(fixture=True)
    readout.run()
    res = full(RESULTS / "smoke", sample=200, reps=200)
    if not (RESULTS / "upworthy_readout.json").exists():
        full()
    if not (RESULTS / "traffic.json").exists():
        from . import traffic

        traffic.run()
    numbers = readme.write()
    _dump(RESULTS / "smoke.json", {
        "smoke_ok": "yes",
        "boundary": [round(float(x), 4) for x in b],
        "sample_tests": res["upworthy_readout"]["summary"]["tests_analysed"],
        "sample_false_positive_rate": res["calibration"]["false_positive_rate"],
        "sample_detection_rate": res["power"]["detection_rate"],
        "readme_numbers": len(numbers),
    })
    print("smoke ok")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="tickmark_analytics")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("smoke", help="short reproducible run that regenerates results/ and the README")
    sub.add_parser("full", help="archive proof on every eligible test with 2,000 replicates")
    r = sub.add_parser("readout", help="the read-out memo")
    r.add_argument("--fixture", action="store_true", required=True)
    sub.add_parser("traffic", help="traffic statement from the read-only analytics API")
    d = sub.add_parser("dashboard", help="render site/dashboard.html")
    g = d.add_mutually_exclusive_group(required=True)
    g.add_argument("--fixture", action="store_true")
    g.add_argument("--docs-dir", type=Path)
    sub.add_parser("patches", help="generate the two site patches from the files on disk")
    sub.add_parser("readme", help="regenerate README.md from results/")
    a = p.parse_args(argv)
    if a.cmd == "smoke":
        return smoke()
    if a.cmd == "full":
        full()
        from . import readme

        readme.write()
        return 0
    if a.cmd == "readout":
        from . import readout

        print(json.dumps(readout.run(), indent=2)[:2000])
        return 0
    if a.cmd == "traffic":
        from . import readme, traffic

        print(traffic.run()["statement"])
        readme.write()
        return 0
    if a.cmd == "dashboard":
        from . import dashboard

        print(dashboard.run(fixture=a.fixture, docs_dir=a.docs_dir))
        return 0
    if a.cmd == "patches":
        from . import patches

        for path in patches.write():
            print(path)
        return 0
    if a.cmd == "readme":
        from . import readme

        readme.write()
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
