"""Unified CLI entry point for Information Architecture tools.

Available commands:
- init: initialize arborescence and starter templates
- validate: verify compliance (C1-C15, R-01-R-72, MMD-01-MMD-04, broken links)
- sync-registry: generate/update registry from tables
- generate-mermaid: render pure %%@-annotated Mermaid diagrams and metadata.json v1.3
- extract-screens: deduce screen sheets
- preview: serve generated deliverables with in-memory Studio or open online Web App
- studio: manage external ai-studio dependency (info, open, update)
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import shutil
import sys
import webbrowser
from pathlib import Path
from typing import List, Optional

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from .markdown_parser import ArborescenceParser, UserflowsParser
from .mermaid_gen import MermaidGenerator
from .screen_sheet_gen import ScreenSheetGenerator
from .studio_sync import (
    DEFAULT_REPO,
    WEBAPP_URL,
    get_cached_studio_path,
    get_studio_status,
    sync_studio,
)
from .sync_registry import RegistrySynchronizer
from .validator import IAValidator


def find_templates_dir() -> Path:
    """Locates the templates directory either within package or parent repo."""
    pkg_tpl = Path(__file__).resolve().parent / "templates"
    if pkg_tpl.exists() and (pkg_tpl / "arborescence").exists():
        return pkg_tpl
    repo_tpl = Path(__file__).resolve().parent.parent / "templates"
    if repo_tpl.exists() and (repo_tpl / "arborescence").exists():
        return repo_tpl
    raise FileNotFoundError("Templates directory not found in package or repository.")


class _StudioMemoryPreviewHandler(http.server.SimpleHTTPRequestHandler):
    """HTTP handler serving generated/ files and the Studio bundle from memory."""

    studio_html_bytes: bytes = b""

    def end_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        super().end_headers()

    def do_GET(self) -> None:
        clean_path = self.path.split("?", 1)[0].split("#", 1)[0]
        if clean_path in ("/", "/index.html", "/preview.html"):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(self.studio_html_bytes)))
            self.end_headers()
            self.wfile.write(self.studio_html_bytes)
            return
        super().do_GET()

    def log_message(self, format: str, *args: object) -> None:
        """Silence noisy default HTTP access logs."""
        return


def _resolve_project_name(root_dir: Path) -> str:
    if root_dir.name == "infoarchi_docs" and root_dir.parent.name:
        return root_dir.parent.name
    return root_dir.name or "default"


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="ia_tools",
        description="Tool suite and validation engine for Information Architecture.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # 0. init
    init_parser = subparsers.add_parser("init", help="Scaffold initial normative templates in a project.")
    init_parser.add_argument("--dir", default=".", help="Target directory (default: .)")
    init_parser.add_argument(
        "--mode",
        choices=["minimal", "full"],
        default="minimal",
        help="Initialization mode (default: minimal)",
    )
    init_parser.add_argument("--force", action="store_true", help="Overwrite existing files")

    # 1. validate
    val_parser = subparsers.add_parser("validate", help="Audit and validate integrity and consistency.")
    val_parser.add_argument("--dir", default=".", help="Root workspace directory (default: .)")
    val_parser.add_argument("--scope", default=None, help="Specific use case scope (e.g. UC-DOSSIER)")
    val_parser.add_argument(
        "--generated-dir",
        default=None,
        help="Generated diagrams directory to audit (MMD-01..MMD-04; defaults to <dir>/generated if present)",
    )
    val_parser.add_argument("--output", default=None, help="Markdown report output file path")

    # 2. sync-registry
    sync_parser = subparsers.add_parser("sync-registry", help="Synchronize registry from arborescence tables.")
    sync_parser.add_argument("--dir", default=".", help="Root directory")
    sync_parser.add_argument("--out", default=None, help="Target registry directory (default: <dir>/registre)")

    # 3. generate-mermaid
    m_parser = subparsers.add_parser("generate-mermaid", help="Render pure %%@ Mermaid diagrams.")
    m_parser.add_argument("--dir", default=".", help="Root directory")
    m_parser.add_argument("--type", choices=["arborescence", "userflows", "all"], default="all")
    m_parser.add_argument("--out", default=None, help="Output directory (default: <dir>/generated)")

    # 4. extract-screens
    scr_parser = subparsers.add_parser("extract-screens", help="Deduce cross-cutting screen sheets.")
    scr_parser.add_argument("--dir", default=".", help="Root directory")
    scr_parser.add_argument(
        "--out",
        default=None,
        help="Output directory (default: <dir>/generated/screen-sheets)",
    )

    # 5. preview
    prev_parser = subparsers.add_parser(
        "preview",
        help="Serve generated deliverables with in-memory Studio or open online Web App.",
    )
    prev_parser.add_argument("--dir", default="generated", help="Generated directory to serve (default: generated)")
    prev_parser.add_argument("--port", type=int, default=8080, help="HTTP server port (default: 8080)")
    prev_parser.add_argument("--no-open", action="store_true", help="Do not open browser automatically")
    prev_parser.add_argument(
        "--online",
        action="store_true",
        help="Open the official online ai-studio Web App instead of starting a local server",
    )

    # 6. studio
    studio_parser = subparsers.add_parser(
        "studio",
        help="Manage external Studio visualizer dependency (ai-studio).",
    )
    studio_sub = studio_parser.add_subparsers(dest="studio_action", help="Studio action")
    studio_update = studio_sub.add_parser(
        "update",
        help="Download standalone Studio bundle into user offline cache",
    )
    studio_update.add_argument("--tag", default=None, help="Release tag (e.g. v1.3.0, default: latest)")
    studio_update.add_argument(
        "--repo",
        default=DEFAULT_REPO,
        help=f"Source repository (default: {DEFAULT_REPO})",
    )
    studio_update.add_argument(
        "--cache-dir",
        default=None,
        help="Override offline cache directory",
    )
    studio_sub.add_parser("info", help="Show studio compatibility info, URLs, and offline cache state")
    studio_open = studio_sub.add_parser("open", help="Open official online ai-studio Web App")
    studio_open.add_argument("--no-open", action="store_true", help="Print URL without opening browser")

    args = parser.parse_args()
    root_dir = Path(getattr(args, "dir", ".")).resolve()

    if args.command == "init":
        templates_dir = find_templates_dir()
        root_dir.mkdir(parents=True, exist_ok=True)
        created_files = []

        tables_src = templates_dir / "arborescence" / "tables"
        if tables_src.exists():
            for tpl in tables_src.glob("*.md"):
                dest_file = root_dir / tpl.name
                if not dest_file.exists() or args.force:
                    shutil.copy2(tpl, dest_file)
                    created_files.append(dest_file)

        reg_src = templates_dir / "userflows" / "registre"
        if reg_src.exists():
            reg_dst = root_dir / "registre"
            reg_dst.mkdir(parents=True, exist_ok=True)
            for tpl in reg_src.glob("*.md"):
                dest_file = reg_dst / tpl.name
                if not dest_file.exists() or args.force:
                    shutil.copy2(tpl, dest_file)
                    created_files.append(dest_file)

        uc_src = templates_dir / "userflows" / "uc" / "UC-template.md"
        if uc_src.exists():
            uc_dst_dir = root_dir / "uc"
            uc_dst_dir.mkdir(parents=True, exist_ok=True)
            uc_dst = uc_dst_dir / "UC-template.md"
            if not uc_dst.exists() or args.force:
                shutil.copy2(uc_src, uc_dst)
                created_files.append(uc_dst)

        if args.mode == "full":
            derived_src = templates_dir / "derived"
            if derived_src.exists():
                derived_dst = root_dir / "templates" / "derived"
                derived_dst.mkdir(parents=True, exist_ok=True)
                for tpl in derived_src.glob("*.md"):
                    dest_file = derived_dst / tpl.name
                    if not dest_file.exists() or args.force:
                        shutil.copy2(tpl, dest_file)
                        created_files.append(dest_file)

            audit_src = templates_dir / "audit"
            if audit_src.exists():
                audit_dst = root_dir / "templates" / "audit"
                audit_dst.mkdir(parents=True, exist_ok=True)
                for tpl in audit_src.glob("*.md"):
                    dest_file = audit_dst / tpl.name
                    if not dest_file.exists() or args.force:
                        shutil.copy2(tpl, dest_file)
                        created_files.append(dest_file)

        print(f"✨ Project successfully initialized in {root_dir} ({len(created_files)} file(s) deployed).")
        return 0

    if args.command == "validate":
        arbo = ArborescenceParser.parse_directory(root_dir)
        if not arbo.pages and (root_dir / "arborescence").exists():
            arbo = ArborescenceParser.parse_directory(root_dir / "arborescence")

        uf = UserflowsParser.parse_directory(root_dir)
        validator = IAValidator(arbo=arbo, userflows=uf)
        violations = validator.validate_all(scope_uc=args.scope)

        gen_dir: Optional[Path] = None
        if args.generated_dir:
            gen_dir = Path(args.generated_dir).resolve()
        elif (root_dir / "generated").exists():
            gen_dir = root_dir / "generated"

        if gen_dir is not None:
            validator.validate_generated_studio_artifacts(gen_dir)

        report = validator.format_report_markdown()
        if args.output:
            Path(args.output).write_text(report, encoding="utf-8")
            print(f"Report written to {args.output}")
        else:
            print(report)

        has_blocking = any(v.severity.value in ("Bloquant", "Blocking") for v in violations)
        return 1 if has_blocking else 0

    if args.command == "sync-registry":
        arbo = ArborescenceParser.parse_directory(root_dir)
        if not arbo.pages and (root_dir / "arborescence").exists():
            arbo = ArborescenceParser.parse_directory(root_dir / "arborescence")
        out_dir = Path(args.out).resolve() if args.out else (root_dir / "registre").resolve()
        sync = RegistrySynchronizer(arbo, out_dir)
        sync.sync_all()
        print(f"✅ Registry successfully synchronized in {out_dir}")
        return 0

    if args.command == "generate-mermaid":
        arbo = ArborescenceParser.parse_directory(root_dir)
        if not arbo.pages and (root_dir / "arborescence").exists():
            arbo = ArborescenceParser.parse_directory(root_dir / "arborescence")
        uf = UserflowsParser.parse_directory(root_dir)
        out_dir = Path(args.out).resolve() if args.out else (root_dir / "generated").resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        project_name = _resolve_project_name(root_dir)
        generated_diagrams: List[str] = []

        if args.type in ("arborescence", "all"):
            gen_mmd = MermaidGenerator.generate_arborescence_generale(arbo, project=project_name)
            (out_dir / "sitemap-overview.mmd").write_text(gen_mmd, encoding="utf-8")
            generated_diagrams.append("sitemap-overview.mmd")

            det_mmd = MermaidGenerator.generate_arborescence_detaillee(arbo, project=project_name)
            (out_dir / "sitemap-detailed.mmd").write_text(det_mmd, encoding="utf-8")
            generated_diagrams.append("sitemap-detailed.mmd")

        if args.type in ("userflows", "all"):
            for cu in uf.cas_usages.values():
                for pf in cu.parcours.values():
                    p_mmd = MermaidGenerator.generate_parcours(
                        pf, uc_title=cu.nom, project=project_name
                    )
                    fname_pf = f"{pf.pf_id}.mmd"
                    (out_dir / fname_pf).write_text(p_mmd, encoding="utf-8")
                    generated_diagrams.append(fname_pf)

        scr_gen = ScreenSheetGenerator(arbo, uf)
        sheets = scr_gen.extract_screen_sheets()
        nodes_registry = MermaidGenerator.build_node_metadata_registry(
            arbo,
            uf,
            sheets,
            project=project_name,
            diagrams=generated_diagrams,
        )
        (out_dir / "metadata.json").write_text(
            json.dumps(nodes_registry, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        print(
            f"✅ {len(generated_diagrams)} diagram(s) and metadata.json generated in {out_dir}"
        )
        print(f"🌐 Open {WEBAPP_URL} and load folder: {out_dir}")
        return 0

    if args.command == "extract-screens":
        arbo = ArborescenceParser.parse_directory(root_dir)
        if not arbo.pages and (root_dir / "arborescence").exists():
            arbo = ArborescenceParser.parse_directory(root_dir / "arborescence")
        uf = UserflowsParser.parse_directory(root_dir)
        out_dir = Path(args.out).resolve() if args.out else (root_dir / "generated" / "screen-sheets").resolve()
        out_dir.mkdir(parents=True, exist_ok=True)

        gen = ScreenSheetGenerator(arbo, uf)
        sheets = gen.extract_screen_sheets()
        for ref, sheet in sheets.items():
            safe_name = (
                ref.replace(":", "_")
                .replace("@", "_")
                .replace("!", "_")
                .replace("#", "_")
            )
            md_content = gen.format_sheet_markdown(sheet)
            (out_dir / f"screen-{safe_name}.md").write_text(md_content, encoding="utf-8")

        print(f"✅ {len(sheets)} screen sheets generated in {out_dir}")
        return 0

    if args.command == "preview":
        target_dir = Path(args.dir).resolve()
        if not target_dir.exists():
            print(f"❌ Error: Directory '{target_dir}' does not exist.")
            return 1

        if args.online:
            print(f"🌐 Official Information Architecture Studio: {WEBAPP_URL}")
            print(f"📂 Load generated folder in Studio: {target_dir}")
            if not args.no_open:
                webbrowser.open(WEBAPP_URL)
            return 0

        cached_bundle = get_cached_studio_path()
        if not cached_bundle.exists():
            print("ℹ️  Offline Studio cache missing; attempting to download standalone bundle...")
            try:
                sync_studio(verbose=True)
            except Exception as exc:
                print(
                    f"❌ Unable to load offline Studio bundle ({exc}).\n"
                    f"   Run 'ia-tools studio update' when online, or use 'ia-tools preview --online'."
                )
                return 1

        studio_bytes = cached_bundle.read_bytes()

        class _BoundMemoryHandler(_StudioMemoryPreviewHandler):
            studio_html_bytes = studio_bytes

        handler = functools.partial(_BoundMemoryHandler, directory=str(target_dir))
        port = args.port

        for p in range(port, port + 20):
            try:
                server = http.server.ThreadingHTTPServer(("127.0.0.1", p), handler)
                url = f"http://127.0.0.1:{p}/"
                print(f"🚀 Information Architecture Studio (in-memory) running at: {url}")
                print(f"📂 Serving deliverables from: {target_dir}")
                print("Press Ctrl+C to stop.")
                if not args.no_open:
                    webbrowser.open(url)
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    print("\n🛑 Server stopped.")
                return 0
            except OSError:
                continue

        print(f"❌ Error: Could not bind to any port in range {port}-{port+20}.")
        return 1

    if args.command == "studio":
        action = getattr(args, "studio_action", None)
        if action == "update":
            cache_dir = Path(args.cache_dir).resolve() if args.cache_dir else None
            try:
                return sync_studio(
                    tag=args.tag,
                    repo=args.repo,
                    verbose=True,
                    cache_dir=cache_dir,
                )
            except Exception as exc:
                print(f"❌ Error updating studio: {exc}")
                return 1
        if action == "info":
            status = get_studio_status()
            print("🎨 Information Architecture Studio (ai-studio)")
            print(f"  • Repository         : https://github.com/{status['repo']}")
            print(f"  • Web App            : {status['webapp_url']}")
            print(f"  • Standalone Bundle  : {status['standalone_url']}")
            print(f"  • Releases           : {status['releases_url']}")
            print(f"  • Target Version     : {status['recommended_version']}")
            print(f"  • Template Version   : {status['template_version']}")
            cache_state = "cached" if status["cached"] else "not cached"
            print(f"  • Offline Cache      : {cache_state} ({status['cache_path']})")
            if status["cached_version"]:
                print(f"  • Cached Version     : {status['cached_version']}")
            return 0
        if action == "open":
            print(f"🌐 Official Information Architecture Studio: {WEBAPP_URL}")
            if not args.no_open:
                webbrowser.open(WEBAPP_URL)
            return 0

        studio_parser.print_help()
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
