"""AUD-15/M2: gene-partition serving coverage.

Gene partitions under ``data/genes/`` are served only through the regex in
``server.Handler.do_GET`` (not ``STATIC_FILES``) and fetched by ``app.js``.
Serving tests below use a synthetic partition tree in a temporary ROOT so
they are deterministic without depending on the generated partitions;
a final test pins the real index<->partition consistency on disk.
"""

import http.client
import json
import threading
import unittest
from pathlib import Path

import server
from scripts.build_gene_reference import gene_partition


ROOT = Path(__file__).resolve().parents[1]


class SyntheticGeneServingTests(unittest.TestCase):
    def setUp(self) -> None:
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.synthetic_root = Path(self._tmp.name).resolve()
        genes = self.synthetic_root / "data" / "genes"
        genes.mkdir(parents=True)
        self.partition_a = {"SYN": {"gene": "SYN", "variantCount": 1, "variants": []}}
        self.partition_default = {"1GENE": {"gene": "1GENE", "variantCount": 0, "variants": []}}
        self.index = {
            "SYN": {"partition": "A", "variantCount": 1},
            "1GENE": {"partition": "_", "variantCount": 0},
        }
        (genes / "A.json").write_text(json.dumps(self.partition_a), encoding="utf-8")
        (genes / "_.json").write_text(json.dumps(self.partition_default), encoding="utf-8")
        (genes / "index.json").write_text(json.dumps(self.index), encoding="utf-8")
        # Files that exist on disk but must NOT be served: the regex allows
        # exactly one uppercase letter (or "_") -- or "index" -- then .json.
        # (No lowercase "a.json" fixture: on case-insensitive filesystems it
        # would overwrite "A.json"; lowercase rejection is pinned by the
        # direct regex test below instead.)
        (genes / "AB.json").write_text("{}", encoding="utf-8")
        (genes / "A.txt").write_text("synthetic", encoding="utf-8")
        (self.synthetic_root / "secret.json").write_text("{}", encoding="utf-8")

        self.original_root = server.ROOT
        server.ROOT = self.synthetic_root
        self.addCleanup(setattr, server, "ROOT", self.original_root)
        self.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(
            target=self.httpd.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
        )
        self.thread.start()
        self.addCleanup(self._stop_server)

    def _stop_server(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    def get(self, path: str):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            connection.request("GET", path, headers={"Host": f"127.0.0.1:{self.port}"})
            response = connection.getresponse()
            return response.status, response.getheader("Content-Type"), response.read()
        finally:
            connection.close()

    def test_synthetic_gene_partitions_and_index_are_served(self) -> None:
        for path, expected in (
            ("/data/genes/A.json", self.partition_a),
            ("/data/genes/_.json", self.partition_default),
            ("/data/genes/index.json", self.index),
        ):
            with self.subTest(path=path):
                status, content_type, body = self.get(path)
                self.assertEqual(status, 200)
                self.assertIn("application/json", content_type or "")
                self.assertEqual(json.loads(body), expected)

    def test_non_partition_gene_paths_are_not_served(self) -> None:
        for path in (
            "/data/genes/AB.json",
            "/data/genes/A.txt",
            "/data/genes/",
            # Resolves inside the root but is not an allowlisted partition.
            "/data/genes/%2e%2e/%2e%2e/secret.json",
            # Escapes the root entirely.
            "/%2e%2e%2fsecret.json",
        ):
            with self.subTest(path=path):
                status, _content_type, _body = self.get(path)
                self.assertEqual(status, 404)

    def test_gene_partition_regex_shape(self) -> None:
        # Direct regex contract (also covers lowercase, which HTTP cannot
        # distinguish on case-insensitive filesystems).
        import re

        pattern = r"data/genes/(?:[A-Z_]|index)\.json"
        for allowed in ("data/genes/A.json", "data/genes/_.json", "data/genes/index.json"):
            self.assertIsNotNone(re.fullmatch(pattern, allowed), allowed)
        for rejected in (
            "data/genes/AB.json",
            "data/genes/a.json",
            "data/genes/A.txt",
            "data/genes/index.txt",
            "data/genes/1.json",
        ):
            self.assertIsNone(re.fullmatch(pattern, rejected), rejected)
        # The handler source must keep using exactly this allowlist shape.
        source = (ROOT / "server.py").read_text(encoding="utf-8")
        self.assertIn(r're.fullmatch(r"data/genes/(?:[A-Z_]|index)\.json"', source)

    def test_app_js_fetches_the_gene_index_and_partitions(self) -> None:
        app = (ROOT / "app.js").read_text(encoding="utf-8")
        self.assertIn("./data/genes/index.json", app)
        self.assertIn("`./data/genes/${partition}.json`", app)
        self.assertIn("genePartitionCache", app)


class RealGenePartitionIntegrityTests(unittest.TestCase):
    def test_real_index_matches_every_partition_and_underscore_file(self) -> None:
        genes_dir = ROOT / "data" / "genes"
        index = json.loads((genes_dir / "index.json").read_text(encoding="utf-8"))
        self.assertTrue(index)
        partitions_on_disk = {
            path.stem for path in genes_dir.glob("*.json") if path.stem != "index"
        }
        partitions_in_index = {entry["partition"] for entry in index.values()}
        self.assertEqual(partitions_on_disk, partitions_in_index)
        # The "_" partition (non-alphabetic gene symbols) must stay servable.
        self.assertIn("_", partitions_on_disk)

        by_partition = {}
        for gene, entry in index.items():
            by_partition.setdefault(entry["partition"], []).append(gene)
        for partition, symbols in by_partition.items():
            with self.subTest(partition=partition):
                data = json.loads(
                    (genes_dir / f"{partition}.json").read_text(encoding="utf-8")
                )
                self.assertEqual(set(data), set(symbols))
                for symbol in symbols:
                    self.assertEqual(gene_partition(symbol), partition)
                    entry = data[symbol]
                    self.assertEqual(entry["variantCount"], index[symbol]["variantCount"])
                    self.assertEqual(entry["variantCount"], len(entry["variants"]))


if __name__ == "__main__":
    unittest.main()
