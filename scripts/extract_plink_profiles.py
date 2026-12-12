"""Extract single-sample PLINK profiles from a large multi-sample PLINK set.

Helix imports at most one profile at a time from a PLINK BED/BIM/FAM set, and it
refuses archives that expand past its local limit. A merged 23andMe-style export can
hold thousands of samples and several gigabytes, so this helper streams the BED and
writes one small single-sample triplet per requested profile. The genotypes never
leave the machine and nothing is printed except counts and file paths.

    python scripts/extract_plink_profiles.py 23andme.zip --samples 1,3,4
    python scripts/extract_plink_profiles.py 23andme.zip --dataset 23andme_filtered \
        --samples 1,2,3 --bundle data/profiles/three-profiles.zip

The .fam of every extracted profile is rewritten to an anonymous label so the
original sample identifiers are not copied into the new files.
"""
from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BED_MAGIC = b"\x6c\x1b\x01"
PLINK_SUFFIXES = (".bed", ".bim", ".fam")


def sample_bytes(sample_count: int) -> int:
    """Bytes per variant row, two bits per sample, as used by PLINK 1 BED."""
    return (sample_count + 3) // 4


def read_fam(handle) -> list[str]:
    """Return the individual IDs of a FAM, rejecting header and blank lines."""
    identifiers: list[str] = []
    for line_number, raw in enumerate(handle, 1):
        fields = raw.decode("utf-8-sig", "replace").split()
        if not fields:
            raise ValueError(f"PLINK FAM contains a blank line at line {line_number}.")
        if len(fields) < 2:
            raise ValueError(
                f"PLINK FAM line {line_number} does not contain a family and individual ID."
            )
        if line_number == 1 and fields[0].lower() == "fid" and fields[1].lower() == "iid":
            raise ValueError("PLINK FAM must not contain a header row.")
        identifiers.append(fields[1])
    if not identifiers:
        raise ValueError("PLINK FAM contains no samples.")
    return identifiers


def count_markers(handle) -> int:
    """Count BIM rows without keeping them in memory."""
    markers = 0
    for line_number, raw in enumerate(handle, 1):
        fields = raw.split()
        if not fields:
            raise ValueError(f"PLINK BIM contains a blank line at line {line_number}.")
        if len(fields) < 6:
            raise ValueError(f"PLINK BIM line {line_number} does not contain six columns.")
        markers += 1
    if markers == 0:
        raise ValueError("PLINK BIM contains no variants.")
    return markers


def complete_sets(entries: list[zipfile.ZipInfo]) -> dict[str, dict[str, zipfile.ZipInfo]]:
    """Group BED/BIM/FAM archive members by their shared stem."""
    by_stem: dict[str, dict[str, zipfile.ZipInfo]] = {}
    for item in entries:
        suffix = Path(item.filename).suffix.lower()
        if suffix in PLINK_SUFFIXES:
            stem = str(Path(item.filename).with_suffix("")).lower()
            by_stem.setdefault(stem, {})[suffix] = item
    return {
        stem: files for stem, files in by_stem.items()
        if all(suffix in files for suffix in PLINK_SUFFIXES)
    }


def pick_dataset(available: dict[str, dict[str, zipfile.ZipInfo]], requested: str | None) -> str:
    if not available:
        raise SystemExit("No complete BED/BIM/FAM set was found in the archive.")
    if requested:
        wanted = requested.lower().removesuffix(".bed").removesuffix(".bim").removesuffix(".fam")
        for stem in available:
            if stem == wanted or Path(stem).name == wanted:
                return stem
        raise SystemExit(
            f"Dataset {requested!r} was not found. Available: {', '.join(sorted(available))}."
        )
    return min(available, key=lambda stem: Path(stem).name)


def parse_selection(values: list[str], sample_count: int) -> list[int]:
    """Turn 1-based sample numbers into 0-based offsets."""
    if not values:
        raise SystemExit("Select at least one sample with --samples.")
    selected: list[int] = []
    for value in values:
        try:
            number = int(value)
        except ValueError:
            raise SystemExit(f"Sample {value!r} is not a number; use 1-based sample numbers.")
        if not 1 <= number <= sample_count:
            raise SystemExit(f"Sample {number} is outside 1..{sample_count}.")
        if number - 1 not in selected:
            selected.append(number - 1)
    return selected


def write_bundle(path: Path, records: list[dict]) -> Path:
    """Bundle single-sample triplets into one ZIP the Helix importer accepts."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Write beside the destination and promote on success so a failed bundle
    # never leaves a partial ZIP of extracted genotypes behind.
    part = path.with_name(path.name + ".part")
    try:
        with zipfile.ZipFile(part, "w", compression=zipfile.ZIP_DEFLATED) as target:
            for record in records:
                for suffix in PLINK_SUFFIXES:
                    source = record[suffix[1:]]
                    target.write(source, arcname=source.name)
        part.replace(path)
    except BaseException:
        try:
            part.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return path


def _close_target_handles(targets: list[dict]) -> None:
    """Close and drop any still-open output handles (safe to call repeatedly)."""
    for target in targets:
        for key in ("bim_handle", "bed_handle"):
            handle = target.pop(key, None)
            if handle is not None:
                try:
                    handle.close()
                except OSError:
                    pass
        target.pop("buffer", None)


def _remove_parts(targets: list[dict]) -> None:
    """Unlink every ``.part`` file for *targets*, ignoring cleanup errors."""
    for target in targets:
        for suffix in ("bed", "bim", "fam"):
            part = target.get(f"{suffix}_part")
            if part is not None:
                try:
                    part.unlink(missing_ok=True)
                except OSError:
                    pass


def extract(
    archive: Path,
    dataset: str | None,
    samples: list[str],
    output: Path,
    bundle: Path | None = None,
    per_profile_zips: bool = False,
) -> list[dict]:
    """Stream the archive and write one single-sample PLINK triplet per sample."""
    archive = Path(archive)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    written: list[dict] = []
    try:
        source = zipfile.ZipFile(archive)
    except zipfile.BadZipFile as error:
        raise SystemExit(f"{archive} is not a ZIP archive: {error}")
    with source:
        entries = [item for item in source.infolist() if not item.is_dir()]
        available = complete_sets(entries)
        stem = pick_dataset(available, dataset)
        files = available[stem]
        with source.open(files[".fam"]) as handle:
            sample_count = len(read_fam(handle))
        with source.open(files[".bim"]) as handle:
            marker_count = count_markers(handle)
        expected = 3 + marker_count * sample_bytes(sample_count)
        declared = files[".bed"].file_size
        if declared != expected:
            raise SystemExit(
                f"{files['.bed'].filename} is {declared} bytes, but {marker_count} variants "
                f"and {sample_count} samples require {expected} bytes. The set is truncated; "
                "extract it again from the source."
            )
        selected = parse_selection(samples, sample_count)
        width = sample_bytes(sample_count)
        label = Path(stem).name
        targets = []
        for position, index in enumerate(selected, 1):
            base = output / f"{label}-profile-{position}"
            target = {
                "index": index,
                "label": f"profile-{position}",
                "bed": base.with_suffix(".bed"),
                "bim": base.with_suffix(".bim"),
                "fam": base.with_suffix(".fam"),
            }
            # Write to .part names first: a corrupt archive must not leave a
            # plausible-looking but truncated PLINK set behind.
            for suffix in ("bed", "bim", "fam"):
                target[f"{suffix}_part"] = target[suffix].with_name(
                    target[suffix].name + ".part"
                )
            targets.append(target)

        # Any failure below (corrupt/truncated archive, size mismatch, I/O
        # error) must not leave .part files holding partial genotype bytes,
        # nor a half-promoted triplet, in the output directory.
        promoted: list[Path] = []
        try:
            # One streaming pass over the BIM duplicates the marker table.
            try:
                with source.open(files[".bim"]) as handle:
                    for target in targets:
                        target["bim_handle"] = target["bim_part"].open("wb")
                    for line in handle:
                        for target in targets:
                            target["bim_handle"].write(line)
            finally:
                _close_target_handles(targets)

            try:
                for target in targets:
                    target["bed_handle"] = target["bed_part"].open("wb")
                    target["bed_handle"].write(BED_MAGIC)
                    target["buffer"] = bytearray()
                with source.open(files[".bed"]) as handle:
                    if handle.read(3) != BED_MAGIC:
                        raise SystemExit(
                            "This PLINK file is not in variant-major BED format; "
                            "re-export it with --make-bed."
                        )
                    rows = 0
                    while True:
                        row = handle.read(width)
                        if not row:
                            break
                        if len(row) != width:
                            raise SystemExit("The BED ended in the middle of a variant row.")
                        for target in targets:
                            shift = (target["index"] % 4) * 2
                            target["buffer"].append((row[target["index"] // 4] >> shift) & 3)
                        rows += 1
                        if len(targets[0]["buffer"]) >= 1 << 16:
                            for target in targets:
                                target["bed_handle"].write(target["buffer"])
                                target["buffer"].clear()
                    if rows != marker_count:
                        raise SystemExit(
                            f"The BED holds {rows} variant rows but the BIM lists {marker_count}."
                        )
                    for target in targets:
                        if target["buffer"]:
                            target["bed_handle"].write(target["buffer"])
                            target["buffer"].clear()
            finally:
                _close_target_handles(targets)

            # Validate every target and write every anonymous FAM .part
            # before promoting any of them, so one bad target cannot leave
            # an earlier profile's finished triplet behind on failure.
            for target in targets:
                size = target["bed_part"].stat().st_size
                if size != 3 + marker_count:
                    raise SystemExit(
                        f"{target['bed'].name} would be {size} bytes, expected {3 + marker_count}."
                    )
                target["fam_part"].write_text(
                    f"0 {target['label']} 0 0 0 -1\n", encoding="utf-8"
                )
            for target in targets:
                target["bim_part"].replace(target["bim"])
                promoted.append(target["bim"])
                target["bed_part"].replace(target["bed"])
                promoted.append(target["bed"])
                target["fam_part"].replace(target["fam"])
                promoted.append(target["fam"])
            for target in targets:
                written.append({
                    "label": target["label"],
                    "sample": target["index"] + 1,
                    "bed": target["bed"],
                    "bim": target["bim"],
                    "fam": target["fam"],
                    "markers": marker_count,
                })
        except BaseException:
            _close_target_handles(targets)
            _remove_parts(targets)
            for path in promoted:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass
            raise

        if bundle:
            bundle = write_bundle(bundle, written)
        if per_profile_zips:
            for record in written:
                record["zip"] = write_bundle(output / f"{record['label']}.zip", [record])
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Extract single-sample PLINK profiles from a multi-sample archive."
    )
    parser.add_argument("archive", type=Path, help="ZIP archive holding a BED/BIM/FAM set")
    parser.add_argument(
        "--dataset", help="Dataset stem inside the archive (default: the first one found)",
    )
    parser.add_argument(
        "--samples", default="1,2,3",
        help="1-based sample numbers, comma separated (default: 1,2,3)",
    )
    parser.add_argument(
        "--output", type=Path, default=ROOT / "data" / "profiles",
        help="Directory for the extracted triplets (default: data/profiles)",
    )
    parser.add_argument(
        "--bundle", type=Path,
        help="Also write one ZIP containing the extracted triplets, for the profile chooser",
    )
    parser.add_argument(
        "--per-profile-zips", action="store_true",
        help="Also write one ZIP per profile, ready to upload when it is your only profile",
    )
    parser.add_argument(
        "--list-samples", action="store_true",
        help="Only report how many samples each dataset holds",
    )
    arguments = parser.parse_args(argv)

    if arguments.list_samples:
        with zipfile.ZipFile(arguments.archive) as source:
            available = complete_sets([item for item in source.infolist() if not item.is_dir()])
            for stem, files in sorted(available.items()):
                with source.open(files[".fam"]) as handle:
                    count = len(read_fam(handle))
                print(f"{Path(stem).name}: {count} samples")
        return 0

    written = extract(
        arguments.archive,
        arguments.dataset,
        arguments.samples.split(","),
        arguments.output,
        arguments.bundle,
        arguments.per_profile_zips,
    )
    for record in written:
        print(
            f"{record['label']} (sample {record['sample']}): "
            f"{record['markers']} markers -> {record['bed']}"
        )
        if record.get("zip"):
            print(f"  uploadable: {record['zip']}")
    if arguments.bundle:
        print(f"bundle: {Path(arguments.bundle)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
