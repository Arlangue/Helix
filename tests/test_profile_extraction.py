from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

import server
from scripts.extract_plink_profiles import complete_sets, extract, read_fam, write_bundle

MAGIC = b"\x6c\x1b\x01"
BIM = (
    "1 rs3131972 0 752721 A G\n"
    "1 rs4475691 0 846808 C T\n"
    "1 rs7537756 0 854250 G A\n"
)
FAM = (
    "user1_file9_yearofbirth_1985_sex_XY user1_file9_yearofbirth_1985_sex_XY 0 0 0 -9\n"
    "user6_file5_yearofbirth_1959_sex_XY user6_file5_yearofbirth_1959_sex_XY 0 0 0 -9\n"
    "user8_file2_yearofbirth_unknown_sex_XX user8_file2_yearofbirth_unknown_sex_XX 0 0 0 -9\n"
)


def bed_row(sample_codes: list[int]) -> int:
    """Pack up to four 0b00/0b01/0b10/0b11 sample codes into one BED byte."""
    packed = 0
    for index, code in enumerate(sample_codes):
        packed |= code << (2 * index)
    return packed


def write_archive(path: Path, rows: list[list[int]], bim: str = BIM, fam: str = FAM) -> None:
    bed = MAGIC + bytes(bed_row(row) for row in rows)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("23andme.bim", bim)
        archive.writestr("23andme.fam", fam)
        archive.writestr("23andme.bed", bed)


class ProfileExtractionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.archive = self.root / "23andme.zip"
        self.output = self.root / "profiles"
        # Three samples; per marker: 0 = hom A1, 1 = missing, 2 = het, 3 = hom A2.
        self.rows = [[0, 3, 2], [2, 0, 3], [3, 2, 0]]
        write_archive(self.archive, self.rows)

    def test_complete_set_discovery_and_fam_reading(self) -> None:
        with zipfile.ZipFile(self.archive) as archive:
            entries = [item for item in archive.infolist() if not item.is_dir()]
            available = complete_sets(entries)
            self.assertEqual(list(available), ["23andme"])
            with archive.open(available["23andme"][".fam"]) as handle:
                self.assertEqual(len(read_fam(handle)), 3)

    def test_each_profile_matches_its_source_sample(self) -> None:
        written = extract(self.archive, None, ["1", "3"], self.output)
        self.assertEqual([record["label"] for record in written], ["profile-1", "profile-2"])
        expected = {
            0: [("A", "A"), ("C", "T"), ("A", "A")],
            2: [("A", "G"), ("T", "T"), ("G", "G")],
        }
        for record, sample_index in zip(written, (0, 2)):
            paths = {suffix: record[suffix[1:]] for suffix in (".bed", ".bim", ".fam")}
            samples = server.parse_fam(paths[".fam"])
            self.assertEqual(server.validate_plink_set(paths, samples), 3)
            calls, counts = server.parse_plink_calls({"sampleCount": 1, "paths": paths}, 0)
            self.assertEqual([calls["rs3131972"], calls["rs4475691"], calls["rs7537756"]],
                             expected[sample_index])
            self.assertEqual(counts["missingCalls"], 0)
            self.assertEqual(counts["unsupportedMarkers"], 0)

    def test_fam_is_anonymous_and_keeps_placeholder_family(self) -> None:
        written = extract(self.archive, None, ["1"], self.output)
        text = written[0]["fam"].read_text(encoding="utf-8")
        self.assertEqual(text, "0 profile-1 0 0 0 -1\n")
        self.assertNotIn("user", text)
        self.assertNotIn("yearofbirth", text)

    def test_missing_sample_call_stays_a_no_call(self) -> None:
        archive = self.root / "missing.zip"
        write_archive(archive, [[1, 0, 0], [2, 1, 0], [3, 0, 1]])
        written = extract(archive, None, ["1"], self.output)
        paths = {suffix: written[0][suffix[1:]] for suffix in (".bed", ".bim", ".fam")}
        calls, counts = server.parse_plink_calls({"sampleCount": 1, "paths": paths}, 0)
        self.assertEqual(counts["missingCalls"], 1)
        self.assertEqual(counts["unsupportedMarkers"], 0)
        self.assertEqual(sorted(calls), ["rs4475691", "rs7537756"])

    def test_bundle_is_importable_by_the_server(self) -> None:
        bundle = self.root / "three-profiles.zip"
        written = extract(self.archive, None, ["1", "2", "3"], self.output, bundle)
        self.assertEqual(len(written), 3)
        self.assertTrue(bundle.is_file())
        destination = self.root / "extracted"
        destination.mkdir()
        datasets = server.zip_datasets(bundle, destination)
        self.assertEqual(len(datasets), 3)
        for dataset in datasets:
            self.assertEqual(dataset["format"], "PLINK binary")
            self.assertEqual(dataset["sampleCount"], 1)
            self.assertEqual(dataset["markerCount"], 3)
            self.assertEqual(dataset["samples"][0]["individualId"],
                             f"profile-{datasets.index(dataset) + 1}")

    def test_per_profile_zip_holds_one_single_sample_set(self) -> None:
        written = extract(self.archive, None, ["2"], self.output, per_profile_zips=True)
        bundle = written[0]["zip"]
        with zipfile.ZipFile(bundle) as archive:
            self.assertEqual(
                sorted(archive.namelist()),
                ["23andme-profile-1.bed", "23andme-profile-1.bim", "23andme-profile-1.fam"],
            )

    def test_selecting_an_out_of_range_sample_is_refused(self) -> None:
        with self.assertRaises(SystemExit):
            extract(self.archive, None, ["4"], self.output)
        with self.assertRaises(SystemExit):
            extract(self.archive, None, ["0"], self.output)

    def test_truncated_bed_is_refused_before_extraction(self) -> None:
        broken = self.root / "broken.zip"
        with zipfile.ZipFile(broken, "w") as archive:
            archive.writestr("set.bim", BIM)
            archive.writestr("set.fam", FAM)
            archive.writestr("set.bed", MAGIC + bytes([0b00_00_00_00]))
        with self.assertRaises(SystemExit):
            extract(broken, None, ["1"], self.output)

    def test_corrupt_archive_leaves_no_finished_plink_set(self) -> None:
        corrupt = self.root / "corrupt.zip"
        write_archive(corrupt, self.rows)
        data = bytearray(corrupt.read_bytes())
        start = data.index(MAGIC)
        data[start + 3] ^= 0xFF
        corrupt.write_bytes(bytes(data))
        with self.assertRaises(Exception):
            extract(corrupt, None, ["1"], self.output)
        for suffix in (".bed", ".bim", ".fam"):
            self.assertFalse((self.output / f"23andme-profile-1{suffix}").exists())
        # AUD-39/L3: partial .part genotype bytes must not survive either.
        self.assertEqual(list(self.output.rglob("*.part")), [])

    def test_bad_bed_magic_failure_leaves_no_part_files(self) -> None:
        # AUD-39/L3: declared size is correct, so extraction creates .part
        # BIM/BED targets before the magic check fails; cleanup must remove
        # every .part file and promote nothing.
        broken = self.root / "bad-magic.zip"
        bed = b"BAD" + bytes(bed_row(row) for row in self.rows)
        with zipfile.ZipFile(broken, "w") as archive:
            archive.writestr("23andme.bim", BIM)
            archive.writestr("23andme.fam", FAM)
            archive.writestr("23andme.bed", bed)
        with self.assertRaises(SystemExit):
            extract(broken, None, ["1"], self.output)
        self.assertEqual(list(self.output.iterdir()), [])

    def test_failed_bundle_write_leaves_no_part_zip(self) -> None:
        # AUD-39/L3 (bundle path): a missing source member fails the bundle
        # write; neither the bundle nor its .part sibling may remain.
        bundle = self.root / "broken-bundle.zip"
        missing = {"bed": self.root / "missing.bed", "bim": self.root / "missing.bim",
                   "fam": self.root / "missing.fam"}
        with self.assertRaises(Exception):
            write_bundle(bundle, [missing])
        self.assertFalse(bundle.exists())
        self.assertFalse(bundle.with_name(bundle.name + ".part").exists())

    def test_dataset_name_must_match_when_requested(self) -> None:
        with self.assertRaises(SystemExit):
            extract(self.archive, "23andme_filtered", ["1"], self.output)


if __name__ == "__main__":
    unittest.main()
