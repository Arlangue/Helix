from __future__ import annotations

import argparse
import atexit
import csv
import itertools
import json
import math
import mimetypes
import random
import re
import shutil
import sqlite3
import time
import uuid
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
DATABASE = DATA_DIR / "snpedia.sqlite"
ORIGINS_PANEL = DATA_DIR / "origins.json"
SESSION_DIR = DATA_DIR / "sessions"
SESSION_DIR.mkdir(parents=True, exist_ok=True)
SESSIONS: dict[str, dict] = {}
COMPLEMENT = str.maketrans("ACGT", "TGCA")
MAX_UPLOAD_BYTES = 1024 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 4096
MAX_ARCHIVE_TOTAL_BYTES = 2 * 1024 * 1024 * 1024
MAX_ARCHIVE_FILE_BYTES = 1024 * 1024 * 1024
MAX_RAW_ARCHIVE_FILES = 50
EXTRACTION_HINT = (
    "For a large multi-sample PLINK set, run scripts/extract_plink_profiles.py "
    "and upload one extracted profile."
)
LOOPBACK_HOSTNAMES = frozenset({"127.0.0.1", "localhost", "::1"})
CSRF_HEADER = "X-Helix-Request"
STATIC_FILES = {
    "index.html", "demo.html", "app.js", "demo.js", "language.js", "theme.js", "metabolism.js", "food.js", "origins.js", "summary.js", "worldmap.js",
    "styles.css", "theme.css", "demo.css", "metabolism.css", "food.css", "origins.css", "summary.css",
    "assets/helix-logo.svg",
    "data/snpedia_top500.json", "data/metabolism.json", "data/food.json", "data/medications.json", "data/origins.json",
    "data/demo-profile.json", "data/SNPEDIA_DATA_SOURCE.txt", "data/genes/README.txt",
}
FLAG_CODES = (
    "bb", "bd", "cn", "co", "es", "eu", "fi", "gb", "gm", "in", "it", "jp",
    "ke", "lk", "mx", "ng", "pe", "pk", "pr", "sl", "us", "vn",
)
FLAG_ASSETS = frozenset(f"assets/population-flags/{code}.svg" for code in FLAG_CODES)
COUNTRY_FLAG_PATTERN = re.compile(r"assets/flags/[a-z]{2}\.svg")
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; "
        "frame-ancestors 'none'; form-action 'self'"
    ),
}


def cleanup_sessions() -> None:
    for session in SESSIONS.values():
        shutil.rmtree(session["directory"], ignore_errors=True)
    SESSIONS.clear()


def clear_all_sessions() -> None:
    SESSIONS.clear()
    for directory in SESSION_DIR.iterdir():
        if directory.is_dir():
            shutil.rmtree(directory, ignore_errors=True)


def prune_stale_sessions(max_age_seconds: int = 24 * 60 * 60) -> None:
    cutoff = time.time() - max_age_seconds
    removed: set[Path] = set()
    for directory in SESSION_DIR.iterdir():
        try:
            if directory.is_dir() and directory.stat().st_mtime < cutoff:
                shutil.rmtree(directory, ignore_errors=True)
                removed.add(directory.resolve())
        except OSError:
            continue
    for session_id, session in list(SESSIONS.items()):
        try:
            if Path(session["directory"]).resolve() in removed:
                SESSIONS.pop(session_id, None)
        except (KeyError, OSError):
            continue


_last_prune = 0.0


def prune_stale_sessions_if_due(interval_seconds: int = 60 * 60) -> None:
    """Apply the retention policy during long-running servers, not only at startup."""
    global _last_prune
    now = time.time()
    if now - _last_prune < interval_seconds:
        return
    _last_prune = now
    prune_stale_sessions()


atexit.register(cleanup_sessions)


def safe_filename(value: str) -> str:
    name = Path(unquote(value)).name
    return re.sub(r"[^A-Za-z0-9._ -]", "_", name) or "dna-upload"


def split_host_header(value: str) -> tuple[str, int | None]:
    """Return the hostname and optional port from a Host/Origin authority."""
    value = (value or "").strip()
    if not value:
        return "", None
    if value.startswith("["):
        match = re.fullmatch(r"\[([^\]]+)\](?::(\d+))?", value)
        if not match:
            return "", None
        return match.group(1).lower(), int(match.group(2)) if match.group(2) else None
    match = re.fullmatch(r"([^:/]+)(?::(\d+))?", value)
    if not match:
        return "", None
    return match.group(1).lower(), int(match.group(2)) if match.group(2) else None


def host_is_allowed(
    host_header: str,
    server_port: int,
    allowed_hostnames: frozenset[str] = LOOPBACK_HOSTNAMES,
) -> bool:
    hostname, port = split_host_header(host_header)
    if hostname not in allowed_hostnames:
        return False
    return port is None or port == server_port


def is_loopback_host(value: str) -> bool:
    """Return True only for an explicit loopback bind value."""
    value = (value or "").strip()
    if value.lower() in {"::1", "[::1]"}:
        return True
    hostname, _ = split_host_header(value)
    return hostname in LOOPBACK_HOSTNAMES


def origin_is_allowed(
    origin: str,
    server_port: int,
    allowed_hostnames: frozenset[str] = LOOPBACK_HOSTNAMES,
) -> bool:
    if not origin:
        return True
    parsed = urlparse(origin)
    if parsed.scheme not in {"http", "https"}:
        return False
    try:
        origin_port = parsed.port
    except ValueError:
        return False
    if origin_port is None:
        origin_port = 443 if parsed.scheme == "https" else 80
    if origin_port != server_port:
        return False
    hostname, _ = split_host_header(parsed.netloc)
    return hostname in allowed_hostnames


def request_is_allowed(
    method: str,
    host_header: str,
    origin: str,
    csrf_header: str,
    server_port: int,
    allowed_hostnames: frozenset[str] = LOOPBACK_HOSTNAMES,
) -> tuple[bool, str]:
    if not host_is_allowed(host_header, server_port, allowed_hostnames):
        return False, "Helix accepts requests only for its local address."
    if method.upper() != "POST":
        return True, ""
    if not origin_is_allowed(origin, server_port, allowed_hostnames):
        return False, "Cross-origin requests are not allowed."
    if csrf_header != "1":
        return False, "The local Helix request header is missing."
    return True, ""


def session_id_from(payload: object) -> str:
    """Return a usable session ID without trusting the JSON value's type."""
    if not isinstance(payload, dict):
        return ""
    value = payload.get("sessionId")
    return value if isinstance(value, str) else ""


def parse_dataset_calls(dataset: dict, sample_index: int) -> tuple[dict[str, tuple[str, str]], dict]:
    """Parse the selected dataset and reject it when no usable calls remain."""
    if dataset["format"] == "PLINK binary":
        calls, counts = parse_plink_calls(dataset, sample_index)
    else:
        if sample_index != 0:
            raise ValueError("Raw DNA text datasets contain a single sample.")
        calls, counts = parse_raw_calls(Path(dataset["path"]))
    if not calls:
        raise ValueError(
            "No usable A/C/G/T genotypes were found in the selected dataset. "
            "Check that it contains rsID-named SNVs and try again."
        )
    return calls, counts


def extract_zip_member(archive: zipfile.ZipFile, item: zipfile.ZipInfo, destination: Path, budget: list[int]) -> None:
    """Stream one member to disk while enforcing the shared extraction budget."""
    with archive.open(item) as source, destination.open("wb") as target:
        while True:
            chunk = source.read(1024 * 1024)
            if not chunk:
                break
            budget[0] -= len(chunk)
            if budget[0] < 0:
                raise ValueError(
                    "This ZIP expands beyond the local extraction limit. "
                    "Extract one dataset and upload it directly. " + EXTRACTION_HINT
                )
            target.write(chunk)


def parse_fam(path: Path) -> list[dict[str, str]]:
    samples = []
    with path.open("r", encoding="utf-8-sig", errors="replace") as handle:
        for line_number, line in enumerate(handle, 1):
            stripped = line.strip()
            if not stripped:
                raise ValueError(f"PLINK FAM contains a blank line at line {line_number}.")
            fields = stripped.split()
            if len(fields) < 2:
                raise ValueError(f"PLINK FAM line {line_number} does not contain a family and individual ID.")
            if line_number == 1 and fields[0].lower() == "fid" and fields[1].lower() == "iid":
                raise ValueError("PLINK FAM must not contain a header row.")
            samples.append({"familyId": fields[0], "individualId": fields[1]})
    if not samples:
        raise ValueError("PLINK FAM contains no samples.")
    return samples


def validate_plink_set(paths: dict[str, Path], samples: list[dict[str, str]]) -> int:
    sample_count = len(samples)
    if sample_count == 0:
        raise ValueError("PLINK FAM contains no samples.")
    marker_count = 0
    with paths[".bim"].open("r", encoding="utf-8-sig", errors="replace") as variants:
        for line_number, line in enumerate(variants, 1):
            stripped = line.strip()
            if not stripped:
                raise ValueError(f"PLINK BIM contains a blank line at line {line_number}.")
            fields = stripped.split()
            if len(fields) < 6:
                raise ValueError(f"PLINK BIM line {line_number} does not contain six columns.")
            if line_number == 1 and (fields[0].lower() in {"chrom", "chr", "#chrom"} or fields[1].lower() in {"snp", "rsid"}):
                raise ValueError("PLINK BIM must not contain a header row.")
            marker_count += 1
    if marker_count == 0:
        raise ValueError("PLINK BIM contains no variants.")
    sample_bytes = (sample_count + 3) // 4
    expected_size = 3 + marker_count * sample_bytes
    actual_size = paths[".bed"].stat().st_size
    if actual_size != expected_size:
        raise ValueError(
            f"PLINK BED size is {actual_size} bytes, but {marker_count} variants and "
            f"{sample_count} samples require {expected_size} bytes."
        )
    with paths[".bed"].open("rb") as bed:
        if bed.read(3) != b"\x6c\x1b\x01":
            raise ValueError("This PLINK file is not in variant-major BED format.")
    return marker_count


def raw_text_dataset(path: Path, dataset_id: str) -> dict:
    calls, counts = parse_raw_calls(path)
    if not calls:
        raise ValueError(
            "No usable A/C/G/T genotypes were found. Supported raw text formats are "
            "rsID/chromosome/position/genotype and rsID/chromosome/position/allele1/allele2."
        )
    warnings = []
    if counts.get("missingCalls"):
        warnings.append(f"{counts['missingCalls']} calls were missing or not A/C/G/T.")
    if counts.get("unsupportedMarkers"):
        warnings.append(f"{counts['unsupportedMarkers']} calls were not simple A/C/G/T SNVs.")
    if counts.get("skippedRows"):
        warnings.append(f"{counts['skippedRows']} lines were skipped as non-rsID or malformed.")
    return {
        "id": dataset_id,
        "name": path.name,
        "format": "Raw DNA text",
        "sampleCount": 1,
        "markerCount": counts.get("inputRows", len(calls)),
        "samples": [{"familyId": "", "individualId": "Imported sample"}],
        "path": str(path),
        "inputForward": True,
        "warnings": warnings,
    }


def zip_datasets(path: Path, directory: Path) -> list[dict]:
    discovered: list[dict] = []
    with zipfile.ZipFile(path) as archive:
        entries = [item for item in archive.infolist() if not item.is_dir()]
        if len(entries) > MAX_ARCHIVE_ENTRIES:
            raise ValueError(
                f"This ZIP contains {len(entries)} files; the local limit is {MAX_ARCHIVE_ENTRIES}. "
                "Extract the dataset you need and upload it directly. " + EXTRACTION_HINT
            )
        declared_bytes = sum(item.file_size for item in entries)
        if declared_bytes > MAX_ARCHIVE_TOTAL_BYTES:
            raise ValueError(
                "This ZIP declares more uncompressed data than the local extraction limit. "
                "Extract one dataset and upload it directly. " + EXTRACTION_HINT
            )
        budget = [MAX_ARCHIVE_TOTAL_BYTES]
        by_stem: dict[str, dict[str, zipfile.ZipInfo]] = {}
        for item in entries:
            suffix = Path(item.filename).suffix.lower()
            stem = str(Path(item.filename).with_suffix("")).lower()
            if suffix in {".bed", ".bim", ".fam"}:
                by_stem.setdefault(stem, {})[suffix] = item

        for stem, files in by_stem.items():
            if not all(extension in files for extension in (".bed", ".bim", ".fam")):
                continue
            dataset_id = f"plink-{len(discovered) + 1}"
            prefix = directory / dataset_id
            extracted = {}
            for extension in (".bed", ".bim", ".fam"):
                destination = prefix.with_suffix(extension)
                if files[extension].file_size > MAX_ARCHIVE_FILE_BYTES:
                    raise ValueError(
                        f"{files[extension].filename} exceeds the local per-file extraction limit. "
                        + EXTRACTION_HINT
                    )
                extract_zip_member(archive, files[extension], destination, budget)
                extracted[extension] = destination

            samples = parse_fam(extracted[".fam"])
            marker_count = validate_plink_set(extracted, samples)
            discovered.append({
                "id": dataset_id,
                "name": Path(stem).name,
                "format": "PLINK binary",
                "sampleCount": len(samples),
                "markerCount": marker_count,
                "samples": samples,
                "paths": extracted,
                "inputForward": True,
            })

        if not discovered:
            raw_entries = [
                item for item in entries
                if Path(item.filename).suffix.lower() in {".txt", ".tsv", ".csv"}
            ]
            if len(raw_entries) > MAX_RAW_ARCHIVE_FILES:
                raise ValueError(
                    f"This ZIP contains {len(raw_entries)} raw text files; the local limit is "
                    f"{MAX_RAW_ARCHIVE_FILES}. Extract one file and upload it directly."
                )
            raw_errors = []
            for item in raw_entries:
                dataset_id = f"raw-{len(discovered) + 1}"
                destination = directory / f"{dataset_id}.txt"
                if item.file_size > MAX_ARCHIVE_FILE_BYTES:
                    raw_errors.append(f"{item.filename}: exceeds the local per-file extraction limit")
                    continue
                extract_zip_member(archive, item, destination, budget)
                try:
                    discovered.append(raw_text_dataset(destination, dataset_id))
                except Exception as error:
                    raw_errors.append(f"{item.filename}: {error}")
                    destination.unlink(missing_ok=True)
            if not discovered and raw_errors:
                raise ValueError("; ".join(raw_errors))

    return discovered


def split_raw_fields(line: str) -> list[str]:
    if "," in line and "\t" not in line:
        try:
            return [field.strip() for field in next(csv.reader([line]))]
        except csv.Error:
            return line.split()
    return line.split()


def raw_genotype(fields: list[str]) -> str:
    if len(fields) >= 5 and len(fields[3]) == 1 and len(fields[4]) == 1:
        return fields[3] + fields[4]
    if len(fields) >= 4:
        return fields[3]
    return ""


def parse_raw_calls(path: Path) -> tuple[dict[str, tuple[str, str]], dict]:
    calls: dict[str, tuple[str, str]] = {}
    duplicates = 0
    missing = 0
    unsupported = 0
    skipped = 0
    input_rows = 0
    with path.open("r", encoding="utf-8-sig", errors="replace") as handle:
        for line in handle:
            stripped = line.strip()
            if not stripped or stripped.startswith(("#", "//")):
                continue
            fields = split_raw_fields(stripped)
            if not fields:
                continue
            if not re.fullmatch(r"(?i)rs\d+", fields[0]):
                if fields[0].lower() in {"rsid", "snp", "marker", "id"}:
                    continue
                skipped += 1
                continue
            input_rows += 1
            rsid = fields[0].lower()
            genotype = raw_genotype(fields).upper().replace("/", "").replace("|", "").replace(",", "")
            if not genotype or genotype in {"--", "00", "NN", "-", "0", "."}:
                missing += 1
                continue
            if not re.fullmatch(r"[ACGT]{2}", genotype):
                unsupported += 1
                continue
            call = tuple(sorted(genotype))
            if rsid in calls and calls[rsid] != call:
                duplicates += 1
                calls.pop(rsid, None)
                continue
            calls[rsid] = call
    return calls, {
        "inputMarkers": len(calls),
        "inputRows": input_rows,
        "missingCalls": missing,
        "unsupportedMarkers": unsupported,
        "conflictingDuplicates": duplicates,
        "skippedRows": skipped,
    }


def parse_plink_calls(dataset: dict, sample_index: int) -> tuple[dict[str, tuple[str, str]], dict]:
    if not 0 <= sample_index < dataset["sampleCount"]:
        raise ValueError("The selected sample is out of range.")
    paths = dataset["paths"]
    sample_bytes = (dataset["sampleCount"] + 3) // 4
    calls: dict[str, tuple[str, str]] = {}
    missing = 0
    unsupported = 0
    skipped = 0
    duplicates = 0
    with paths[".bim"].open("r", encoding="utf-8-sig", errors="replace") as variants, paths[".bed"].open("rb") as bed:
        magic = bed.read(3)
        if magic != b"\x6c\x1b\x01":
            raise ValueError("This PLINK file is not in variant-major BED format.")
        for line in variants:
            fields = line.split()
            encoded = bed.read(sample_bytes)
            if len(fields) < 6 or len(encoded) != sample_bytes:
                skipped += 1
                continue
            rsid = fields[1].lower()
            if not re.fullmatch(r"rs\d+", rsid):
                skipped += 1
                continue
            code = (encoded[sample_index // 4] >> ((sample_index % 4) * 2)) & 3
            allele1, allele2 = fields[4].upper(), fields[5].upper()
            if code == 1:
                missing += 1
                continue
            if allele1 not in "ACGT" or allele2 not in "ACGT":
                unsupported += 1
                continue
            call = ((allele1, allele1) if code == 0 else
                    (allele1, allele2) if code == 2 else
                    (allele2, allele2))
            if rsid in calls and calls[rsid] != tuple(sorted(call)):
                duplicates += 1
                calls.pop(rsid, None)
                continue
            calls[rsid] = tuple(sorted(call))
    return calls, {
        "inputMarkers": len(calls),
        "missingCalls": missing,
        "unsupportedMarkers": unsupported,
        "conflictingDuplicates": duplicates,
        "skippedMarkers": skipped,
    }


def annotation_fields(content: str, template: str) -> dict[str, str]:
    match = re.search(rf"\{{\{{{template}\s*\|(.*?)\}}\}}", content, re.DOTALL)
    if not match:
        return {}
    result = {}
    for line in match.group(1).splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            result[key.strip().lstrip("|").lower()] = value.strip()
    return result


def query_pages(connection: sqlite3.Connection, titles: list[str]) -> dict[str, str]:
    pages = {}
    for offset in range(0, len(titles), 400):
        batch = titles[offset:offset + 400]
        placeholders = ",".join("?" for _ in batch)
        pages.update(connection.execute(
            f"SELECT title, content FROM pages WHERE title IN ({placeholders})", batch
        ).fetchall())
    return pages


def analyze_calls(calls: dict[str, tuple[str, str]], counts: dict, input_forward: bool = True) -> dict:
    rsids = list(calls)
    connection = sqlite3.connect(DATABASE)
    variant_pages = query_pages(connection, [f"Rs{rsid[2:]}" for rsid in rsids])
    oriented_calls: dict[str, tuple[str, str]] = {}
    strand_matches: dict[str, str] = {}
    for rsid, alleles in calls.items():
        meta = annotation_fields(variant_pages.get(f"Rs{rsid[2:]}", ""), "Rsnum")
        stable_orientation = meta.get("stabilizedorientation", meta.get("orientation", "")).lower()
        if input_forward and stable_orientation == "minus":
            oriented_calls[rsid] = tuple(sorted("".join(alleles).translate(COMPLEMENT)))
            strand_matches[rsid] = "complemented"
        else:
            oriented_calls[rsid] = alleles
            strand_matches[rsid] = "direct"
    direct_titles = [f"Rs{rsid[2:]}({';'.join(alleles)})" for rsid, alleles in oriented_calls.items()]
    complement_titles = [
        f"Rs{rsid[2:]}({';'.join(tuple(sorted(''.join(alleles).translate(COMPLEMENT))))})"
        for rsid, alleles in oriented_calls.items()
    ]
    genotype_pages = query_pages(connection, direct_titles + complement_titles)
    annotations = []
    unresolved = 0
    ambiguous_count = 0
    fallback_count = 0
    assumption_count = 0
    complemented_count = 0
    for rsid, original_alleles in calls.items():
        alleles = oriented_calls[rsid]
        page_title = f"Rs{rsid[2:]}"
        page = variant_pages.get(page_title, "")
        meta = annotation_fields(page, "Rsnum")
        orientation = meta.get("stabilizedorientation", meta.get("orientation", ""))
        direct_title = f"Rs{rsid[2:]}({';'.join(alleles)})"
        complement = tuple(sorted("".join(alleles).translate(COMPLEMENT)))
        complement_title = f"Rs{rsid[2:]}({';'.join(complement)})"
        direct_exists = direct_title in genotype_pages
        complement_exists = complement_title in genotype_pages
        ambiguous = direct_title != complement_title and direct_exists and complement_exists
        if ambiguous:
            ambiguous_count += 1
        if direct_exists:
            genotype_title = direct_title
            matched_alleles = alleles
            strand = strand_matches[rsid]
            if strand == "complemented":
                complemented_count += 1
        elif complement_exists:
            genotype_title = complement_title
            matched_alleles = complement
            strand = "complemented fallback"
            fallback_count += 1
        else:
            unresolved += 1
            continue
        if not orientation or ambiguous or strand == "complemented fallback":
            assumption_count += 1
        genotype_page = genotype_pages.get(genotype_title)
        if not genotype_page:
            unresolved += 1
            continue

        genotype = annotation_fields(genotype_page, "Genotype")
        try:
            magnitude = float(genotype.get("magnitude", "0") or 0)
        except ValueError:
            magnitude = 0.0
        gene = meta.get("gene", meta.get("gene_s", ""))
        annotations.append({
            "rsid": rsid,
            "gene": gene,
            "inputGenotype": ";".join(original_alleles),
            "orientedGenotype": ";".join(alleles),
            "genotype": ";".join(matched_alleles),
            "ambiguous": ambiguous,
            "magnitude": magnitude,
            "repute": genotype.get("repute", ""),
            "summary": genotype.get("summary", "SNPedia genotype entry"),
            "chromosome": meta.get("chromosome", ""),
            "position": meta.get("position", ""),
            "orientation": orientation,
            "strandMatch": strand,
            "source": f"https://www.snpedia.com/index.php/{genotype_title.replace(';', '%3B').replace('(', '%28').replace(')', '%29')}",
        })

    connection.close()

    annotations.sort(key=lambda item: (-item["magnitude"], item["rsid"]))
    return {
        "summary": {
            **counts,
            "matchedGenotypes": len(annotations),
            "unmatchedCalls": unresolved,
            "higherMagnitude": sum(item["magnitude"] >= 3 for item in annotations),
            "orientationAssumptions": assumption_count,
            "ambiguousOrientation": ambiguous_count,
            "complementedCalls": complemented_count,
            "fallbackCalls": fallback_count,
        },
        "findings": annotations,
    }


PALINDROMIC = frozenset({frozenset("AT"), frozenset("CG")})
MIN_RELIABLE_ORIGINS_MARKERS = 20
_origins_cache: dict | None = None
_origins_cache_mtime: float | None = None


def load_origins_panel(path: Path = ORIGINS_PANEL) -> dict | None:
    """Load the static reference panel once per file version."""
    global _origins_cache, _origins_cache_mtime
    try:
        modified = path.stat().st_mtime
    except OSError:
        return None
    if _origins_cache is not None and _origins_cache_mtime == modified:
        return _origins_cache
    try:
        panel = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(panel, dict) or not panel.get("markers") or not panel.get("regions"):
        return None
    _origins_cache, _origins_cache_mtime = panel, modified
    return panel


def genotype_likelihood(dosage: int, frequency: float) -> float:
    """Hardy-Weinberg probability of a genotype dosage under one allele frequency."""
    p = min(max(float(frequency), 1e-9), 1 - 1e-9)
    if dosage <= 0:
        return (1 - p) ** 2
    if dosage == 1:
        return 2 * p * (1 - p)
    return p * p


def fit_origins_proportions(observations: list[dict], count: int, iterations: int = 250) -> list[float]:
    """EM fit for admixture proportions from precomputed genotype likelihoods."""
    proportions = [1.0 / count] * count
    for _ in range(iterations):
        totals = [0.0] * count
        for observation in observations:
            likelihoods = observation["regionLikelihoods"]
            weights = [proportions[index] * likelihoods[index] for index in range(count)]
            denominator = sum(weights)
            if denominator <= 0:
                continue
            for index in range(count):
                totals[index] += weights[index] / denominator
        updated = [total / len(observations) for total in totals]
        converged = max(abs(updated[index] - proportions[index]) for index in range(count)) < 1e-9
        proportions = updated
        if converged:
            break
    total = sum(proportions) or 1.0
    return [value / total for value in proportions]


def percentile(values: list[float], fraction: float) -> float:
    """Linear-interpolated percentile for a small list of bootstrap values."""
    ordered = sorted(values)
    if not ordered:
        return 0.0
    position = (len(ordered) - 1) * fraction
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def nearest_populations(
    observations: list[dict],
    panel: dict,
    region_key: str,
    limit: int = 6,
    bootstrap: int = 0,
    seed: int = 0,
) -> list[dict]:
    """Rank 1000 Genomes populations in the leading group by genotype likelihood.

    This is a similarity ranking, not a population or country assignment. Populations
    with data for fewer than half of the usable markers are skipped. The optional
    stability value is the fraction of marker-level bootstrap resamples in which a
    population keeps its rank; it is a resolution check, not a probability.
    """
    populations = [item for item in panel.get("populations", []) if item.get("super") == region_key]
    required = max(2, int(len(observations) * 0.5))
    scored: list[tuple[float, int, int, dict]] = []
    likelihoods: list[list[float | None]] = []
    for population in populations:
        key = population["key"]
        row: list[float | None] = []
        log_likelihood = 0.0
        used = 0
        for observation in observations:
            frequency = observation["marker"].get("populationFrequencies", {}).get(key)
            if frequency is None:
                row.append(None)
                continue
            value = genotype_likelihood(observation["dosage"], frequency)
            row.append(value)
            log_likelihood += math.log(value)
            used += 1
        if used >= required:
            scored.append((log_likelihood, used, len(likelihoods), population))
            likelihoods.append(row)
    if not scored:
        return []
    scored.sort(key=lambda item: item[0], reverse=True)

    stability: dict[int, float] = {}
    if bootstrap > 0 and len(scored) > 1:
        generator = random.Random(seed)
        size = len(observations)
        tops = [0] * len(scored)
        for _ in range(bootstrap):
            indices = [generator.randrange(size) for _ in range(size)]
            best_index = max(
                range(len(scored)),
                key=lambda index: sum(
                    math.log(likelihoods[scored[index][2]][position])
                    for position in indices
                    if likelihoods[scored[index][2]][position] is not None
                ),
            )
            tops[best_index] += 1
        for position, (_log_likelihood, _used, _row_index, population) in enumerate(scored):
            stability[position] = round(tops[position] / bootstrap, 4)

    best = scored[0][0]
    return [
        {
            "key": population["key"],
            "name": population.get("name", population["key"]),
            "super": population.get("super", region_key),
            "markers": used,
            "relative": round(math.exp(log_likelihood - best), 4),
            "stability": stability.get(position, 0.0),
        }
        for position, (log_likelihood, used, _row_index, population) in enumerate(scored[:limit])
    ]


def bootstrap_fit(
    observations: list[dict],
    count: int,
    resamples: int,
    iterations: int,
    seed: int,
) -> tuple[list[tuple[float, float]], list[int], str]:
    """Resample whole chromosomes when possible, else markers, and refit.

    Chromosome blocks keep markers on the same chromosome together, which is a more
    conservative interval than treating every marker as independent.
    """
    generator = random.Random(seed)
    samples: list[list[float]] = [[] for _ in range(count)]
    tops = [0] * count
    blocks: list[list[dict]] | None = None
    by_chromosome: dict[str, list[dict]] = {}
    for observation in observations:
        chromosome = str(observation["marker"].get("chromosome") or "")
        by_chromosome.setdefault(chromosome, []).append(observation)
    if len(by_chromosome) >= 8:
        blocks = list(by_chromosome.values())
    for _ in range(resamples):
        if blocks is not None:
            resample: list[dict] = []
            for _ in range(len(blocks)):
                resample.extend(blocks[generator.randrange(len(blocks))])
        else:
            size = len(observations)
            resample = [observations[generator.randrange(size)] for _ in range(size)]
        fitted = fit_origins_proportions(resample, count, max(40, iterations // 4))
        for index, value in enumerate(fitted):
            samples[index].append(value)
        tops[max(range(count), key=lambda index: fitted[index])] += 1
    intervals = [(percentile(values, 0.025), percentile(values, 0.975)) for values in samples]
    method = "chromosome-block bootstrap" if blocks is not None else "marker bootstrap"
    return intervals, tops, method


def model_selection(observations: list[dict], region_keys: list[str], iterations: int = 120) -> dict:
    """Approximate BIC over every subset of reference groups.

    The panel can only support a limited number of distinguishable components. This
    compares 1..n-group admixture fits and reports the most parsimonious one; it is a
    heuristic, not a hypothesis test or a validated ancestry model.
    """
    count = len(region_keys)
    size = len(observations)
    models: list[dict] = []
    for k in range(1, count + 1):
        best: dict | None = None
        for combo in itertools.combinations(range(count), k):
            restricted = [
                {
                    "dosage": observation["dosage"],
                    "regionLikelihoods": [observation["regionLikelihoods"][index] for index in combo],
                }
                for observation in observations
            ]
            fitted = fit_origins_proportions(restricted, k, iterations)
            proportions = [0.0] * count
            for position, index in enumerate(combo):
                proportions[index] = fitted[position]
            log_likelihood = 0.0
            for observation in observations:
                mixture = sum(
                    proportions[index] * observation["regionLikelihoods"][index]
                    for index in range(count)
                )
                log_likelihood += math.log(max(mixture, 1e-300))
            bic = -2.0 * log_likelihood + (k - 1) * math.log(size)
            candidate = {
                "k": k,
                "bic": round(bic, 2),
                "logLikelihood": round(log_likelihood, 2),
                "regions": [region_keys[index] for index in combo],
                "proportions": [round(value, 4) for value in proportions],
            }
            if best is None or candidate["bic"] < best["bic"]:
                best = candidate
        if best is not None:
            models.append(best)
    selected = min(models, key=lambda item: (item["bic"], item["k"]))
    return {
        "selected": selected["k"],
        "supported": selected["regions"],
        "criterion": "approximate BIC",
        "models": models,
    }


def estimate_origins(
    calls: dict[str, tuple[str, str]],
    panel: dict,
    iterations: int = 250,
    bootstrap: int = 200,
    seed: int = 20261208,
) -> dict:
    """Estimate broad region affinity with an admixture maximum-likelihood fit.

    The result is a coarse continental affinity, not a genealogical or country-level
    estimate. Palindromic markers and genotypes whose alleles are absent from the panel
    are excluded and counted instead of being silently dropped. Bootstrap intervals
    resample whole chromosomes when the panel covers enough of them; they reflect the
    finite panel, not reference-frequency uncertainty. An approximate BIC comparison
    reports how many reference components the data can distinguish.
    """
    region_keys = [region["key"] for region in panel["regions"]]
    observations: list[dict] = []
    marker_rows: list[dict] = []
    palindromic = missing = unmapped = 0

    for marker in panel["markers"]:
        alleles = marker.get("alleles") or []
        frequencies = marker.get("frequencies") or {}
        usable_frequencies = [frequencies.get(key) for key in region_keys]
        row = {
            "rsid": marker.get("rsid", ""),
            "chromosome": marker.get("chromosome", ""),
            "position": marker.get("position"),
            "alleles": alleles,
            "frequencies": {key: frequencies.get(key) for key in region_keys},
            "spread": (
                round(max(usable_frequencies) - min(usable_frequencies), 4)
                if usable_frequencies and all(isinstance(value, (int, float)) for value in usable_frequencies)
                else None
            ),
            "genotype": None,
            "status": "missing",
        }
        if (
            len(alleles) != 2
            or frozenset(alleles) in PALINDROMIC
            or any(not isinstance(frequencies.get(key), (int, float)) for key in region_keys)
        ):
            row["status"] = "palindromic"
            palindromic += 1
            marker_rows.append(row)
            continue
        call = calls.get(marker["rsid"])
        if not call:
            missing += 1
            marker_rows.append(row)
            continue
        row["genotype"] = ";".join(call)
        if not set(call).issubset(set(alleles)):
            row["status"] = "unmapped"
            unmapped += 1
            marker_rows.append(row)
            continue
        row["status"] = "used"
        marker_rows.append(row)
        dosage = sum(1 for allele in call if allele == alleles[0])
        observations.append({
            "marker": marker,
            "dosage": dosage,
            "regionLikelihoods": [genotype_likelihood(dosage, float(frequencies[key])) for key in region_keys],
        })

    coverage = {
        "panel": len(panel["markers"]),
        "used": len(observations),
        "missing": missing,
        "palindromic": palindromic,
        "unmapped": unmapped,
        "minimum": MIN_RELIABLE_ORIGINS_MARKERS,
        "reliable": len(observations) >= MIN_RELIABLE_ORIGINS_MARKERS,
    }
    result = {
        "available": bool(observations),
        "panel": {
            "name": panel.get("panel", ""),
            "size": panel.get("panelSize", len(panel["markers"])),
            "citation": panel.get("citation", ""),
            "citationUrl": panel.get("citationUrl", ""),
            "frequencySource": panel.get("frequencySource", ""),
            "method": panel.get("method", ""),
        },
        "coverage": coverage,
        "markers": marker_rows,
        "regions": [],
        "topRegion": None,
        "margin": None,
        "stability": None,
        "components": None,
        "nearest": [],
        "bootstrap": {"resamples": bootstrap if observations else 0, "used": len(observations)},
    }
    if not observations:
        return result

    count = len(region_keys)
    proportions = fit_origins_proportions(observations, count, iterations)

    if bootstrap > 0:
        intervals, tops, method = bootstrap_fit(
            observations,
            count,
            bootstrap,
            iterations,
            seed,
        )
        ranking = sorted(range(count), key=lambda index: proportions[index], reverse=True)
        result["stability"] = round(tops[ranking[0]] / bootstrap, 4)
        result["bootstrap"]["method"] = method
    else:
        intervals = [(value, value) for value in proportions]
        ranking = sorted(range(count), key=lambda index: proportions[index], reverse=True)
        result["bootstrap"]["method"] = "none"
    result["bootstrap"]["stability"] = result["stability"]
    result["bootstrap"]["blockResampling"] = result["bootstrap"].get("method") == "chromosome-block bootstrap"

    result["regions"] = [
        {
            "key": region_keys[index],
            "name": panel["regions"][index].get("name", region_keys[index]),
            "probability": round(proportions[index], 6),
            "low": round(intervals[index][0], 6),
            "high": round(intervals[index][1], 6),
        }
        for index in ranking
    ]
    result["topRegion"] = region_keys[ranking[0]]
    result["margin"] = round(proportions[ranking[0]] - proportions[ranking[1]], 6)
    if len(observations) >= 8:
        result["components"] = model_selection(observations, region_keys)
    result["nearest"] = nearest_populations(
        observations,
        panel,
        result["topRegion"],
        bootstrap=min(bootstrap, 120) if bootstrap > 0 else 0,
        seed=seed + 1,
    )
    return result



class Handler(BaseHTTPRequestHandler):
    server_version = "HelixLocal/1.0"

    def version_string(self) -> str:
        return self.server_version

    def log_message(self, _format: str, *args) -> None:
        return

    def send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for name, value in SECURITY_HEADERS.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def allowed_hostnames(self) -> frozenset[str]:
        return getattr(self.server, "helix_allowed_hosts", LOOPBACK_HOSTNAMES)

    def reject_request(self, message: str) -> None:
        self.close_connection = True
        self.send_json(403, {"error": message})

    def request_is_permitted(self, method: str) -> bool:
        allowed, message = request_is_allowed(
            method,
            self.headers.get("Host", ""),
            self.headers.get("Origin", ""),
            self.headers.get(CSRF_HEADER, ""),
            self.server.server_address[1],
            self.allowed_hostnames(),
        )
        if not allowed:
            self.reject_request(message)
        return allowed

    def do_GET(self) -> None:
        if not self.request_is_permitted("GET"):
            return
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            return self.send_json(200, {"local": True, "snpediaIndex": DATABASE.exists()})
        relative = unquote(parsed.path.lstrip("/")) or "index.html"
        target = (ROOT / relative).resolve()
        if ROOT not in target.parents:
            return self.send_error(404)
        static_path = target.relative_to(ROOT).as_posix()
        if (
            static_path not in STATIC_FILES
            and static_path not in FLAG_ASSETS
            and not COUNTRY_FLAG_PATTERN.fullmatch(static_path)
            and not re.fullmatch(r"data/genes/(?:[A-Z_]|index)\.json", static_path)
        ):
            return self.send_error(404)
        if not target.is_file():
            return self.send_error(404)
        content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if target.suffix == ".json":
            content_type = "application/json; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(target.stat().st_size))
        self.send_header("Cache-Control", "no-store")
        for name, value in SECURITY_HEADERS.items():
            self.send_header(name, value)
        self.end_headers()
        with target.open("rb") as handle:
            shutil.copyfileobj(handle, self.wfile)

    def do_POST(self) -> None:
        if not self.request_is_permitted("POST"):
            return
        parsed = urlparse(self.path)
        if parsed.path == "/api/import":
            return self.import_file(parsed)
        if parsed.path == "/api/analyze":
            return self.analyze()
        if parsed.path == "/api/reset":
            payload = self.read_json()
            session_id = session_id_from(payload)
            if not session_id:
                return self.send_json(400, {"error": "A valid session ID is required."})
            session = SESSIONS.pop(session_id, None)
            if session:
                shutil.rmtree(session["directory"], ignore_errors=True)
            return self.send_json(200, {"cleared": True})
        if parsed.path == "/api/reset-all":
            clear_all_sessions()
            return self.send_json(200, {"cleared": True})
        return self.send_error(404)

    def read_json(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 0 or length > 16 * 1024 * 1024:
                return {}
            payload = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError):
            return {}
        return payload if isinstance(payload, dict) else {}

    def import_file(self, parsed) -> None:
        prune_stale_sessions_if_due()
        session_id = uuid.uuid4().hex
        directory = SESSION_DIR / session_id
        directory.mkdir(parents=True)
        filename = safe_filename(parse_qs(parsed.query).get("filename", ["dna-upload"])[0])
        upload_path = directory / filename
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            shutil.rmtree(directory, ignore_errors=True)
            return self.send_json(400, {"error": "Invalid upload length."})
        if length <= 0:
            shutil.rmtree(directory, ignore_errors=True)
            return self.send_json(400, {"error": "The uploaded file is empty."})
        if length > MAX_UPLOAD_BYTES:
            shutil.rmtree(directory, ignore_errors=True)
            return self.send_json(413, {"error": "The uploaded file is too large for this local app."})
        try:
            remaining = length
            with upload_path.open("wb") as destination:
                while remaining:
                    chunk = self.rfile.read(min(1024 * 1024, remaining))
                    if not chunk:
                        raise ValueError("The upload ended before the full file arrived.")
                    destination.write(chunk)
                    remaining -= len(chunk)
            if zipfile.is_zipfile(upload_path):
                datasets = zip_datasets(upload_path, directory)
            else:
                datasets = [raw_text_dataset(upload_path, "raw-1")]
            if not datasets:
                raise ValueError("No usable raw DNA text file or PLINK BED/BIM/FAM set was found.")
            SESSIONS[session_id] = {"directory": directory, "datasets": datasets}
            public = [{key: value for key, value in dataset.items() if key not in {"path", "paths"}}
                      for dataset in datasets]
            return self.send_json(200, {"sessionId": session_id, "datasets": public})
        except Exception as error:
            shutil.rmtree(directory, ignore_errors=True)
            return self.send_json(400, {"error": str(error)})

    def analyze(self) -> None:
        payload = self.read_json()
        session_id = session_id_from(payload)
        session = SESSIONS.get(session_id) if session_id else None
        if not session:
            return self.send_json(404, {"error": "This local import session has expired. Import the file again."})
        dataset = next((item for item in session["datasets"] if item["id"] == payload.get("datasetId")), None)
        if not dataset:
            return self.send_json(404, {"error": "The selected dataset was not found."})
        try:
            sample_index = int(payload.get("sampleIndex", 0))
            calls, counts = parse_dataset_calls(dataset, sample_index)
            result = analyze_calls(calls, counts, input_forward=dataset.get("inputForward", True))
            panel = load_origins_panel()
            if panel:
                try:
                    result["origins"] = estimate_origins(calls, panel)
                except Exception:
                    result["origins"] = None
            result["sample"] = dataset["samples"][sample_index]
            result["dataset"] = {key: dataset[key] for key in ("name", "format", "sampleCount", "markerCount")}
            result["warnings"] = dataset.get("warnings", [])
            return self.send_json(200, result)
        except Exception as error:
            return self.send_json(400, {"error": str(error)})


def main() -> None:
    parser = argparse.ArgumentParser(description="Helix local SNPedia analysis server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=4173)
    parser.add_argument(
        "--allow-remote",
        action="store_true",
        help="Allow a non-loopback bind. This exposes unencrypted DNA data without authentication.",
    )
    args = parser.parse_args()
    if not is_loopback_host(args.host) and not args.allow_remote:
        raise SystemExit(
            f"Refusing to bind {args.host!r}: Helix is local-only by default. "
            "Use --host 127.0.0.1, or pass --allow-remote explicitly if you understand "
            "that the app has no authentication and stores DNA unencrypted."
        )
    if not is_loopback_host(args.host):
        print(
            "WARNING: binding beyond loopback. Helix has no authentication and stores "
            "uploaded DNA unencrypted. Use only on a trusted network."
        )
    if not DATABASE.exists():
        raise SystemExit(
            f"SNPedia database not found: {DATABASE}. "
            "Restore it from data/snpedia.sqlite.gz first."
        )
    prune_stale_sessions_if_due()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    allowed_hosts = set(LOOPBACK_HOSTNAMES)
    if args.host not in {"", "0.0.0.0", "::"}:
        allowed_hosts.add(args.host.strip("[]").lower())
    server.helix_allowed_hosts = frozenset(allowed_hosts)
    print(f"Helix local analysis is ready at http://{args.host}:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
