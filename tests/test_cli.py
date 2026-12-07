"""Tests unitaires pour l'interface CLI et l'intégration ai-studio."""

import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from ia_tools.cli import find_templates_dir, main


class TestCLI(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp(prefix="test_cli_ia_"))

    def tearDown(self):
        if self.temp_dir.exists():
            shutil.rmtree(self.temp_dir)

    def test_find_templates_dir(self):
        tpl_dir = find_templates_dir()
        self.assertTrue(tpl_dir.exists())
        self.assertTrue((tpl_dir / "arborescence").exists())

    def test_init_minimal(self):
        old_argv = sys.argv
        try:
            sys.argv = ["ia_tools", "init", "--dir", str(self.temp_dir), "--mode", "minimal"]
            exit_code = main()
            self.assertEqual(exit_code, 0)
            self.assertTrue((self.temp_dir / "pages.md").exists())
            self.assertTrue((self.temp_dir / "modules.md").exists())
            self.assertTrue((self.temp_dir / "registre" / "glossaire.md").exists())
            self.assertTrue((self.temp_dir / "uc" / "UC-template.md").exists())
            self.assertFalse((self.temp_dir / "templates" / "derived").exists())
        finally:
            sys.argv = old_argv

    def test_init_full(self):
        old_argv = sys.argv
        try:
            sys.argv = ["ia_tools", "init", "--dir", str(self.temp_dir), "--mode", "full"]
            exit_code = main()
            self.assertEqual(exit_code, 0)
            self.assertTrue((self.temp_dir / "pages.md").exists())
            self.assertTrue((self.temp_dir / "templates" / "derived" / "tracking-plan-template.md").exists())
            self.assertTrue((self.temp_dir / "templates" / "audit" / "audit-report-template.md").exists())
        finally:
            sys.argv = old_argv

    def test_generate_mermaid_studio_contract(self):
        old_argv = sys.argv
        fixtures_dir = Path(__file__).parent / "fixtures" / "valid_project"
        out_dir = self.temp_dir / "generated"
        try:
            sys.argv = [
                "ia_tools",
                "generate-mermaid",
                "--dir",
                str(fixtures_dir),
                "--out",
                str(out_dir),
                "--type",
                "all",
            ]
            exit_code = main()
            self.assertEqual(exit_code, 0)

            self.assertTrue((out_dir / "sitemap-overview.mmd").exists())
            self.assertTrue((out_dir / "sitemap-detailed.mmd").exists())
            self.assertTrue((out_dir / "PF-DOSSIER-NOM.mmd").exists())
            self.assertFalse((out_dir / "UC-DOSSIER-overview.mmd").exists())
            self.assertFalse((out_dir / "PF-DOSSIER-NOM-collapsed.mmd").exists())
            self.assertFalse((out_dir / "preview.html").exists())
            self.assertFalse((out_dir / "index.html").exists())

            overview_content = (out_dir / "sitemap-overview.mmd").read_text(encoding="utf-8")
            self.assertTrue(overview_content.startswith("%%@file "))
            self.assertIn("kind=sitemap", overview_content)
            self.assertNotIn("---", overview_content.splitlines()[0])

            pf_content = (out_dir / "PF-DOSSIER-NOM.mmd").read_text(encoding="utf-8")
            self.assertTrue(pf_content.startswith("%%@file "))
            self.assertIn("kind=userflow", pf_content)
            self.assertIn("uc=UC-DOSSIER", pf_content)

            meta_json_file = out_dir / "metadata.json"
            self.assertTrue(meta_json_file.exists())
            meta = json.loads(meta_json_file.read_text(encoding="utf-8"))
            self.assertEqual(meta["header"]["format"], "ia-metadata")
            self.assertEqual(meta["header"]["template_version"], "1.3.0")
            self.assertIn("PF-DOSSIER-NOM.mmd", meta["diagrams"])
            self.assertIn("UC-DOSSIER", meta["use_cases"])
            self.assertIn("HOME", meta["entities"])
            self.assertIn("L001", meta["entities"])
        finally:
            sys.argv = old_argv

    def test_extract_screens_english_naming(self):
        old_argv = sys.argv
        fixtures_dir = Path(__file__).parent / "fixtures" / "valid_project"
        out_dir = self.temp_dir / "generated" / "screen-sheets"
        try:
            sys.argv = [
                "ia_tools",
                "extract-screens",
                "--dir",
                str(fixtures_dir),
                "--out",
                str(out_dir),
            ]
            exit_code = main()
            self.assertEqual(exit_code, 0)

            generated_screens = list(out_dir.glob("screen-*.md"))
            self.assertTrue(len(generated_screens) > 0)
            self.assertTrue(any("screen-C001" in s.name or "screen-L001" in s.name for s in generated_screens))
        finally:
            sys.argv = old_argv

    def test_studio_info(self):
        old_argv = sys.argv
        captured_out = io.StringIO()
        try:
            sys.argv = ["ia_tools", "studio", "info"]
            old_stdout = sys.stdout
            sys.stdout = captured_out
            exit_code = main()
            self.assertEqual(exit_code, 0)
            output = captured_out.getvalue()
            self.assertIn("https://github.com/Pi0up/ai-studio", output)
            self.assertIn("https://pi0up.github.io/ai-studio/", output)
            self.assertIn("standalone.html", output)
            self.assertIn("1.3.0", output)
        finally:
            sys.stdout = old_stdout
            sys.argv = old_argv

    def test_studio_sync_validation(self):
        from ia_tools.studio_sync import validate_studio_content

        self.assertFalse(validate_studio_content(""))
        self.assertFalse(validate_studio_content("short content"))
        self.assertFalse(validate_studio_content("<html>" + "a" * 60000 + "</html>"))

        # Reject modular GitHub Pages index.html (~9 KB with ./js/index-*.js and type="module")
        modular_html = (
            '<!doctype html><html><head><title>Information Architecture Studio v1.3.0</title>'
            '<script type="module" src="./js/index-Da5cihyi.js"></script>'
            '<link rel="stylesheet" href="./css/index-CysxfB4-.css"></head>'
            '<body><div id="render-target"></div>'
            + ("x" * 60000)
            + "</body></html>"
        )
        self.assertFalse(validate_studio_content(modular_html))

        # Accept >= 50 KB self-contained standalone HTML
        standalone_html = (
            "<!doctype html><html><head><title>Information Architecture Studio v1.3.0</title>"
            "<style>body{}</style></head><body><div id=\"render-target\"></div>"
            "<script>const v='1.3.0';</script>"
            + ("x" * 55000)
            + "</body></html>"
        )
        self.assertTrue(validate_studio_content(standalone_html))

    def test_infoarchi_docs_convention(self):
        """Confirme que la racine unique infoarchi_docs génère sitemap et userflows conformes sans preview.html."""
        repo_root = Path(__file__).resolve().parent.parent
        ia_root = repo_root / "infoarchi_docs"
        self.assertTrue(ia_root.exists(), "infoarchi_docs folder must exist")

        from ia_tools.markdown_parser import ArborescenceParser, UserflowsParser
        from ia_tools.validator import IAValidator

        arbo = ArborescenceParser.parse_directory(ia_root)
        uf = UserflowsParser.parse_directory(ia_root)

        self.assertIn("HOME", arbo.pages)
        self.assertIn("C001", arbo.pages)
        self.assertIn("UC-CATALOGUE", uf.cas_usages)
        self.assertIn("UC-DOSSIER", uf.cas_usages)

        validator = IAValidator(arbo=arbo, userflows=uf)
        violations = validator.validate_all()
        blocking = [v for v in violations if v.severity.value in ("Bloquant", "Blocking")]
        self.assertEqual(len(blocking), 0, f"No blocking violations allowed in infoarchi_docs: {blocking}")

        old_argv = sys.argv
        gen_dir = self.temp_dir / "generated"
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
            exit_code = main()
            self.assertEqual(exit_code, 0)

            sys.argv = [
                "ia_tools",
                "extract-screens",
                "--dir",
                str(ia_root),
                "--out",
                str(gen_dir / "screen-sheets"),
            ]
            exit_code = main()
            self.assertEqual(exit_code, 0)
        finally:
            sys.argv = old_argv

        self.assertFalse((gen_dir / "preview.html").exists())
        self.assertFalse((gen_dir / "UC-CATALOGUE-overview.mmd").exists())
        self.assertFalse((gen_dir / "UC-DOSSIER-overview.mmd").exists())
        self.assertTrue((gen_dir / "metadata.json").exists())
        self.assertTrue((gen_dir / "sitemap-overview.mmd").exists())
        self.assertTrue((gen_dir / "sitemap-detailed.mmd").exists())
        self.assertTrue((gen_dir / "PF-CATALOGUE-NOM.mmd").exists())
        self.assertTrue((gen_dir / "screen-sheets").exists())


    def test_default_output_resolution_relative_to_dir(self):
        """Vérifie que sans argument --out, generate-mermaid, extract-screens et sync-registry
        résolvent automatiquement leurs sorties sous <dir>/generated et <dir>/registre."""
        import sys
        old_argv = sys.argv
        fixtures_dir = Path(__file__).parent / "fixtures" / "valid_project"
        
        # Copier le fixture dans un dossier temporaire isolé
        test_workspace = self.temp_dir / "custom_ia_project"
        shutil.copytree(fixtures_dir, test_workspace)
        
        try:
            # 1. sync-registry sans --out
            sys.argv = ["ia_tools", "sync-registry", "--dir", str(test_workspace)]
            exit_code = main()
            self.assertEqual(exit_code, 0)
            self.assertTrue((test_workspace / "registre" / "pages.md").exists())

            # 2. generate-mermaid sans --out
            sys.argv = ["ia_tools", "generate-mermaid", "--dir", str(test_workspace), "--type", "all"]
            exit_code = main()
            self.assertEqual(exit_code, 0)
            
            # Sitemaps et Userflows (UF) co-localisés dans le même dossier generated/
            self.assertTrue((test_workspace / "generated" / "sitemap-overview.mmd").exists())
            self.assertTrue((test_workspace / "generated" / "sitemap-detailed.mmd").exists())
            self.assertTrue((test_workspace / "generated" / "PF-DOSSIER-NOM.mmd").exists())
            self.assertFalse((test_workspace / "generated" / "UC-DOSSIER-overview.mmd").exists())
            self.assertFalse((test_workspace / "generated" / "preview.html").exists())
            self.assertTrue((test_workspace / "generated" / "metadata.json").exists())

            # 3. extract-screens sans --out
            sys.argv = ["ia_tools", "extract-screens", "--dir", str(test_workspace)]
            exit_code = main()
            self.assertEqual(exit_code, 0)
            self.assertTrue((test_workspace / "generated" / "screen-sheets").exists())
            self.assertTrue(len(list((test_workspace / "generated" / "screen-sheets").glob("screen-*.md"))) > 0)
        finally:
            sys.argv = old_argv


if __name__ == "__main__":
    unittest.main()
