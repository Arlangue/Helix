import json
import unittest
from pathlib import Path

import server


ROOT = Path(__file__).resolve().parents[1]


class DemoAssetTests(unittest.TestCase):
    def test_demo_assets_are_served(self):
        for asset in ("demo.html", "demo.js", "demo.css", "data/demo-profile.json"):
            with self.subTest(asset=asset):
                self.assertIn(asset, server.STATIC_FILES)
                self.assertTrue((ROOT / asset).is_file())

    def test_index_loads_demo_assets(self):
        page = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="demo.css"', page)
        self.assertIn('src="demo.js"', page)
        self.assertLess(page.index('href="theme.css"'), page.index('href="demo.css"'))
        self.assertLess(page.index('src="summary.js"'), page.index('src="demo.js"'))

    def test_demo_entry_redirects_to_the_static_mode(self):
        page = (ROOT / "demo.html").read_text(encoding="utf-8")
        self.assertIn('url=index.html?demo=1', page)

    def test_demo_payload_is_synthetic_and_populated(self):
        payload = json.loads((ROOT / "data" / "demo-profile.json").read_text(encoding="utf-8"))
        report = payload["report"]
        self.assertEqual(report["dataset"]["name"], "Synthetic demo profile")
        self.assertIn("Synthetic", payload["note"])
        self.assertGreater(len(payload["findings"]), 100)
        self.assertGreater(report["summary"]["matchedGenotypes"], 100)
        self.assertTrue(report["origins"]["coverage"]["reliable"])
        self.assertGreaterEqual(report["origins"]["coverage"]["used"], server.MIN_RELIABLE_ORIGINS_MARKERS)
        text = json.dumps(payload).lower()
        for forbidden in ("familytreedna", "ancestrydna", "23andme", "data/sessions", "data/profiles"):
            self.assertNotIn(forbidden, text)

    def test_demo_mode_is_gated_and_has_no_storage(self):
        script = (ROOT / "demo.js").read_text(encoding="utf-8")
        self.assertIn("get('demo')", script)
        self.assertIn("helixLoadDemo", script)
        self.assertIn("demo-profile.json", script)
        self.assertNotIn("localStorage", script)
        self.assertNotIn("sessionStorage", script)

    def test_demo_loader_is_exposed_by_the_app(self):
        app = (ROOT / "app.js").read_text(encoding="utf-8")
        self.assertIn("window.helixLoadDemo", app)

    def test_demo_payload_reports_consumer_array_scale(self):
        payload = json.loads((ROOT / "data" / "demo-profile.json").read_text(encoding="utf-8"))
        summary = payload["report"]["summary"]
        self.assertGreaterEqual(summary["inputMarkers"], 500_000)
        self.assertEqual(summary["inputMarkers"], payload["report"]["dataset"]["markerCount"])
        self.assertGreater(summary["unmatchedCalls"], 500_000)
        # Padding calls are only counted; they must never be serialized per-call.
        self.assertNotIn("rs9000000", json.dumps(payload))

    def test_demo_hides_import_controls(self):
        css = (ROOT / "demo.css").read_text(encoding="utf-8")
        # .upload sets display:flex, which otherwise beats the hidden attribute.
        self.assertIn(".helix-demo .upload[hidden]", css)
        self.assertIn(".helix-demo .outline-btn[hidden]", css)

    def test_nojekyll_marker_exists(self):
        self.assertTrue((ROOT / ".nojekyll").is_file())


if __name__ == "__main__":
    unittest.main()
