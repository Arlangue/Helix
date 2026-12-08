"""Build the static Helix demo payload from synthetic genotypes.

The demo profile is assembled from public reference alleles and the synthetic
Food fixture. No provider archive or personal genotype is read. The generated
JSON contains only synthetic calls and reference annotations.
"""
from __future__ import annotations

import json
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


def main() -> int:
    calls = load_calls()
    FIXTURE.write_text(
        "".join(f"{rsid} 1 0 {allele1} {allele2}\n" for rsid, (allele1, allele2) in sorted(calls.items())),
        encoding="utf-8",
    )
    parsed_calls, counts = server.parse_raw_calls(FIXTURE)
    result = server.analyze_calls(parsed_calls, counts)
    panel = server.load_origins_panel()
    origins = server.estimate_origins(parsed_calls, panel) if panel else None
    report = {
        "summary": result["summary"],
        "dataset": {
            "name": "Synthetic demo profile",
            "format": "Synthetic raw DNA text",
            "sampleCount": 1,
            "markerCount": len(parsed_calls),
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
    print(f"calls={len(parsed_calls)} findings={len(result['findings'])}")
    print(f"origins available={bool(origins and origins.get('available'))} used={origins.get('coverage', {}).get('used') if origins else 0}")
    print(f"wrote {OUTPUT.relative_to(ROOT)} ({OUTPUT.stat().st_size} bytes)")
    print(f"wrote {FIXTURE.relative_to(ROOT)} ({FIXTURE.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
