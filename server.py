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
import threading
import time
import uuid
import zipfile
from contextlib import closing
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
SESSIONS_LOCK = threading.RLock()
SESSION_MAX_AGE_SECONDS = 24 * 60 * 60
COMPLEMENT = str.maketrans("ACGT", "TGCA")
VALID_ALLELES = frozenset({"A", "C", "G", "T"})
MAX_UPLOAD_BYTES = 1024 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 4096
MAX_ARCHIVE_TOTAL_BYTES = 2 * 1024 * 1024 * 1024
MAX_ARCHIVE_FILE_BYTES = 1024 * 1024 * 1024
MAX_RAW_ARCHIVE_FILES = 50
# Conservative resource quotas (SEC-04/AUD-05). The per-upload and ZIP caps above
# are unchanged; these bounds only stop unbounded threads/sessions from piling up
# in a long-running single-user server. The socket timeout is a per-operation
# idle timeout, so a steadily transferring legitimate upload is unaffected.
REQUEST_TIMEOUT_SECONDS = 120
MAX_SESSIONS = 16
MAX_CONCURRENT_IMPORTS = 2
_IMPORT_SEMAPHORE = threading.BoundedSemaphore(MAX_CONCURRENT_IMPORTS)
WINDOWS_RESERVED_BASENAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{number}" for number in range(1, 10)}
    | {f"LPT{number}" for number in range(1, 10)}
)
GENERIC_IMPORT_ERROR = "Import failed. Check that the file is a supported DNA text or PLINK file and try again."
GENERIC_ANALYZE_ERROR = "Analysis failed. Import the file again and try again."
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
        # AUD-46: no data-URI images are used (flags/logo are same-origin files).
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; "
        "connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; "
        "frame-ancestors 'none'; form-action 'self'"
    ),
}


def cleanup_sessions() -> None:
    with SESSIONS_LOCK:
        sessions = list(SESSIONS.values())
        SESSIONS.clear()
        for session in sessions:
            shutil.rmtree(session["directory"], ignore_errors=True)


def clear_all_sessions() -> None:
    with SESSIONS_LOCK:
        directories = [Path(session["directory"]) for session in SESSIONS.values()]
        SESSIONS.clear()
        try:
            directories.extend(directory for directory in SESSION_DIR.iterdir() if directory.is_dir())
        except OSError:
            pass
        for directory in directories:
            shutil.rmtree(directory, ignore_errors=True)


def prune_stale_sessions(max_age_seconds: int = SESSION_MAX_AGE_SECONDS) -> None:
    cutoff = time.time() - max_age_seconds
    removed: set[Path] = set()
    with SESSIONS_LOCK:
        try:
            directories = list(SESSION_DIR.iterdir())
        except OSError:
            directories = []
        for directory in directories:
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
    """Apply the retention policy during long-running servers, not only at startup.

    Called on startup, import, and analyze (SEC-02/AUD-02) so a long-running
    server that receives no further imports still expires sessions. The
    timestamp is updated only after a successful sweep, so a failed prune
    does not suppress the next attempt for an hour.
    """
    global _last_prune
    with SESSIONS_LOCK:
        now = time.time()
        if now - _last_prune < interval_seconds:
            return
        prune_stale_sessions()
        _last_prune = time.time()


def session_expired(session: dict, max_age_seconds: int = SESSION_MAX_AGE_SECONDS) -> bool:
    """Return True when a registered session is older than the retention policy."""
    created = session.get("createdAt")
    if not isinstance(created, (int, float)):
        try:
            created = Path(session["directory"]).stat().st_mtime
        except (KeyError, OSError, TypeError):
            return False
    return time.time() - float(created) > max_age_seconds


atexit.register(cleanup_sessions)


def safe_filename(value: str) -> str:
    """Return a traversal-free upload name that is safe on Windows (SEC-07/AUD-17).

    Directory components are stripped, empty/dot-only names fall back to a
    fixed name, trailing dots/spaces are removed, names are capped at 128
    characters (keeping a short extension), and Windows reserved device
    basenames (CON, NUL, COM1, ...) are rewritten with a leading underscore.
    """
    name = Path(unquote(value)).name
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", name).rstrip(". ")
    if not name or set(name) == {"."}:
        return "dna-upload"
    if len(name) > 128:
        suffix = Path(name).suffix
        if suffix and len(suffix) <= 11:
            name = name[: 128 - len(suffix)].rstrip(". ") + suffix
        else:
            name = name[:128].rstrip(". ")
        if not name or set(name) == {"."}:
            return "dna-upload"
    basename = name.split(".", 1)[0].strip().upper()
    if basename in WINDOWS_RESERVED_BASENAMES:
        name = "_" + name
    return name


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


def is_ipv6_bind_host(value: str) -> bool:
    """Return True for an IPv6 literal bind (AUD-47).

    ThreadingHTTPServer is AF_INET, so IPv6 binds fail closed at socket
    creation; main() rejects them earlier with a clear message instead.
    """
    return ":" in (value or "").strip()


# Synthetic single-profile label: a one-sample dataset needs no real FAM
# identifiers in API responses (AUD-21). Multi-sample datasets keep their
# samples because the profile chooser genuinely needs them (and only there).
IMPORTED_SAMPLE_PLACEHOLDER = {"familyId": "", "individualId": "Imported sample"}


def public_samples(dataset: dict) -> list[dict]:
    samples = dataset.get("samples") or []
    if len(samples) <= 1:
        return [dict(IMPORTED_SAMPLE_PLACEHOLDER)]
    return samples


def connect_snpedia_readonly() -> sqlite3.Connection:
    """Open the SNPedia snapshot read-only (AUD-48).

    mode=ro means analysis can never create or modify the snapshot file;
    a missing database fails instead of leaving an empty file behind.
    """
    return sqlite3.connect(f"{DATABASE.resolve().as_uri()}?mode=ro", uri=True)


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


def extract_zip_member(
    archive: zipfile.ZipFile,
    item: zipfile.ZipInfo,
    destination: Path,
    budget: list[int],
    per_file_limit: int | None = None,
) -> None:
    """Stream one member under the shared budget and a per-file actual cap.

    Declared ZipInfo sizes are only a fast pre-check by callers (AUD-22);
    the per-file limit here is enforced on bytes actually streamed, before
    the chunk that would exceed it is written. ``per_file_limit=None``
    reads MAX_ARCHIVE_FILE_BYTES at call time (monkeypatch-friendly).
    """
    limit = MAX_ARCHIVE_FILE_BYTES if per_file_limit is None else per_file_limit
    written = 0
    with archive.open(item) as source, destination.open("wb") as target:
        while True:
            chunk = source.read(1024 * 1024)
            if not chunk:
                break
            if written + len(chunk) > limit:
                raise ValueError(
                    "This ZIP member exceeds the local per-file extraction limit. "
                    + EXTRACTION_HINT
                )
            budget[0] -= len(chunk)
            if budget[0] < 0:
                raise ValueError(
                    "This ZIP expands beyond the local extraction limit. "
                    "Extract one dataset and upload it directly. " + EXTRACTION_HINT
                )
            target.write(chunk)
            written += len(chunk)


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
    # AUD-50 (documented leniency): markerCount counts attempted input rows,
    # like PLINK's BIM variant count -- missing/unsupported rows included.
    # Usable calls are the parsers' inputMarkers and analysis stats. Chr/pos
    # values are not validated beyond column position; they play no role in
    # analysis and provider spellings (X/M/...) vary too much to gate on.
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
                # AUD-22: a second member with the same stem+extension must
                # not silently replace the first; rejecting the archive is
                # the only safe reading of such a crafted duplicate.
                if suffix in by_stem.get(stem, {}):
                    raise ValueError(
                        "This ZIP contains duplicate PLINK files for the same dataset. "
                        "Extract one dataset and upload it directly. " + EXTRACTION_HINT
                    )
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
                try:
                    # AUD-22: the per-file cap inside extract_zip_member is
                    # enforced on actual streamed bytes, so a member whose
                    # header understated its size is skipped like one whose
                    # declared size was over the limit.
                    extract_zip_member(archive, item, destination, budget)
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


MISSING_GENOTYPES = frozenset({"--", "00", "NN", "-", "0", "."})


def raw_genotype(fields: list[str]) -> str:
    # Five-column rows are two separate allele fields: never fall back to
    # fields[3] alone, which would reinterpret a multi-base first allele
    # (e.g. an indel "AT") as a diploid SNV (C-03/AUD-09). Concatenating both
    # fields yields a non-SNV string that the caller counts as unsupported.
    if len(fields) >= 5:
        return fields[3] + fields[4]
    if len(fields) >= 4:
        return fields[3]
    return ""


def parse_raw_calls(path: Path) -> tuple[dict[str, tuple[str, str]], dict]:
    calls: dict[str, tuple[str, str]] = {}
    # AUD-28: once an rsID conflicts, it stays poisoned -- a third row must
    # not resurrect a call. Missing/unsupported rows do not retract a valid
    # call (a concatenation placeholder should not erase real data); they
    # are only counted, as before.
    conflicted: set[str] = set()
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
            if len(fields) >= 5:
                # A five-column no-call may spell each allele as a missing
                # token ("--" / "--"); that stays missing, not unsupported.
                # Any other non-single-base allele is unsupported below.
                allele_fields = [
                    field.upper().replace("/", "").replace("|", "").replace(",", "")
                    for field in fields[3:5]
                ]
                if all(field in MISSING_GENOTYPES or not field for field in allele_fields):
                    missing += 1
                    continue
            genotype = raw_genotype(fields).upper().replace("/", "").replace("|", "").replace(",", "")
            if not genotype or genotype in MISSING_GENOTYPES:
                missing += 1
                continue
            if not re.fullmatch(r"[ACGT]{2}", genotype):
                unsupported += 1
                continue
            call = tuple(sorted(genotype))
            if rsid in conflicted:
                duplicates += 1
                continue
            if rsid in calls and calls[rsid] != call:
                duplicates += 1
                calls.pop(rsid, None)
                conflicted.add(rsid)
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
    # Re-run the exact BED-size check at analyze time (SEC-09/AUD-19): the
    # import-time validation in validate_plink_set is not enough if the file
    # was truncated or altered between import and analyze (TOCTOU).
    with paths[".bim"].open("r", encoding="utf-8-sig", errors="replace") as variants:
        marker_count = sum(1 for line in variants if line.strip())
    if marker_count:
        expected_size = 3 + marker_count * sample_bytes
        actual_size = paths[".bed"].stat().st_size
        if actual_size != expected_size:
            raise ValueError(
                f"PLINK BED size is {actual_size} bytes, but {marker_count} variants and "
                f"{dataset['sampleCount']} samples require {expected_size} bytes."
            )
    calls: dict[str, tuple[str, str]] = {}
    conflicted: set[str] = set()  # AUD-28: poisoned rsIDs never resurrect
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
            # Exact single-base membership: "AC" in "ACGT" is True as a
            # substring test, so multi-character alleles must not pass
            # (SEC-08/AUD-18). They count as unsupported, never as calls.
            if allele1 not in VALID_ALLELES or allele2 not in VALID_ALLELES:
                unsupported += 1
                continue
            call = ((allele1, allele1) if code == 0 else
                    (allele1, allele2) if code == 2 else
                    (allele2, allele2))
            if rsid in conflicted:
                duplicates += 1
                continue
            if rsid in calls and calls[rsid] != tuple(sorted(call)):
                duplicates += 1
                calls.pop(rsid, None)
                conflicted.add(rsid)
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
    # AUD-48: read-only open, and closing() guarantees the handle is
    # released on error paths too, not only after a successful loop.
    with closing(connect_snpedia_readonly()) as connection:
        return _analyze_calls_open(connection, calls, counts, input_forward)


def _analyze_calls_open(
    connection: sqlite3.Connection,
    calls: dict[str, tuple[str, str]],
    counts: dict,
    input_forward: bool = True,
) -> dict:
    rsids = list(calls)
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
        # The complement page may only rescue a finding whose orientation is
        # unknown. With a known orientation it would contradict the
        # stabilized orientation (and the complementing already done above),
        # so such a call stays unresolved instead (C-02/AUD-08).
        known_orientation = orientation.strip().lower() not in {"", "unknown"}
        if direct_exists:
            genotype_title = direct_title
            matched_alleles = alleles
            strand = strand_matches[rsid]
            if strand == "complemented":
                complemented_count += 1
        elif complement_exists and not known_orientation:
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
        summary_text = genotype.get("summary", "")
        repute_text = genotype.get("repute", "")
        source_url = f"https://www.snpedia.com/index.php/{genotype_title.replace(';', '%3B').replace('(', '%28').replace(')', '%29')}"
        if ambiguous:
            # Both strand pages exist: never present the direct page's
            # annotation as the certain one (C-01/AUD-07, server side). The
            # finding keeps its provenance and the ambiguous flag, but the
            # quotable fields stay neutral and the source is the base variant
            # page, so downstream notes cannot quote one page as "the" text.
            magnitude = 0.0
            repute_text = ""
            summary_text = ""
            source_url = f"https://www.snpedia.com/index.php/{page_title}"
        gene = meta.get("gene", meta.get("gene_s", ""))
        annotations.append({
            "rsid": rsid,
            "gene": gene,
            "inputGenotype": ";".join(original_alleles),
            "orientedGenotype": ";".join(alleles),
            "genotype": ";".join(matched_alleles),
            "ambiguous": ambiguous,
            "magnitude": magnitude,
            "repute": repute_text,
            "summary": summary_text,
            "chromosome": meta.get("chromosome", ""),
            "position": meta.get("position", ""),
            "orientation": orientation,
            "strandMatch": strand,
            "source": source_url,
        })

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
    with data for fewer than half of the usable markers are skipped. Ranking uses
    the mean per-marker log-likelihood (C-08/AUD-26): summed log-likelihoods would
    favour a population merely for having fewer markers scored, because every
    term is <= 0. The optional stability value is the fraction of marker-level
    bootstrap resamples in which a population keeps its rank; it is a resolution
    check, not a probability.
    """
    populations = [item for item in panel.get("populations", []) if item.get("super") == region_key]
    required = max(2, int(len(observations) * 0.5))
    # Each entry: (mean log-likelihood per marker used, markers used, row, population)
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
            scored.append((log_likelihood / used, used, len(likelihoods), population))
            likelihoods.append(row)
    if not scored:
        return []
    scored.sort(key=lambda item: item[0], reverse=True)

    def resample_mean(row_index: int, indices: list[int]) -> float:
        total = 0.0
        present = 0
        for position in indices:
            value = likelihoods[row_index][position]
            if value is not None:
                total += math.log(value)
                present += 1
        return total / present if present else float("-inf")

    stability: dict[int, float] = {}
    if bootstrap > 0 and len(scored) > 1:
        generator = random.Random(seed)
        size = len(observations)
        tops = [0] * len(scored)
        for _ in range(bootstrap):
            indices = [generator.randrange(size) for _ in range(size)]
            best_index = max(
                range(len(scored)),
                key=lambda index: resample_mean(scored[index][2], indices),
            )
            tops[best_index] += 1
        for position, (_mean_log_likelihood, _used, _row_index, population) in enumerate(scored):
            stability[position] = round(tops[position] / bootstrap, 4)

    best_mean = scored[0][0]
    # Scale the per-marker gap back to a common marker count so `relative`
    # keeps its previous meaning when every population uses the same markers.
    reference_markers = max(used for _mean, used, _row, _pop in scored)
    return [
        {
            "key": population["key"],
            "name": population.get("name", population["key"]),
            "super": population.get("super", region_key),
            "markers": used,
            "relative": round(math.exp((mean_log_likelihood - best_mean) * reference_markers), 4),
            "stability": stability.get(position, 0.0),
        }
        for position, (mean_log_likelihood, used, _row_index, population) in enumerate(scored[:limit])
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
    palindromic = missing = unmapped = invalid = 0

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
        # AUD-27: "palindromic" means only an A/T or C/G allele pair whose
        # strand orientation is ambiguous. Wrong allele counts and
        # missing/non-numeric frequencies are broken reference data and
        # are counted separately as "invalid" (checked first, so a marker
        # that is both is reported by its data defect, not its alleles).
        if len(alleles) != 2 or any(
            isinstance(frequencies.get(key), bool)
            or not isinstance(frequencies.get(key), (int, float))
            for key in region_keys
        ):
            row["status"] = "invalid"
            invalid += 1
            marker_rows.append(row)
            continue
        if frozenset(alleles) in PALINDROMIC:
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
        "invalid": invalid,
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
    # AUD-49 (server part): a one-region panel has no runner-up; margin
    # stays None instead of raising into a misleading load-failure path.
    result["margin"] = (
        round(proportions[ranking[0]] - proportions[ranking[1]], 6)
        if len(ranking) > 1
        else None
    )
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
    # Per-operation idle socket timeout (SEC-04/AUD-05): a stalled client
    # cannot hold a thread forever, while a steadily transferring upload
    # keeps resetting the timer on every chunk.
    timeout = REQUEST_TIMEOUT_SECONDS

    def version_string(self) -> str:
        return self.server_version

    def log_message(self, _format: str, *args) -> None:
        return

    def send_error(self, code, message=None, explain=None) -> None:
        """Send a generic error with the same security headers as successes.

        SEC-06/AUD-16: framework-generated errors (404/501/malformed
        requests) previously bypassed SECURITY_HEADERS, and the default
        body can echo request-derived text. Both are avoided here.
        """
        self.close_connection = True
        reason = self.responses.get(code, ("Error", ""))[0]
        body = f"{code} {reason}\n".encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        for name, value in SECURITY_HEADERS.items():
            self.send_header(name, value)
        self.end_headers()
        if getattr(self, "command", "") != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass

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

    def method_not_allowed(self, method: str) -> None:
        """Reject unsupported verbs with 405 after the Host check (SEC-06)."""
        if not self.request_is_permitted(method):
            return
        self.close_connection = True
        if method == "HEAD":
            self.send_response(405)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", "0")
            self.send_header("Cache-Control", "no-store")
            for name, value in SECURITY_HEADERS.items():
                self.send_header(name, value)
            self.end_headers()
            return
        self.send_json(405, {"error": "Method not allowed."})

    def do_PUT(self) -> None:
        self.method_not_allowed("PUT")

    def do_DELETE(self) -> None:
        self.method_not_allowed("DELETE")

    def do_PATCH(self) -> None:
        self.method_not_allowed("PATCH")

    def do_HEAD(self) -> None:
        self.method_not_allowed("HEAD")

    def do_OPTIONS(self) -> None:
        self.method_not_allowed("OPTIONS")

    def do_TRACE(self) -> None:
        self.method_not_allowed("TRACE")

    def do_CONNECT(self) -> None:
        self.method_not_allowed("CONNECT")

    def do_GET(self) -> None:
        if not self.request_is_permitted("GET"):
            return
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            return self.send_json(200, {"local": True, "snpediaIndex": DATABASE.exists()})
        relative = unquote(parsed.path.lstrip("/")) or "index.html"
        target = (ROOT / relative).resolve()
        if ROOT not in target.parents:
            return self.send_json(404, {"error": "Not found."})
        static_path = target.relative_to(ROOT).as_posix()
        if (
            static_path not in STATIC_FILES
            and static_path not in FLAG_ASSETS
            and not COUNTRY_FLAG_PATTERN.fullmatch(static_path)
            and not re.fullmatch(r"data/genes/(?:[A-Z_]|index)\.json", static_path)
        ):
            return self.send_json(404, {"error": "Not found."})
        if not target.is_file():
            return self.send_json(404, {"error": "Not found."})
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
            with SESSIONS_LOCK:
                session = SESSIONS.pop(session_id, None)
                if session:
                    shutil.rmtree(session["directory"], ignore_errors=True)
            return self.send_json(200, {"cleared": True})
        if parsed.path == "/api/reset-all":
            # AUD-06 (minimal mitigation): wiping every session is bulk
            # destructive authority, so under --allow-remote only a
            # loopback peer may do it. The full per-session secret model
            # stays Decision-needed: enforcing a secret server-side today
            # would break the current app.js client (it sends only the
            # bearer sessionId; app.js is outside this change's scope),
            # while optional enforcement would be a no-op an attacker
            # simply omits. A loopback peer check also cannot stop local
            # processes by construction; it only closes the remote case.
            peer = self.client_address[0] if self.client_address else ""
            if not is_loopback_host(peer):
                return self.send_json(
                    403, {"error": "Clearing all local sessions requires a loopback connection."}
                )
            clear_all_sessions()
            return self.send_json(200, {"cleared": True})
        return self.send_json(404, {"error": "Not found."})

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
        # Bound concurrent uploads (SEC-04/AUD-05); a single-user browser
        # import never needs more than one in flight.
        if not _IMPORT_SEMAPHORE.acquire(blocking=False):
            return self.send_json(429, {"error": "Too many concurrent imports. Wait for the current import to finish."})
        try:
            return self._import_file_inner(parsed)
        finally:
            _IMPORT_SEMAPHORE.release()

    def _import_file_inner(self, parsed) -> None:
        prune_stale_sessions_if_due()
        with SESSIONS_LOCK:
            if len(SESSIONS) >= MAX_SESSIONS:
                return self.send_json(429, {"error": "Too many local import sessions. Delete local DNA data and try again."})
        session_id = uuid.uuid4().hex
        directory = SESSION_DIR / session_id
        directory.mkdir(parents=True)
        # AUD-21: prefer a filename header so the name need not travel in
        # the URL query; the query parameter stays as fallback for the
        # current app.js client (switching it is a frontend follow-up).
        filename = safe_filename(
            self.headers.get("X-Helix-Filename")
            or parse_qs(parsed.query).get("filename", ["dna-upload"])[0]
        )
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
            if zipfile.is_zipfile(upload_path):
                # AUD-03 (duplication part only; encryption-at-rest stays
                # Decision-needed): extracted members are the datasets now,
                # so the uploaded container is a second full copy. Delete
                # it unless a dataset path somehow is the container itself.
                # A non-ZIP raw upload is its own dataset and stays (one copy).
                dataset_paths = set()
                for dataset in datasets:
                    if "path" in dataset:
                        dataset_paths.add(Path(dataset["path"]).resolve())
                    dataset_paths.update(
                        Path(path).resolve() for path in dataset.get("paths", {}).values()
                    )
                if upload_path.resolve() not in dataset_paths:
                    try:
                        upload_path.unlink(missing_ok=True)
                    except OSError:
                        pass
            with SESSIONS_LOCK:
                # A concurrent reset/prune may have removed this still
                # unregistered directory; fail cleanly instead of registering
                # a session whose files are gone (SEC-09/AUD-19).
                if not directory.is_dir():
                    raise ValueError("The import session is no longer available.")
                # AUD-06 Decision-needed (see reset-all): a separate
                # per-session secret would need a coordinated app.js client
                # change; the unguessable bearer ID remains the authority
                # for analyze/reset within the loopback threat model.
                SESSIONS[session_id] = {"directory": directory, "datasets": datasets, "createdAt": time.time()}
            # AUD-21: single-sample datasets expose only the synthetic
            # placeholder label, never raw FAM identifiers; multi-sample
            # datasets keep samples solely for the profile chooser.
            public = [
                {
                    **{key: value for key, value in dataset.items() if key not in {"path", "paths", "samples"}},
                    "samples": public_samples(dataset),
                }
                for dataset in datasets
            ]
            return self.send_json(200, {"sessionId": session_id, "datasets": public})
        except Exception:
            # Generic client message only (SEC-06/AUD-16): exception text can
            # embed absolute session paths or ZIP member names.
            shutil.rmtree(directory, ignore_errors=True)
            return self.send_json(400, {"error": GENERIC_IMPORT_ERROR})

    def analyze(self) -> None:
        # Retention is enforced here too, not only at startup/import
        # (SEC-02/AUD-02), and the per-session age check below expires a
        # session even when the hourly sweep is not due.
        prune_stale_sessions_if_due()
        payload = self.read_json()
        session_id = session_id_from(payload)
        result = None
        # Holding the lock through parsing prevents a concurrent prune/reset
        # from deleting the dataset files mid-analysis (SEC-09/AUD-19).
        with SESSIONS_LOCK:
            session = SESSIONS.get(session_id) if session_id else None
            if session and session_expired(session):
                SESSIONS.pop(session_id, None)
                shutil.rmtree(session["directory"], ignore_errors=True)
                session = None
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
                # AUD-21: heroes show the dataset name only, so a real FAM
                # sample is returned only for an explicit multi-profile
                # choice; single-profile analyses get the placeholder.
                result["sample"] = (
                    dataset["samples"][sample_index]
                    if len(dataset.get("samples") or []) > 1
                    else dict(IMPORTED_SAMPLE_PLACEHOLDER)
                )
                result["dataset"] = {key: dataset[key] for key in ("name", "format", "sampleCount", "markerCount")}
                result["warnings"] = dataset.get("warnings", [])
            except Exception:
                # Generic client message only (SEC-06/AUD-16): exception text
                # can embed absolute session paths.
                result = None
        if result is None:
            return self.send_json(400, {"error": GENERIC_ANALYZE_ERROR})
        return self.send_json(200, result)


def main() -> None:
    parser = argparse.ArgumentParser(description="Helix local SNPedia analysis server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=4173)
    parser.add_argument(
        "--allow-remote",
        action="store_true",
        help=(
            "Allow a non-loopback bind (AUD-01). WARNING: this exposes an "
            "unauthenticated, unencrypted plaintext HTTP service: anyone who can "
            "reach it can upload files, delete all sessions, and read analyses "
            "for any session ID they learn; DNA data and session IDs travel in "
            "cleartext. The Host check is not authentication. Do not use this "
            "on untrusted, public, or shared LAN networks; loopback is the "
            "only supported posture."
        ),
    )
    args = parser.parse_args()
    if is_ipv6_bind_host(args.host):
        # AUD-47: IPv6 binds fail closed anyway (AF_INET server); say so
        # plainly instead of surfacing a raw socket error.
        raise SystemExit(
            f"Refusing to bind {args.host!r}: IPv6 binds are not supported by this "
            "server. Use --host 127.0.0.1 (the loopback default) or an IPv4 address."
        )
    if not is_loopback_host(args.host) and not args.allow_remote:
        raise SystemExit(
            f"Refusing to bind {args.host!r}: Helix is local-only by default. "
            "Use --host 127.0.0.1, or pass --allow-remote explicitly only if you understand "
            "that --allow-remote exposes an unauthenticated, unencrypted plaintext service: "
            "anyone who can reach it can upload files, delete all sessions, and read analyses "
            "for session IDs they learn, and DNA data travels in cleartext. "
            "Never use --allow-remote on untrusted, public, or shared LAN networks."
        )
    if not is_loopback_host(args.host):
        print(
            "WARNING: binding beyond loopback with --allow-remote. Helix has NO "
            "authentication and NO TLS: uploaded DNA, analyses, and session IDs "
            "travel unencrypted, and anyone who can reach this address can upload "
            "files, delete all sessions, and read analyses for session IDs they "
            "learn. The Host check is not authentication. Use only on a trusted "
            "network you control; never on untrusted, public, or shared LAN networks. "
            "Loopback (127.0.0.1) is the only supported posture."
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
