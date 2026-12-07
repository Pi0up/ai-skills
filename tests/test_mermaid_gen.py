"""Tests unitaires pour les générateurs Mermaid purs (%%@) et metadata v1.3."""

import unittest
from pathlib import Path

from ia_tools.markdown_parser import ArborescenceParser, UserflowsParser
from ia_tools.mermaid_gen import MermaidGenerator
from ia_tools.models import ArborescenceModel, Page


class TestMermaidGenerator(unittest.TestCase):
    def setUp(self):
        self.fixtures_dir = Path(__file__).parent / "fixtures" / "valid_project"
        self.arbo = ArborescenceParser.parse_directory(self.fixtures_dir)
        self.uf = UserflowsParser.parse_directory(self.fixtures_dir)

    def _assert_pure_mermaid(self, mmd: str) -> None:
        self.assertTrue(mmd.startswith("%%@file "))
        self.assertFalse(mmd.lstrip().startswith("---"))
        self.assertNotIn("classDef ", mmd)
        self.assertNotIn("linkStyle ", mmd)
        self.assertNotIn(":::", mmd)
        self.assertNotIn("ia-card", mmd)

    def test_generate_arborescence_generale_pure(self):
        mmd = MermaidGenerator.generate_arborescence_generale(self.arbo, project="valid_project")
        self._assert_pure_mermaid(mmd)
        meta, clean_src = MermaidGenerator.parse_directives(mmd)
        self.assertEqual(meta.get("id"), "sitemap-overview")
        self.assertEqual(meta.get("kind"), "sitemap")
        self.assertEqual(meta.get("view"), "general")
        self.assertEqual(meta.get("project"), "valid_project")
        self.assertIn("flowchart TD", clean_src)
        self.assertIn('HOME["home<br/>/"]', mmd)
        self.assertIn('L001["search-results<br/>search-results/"]', mmd)
        self.assertIn("subgraph ZonePublique", mmd)
        self.assertIn("subgraph ZoneProtegee", mmd)
        self.assertIn("HOME --> L001", mmd)
        self.assertIn("%%@node M001 code=M001 type=MOD", mmd)
        self.assertIn("%%@edge HOME>L001 kind=navigation", mmd)

    def test_generate_arborescence_detaillee_pure(self):
        mmd = MermaidGenerator.generate_arborescence_detaillee(self.arbo, project="valid_project")
        self._assert_pure_mermaid(mmd)
        meta, clean_src = MermaidGenerator.parse_directives(mmd)
        self.assertEqual(meta.get("id"), "sitemap-detailed")
        self.assertEqual(meta.get("kind"), "sitemap")
        self.assertEqual(meta.get("view"), "detailed")
        self.assertIn("flowchart TD", clean_src)
        self.assertIn('HOME["home<br/>/"]', mmd)
        self.assertIn('L001["search-results<br/>search-results/"]', mmd)
        self.assertIn("Sub_C001", mmd)
        self.assertIn("#reviews", mmd)
        self.assertIn("!quick-view", mmd)
        self.assertIn("C001_BUYER", mmd)
        self.assertIn('C001_BUYER -.->|"FEAT-COMMANDER"| F002', mmd)
        self.assertIn("%%@edge C001_BUYER>F002 kind=action ref=FEAT-COMMANDER", mmd)

    def test_generate_parcours_linear_pure(self):
        cu = self.uf.cas_usages["UC-DOSSIER"]
        pf = cu.parcours["PF-DOSSIER-NOM"]
        mmd = MermaidGenerator.generate_parcours(pf, uc_title=cu.nom, project="valid_project")
        self._assert_pure_mermaid(mmd)

        meta, clean_src = MermaidGenerator.parse_directives(mmd)
        self.assertEqual(meta.get("id"), "PF-DOSSIER-NOM")
        self.assertEqual(meta.get("kind"), "userflow")
        self.assertEqual(meta.get("uc"), "UC-DOSSIER")
        self.assertEqual(meta.get("statut"), "nominal")
        self.assertNotIn("- Collapsed", str(meta.get("title", "")))

        self.assertIn("flowchart LR", clean_src)
        self.assertIn('ND_010(["ND-010 ECR C010:EDIT"])', mmd)
        self.assertIn('ND_011["ND-011 ACT FEAT-VALIDER-INFOS"]', mmd)
        self.assertIn('[["CALL PF-DOSSIER-PJ-SEG"]]', mmd)
        self.assertIn('ND_020(["ND-020 ECR C010"])', mmd)
        self.assertIn('ND_021["ND-021 ACT FEAT-SOUMETTRE"]', mmd)

        # Edges emitted strictly one per line (never chained)
        self.assertIn("    ND_010 --> ND_011", mmd)
        self.assertIn("    ND_011 --> STEP_3", mmd)
        self.assertIn("%%@edge ND_010>ND_011 kind=nominal", mmd)
        for line in mmd.splitlines():
            if not line.strip().startswith("%%"):
                self.assertLessEqual(line.count("-->") + line.count("-.->"), 1)

    def test_parse_directives_and_metadata_registry_v13(self):
        mmd = MermaidGenerator.generate_arborescence_generale(self.arbo, project="demo")
        meta, clean_src = MermaidGenerator.parse_directives(mmd)
        self.assertEqual(meta.get("kind"), "sitemap")
        self.assertEqual(meta.get("id"), "sitemap-overview")
        self.assertIn("flowchart TD", clean_src)

        registry = MermaidGenerator.build_node_metadata_registry(
            self.arbo,
            self.uf,
            project="demo",
            diagrams=["sitemap-overview.mmd"],
        )
        self.assertEqual(registry["header"]["format"], "ia-metadata")
        self.assertEqual(registry["header"]["version"], "1.3.0")
        self.assertEqual(registry["header"]["template_version"], "1.3.0")
        self.assertEqual(registry["header"]["project"], "demo")
        self.assertEqual(registry["diagrams"], ["sitemap-overview.mmd"])
        self.assertIn("UC-DOSSIER", registry["use_cases"])

        entities = registry["entities"]
        self.assertIn("HOME", entities)
        self.assertIn("L001", entities)
        self.assertIn("M001", entities)
        self.assertEqual(entities["HOME"]["url"], "/")
        self.assertEqual(entities["HOME"]["template"], "HOME")
        self.assertEqual(entities["L001"]["nature"], "Absolu")
        self.assertEqual(entities["M001"]["nature"], "Module")

    def test_page_card_rendering_and_relative_url(self):
        arbo = ArborescenceModel()
        home = Page(code="HOME", label="Accueil du portail", url="/", access=["ANONYMOUS"], ordre=0)
        h001 = Page(code="H001", label="Catalogue", parent="HOME", url="/catalogue", access=["ANONYMOUS"], ordre=1)
        h002 = Page(code="H002", label="Administration", parent="H001", url="/catalogue/administration", access=["AUTH"], ordre=1)
        arbo.pages = {"HOME": home, "H001": h001, "H002": h002}

        self.assertEqual(MermaidGenerator.compute_page_relative_url(home, None), "/")
        self.assertEqual(MermaidGenerator.compute_page_relative_url(h001, home), "catalogue/")
        self.assertEqual(MermaidGenerator.compute_page_relative_url(h002, h001), "administration/")

        mmd = MermaidGenerator.generate_arborescence_generale(arbo)
        self.assertIn('HOME["Accueil du portail<br/>/"]', mmd)
        self.assertIn('H001["Catalogue<br/>catalogue/"]', mmd)
        self.assertIn('H002["Administration<br/>administration/"]', mmd)


if __name__ == "__main__":
    unittest.main()
