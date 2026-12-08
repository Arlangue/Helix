"""Build the static Helix demo payload from synthetic genotypes.

The demo profile is assembled from public reference alleles and the synthetic
Food fixture. No provider archive or personal genotype is read. The generated
JSON contains only synthetic calls and reference annotations.

The annotated calls are padded with synthetic rsIDs above the dbSNP range so the
report has the marker scale of a real consumer array (about 600k calls) while
every finding still comes from the curated synthetic set. The padding calls
cannot match a SNPedia page, they are only counted as unmatched, and the
serialized payload stays the size of the annotated findings.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import server

FIXTURE = ROOT / "tests" / "fixtures" / "demo-profile.txt"
OUTPUT = ROOT / "data" / "demo-profile.json"
TOP500 = ROOT / "data" / "snpedia_top500.json"
ORIGINS = ROOT / "data" / "origins.json"
FOOD_FIXTURE = ROOT / "tests" / "fixtures" / "food-panel.txt"

DEFAULT_MARKERS = 600_000
PADDING_BASE = 9_000_000_000
PADDING_SEED = 20_261_208
ALLELES = "ACGT"


def load_calls() -> dict[str, tuple[str, str]]:
    calls: dict[str, tuple[str, str]] = {}

    panel = json.loads(ORIGINS.read_text(encoding="utf-8"))
    for marker in panel["markers"]:
        frequencies = marker.get("frequencies") or {}
        allele = marker["alleles"][0] if frequencies.get("EUR", 0) >= 0.5 else marker["alleles"][1]
        calls[marker["rsid"]] = tuple(sorted((allele, allele)))

    food_calls, _ = server.parse_raw_calls(FOOD_FIXTURE)
    for rsid, call in food_calls.items():
        calls.setdefault(rsid, call)

    for item in json.loads(TOP500.read_text(encoding="utf-8")):
        rsid = str(item.get("rsid", "")).lower()
        alleles = item.get("alleles") or []
        if not re.fullmatch(r"rs\d+", rsid) or len(alleles) != 2:
            continue
        if any(allele not in "ACGT" for allele in alleles):
            continue
        calls.setdefault(rsid, tuple(sorted(alleles)))

    return calls


def padding_calls(count: int) -> dict[str, tuple[str, str]]:
    """Synthetic calls above the dbSNP range, so none can match SNPedia."""
    rng = random.Random(PADDING_SEED)
    calls: dict[str, tuple[str, str]] = {}
    for index in range(count):
        calls[f"rs{PADDING_BASE + index}"] = tuple(sorted((rng.choice(ALLELES), rng.choice(ALLELES))))
    return calls


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the synthetic Helix demo payload.")
    parser.add_argument(
        "--markers",
        type=int,
        default=DEFAULT_MARKERS,
        help=f"total synthetic calls to report, annotated plus padding (default {DEFAULT_MARKERS:,})",
    )
    args = parser.parse_args(argv)

    calls = load_calls()
    FIXTURE.write_text(
        "".join(f"{rsid} 1 0 {allele1} {allele2}\n" for rsid, (allele1, allele2) in sorted(calls.items())),
        encoding="utf-8",
    )
    parsed_calls, counts = server.parse_raw_calls(FIXTURE)
    if args.markers < len(parsed_calls):
        parser.error(f"--markers must be at least the {len(parsed_calls)} annotated synthetic calls")
    dense_calls = {**parsed_calls, **padding_calls(args.markers - len(parsed_calls))}
    dense_counts = {**counts, "inputMarkers": len(dense_calls), "inputRows": len(dense_calls)}
    result = server.analyze_calls(dense_calls, dense_counts)
    panel = server.load_origins_panel()
    origins = server.estimate_origins(dense_calls, panel) if panel else None
    report = {
        "summary": result["summary"],
        "dataset": {
            "name": "Synthetic demo profile",
            "format": "Synthetic raw DNA text",
            "sampleCount": 1,
            "markerCount": len(dense_calls),
        },
        "warnings": ["Synthetic demo data generated from public reference alleles; this is not a person."],
        "origins": origins,
    }
    payload = {
        "note": "Synthetic demo profile. No DNA was uploaded and no real person is represented.",
        "report": report,
        "findings": result["findings"],
    }
    OUTPUT.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    print(f"calls={len(dense_calls)} findings={len(result['findings'])}")
    print(f"unmatched={result['summary']['unmatchedCalls']}")
    print(f"origins available={bool(origins and origins.get('available'))} used={origins.get('coverage', {}).get('used') if origins else 0}")
    print(f"wrote {OUTPUT.relative_to(ROOT)} ({OUTPUT.stat().st_size} bytes)")
    print(f"wrote {FIXTURE.relative_to(ROOT)} ({FIXTURE.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
