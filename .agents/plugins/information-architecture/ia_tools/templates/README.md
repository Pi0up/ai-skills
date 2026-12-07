# Templates Catalog — Information Architecture

This directory provides standardized **Markdown data templates** and **pure `%%@` Mermaid diagram templates** for scoping, modeling, visualizing in [`ai-studio`](https://pi0up.github.io/ai-studio/), and testing information architecture deliverables:
1. **Arborescence (Part 1)** — conforming to [`spec-arborescence.md`](../specs/spec-arborescence.md).
2. **Userflows / Journey Graph (Part 2)** — conforming to [`spec-userflows.md`](../specs/spec-userflows.md).
3. **Derived Deliverables** — Screen sheets, tracking plans, QA/UAT test notebooks.
4. **Audit** — Diagnostic audit report.

---

> [!IMPORTANT]
> **Deliverable Language Rule:**
> While templates and guides are authored in English, **deliverables created from these templates MUST adopt the language of the user's prompt** (e.g. French if prompted in French, English if in English, etc.). Formal codes (`HOME`, `L001`, `FEAT-xxx`, `ND-xxx`, `!`, `#`, `⏸`, `key=VALUE`) remain unlocalized.

---

## 1. Arborescence Reference Tables (`templates/arborescence/tables/`)

Reference tables serve as the single source of truth for application structure:
* [`pages.md`](./arborescence/tables/pages.md): Table `pages` (code, label, parent, order, canonical url, access, features).
* [`variantes.md`](./arborescence/tables/variantes.md): Table `variantes` (ref `@ROLE:VARIANT`, condition_spec, access, distinct_url).
* [`modules.md`](./arborescence/tables/modules.md): Table `modules` (code `M`, invocation `!key`, access, scope).
* [`composants_page.md`](./arborescence/tables/composants_page.md): Table `composants_page` (`page!key` for modals/prompts, `page#key` for internal anchors).
* [`renvois.md`](./arborescence/tables/renvois.md): Table `renvois` (source, feature `FEAT-XXX`, target, type).
* [`roles.md`](./arborescence/tables/roles.md): Table `roles` (unique code, label, with mandatory `ANONYMOUS`).
* [`services_externes.md`](./arborescence/tables/services_externes.md): Table `services_externes` (external third-party services `EXT-xxx`).

---

## 2. Mermaid Diagram Templates — Arborescence (`templates/arborescence/`)

* [`sitemap-overview.mmd`](./arborescence/sitemap-overview.mmd): General level (global tree, public/protected zones, out-of-tree transversal modules).
* [`sitemap-detailed.mmd`](./arborescence/sitemap-detailed.mmd): Detailed level (variants `@ROLE:VARIANT`, attached components `!modal` and `#anchor`, functional cross-references).
* [`sitemap-by-role.mmd`](./arborescence/sitemap-by-role.mmd): Filtered projection for a single role (e.g., `@BUYER`).

---

## 3. Registry & Use Case Templates — Userflows (`templates/userflows/`)

* [`uc/UC-template.md`](./userflows/uc/UC-template.md): Complete use case template with nominal journey, variants (`diverge_de`/`rejoint`), factored segments, and breaks `⏸`.
* [`registre/glossaire.md`](./userflows/registre/glossaire.md): Closed context vocabulary (`key=VALUE`).
* [`registre/noeuds.md`](./userflows/registre/noeuds.md): Event node and observability signal catalog.

---

## 4. Mermaid Diagram Templates — Userflows (`templates/userflows/`)

* [`components-palette.mmd`](./userflows/components-palette.mmd): Full palette and cheat sheet of all nodes, edges, and annotations.
* [`flow-collapsed.mmd`](./userflows/flow-collapsed.mmd): Nominal linear journey with CALL node.
* [`flow-expanded.mmd`](./userflows/flow-expanded.mmd): Linear journey with expanded sub-steps.
* [`flow-variant.mmd`](./userflows/flow-variant.mmd): Linear variant journey with `diverge`/`rejoin`, external event (EXT), and declared break `⏸`.

---

## 5. Derived Deliverables & Audit

* [`derived/screen-sheet-template.md`](./derived/screen-sheet-template.md): Deduced screen sheet template (inputs, outputs, contexts, features, roles, breaks).
* [`derived/tracking-plan-template.md`](./derived/tracking-plan-template.md): Funnel tracking and observability plan template.
* [`derived/qa-uat-test-plan-template.md`](./derived/qa-uat-test-plan-template.md): Step-by-step QA & UAT test notebook template.
* [`audit/audit-report-template.md`](./audit/audit-report-template.md): Normative audit report template.
