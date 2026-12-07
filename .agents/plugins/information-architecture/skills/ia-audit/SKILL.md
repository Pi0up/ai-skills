---
name: ia-audit
description: >-
  Information Architecture integrity, continuous consistency, and repair audit skill.
  Used to audit full projects or scoped use cases, detect broken links
  (following external changes, page or URL renaming), and generate normative audit reports.
---

# Skill: IA Audit & Continuous Repair

This skill audits the entire set of IA deliverables against normative checks and rules:
- **Arborescence Integrity Checks**: C1 to C15 (Section 10 of `spec-arborescence.md`)
- **Userflows Audit Rules**: R-01 to R-72 (Section 8 of `spec-userflows.md`)
- **Generated Mermaid & Studio Compliance Checks**: file metadata directives (`%%@file`), kind classification, and absence of local visualizer copies.

---

> [!IMPORTANT]
> **Deliverable Language Rule:**
> While instructions and rules are written in English, **the audit report and proposed corrective actions MUST be generated in the language of the user's prompt** (e.g., French if prompting in French, English if prompting in English, etc.). Technical rule IDs (`C1`, `R-01`, etc.) and code references remain unchanged.

---

## Broken Link Detection (External Changes)

When a page is renamed, removed, or an external URL is changed:
1. **Arborescence**:
   - Broken parent links in `pages.parent`
   - Orphan variants in `variantes.ref`
   - Orphan components in `composants_page.page`
   - Orphan scoped modules in `modules.portee (PAGE:...)`
   - Broken cross-references in `renvois.source` or `renvois.cible`
2. **Userflows**:
   - `ECR` nodes targeting non-existent screen codes
   - `ACT` nodes triggering features not declared on the target screen
   - Landing screen mismatches following a `CALL`
   - Invalid `diverge_de` or `rejoint` anchors

---

## Generated Diagrams & Studio Compliance Audit

When auditing generated directories (`<ia_root>/generated/`, where `<ia_root>` is determined from the target project or confirmed with the user), systematically verify diagram metadata headers, co-location hygiene, and absence of visualizer copies:

0. **Co-location Check (Sitemap & Userflows)**:
   - Sitemap diagrams (`sitemap-*.mmd`) and Userflow diagrams (`PF-*.mmd`, `UC-*-overview.mmd`) MUST reside in the same `<ia_root>/generated/` folder. They must never be segregated into separate output folders.

1. **Userflows Metadata (`PF-*.mmd`)**:
   - Line 1 must begin with the `%%@file` directive before diagram content.
   - Must contain `kind=userflow` (never `kind=sitemap` or omitted, as Studio parser defaults unannotated files to `kind=sitemap`).
   - Must declare `id=PF-...`, `title="..."`, `uc=UC-...`, and appropriate `statut=nominal|variante|segment`.
   - If variant or branching: must declare `diverge=PF-...@N` (and `rejoint=PF-...@M` if applicable).
   - Identifiers `id` and `uc` must strictly match definitions in `infoarchi_docs/uc/UC-*.md`.

2. **Use Cases & Linear Journeys (`PF-*.mmd`)**:
   - No monolithic `UC-*-overview.mmd` file should be present (UCs are native Studio folders grouped via `uc=UC-...` and `use_cases` in `metadata.json`).
   - Every `PF-*.mmd` must declare line 1 `%%@file` with `kind=userflow` (never `kind=sitemap`), `id=PF-...`, `title="..."`, `uc=UC-...`, and `statut=nominal|variante|segment`.
   - If variant or branching: must declare `diverge=PF-...@N` (and `rejoint=PF-...@M` if applicable).
   - Identifiers `id` and `uc` must strictly match definitions in `infoarchi_docs/uc/UC-*.md`.
   - Edges must be declared one per line (or accompanied by explicit `%%@edge` directives).

3. **Sitemaps Metadata (`sitemap-*.mmd`)**:
   - Line 1 must declare `%%@file` with `kind=sitemap` explicitly (e.g., `%%@file id=sitemap-overview title="..." kind=sitemap`).

4. **Studio Visualizer Cleanliness & Metadata Contract**:
   - The reference visualizer is hosted online at: **https://pi0up.github.io/ai-studio/**
   - **Zero-runtime check (`MMD-03`)**: Verify that NO `preview.html` or `index.html` (nor any local copy of the Studio viewer application) is present in `generated/`. Generated directories must only contain diagrams (`*.mmd`), `metadata.json`, and `screen-sheets/`.
   - **Metadata v1.3 check (`MMD-04`)**: Verify that `metadata.json` is valid JSON following the canonical v1.3 schema (`header.format == "ia-metadata"`, `header.template_version`, `use_cases`, `entities`).

---

## Execution Commands

### 1. Global Audit
```bash
python -m ia_tools.cli validate --dir .
```

### 2. Scoped Audit on a Single Use Case
```bash
python -m ia_tools.cli validate --dir . --scope UC-DOSSIER
```

### 3. Export Markdown Audit Report
```bash
python -m ia_tools.cli validate --dir . --output rapport-audit.md
```

---

## Diagnostic & Remediation Procedure

1. **Resolve Blocking Anomalies (Must)**:
   - C1 / C2: Correct codes not matching grammar.
   - C3 / C4: Restore strict hierarchical tree (single parent per page, absolute ban on multi-parenting) and cascading URLs.
   - R-01: Update screen references in userflow steps to valid codes.
   - R-11: Ensure each objective has exactly one nominal journey.
   - R-12 / C9: If a page is not covered by a journey, integrate it into a relevant use case.
   - R-21: Adjust post-CALL screen to match the callee's guaranteed landing screen.
   - R-30: Insert `⏸` and session memory specifications on `ATT` waits and `EXT` external exchanges.
   - MMD-01: Correct or add missing `%%@file` headers in generated `.mmd` files, ensuring `kind=userflow` on all userflows and `kind=sitemap` on sitemaps, with zero YAML frontmatter or inline styling.
   - MMD-02: Remove any obsolete `UC-*-overview.mmd`, ensure every `PF-*.mmd` declares `kind=userflow`, `uc=UC-...`, and `statut=nominal|variante|segment`, and avoid chained edges without `%%@edge`.
   - MMD-03: Remove any `preview.html` or `index.html` viewer copy accidentally generated or copied into `generated/`.
   - MMD-04: Ensure `metadata.json` is valid JSON matching schema v1.3 (`header`, `diagrams`, `use_cases`, `entities`).
2. **Address Warnings (Should)**:
   - C15 / R-05: Identify unjustified duplicate screens for the same entity; request human arbitration to mutualize with variants or document functional divergence.
   - R-15: Connect or archive orphan segments.
   - C10 / C11: Adjust module scopes and cross-references.
3. **Re-synchronize Registry and Re-validate**:
   ```bash
   python -m ia_tools.cli sync-registry
   python -m ia_tools.cli validate
   ```
