"""Générateur de diagrammes Mermaid normalisés pour l'Architecture de l'Information.

Conforme aux spécifications :
- spec-arborescence.md
- spec-userflows.md
- Contrat ai-studio v1.3 (directives %%@ pures, zéro style inline, metadata.json v1.3)
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Set, Tuple

from .models import (
    ArborescenceModel,
    CasUsage,
    Etape,
    Module,
    Page,
    Parcours,
    UserflowsModel,
)
from .studio_sync import load_studio_compat


TEMPLATE_LABELS: Dict[str, str] = {
    "HOME": "Homepage",
    "H": "Hub",
    "L": "Liste / Datagrid",
    "F": "Formulaire",
    "C": "Consultation",
    "D": "Dashboard",
    "E": "Technique",
    "M": "Module",
}

_META_KV_RE = re.compile(r'([a-zA-Z0-9_-]+)=(?:"([^"]*)"|\'([^\']*)\'|([^\s]+))')


class MermaidGenerator:
    """Generates pure Mermaid diagrams annotated with %%@ directives and metadata v1.3."""

    @classmethod
    def safe_mermaid_id(cls, ref: str) -> str:
        """Convert a canonical IA reference (e.g. L003!suppression, C001@BUYER) into a safe Mermaid ID."""
        if "!" in ref:
            page, cle = ref.split("!", 1)
            return f"{re.sub(r'[^A-Za-z0-9_]', '_', page)}_dlg_{re.sub(r'[^A-Za-z0-9_]', '_', cle)}"
        if "#" in ref:
            page, cle = ref.split("#", 1)
            return f"{re.sub(r'[^A-Za-z0-9_]', '_', page)}_anc_{re.sub(r'[^A-Za-z0-9_]', '_', cle)}"
        return re.sub(r"[^A-Za-z0-9_]", "_", ref)

    @classmethod
    def _quote_meta(cls, value: str) -> str:
        """Quote a %%@ directive value safely."""
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'

    @classmethod
    def _escape_label(cls, text: str) -> str:
        """Escape double quotes inside Mermaid quoted node or edge labels."""
        return text.replace('"', "'")

    @classmethod
    def parse_directives(cls, content: str) -> Tuple[Dict[str, Any], str]:
        """Parse %%@file metadata directives from a Mermaid diagram.

        Returns (metadata_dict, mermaid_source_without_file_directives).
        """
        metadata: Dict[str, Any] = {}
        remaining_lines: List[str] = []

        for line in content.splitlines():
            trimmed = line.strip()
            if trimmed.startswith("%%@file"):
                payload = trimmed[7:].strip()
                for match in _META_KV_RE.finditer(payload):
                    key = match.group(1)
                    val = (
                        match.group(2)
                        if match.group(2) is not None
                        else (match.group(3) if match.group(3) is not None else match.group(4))
                    )
                    if key in ("roles", "tags") or (
                        "," in val and "label" not in key and "title" not in key
                    ):
                        metadata[key] = [item.strip() for item in val.split(",") if item.strip()]
                    else:
                        metadata[key] = val
            else:
                remaining_lines.append(line)

        return metadata, "\n".join(remaining_lines).strip()

    @classmethod
    def build_node_metadata_registry(
        cls,
        arbo: ArborescenceModel,
        uf: Optional[UserflowsModel] = None,
        screen_sheets: Optional[Dict[str, Any]] = None,
        project: Optional[str] = None,
        diagrams: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Build the canonical v1.3 metadata.json structure (header, diagrams, use_cases, entities)."""
        try:
            compat = load_studio_compat()
        except OSError:
            compat = {
                "metadata_format": "ia-metadata",
                "metadata_version": "1.3.0",
                "template_version": "1.3.0",
            }

        entities: Dict[str, Any] = {}

        # 1. Pages de l'arborescence
        for code, page in arbo.pages.items():
            nature = "Absolu" if page.url == "/" or page.url.startswith("/") else "Relatif"
            tpl_label = TEMPLATE_LABELS.get(page.template, "Page")
            access_roles = (
                list(page.access)
                if page.access
                else (["ANONYMOUS"] if not page.is_protected else ["AUTH"])
            )

            sheet = screen_sheets.get(code) if screen_sheets else None
            inputs = list(sheet.entrees) if sheet else []
            outputs = list(sheet.sorties) if sheet else []
            contexts = list(sheet.contextes_observes) if sheet else []
            features = list(sheet.fonctionnalites_actionnees) if sheet else []

            entities[code] = {
                "code": code,
                "label": page.label or code,
                "url": page.url,
                "nature": nature,
                "is_protected": page.is_protected,
                "template": page.template,
                "template_label": tpl_label,
                "order": page.ordre,
                "parent": page.parent,
                "roles": access_roles,
                "inputs": inputs,
                "outputs": outputs,
                "contexts": contexts,
                "features": features,
                "signals": [f"URL: {page.url}"],
                "screen_sheet": f"screen-sheets/screen-{code}.md",
                "description": f"Page {code} ({page.label or page.url})",
            }

        # 2. Modules transverses
        for mcode, mod in arbo.modules.items():
            entities[mcode] = {
                "code": mcode,
                "label": mod.label or mcode,
                "url": f"!{mod.invocation}",
                "nature": "Module",
                "is_protected": mod.portee not in ("ALL", "PUBLIC"),
                "template": "M",
                "template_label": "Module Transverse",
                "order": None,
                "parent": None,
                "roles": [mod.portee],
                "inputs": [],
                "outputs": [],
                "contexts": [],
                "features": list(mod.fonctionnalites),
                "signals": [f"MOD: !{mod.invocation}"],
                "screen_sheet": f"screen-sheets/screen-M_{mcode}.md",
                "description": f"Module transverse {mod.code} ({mod.label or mod.invocation})",
            }

        # 3. Variantes d'écran
        for vref, var in arbo.variantes.items():
            safe_id = cls.safe_mermaid_id(vref)
            base = arbo.pages.get(var.page_base)
            url = var.url_distincte or (base.url if base else "")
            access_roles = (
                list(var.access)
                if var.access
                else (list(base.access) if base else ["AUTH"])
            )
            sheet = screen_sheets.get(vref) if screen_sheets else None

            var_meta = {
                "code": vref,
                "label": vref,
                "url": url,
                "nature": "Variante",
                "is_protected": "ANONYMOUS" not in access_roles,
                "template": base.template if base else "C",
                "template_label": f"Variante ({TEMPLATE_LABELS.get(base.template, 'Page') if base else 'Page'})",
                "order": None,
                "parent": var.page_base,
                "roles": access_roles,
                "inputs": list(sheet.entrees) if sheet else [],
                "outputs": list(sheet.sorties) if sheet else [],
                "contexts": list(sheet.contextes_observes) if sheet else [],
                "features": list(sheet.fonctionnalites_actionnees) if sheet else [],
                "signals": [f"VAR: {vref}"],
                "screen_sheet": f"screen-sheets/screen-{re.sub(r'[^A-Za-z0-9_]', '_', vref)}.md",
                "description": f"Variante d'écran {vref} ({var.condition_spec})",
            }
            entities[safe_id] = var_meta
            entities[vref] = var_meta

        # 4. Services externes
        for ecode, ext in arbo.services_externes.items():
            safe_id = cls.safe_mermaid_id(ecode)
            ext_meta = {
                "code": ecode,
                "label": ext.label or ecode,
                "url": ext.url,
                "nature": "Service Externe",
                "is_protected": "ANONYMOUS" not in ext.access,
                "template": "EXT",
                "template_label": "Service Externe",
                "order": None,
                "parent": None,
                "roles": list(ext.access) if ext.access else ["AUTH"],
                "inputs": [],
                "outputs": [],
                "contexts": [],
                "features": list(ext.fonctionnalites),
                "signals": [f"EXT: {ext.url}"],
                "screen_sheet": None,
                "description": f"Service externe {ecode} ({ext.label or ext.url})",
            }
            entities[safe_id] = ext_meta
            entities[ecode] = ext_meta

        # 5. Étapes & Cas d'usage des Userflows
        use_cases: Dict[str, Any] = {}
        if uf:
            for cu in uf.cas_usages.values():
                use_cases[cu.uc_id] = {
                    "id": cu.uc_id,
                    "title": cu.nom or cu.uc_id,
                    "nature": cu.nature,
                    "importance": cu.importance,
                    "objectifs": list(cu.objectifs),
                    "roles": list(cu.roles),
                    "journeys": list(cu.parcours.keys()),
                }
                for pf in cu.parcours.values():
                    for etape in pf.etapes:
                        nid = etape.noeud if etape.noeud else f"STEP_{etape.numero}"
                        nid_clean = cls.safe_mermaid_id(nid)
                        step_meta = {
                            "code": nid,
                            "label": etape.reference,
                            "url": f"Étape #{etape.numero:02d}",
                            "nature": "Étape de Parcours",
                            "is_protected": False,
                            "template": etape.type,
                            "template_label": f"Type {etape.type}",
                            "order": etape.numero,
                            "parent": pf.pf_id,
                            "roles": [cu.uc_id],
                            "inputs": [f"Parcours {pf.pf_id}"],
                            "outputs": [],
                            "contexts": [f"Statut: {pf.statut}"],
                            "features": [etape.reference] if etape.type == "ACT" else [],
                            "signals": [f"Signal: {etape.signal}"] if etape.signal else [],
                            "screen_sheet": (
                                f"screen-sheets/screen-{re.sub(r'[^A-Za-z0-9_]', '_', etape.reference)}.md"
                                if etape.type == "ECR"
                                else None
                            ),
                            "description": f"Étape {etape.numero:02d} ({etape.type}) du parcours {pf.pf_id}",
                        }
                        entities[nid_clean] = step_meta
                        entities[nid] = step_meta

        return {
            "header": {
                "format": compat.get("metadata_format", "ia-metadata"),
                "version": compat.get("metadata_version", "1.3.0"),
                "template_version": compat.get("template_version", "1.3.0"),
                "project": project or "default",
            },
            "diagrams": list(diagrams) if diagrams else [],
            "use_cases": use_cases,
            "entities": entities,
        }

    # ==========================================================================
    # Helpers : Calcul d'URL
    # ==========================================================================

    @classmethod
    def compute_page_relative_url(
        cls, page: Page, parent_page: Optional[Page] = None
    ) -> str:
        """Compute the display URL for a page card: '/' for HOME, relative path for children."""
        if page.code == "HOME":
            return "/"

        child_url = page.url
        if parent_page and parent_page.url:
            parent_url = parent_page.url.rstrip("/")
            if parent_url and child_url.startswith(parent_url + "/"):
                rel = child_url[len(parent_url) + 1 :]
            elif parent_url and child_url.startswith(parent_url):
                rel = child_url[len(parent_url) :].lstrip("/")
            else:
                rel = child_url.lstrip("/")
        else:
            rel = child_url.lstrip("/")

        if not rel.endswith("/") and not any(rel.endswith(x) for x in ["#", "!"]):
            rel += "/"
        return rel

    @classmethod
    def _collect_arbo_roles(cls, arbo: ArborescenceModel) -> str:
        roles_set: Set[str] = set()
        for page in arbo.pages.values():
            roles_set.update(page.access)
        return ",".join(sorted(roles_set)) if roles_set else "ALL"

    @classmethod
    def _page_node_directive(cls, page: Page) -> str:
        access_mode = "protected" if page.is_protected else "public"
        roles = (
            ",".join(page.access)
            if page.access
            else ("AUTH" if page.is_protected else "ANONYMOUS")
        )
        parts = [
            f"%%@node {page.code}",
            f"code={page.code}",
            f"type={page.template or 'C'}",
            f"access={access_mode}",
            f"roles={roles}",
            f"url={page.url}",
        ]
        if page.ordre is not None:
            parts.append(f"order={page.ordre}")
        if "[" in page.url or ":" in page.url:
            parts.append("dynamic=yes")
        return " ".join(parts)

    # ==========================================================================
    # 1. Arborescence : Vue Générale (flowchart TD)
    # ==========================================================================

    @classmethod
    def generate_arborescence_generale(
        cls, arbo: ArborescenceModel, project: Optional[str] = None
    ) -> str:
        """Generate the high-level sitemap Mermaid diagram with %%@ directives."""
        roles_str = cls._collect_arbo_roles(arbo)
        file_parts = [
            "%%@file id=sitemap-overview",
            f"project={project}" if project else None,
            "kind=sitemap",
            "view=general",
            f"roles={roles_str}",
            'title="Sitemap Overview"',
            'version="1.3"',
        ]
        lines: List[str] = [" ".join(p for p in file_parts if p)]

        # Directives %%@node
        for page in arbo.pages.values():
            lines.append(cls._page_node_directive(page))
        for mcode, mod in arbo.modules.items():
            lines.append(f"%%@node {mcode} code={mcode} type=MOD scope={mod.portee}")
        for ecode, ext in arbo.services_externes.items():
            ext_id = cls.safe_mermaid_id(ecode)
            ext_access = "protected" if "ANONYMOUS" not in ext.access else "public"
            ext_roles = ",".join(ext.access) if ext.access else "AUTH"
            lines.append(
                f"%%@node {ext_id} code={ecode} type=EXT access={ext_access} roles={ext_roles} url={ext.url}"
            )

        # Directives %%@edge
        for code, page in arbo.pages.items():
            if page.parent:
                lines.append(f"%%@edge {page.parent}>{code} kind=navigation")

        lines.extend([
            "flowchart TD",
            "",
            "    %% Racine",
        ])

        home_page = arbo.pages.get("HOME")
        home_label = cls._escape_label(
            home_page.label if home_page and home_page.label else "HOME"
        )
        lines.append(f'    HOME["{home_label}<br/>/"]')
        lines.append("")

        public_pages: List[str] = []
        protected_pages: List[str] = []

        for code, page in arbo.pages.items():
            if code == "HOME":
                continue
            parent_page = arbo.pages.get(page.parent) if page.parent else None
            page_title = cls._escape_label(page.label if page.label else page.code)
            rel_url = cls.compute_page_relative_url(page, parent_page)
            node_def = f'        {code}["{page_title}<br/>{rel_url}"]'
            if page.is_protected:
                protected_pages.append(node_def)
            else:
                public_pages.append(node_def)

        if public_pages:
            lines.append('    subgraph ZonePublique["Zone Publique"]')
            lines.append("        direction TB")
            lines.extend(public_pages)
            lines.append("    end")
            lines.append("")

        if protected_pages:
            lines.append('    subgraph ZoneProtegee["Zone Protégée"]')
            lines.append("        direction TB")
            lines.extend(protected_pages)
            lines.append("    end")
            lines.append("")

        lines.append("    %% Hiérarchie")
        for code, page in arbo.pages.items():
            if page.parent:
                lines.append(f"    {page.parent} --> {code}")

        if arbo.modules:
            lines.append("")
            lines.append('    subgraph ModulesTransverses["Modules Transverses"]')
            lines.append("        direction TB")
            for mcode, mod in arbo.modules.items():
                mlabel = cls._escape_label(mod.label or mcode)
                lines.append(f'        {mcode}["{mlabel}<br/>!{mod.invocation}"]')
            lines.append("    end")

        if arbo.services_externes:
            lines.append("")
            lines.append('    subgraph ServicesExternes["Services Externes"]')
            lines.append("        direction TB")
            for ecode, ext in arbo.services_externes.items():
                ext_id = cls.safe_mermaid_id(ecode)
                elabel = cls._escape_label(ext.label or ext.url or ecode)
                lines.append(f'        {ext_id}[/"{elabel}"/]')
            lines.append("    end")

        return "\n".join(lines)

    # ==========================================================================
    # 2. Arborescence : Vue Détaillée (flowchart TD)
    # ==========================================================================

    @classmethod
    def generate_arborescence_detaillee(
        cls, arbo: ArborescenceModel, project: Optional[str] = None
    ) -> str:
        """Generate the detailed sitemap Mermaid diagram with components, variants, modules, and renvois."""
        roles_str = cls._collect_arbo_roles(arbo)
        file_parts = [
            "%%@file id=sitemap-detailed",
            f"project={project}" if project else None,
            "kind=sitemap",
            "view=detailed",
            f"roles={roles_str}",
            'title="Sitemap Detailed"',
            'version="1.3"',
        ]
        lines: List[str] = [" ".join(p for p in file_parts if p)]

        # Directives %%@node
        for page in arbo.pages.values():
            lines.append(cls._page_node_directive(page))

        for comp in arbo.composants.values():
            comp_id = cls.safe_mermaid_id(comp.ref)
            ctype = "DLG" if comp.marqueur == "!" else "ANC"
            lines.append(f"%%@node {comp_id} code={comp.ref} type={ctype}")

        for vref, var in arbo.variantes.items():
            var_id = cls.safe_mermaid_id(vref)
            base = arbo.pages.get(var.page_base)
            vtype = base.template if base else "C"
            v_roles_list = list(var.access) if var.access else (list(base.access) if base else ["AUTH"])
            v_access = "protected" if "ANONYMOUS" not in v_roles_list else "public"
            v_url = var.url_distincte or (base.url if base else "")
            v_parts = [
                f"%%@node {var_id}",
                f"code={vref}",
                f"type={vtype}",
                f"access={v_access}",
                f"roles={','.join(v_roles_list)}",
            ]
            if v_url:
                v_parts.append(f"url={v_url}")
            lines.append(" ".join(v_parts))

        for mcode, mod in arbo.modules.items():
            lines.append(f"%%@node {mcode} code={mcode} type=MOD scope={mod.portee}")

        for ecode, ext in arbo.services_externes.items():
            ext_id = cls.safe_mermaid_id(ecode)
            ext_access = "protected" if "ANONYMOUS" not in ext.access else "public"
            ext_roles = ",".join(ext.access) if ext.access else "AUTH"
            lines.append(
                f"%%@node {ext_id} code={ecode} type=EXT access={ext_access} roles={ext_roles} url={ext.url}"
            )

        # Directives %%@edge
        for code, page in arbo.pages.items():
            if page.parent:
                lines.append(f"%%@edge {page.parent}>{code} kind=navigation")
        for comp in arbo.composants.values():
            comp_id = cls.safe_mermaid_id(comp.ref)
            lines.append(f"%%@edge {comp.page}>{comp_id} kind=attach")
        for vref, var in arbo.variantes.items():
            var_id = cls.safe_mermaid_id(vref)
            lines.append(f"%%@edge {var.page_base}>{var_id} kind=attach")
        for ecode, ext in arbo.services_externes.items():
            ext_id = cls.safe_mermaid_id(ecode)
            for feat in ext.fonctionnalites:
                for pcode, page in arbo.pages.items():
                    if feat in page.fonctionnalites:
                        lines.append(f"%%@edge {pcode}>{ext_id} kind=invoke ref={feat}")
        for renvoi in arbo.renvois:
            src_id = cls.safe_mermaid_id(renvoi.source)
            dst_id = cls.safe_mermaid_id(renvoi.cible)
            lines.append(
                f"%%@edge {src_id}>{dst_id} kind=action ref={renvoi.fonctionnalite}"
            )

        lines.extend([
            "flowchart TD",
            "",
            "    %% 1. Hiérarchie principale",
        ])

        home_page = arbo.pages.get("HOME")
        home_label = cls._escape_label(
            home_page.label if home_page and home_page.label else "HOME"
        )
        lines.append(f'    HOME["{home_label}<br/>/"]')

        for code, page in arbo.pages.items():
            if code == "HOME":
                continue
            parent_page = arbo.pages.get(page.parent) if page.parent else None
            page_title = cls._escape_label(page.label if page.label else page.code)
            rel_url = cls.compute_page_relative_url(page, parent_page)
            lines.append(f'    {code}["{page_title}<br/>{rel_url}"]')

        for code, page in arbo.pages.items():
            if page.parent:
                lines.append(f"    {page.parent} --> {code}")

        # 2. Composants rattachés
        if arbo.composants:
            lines.append("")
            lines.append("    %% 2. Composants rattachés (ancres # et popins !)")
            comps_by_page: Dict[str, List[Tuple[str, str, str]]] = {}
            for comp in arbo.composants.values():
                node_id = cls.safe_mermaid_id(comp.ref)
                comp_label = cls._escape_label(
                    f"{comp.marqueur}{comp.cle}"
                    + (f" ({comp.label})" if comp.label else "")
                )
                comps_by_page.setdefault(comp.page, []).append(
                    (node_id, comp_label, comp.page)
                )

            for page_code, comps in comps_by_page.items():
                lines.append(f'    subgraph Sub_{page_code}["Composants de {page_code}"]')
                lines.append("        direction TB")
                for nid, lbl, _ in comps:
                    lines.append(f'        {nid}["{lbl}"]')
                lines.append("    end")
                for nid, _, pcode in comps:
                    lines.append(f"    {pcode} -.-> {nid}")

        # 3. Variantes déclarées
        if arbo.variantes:
            lines.append("")
            lines.append("    %% 3. Variantes déclarées")
            vars_by_base: Dict[str, List[Tuple[str, str]]] = {}
            for vref, var in arbo.variantes.items():
                var_id = cls.safe_mermaid_id(vref)
                vars_by_base.setdefault(var.page_base, []).append((var_id, vref))

            for base_code, vars_list in vars_by_base.items():
                lines.append(f'    subgraph Sub_Var_{base_code}["Variantes de {base_code}"]')
                lines.append("        direction TB")
                for vid, vref in vars_list:
                    lines.append(f'        {vid}["{cls._escape_label(vref)}"]')
                lines.append("    end")
                for vid, _ in vars_list:
                    lines.append(f"    {base_code} -.-> {vid}")

        # 4. Modules transverses
        if arbo.modules:
            lines.append("")
            lines.append("    %% 4. Modules transverses")
            lines.append('    subgraph ModulesTransverses["Modules Transverses"]')
            lines.append("        direction TB")
            for mcode, mod in arbo.modules.items():
                mlabel = cls._escape_label(mod.label or mcode)
                lines.append(f'        {mcode}["{mlabel}<br/>!{mod.invocation}"]')
            lines.append("    end")

        # 4.bis Services externes
        if arbo.services_externes:
            lines.append("")
            lines.append("    %% 4.bis Services Externes")
            lines.append('    subgraph ServicesExternes["Services Externes"]')
            lines.append("        direction TB")
            for ecode, ext in arbo.services_externes.items():
                ext_id = cls.safe_mermaid_id(ecode)
                elabel = cls._escape_label(ext.label or ext.url or ecode)
                lines.append(f'        {ext_id}[/"{elabel}"/]')
            lines.append("    end")
            for ecode, ext in arbo.services_externes.items():
                ext_id = cls.safe_mermaid_id(ecode)
                for feat in ext.fonctionnalites:
                    for pcode, page in arbo.pages.items():
                        if feat in page.fonctionnalites:
                            lines.append(f'    {pcode} -.->|"{feat}"| {ext_id}')

        # 5. Renvois fonctionnels
        if arbo.renvois:
            lines.append("")
            lines.append("    %% 5. Renvois fonctionnels")
            for renvoi in arbo.renvois:
                src_id = cls.safe_mermaid_id(renvoi.source)
                dst_id = cls.safe_mermaid_id(renvoi.cible)
                lines.append(f'    {src_id} -.->|"{renvoi.fonctionnalite}"| {dst_id}')

        return "\n".join(lines)

    # ==========================================================================
    # 3. Userflows : Parcours linéaire (flowchart LR)
    # ==========================================================================

    @classmethod
    def _format_node(cls, etape: Etape) -> Tuple[str, str]:
        """Return (safe_mermaid_id, pure_mermaid_node_declaration)."""
        nid = etape.noeud if etape.noeud else f"STEP_{etape.numero}"
        nid_clean = cls.safe_mermaid_id(nid)
        rupture_mark = " ⏸" if (etape.rupture and etape.rupture.active) else ""
        ref_text = cls._escape_label(etape.reference)

        if etape.type == "ECR":
            return nid_clean, f'    {nid_clean}(["{nid} ECR {ref_text}{rupture_mark}"])'
        if etape.type == "ACT":
            return nid_clean, f'    {nid_clean}["{nid} ACT {ref_text}{rupture_mark}"]'
        if etape.type == "ATT":
            return nid_clean, f'    {nid_clean}{{{{"{nid} ATT {ref_text}{rupture_mark}"}}}}'
        if etape.type == "EXT":
            return nid_clean, f'    {nid_clean}[/"{nid} EXT {ref_text}{rupture_mark}"/]'
        if etape.type == "CALL":
            return nid_clean, f'    {nid_clean}[["CALL {ref_text}"]]'
        return nid_clean, f'    {nid_clean}["{nid} {ref_text}"]'

    @classmethod
    def _step_node_directive(cls, etape: Etape) -> str:
        nid = etape.noeud if etape.noeud else f"STEP_{etape.numero}"
        nid_clean = cls.safe_mermaid_id(nid)
        parts: List[str] = [f"%%@node {nid_clean}"]

        if etape.type == "ECR":
            parts.extend([f"code={etape.reference}", "type=ECR"])
        elif etape.type == "ACT":
            parts.extend([f"code={nid}", "type=ACT", f"ref={etape.reference}"])
        elif etape.type == "ATT":
            parts.extend([f"code={nid}", "type=ATT"])
        elif etape.type == "EXT":
            ext_code = etape.reference if etape.reference.startswith("EXT") else nid
            parts.extend([f"code={ext_code}", "type=EXT"])
        elif etape.type == "CALL":
            parts.extend([f"code={etape.reference}", "type=CALL", f"ref={etape.reference}"])
        else:
            parts.extend([f"code={nid}", f"type={etape.type}"])

        parts.append(f"order={etape.numero}")

        if etape.non_observable:
            parts.append("obs=none")

        if etape.rupture and etape.rupture.active:
            parts.append("break=yes")
            if etape.rupture.point_reprise:
                parts.append(f"resume={cls.safe_mermaid_id(etape.rupture.point_reprise)}")
            if etape.rupture.niveau:
                parts.append(
                    f"persist={cls._quote_meta(etape.rupture.niveau) if ' ' in etape.rupture.niveau else etape.rupture.niveau}"
                )
            if etape.rupture.delai:
                parts.append(
                    f"delay={cls._quote_meta(etape.rupture.delai) if ' ' in etape.rupture.delai else etape.rupture.delai}"
                )

        return " ".join(parts)

    @classmethod
    def generate_parcours(
        cls,
        parcours: Parcours,
        uc_title: Optional[str] = None,
        project: Optional[str] = None,
    ) -> str:
        """Generate a strictly linear userflow diagram (PF-*.mmd) with %%@ directives."""
        title = parcours.objectif.strip() if parcours.objectif else parcours.pf_id
        roles_str = ",".join(parcours.roles) if parcours.roles else "ALL"

        file_parts = [
            f"%%@file id={parcours.pf_id}",
            f"project={project}" if project else None,
            "kind=userflow",
            f"uc={parcours.uc}",
            f"uc_title={cls._quote_meta(uc_title)}" if uc_title else None,
            f"statut={parcours.statut}",
            f"roles={roles_str}",
            f"diverge={parcours.diverge_de}" if parcours.diverge_de else None,
            f"rejoint={parcours.rejoint}" if parcours.rejoint else None,
            f"atterrissage={parcours.atterrissage}" if parcours.atterrissage else None,
            f"title={cls._quote_meta(title)}",
            'version="1.3"',
        ]
        lines: List[str] = [" ".join(p for p in file_parts if p)]

        # Directives %%@node
        node_ids: List[str] = []
        node_decls: List[str] = []
        for etape in parcours.etapes:
            lines.append(cls._step_node_directive(etape))
            nid_clean, node_decl = cls._format_node(etape)
            node_ids.append(nid_clean)
            node_decls.append(node_decl)

        # Directives %%@edge (one per consecutive pair)
        edge_count = max(0, len(node_ids) - 1)
        for idx in range(edge_count):
            src_id = node_ids[idx]
            dst_id = node_ids[idx + 1]
            if parcours.statut == "variante":
                if idx == 0:
                    edge_kind = "diverge"
                elif idx == edge_count - 1 and parcours.rejoint and len(node_ids) >= 2:
                    edge_kind = "rejoin"
                else:
                    edge_kind = "variant"
            else:
                edge_kind = "nominal"
            lines.append(f"%%@edge {src_id}>{dst_id} kind={edge_kind}")

        lines.extend([
            "flowchart LR",
            "",
        ])
        lines.extend(node_decls)

        if edge_count > 0:
            lines.append("")
            arrow = " -.-> " if parcours.statut == "variante" else " --> "
            for idx in range(edge_count):
                lines.append(f"    {node_ids[idx]}{arrow}{node_ids[idx + 1]}")

        return "\n".join(lines)

    @classmethod
    def generate_parcours_replie(
        cls,
        parcours: Parcours,
        uc_title: Optional[str] = None,
        project: Optional[str] = None,
    ) -> str:
        """Backward-compatible alias delegating to generate_parcours."""
        return cls.generate_parcours(parcours, uc_title=uc_title, project=project)
