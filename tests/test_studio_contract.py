"""Contract tests for ai-studio v1.3 integration, MMD-01..MMD-04 rules, cache sync, and in-memory preview."""

import functools
import http.server
import json
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from ia_tools.cli import _StudioMemoryPreviewHandler, main
from ia_tools.markdown_parser import ArborescenceParser, UserflowsParser
from ia_tools.studio_sync import (
    get_cache_meta_path,
    get_cached_studio_path,
    get_studio_status,
    sync_studio,
)
from ia_tools.validator import IAValidator


class TestStudioContract(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp(prefix="test_studio_contract_"))

    def tearDown(self):
        if self.temp_dir.exists():
            shutil.rmtree(self.temp_dir)

    def test_end_to_end_infoarchi_docs_passes_mmd_validation(self):
        repo_root = Path(__file__).resolve().parent.parent
        ia_root = repo_root / "infoarchi_docs"
        gen_dir = self.temp_dir / "generated"

        old_argv = sys.argv
        try:
            sys.argv = [
                "ia_tools",
                "generate-mermaid",
                "--dir",
                str(ia_root),
                "--out",
                str(gen_dir),
                "--type",
                "all",
            ]
            self.assertEqual(main(), 0)

            sys.argv = [
                "ia_tools",
                "extract-screens",
                "--dir",
                str(ia_root),
                "--out",
                str(gen_dir / "screen-sheets"),
            ]
            self.assertEqual(main(), 0)
        finally:
            sys.argv = old_argv

        arbo = ArborescenceParser.parse_directory(ia_root)
        uf = UserflowsParser.parse_directory(ia_root)
        validator = IAValidator(arbo=arbo, userflows=uf)
        validator.validate_all()
        mmd_violations = validator.validate_generated_studio_artifacts(gen_dir)

        self.assertEqual(
            mmd_violations,
            [],
            f"Expected zero MMD violations on generated infoarchi_docs artifacts, got: {mmd_violations}",
        )

    def test_mmd_01_violations(self):
        gen_dir = self.temp_dir / "gen_mmd01"
        gen_dir.mkdir(parents=True, exist_ok=True)
        (gen_dir / "sitemap-bad.mmd").write_text(
            "---\nid: sitemap-bad\ntype: sitemap\n---\nflowchart TD\n    HOME --> L001\n    classDef x fill:#fff;\n",
            encoding="utf-8",
        )

        validator = IAValidator(ArborescenceModelStub(), None)
        violations = validator.validate_generated_studio_artifacts(gen_dir)
        mmd01 = [v for v in violations if v.rule_id == "MMD-01"]
        # Missing %%@file / YAML frontmatter + missing kind + classDef inline style
        self.assertGreaterEqual(len(mmd01), 3)

    def test_mmd_02_violations(self):
        gen_dir = self.temp_dir / "gen_mmd02"
        gen_dir.mkdir(parents=True, exist_ok=True)
        (gen_dir / "UC-DOSSIER-overview.mmd").write_text(
            "%%@file id=UC-DOSSIER kind=userflow\nflowchart LR\n    A --> B\n",
            encoding="utf-8",
        )
        (gen_dir / "PF-BAD.mmd").write_text(
            "%%@file id=PF-BAD kind=sitemap\nflowchart LR\n    A --> B --> C\n",
            encoding="utf-8",
        )

        validator = IAValidator(ArborescenceModelStub(), None)
        violations = validator.validate_generated_studio_artifacts(gen_dir)
        mmd02 = [v for v in violations if v.rule_id == "MMD-02"]
        # Legacy UC overview + PF without userflow/uc + missing statut + chained arrows without %%@edge
        self.assertGreaterEqual(len(mmd02), 4)

    def test_mmd_03_forbidden_preview_html(self):
        gen_dir = self.temp_dir / "gen_mmd03"
        gen_dir.mkdir(parents=True, exist_ok=True)
        (gen_dir / "preview.html").write_text("<html></html>", encoding="utf-8")

        validator = IAValidator(ArborescenceModelStub(), None)
        violations = validator.validate_generated_studio_artifacts(gen_dir)
        mmd03 = [v for v in violations if v.rule_id == "MMD-03"]
        self.assertEqual(len(mmd03), 1)

    def test_mmd_04_metadata_validation(self):
        gen_dir = self.temp_dir / "gen_mmd04"
        gen_dir.mkdir(parents=True, exist_ok=True)

        # Invalid JSON
        (gen_dir / "metadata.json").write_text("{not-json", encoding="utf-8")
        v1 = IAValidator(ArborescenceModelStub(), None).validate_generated_studio_artifacts(gen_dir)
        self.assertTrue(any(v.rule_id == "MMD-04" and v.severity.value == "Bloquant" for v in v1))

        # Legacy flat JSON -> Avertissement
        (gen_dir / "metadata.json").write_text(json.dumps({"HOME": {"code": "HOME"}}), encoding="utf-8")
        v2 = IAValidator(ArborescenceModelStub(), None).validate_generated_studio_artifacts(gen_dir)
        self.assertTrue(any(v.rule_id == "MMD-04" and v.severity.value == "Avertissement" for v in v2))

        # Unsupported template_version -> Avertissement
        (gen_dir / "metadata.json").write_text(
            json.dumps(
                {
                    "header": {
                        "format": "ia-metadata",
                        "version": "9.9.0",
                        "template_version": "9.9.0",
                    },
                    "entities": {},
                }
            ),
            encoding="utf-8",
        )
        v3 = IAValidator(ArborescenceModelStub(), None).validate_generated_studio_artifacts(gen_dir)
        self.assertTrue(any(v.rule_id == "MMD-04" and v.severity.value == "Avertissement" for v in v3))

    def test_offline_cache_sync_writes_only_in_cache_dir(self):
        cache_dir = self.temp_dir / "studio_cache"
        standalone_html = (
            "<!doctype html><html><head><title>Information Architecture Studio v1.3.0</title>"
            "<style>body{}</style></head><body><div id=\"render-target\"></div>"
            "<script>const __APP_VERSION__='1.3.0';</script>"
            + ("x" * 55000)
            + "</body></html>"
        )

        with mock.patch(
            "ia_tools.studio_sync.download_studio_bundle",
            return_value=(standalone_html, "https://pi0up.github.io/ai-studio/standalone.html"),
        ):
            rc = sync_studio(verbose=False, cache_dir=cache_dir)
            self.assertEqual(rc, 0)

        bundle_path = get_cached_studio_path(cache_dir)
        meta_path = get_cache_meta_path(cache_dir)
        self.assertTrue(bundle_path.exists())
        self.assertTrue(meta_path.exists())

        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        self.assertEqual(meta["version"], "1.3.0")
        self.assertEqual(len(meta["sha256"]), 64)

        status = get_studio_status(cache_dir=cache_dir)
        self.assertTrue(status["cached"])
        self.assertEqual(status["cached_version"], "1.3.0")

    def test_in_memory_preview_handler_never_writes_preview_html(self):
        out_dir = self.temp_dir / "generated_preview"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "metadata.json").write_text(json.dumps({"ok": True}), encoding="utf-8")

        fake_html = b"<!doctype html><html><body>Information Architecture Studio Memory</body></html>"

        class _TestMemoryHandler(_StudioMemoryPreviewHandler):
            studio_html_bytes = fake_html

        handler = functools.partial(_TestMemoryHandler, directory=str(out_dir))
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                self.assertEqual(resp.read(), fake_html)
                self.assertEqual(resp.headers.get("Access-Control-Allow-Origin"), "*")

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/metadata.json", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                self.assertEqual(json.loads(resp.read().decode("utf-8")), {"ok": True})
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

        self.assertFalse((out_dir / "preview.html").exists())
        self.assertFalse((out_dir / "index.html").exists())


def ArborescenceModelStub():
    from ia_tools.models import ArborescenceModel

    return ArborescenceModel()


if __name__ == "__main__":
    unittest.main()
