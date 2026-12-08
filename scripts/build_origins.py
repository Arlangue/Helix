"""Build the local origins panel from published AISNPs and public frequencies.

The panel combines the Kidd Lab 55 AISNPs (Kidd et al. 2014) with the Seldin 128
AISNPs (Kosoy et al. 2009), as combined by Pakstis et al. 2019. Ensembl REST is queried
for allele frequencies: gnomAD genome super-populations first, gnomAD exomes next, then
the 1000 Genomes phase 3 super-population aggregate. 1000 Genomes phase 3 population
frequencies are stored as well so the app can rank the closest reference populations.

The output is static reference data: no personal genotype is ever fetched, stored or
written by this script.

Usage:
    python scripts/build_origins.py
    python scripts/build_origins.py --output data/origins.json

Requires a network connection and only the Python standard library.
"""

from __future__ import annotations

import argparse
import json
import re
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "data" / "origins.json"
CACHE_DIR = ROOT / "scripts" / ".cache" / "ensembl"
ENSEMBL = "https://rest.ensembl.org"
USER_AGENT = "Helix-local-reference-builder/1.0 (offline consumer genome explorer)"

# Kidd Lab Set of 55 AISNPs. Table 1 of Kidd et al. 2014,
# "Progress toward an efficient panel of SNPs for ancestry inference",
# Forensic Science International: Genetics 10:23-32.
KIDD_55 = [
    "rs3737576", "rs7554936", "rs2814778", "rs798443", "rs1876482",
    "rs1834619", "rs3827760", "rs260690", "rs6754311", "rs10497191",
    "rs12498138", "rs4833103", "rs1229984", "rs3811801", "rs7657799",
    "rs16891982", "rs7722456", "rs870347", "rs3823159", "rs192655",
    "rs917115", "rs1462906", "rs6990312", "rs2196051", "rs1871534",
    "rs3814134", "rs4918664", "rs174570", "rs1079597", "rs2238151",
    "rs671", "rs7997709", "rs1572018", "rs2166624", "rs7326934",
    "rs9522149", "rs200354", "rs1800414", "rs12913832", "rs12439433",
    "rs735480", "rs1426654", "rs459920", "rs4411548", "rs2593595",
    "rs17642714", "rs4471745", "rs11652805", "rs2042762", "rs7226659",
    "rs3916235", "rs4891825", "rs7251928", "rs310644", "rs2024566",
]

# Seldin 128 AISNPs (Kosoy et al. 2009), as distributed with the ezancestry project
# and the combined 170-SNP paper (Pakstis et al. 2019). The public list contains 127
# assayable rsIDs.
SELDIN_128 = [
    "rs731257", "rs2946788", "rs3793451", "rs10236187", "rs1569175",
    "rs2030763", "rs8035124", "rs4463276", "rs316873", "rs647325",
    "rs734873", "rs260690", "rs192655", "rs385194", "rs1879488",
    "rs10007810", "rs818386", "rs12439433", "rs9845457", "rs1503767",
    "rs12629908", "rs1513181", "rs7844723", "rs1871428", "rs1408801",
    "rs10511828", "rs7803075", "rs32314", "rs214678", "rs4821004",
    "rs4908343", "rs1296819", "rs705308", "rs6464211", "rs3784230",
    "rs1950993", "rs2070586", "rs8113143", "rs2033111", "rs1837606",
    "rs6451722", "rs316598", "rs200354", "rs1040404", "rs4918842",
    "rs881728", "rs870347", "rs2306040", "rs12657828", "rs1513056",
    "rs1369093", "rs1500127", "rs1407434", "rs3118378", "rs12544346",
    "rs772262", "rs1040045", "rs1471939", "rs948028", "rs1760921",
    "rs798443", "rs3907047", "rs1325502", "rs10510228", "rs946918",
    "rs874299", "rs37369", "rs4781011", "rs2001907", "rs4717865",
    "rs2330442", "rs3943253", "rs2899826", "rs2269793", "rs2125345",
    "rs2627037", "rs2835370", "rs2073821", "rs2966849", "rs2986742",
    "rs2357442", "rs2397060", "rs2416791", "rs2532060", "rs2504853",
    "rs6541030", "rs7554936", "rs10839880", "rs11227699", "rs9530435",
    "rs2702414", "rs9319336", "rs4458655", "rs3737576", "rs3745099",
    "rs3793791", "rs4666200", "rs4746136", "rs4984913", "rs4891825",
    "rs4670767", "rs4798812", "rs4800105", "rs7238445", "rs6422347",
    "rs6548616", "rs7745461", "rs8021730", "rs7657799", "rs5768007",
    "rs9291090", "rs10497191", "rs9809104", "rs10513300", "rs4951629",
    "rs7997709", "rs6104567", "rs10512572", "rs10108270", "rs9522149",
    "rs11652805", "rs7421394", "rs6556352", "rs4880436", "rs13400937",
    "rs12130799", "rs4955316",
]

PANEL_AISNPS = sorted(set(KIDD_55) | set(SELDIN_128), key=lambda value: int(value[2:]))

# Each region lists its reference sources in priority order. gnomAD labels European
# samples as "nfe" (non-Finnish European); the 1000 Genomes aggregate is the fallback.
REGIONS = [
    {"key": "AFR", "name": "African",
     "sources": ["gnomADg:afr", "gnomADe:afr", "1000GENOMES:phase_3:AFR"]},
    {"key": "AMR", "name": "Admixed American",
     "sources": ["gnomADg:amr", "gnomADe:amr", "1000GENOMES:phase_3:AMR"]},
    {"key": "EAS", "name": "East Asian",
     "sources": ["gnomADg:eas", "gnomADe:eas", "1000GENOMES:phase_3:EAS"]},
    {"key": "EUR", "name": "European",
     "sources": ["gnomADg:nfe", "gnomADe:nfe", "1000GENOMES:phase_3:EUR"]},
    {"key": "SAS", "name": "South Asian",
     "sources": ["gnomADg:sas", "gnomADe:sas", "1000GENOMES:phase_3:SAS"]},
]

# 1000 Genomes phase 3 populations used for nearest-reference ranking.
POPULATIONS = [
    ("YRI", "Yoruba in Ibadan, Nigeria", "AFR"),
    ("LWK", "Luhya in Webuye, Kenya", "AFR"),
    ("GWD", "Gambian in Western Divisions in the Gambia", "AFR"),
    ("MSL", "Mende in Sierra Leone", "AFR"),
    ("ESN", "Esan in Nigeria", "AFR"),
    ("ASW", "Americans of African Ancestry in SW USA", "AFR"),
    ("ACB", "African Caribbeans in Barbados", "AFR"),
    ("MXL", "Mexican Ancestry from Los Angeles, USA", "AMR"),
    ("PUR", "Puerto Ricans from Puerto Rico", "AMR"),
    ("CLM", "Colombians from Medellin, Colombia", "AMR"),
    ("PEL", "Peruvians from Lima, Peru", "AMR"),
    ("CHB", "Han Chinese in Beijing, China", "EAS"),
    ("JPT", "Japanese in Tokyo, Japan", "EAS"),
    ("CHS", "Southern Han Chinese", "EAS"),
    ("CDX", "Chinese Dai in Xishuangbanna, China", "EAS"),
    ("KHV", "Kinh in Ho Chi Minh City, Vietnam", "EAS"),
    ("CEU", "Utah residents with Northern and Western European ancestry", "EUR"),
    ("TSI", "Toscani in Italia", "EUR"),
    ("FIN", "Finnish in Finland", "EUR"),
    ("GBR", "British in England and Scotland", "EUR"),
    ("IBS", "Iberian population in Spain", "EUR"),
    ("GIH", "Gujarati Indian from Houston, Texas", "SAS"),
    ("PJL", "Punjabi from Lahore, Pakistan", "SAS"),
    ("BEB", "Bengali from Bangladesh", "SAS"),
    ("STU", "Sri Lankan Tamil from the UK", "SAS"),
    ("ITU", "Indian Telugu from the UK", "SAS"),
]

CITATION = (
    "Kidd KK, et al. Progress toward an efficient panel of SNPs for ancestry "
    "inference. Forensic Sci Int Genet. 2014;10:23-32; Kosoy R, et al. Ancestry "
    "informative marker sets for determining continental origin and admixture "
    "proportions in common populations in America. Hum Mutat. 2009;30(1):69-78; "
    "Pakstis AJ, et al. Population relationships based on 170 ancestry SNPs from the "
    "combined Kidd and Seldin panels. Sci Rep. 2019;9:18874."
)
CITATION_URL = "https://doi.org/10.1038/s41598-019-55175-x"
FREQUENCY_SOURCE = (
    "Ensembl REST variation API: gnomAD genome super-populations (afr, amr, eas, nfe, "
    "sas), gnomAD exome super-populations as fallback, then 1000 Genomes phase 3 "
    "super-population aggregates for the main fit. 1000 Genomes phase 3 population "
    "frequencies are stored for nearest-reference ranking."
)


def fetch_json(path: str, attempts: int = 4) -> dict:
    """GET one Ensembl JSON document, with a small on-disk cache and retries."""
    cache_key = re.sub(r"[^A-Za-z0-9]+", "_", path).strip("_")
    cache_path = CACHE_DIR / f"{cache_key}.json"
    if cache_path.exists():
        try:
            return json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass

    url = f"{ENSEMBL}{path}"
    last_error: Exception | None = None
    for attempt in range(attempts):
        request = urllib.request.Request(
            url,
            headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = json.loads(response.read().decode("utf-8"))
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(payload), encoding="utf-8")
            return payload
        except urllib.error.HTTPError as error:
            last_error = error
            if error.code in {429, 500, 502, 503, 504}:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise
        except (urllib.error.URLError, TimeoutError) as error:
            last_error = error
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Ensembl request failed: {path}: {last_error}")


def frequency_sources(populations: list[dict]) -> tuple[dict[str, dict[str, float]], dict[str, dict[str, float]], dict[str, str]]:
    """Return per-source allele frequencies, the chosen super-pop maps and sources."""
    by_source: dict[str, dict[str, float]] = {}
    for item in populations:
        source = item.get("population", "")
        allele = item.get("allele", "")
        frequency = item.get("frequency")
        if allele not in {"A", "C", "G", "T"} or not isinstance(frequency, (int, float)):
            continue
        if frequency < 0 or frequency > 1:
            continue
        by_source.setdefault(source, {})[allele] = float(frequency)

    chosen: dict[str, dict[str, float]] = {}
    chosen_source: dict[str, str] = {}
    for region in REGIONS:
        for source in region["sources"]:
            frequencies = by_source.get(source)
            if frequencies and sum(frequencies.values()) > 0:
                chosen[region["key"]] = frequencies
                chosen_source[region["key"]] = source
                break
    return by_source, chosen, chosen_source


def normalized_pair(frequencies: dict[str, float], alleles: list[str]) -> float | None:
    """Frequency of alleles[0] after restricting to the panel's two alleles."""
    first = frequencies.get(alleles[0], 0.0)
    second = frequencies.get(alleles[1], 0.0)
    total = first + second
    if total <= 0:
        return None
    return round(first / total, 6)


def build_marker(rsid: str, payload: dict) -> dict | None:
    mapping = next((item for item in payload.get("mappings") or [] if item.get("assembly_name") == "GRCh38"), None)
    if not mapping:
        mapping = (payload.get("mappings") or [None])[0]
    by_source, chosen, chosen_source = frequency_sources(payload.get("populations") or [])
    if len(chosen) != len(REGIONS):
        return None

    totals: dict[str, float] = {}
    for frequencies in chosen.values():
        for allele, frequency in frequencies.items():
            totals[allele] = totals.get(allele, 0.0) + frequency
    alleles = sorted(sorted(totals, key=totals.get, reverse=True)[:2])
    if len(alleles) != 2:
        return None

    frequencies: dict[str, float] = {}
    for region_key, source_frequencies in chosen.items():
        value = normalized_pair(source_frequencies, alleles)
        if value is None:
            return None
        frequencies[region_key] = value

    population_frequencies: dict[str, float] = {}
    for key, _name, _super in POPULATIONS:
        source_frequencies = by_source.get(f"1000GENOMES:phase_3:{key}")
        if not source_frequencies:
            continue
        value = normalized_pair(source_frequencies, alleles)
        if value is not None:
            population_frequencies[key] = value

    chromosome = str(mapping.get("seq_region_name", "")) if mapping else ""
    position = mapping.get("start") if mapping else None
    return {
        "rsid": rsid,
        "chromosome": chromosome,
        "position": position,
        "alleles": alleles,
        "frequencies": frequencies,
        "populationFrequencies": population_frequencies,
        "source": sorted(set(chosen_source.values())),
    }


def fetch_marker(rsid: str) -> tuple[str, dict | None, str | None]:
    """Fetch and shape one marker; return a reason string when it is unusable."""
    try:
        payload = fetch_json(f"/variation/human/{rsid}?pops=1")
        marker = build_marker(rsid, payload)
    except Exception as error:
        return rsid, None, str(error)
    if marker is None:
        return rsid, None, "insufficient or unusable population frequencies"
    return rsid, marker, None


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the local origins reference panel.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--skip-release", action="store_true", help="Do not query the Ensembl API version.")
    parser.add_argument("--workers", type=int, default=6, help="Parallel Ensembl requests (default 6).")
    args = parser.parse_args()

    api_version = None
    if not args.skip_release:
        try:
            api_version = fetch_json("/info/rest").get("release")
        except Exception:
            api_version = None

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    markers: list[dict] = []
    excluded: list[dict] = []
    workers = max(1, min(args.workers, 12))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(fetch_marker, rsid) for rsid in PANEL_AISNPS]
        for completed, future in enumerate(as_completed(futures), 1):
            rsid, marker, error = future.result()
            if marker is None:
                excluded.append({"rsid": rsid, "reason": error})
                print(f"[{completed:03d}/{len(PANEL_AISNPS)}] {rsid}: skipped ({error})", flush=True)
            else:
                markers.append(marker)
                print(
                    f"[{completed:03d}/{len(PANEL_AISNPS)}] {rsid}: {''.join(marker['alleles'])} "
                    f"{marker['frequencies']} "
                    f"({len(marker['populationFrequencies'])}/26 populations)",
                    flush=True,
                )

    markers.sort(key=lambda item: int(item["rsid"][2:]))
    excluded.sort(key=lambda item: int(item["rsid"][2:]))
    output = {
        "panel": "Combined Kidd + Seldin AISNP panel",
        "panelSize": len(PANEL_AISNPS),
        "citation": CITATION,
        "citationUrl": CITATION_URL,
        "frequencySource": FREQUENCY_SOURCE,
        "ensemblApiVersion": api_version,
        "generated": date.today().isoformat(),
        "method": (
            "admixture maximum likelihood with Hardy-Weinberg genotype likelihoods; "
            "chromosome-block bootstrap 95% intervals with bootstrap stability; "
            "approximate BIC component selection; nearest 1000 Genomes reference "
            "populations by genotype likelihood"
        ),
        "regions": [
            {"key": region["key"], "name": region["name"], "reference": region["sources"][0]}
            for region in REGIONS
        ],
        "populations": [
            {
                "key": key,
                "name": name,
                "super": super_key,
                "markers": sum(1 for marker in markers if key in marker["populationFrequencies"]),
            }
            for key, name, super_key in POPULATIONS
        ],
        "markers": markers,
        "excluded": excluded,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(output, ensure_ascii=False, indent=2, sort_keys=False) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {len(markers)} markers to {args.output}")
    if excluded:
        print(f"Excluded {len(excluded)} markers; see the excluded list in the output.")


if __name__ == "__main__":
    main()
