#!/usr/bin/env python3
"""Synchronize or verify distribution mirrors from canonical root sources.

Canonical sources -> Targets:
- templates/ -> ia_tools/templates/
- skills/    -> .agents/skills/, .claude/skills/, .cursor/skills/, .gemini/skills/, .github/skills/
- plugin.json, README.md, pyproject.toml, skills/, ia_tools/, templates/, specs/
             -> .agents/plugins/information-architecture/
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
from pathlib import Path
from typing import Dict, List, Tuple

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

IGNORED_DIR_NAMES = {"__pycache__", ".pytest_cache"}
IGNORED_SUFFIXES = {".pyc", ".pyo"}

SKILL_MIRROR_DIRS = [
    Path(".agents/skills"),
    Path(".claude/skills"),
    Path(".cursor/skills"),
    Path(".gemini/skills"),
    Path(".github/skills"),
]

PLUGIN_DIR = Path(".agents/plugins/information-architecture")
PLUGIN_ITEMS = [
    "plugin.json",
    "README.md",
    "pyproject.toml",
    "skills",
    "ia_tools",
    "templates",
    "specs",
]


def _should_ignore(path: Path) -> bool:
    if any(part in IGNORED_DIR_NAMES for part in path.parts):
        return True
    return path.suffix in IGNORED_SUFFIXES


def _collect_tree(base: Path) -> Dict[Path, Path]:
    """Return mapping of relative file path -> absolute source file path."""
    files: Dict[Path, Path] = {}
    if not base.exists():
        return files
    if base.is_file():
        if not _should_ignore(base):
            files[Path(base.name)] = base
        return files
    for item in sorted(base.rglob("*")):
        if item.is_file():
            rel = item.relative_to(base)
            if not _should_ignore(rel):
                files[rel] = item
    return files


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sync_directory(src_dir: Path, dst_dir: Path) -> Tuple[int, int]:
    """Sync src_dir into dst_dir cleanly, removing stale files."""
    src_files = _collect_tree(src_dir)
    dst_files = _collect_tree(dst_dir)

    copied = 0
    removed = 0

    for rel in sorted(set(dst_files) - set(src_files)):
        target = dst_dir / rel
        if target.exists():
            target.unlink()
            removed += 1

    # Prune empty directories left in dst_dir
    if dst_dir.exists():
        for dir_path in sorted(
            (p for p in dst_dir.rglob("*") if p.is_dir() and not _should_ignore(p)),
            key=lambda p: len(p.parts),
            reverse=True,
        ):
            if not any(dir_path.iterdir()):
                dir_path.rmdir()

    for rel, src_path in src_files.items():
        dst_path = dst_dir / rel
        if not dst_path.exists() or _sha256(src_path) != _sha256(dst_path):
            dst_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_path, dst_path)
            copied += 1

    return copied, removed


def _check_directory(src_dir: Path, dst_dir: Path, label: str) -> List[str]:
    """Compare src_dir and dst_dir, returning a list of drift descriptions."""
    issues: List[str] = []
    src_files = _collect_tree(src_dir)
    dst_files = _collect_tree(dst_dir)

    for rel in sorted(set(src_files) - set(dst_files)):
        issues.append(f"MISSING in {label}: {rel.as_posix()}")
    for rel in sorted(set(dst_files) - set(src_files)):
        issues.append(f"EXTRA in {label}: {rel.as_posix()}")
    for rel in sorted(set(src_files) & set(dst_files)):
        if _sha256(src_files[rel]) != _sha256(dst_files[rel]):
            issues.append(f"DRIFT in {label}: {rel.as_posix()}")
    return issues


def sync_all(repo_root: Path) -> int:
    """Synchronize all local mirrors from canonical root sources."""
    total_copied = 0
    total_removed = 0

    # 1. templates/ -> ia_tools/templates/ (must run before plugin copy)
    c, r = _sync_directory(repo_root / "templates", repo_root / "ia_tools" / "templates")
    total_copied += c
    total_removed += r

    # 2. skills/ -> multi-agent skill mirrors
    for mirror in SKILL_MIRROR_DIRS:
        c, r = _sync_directory(repo_root / "skills", repo_root / mirror)
        total_copied += c
        total_removed += r

    # 3. Root bundle -> .agents/plugins/information-architecture/
    plugin_root = repo_root / PLUGIN_DIR
    plugin_root.mkdir(parents=True, exist_ok=True)
    for item in PLUGIN_ITEMS:
        src = repo_root / item
        dst = plugin_root / item
        if src.is_dir():
            c, r = _sync_directory(src, dst)
            total_copied += c
            total_removed += r
        elif src.is_file():
            if not dst.exists() or _sha256(src) != _sha256(dst):
                shutil.copy2(src, dst)
                total_copied += 1

    print(
        f"✅ Distribution mirrors synchronized ({total_copied} file(s) updated, {total_removed} stale file(s) removed)."
    )
    return 0


def check_all(repo_root: Path) -> int:
    """Verify all distribution mirrors match canonical root sources."""
    issues: List[str] = []

    issues.extend(
        _check_directory(
            repo_root / "templates",
            repo_root / "ia_tools" / "templates",
            "ia_tools/templates",
        )
    )

    for mirror in SKILL_MIRROR_DIRS:
        issues.extend(
            _check_directory(repo_root / "skills", repo_root / mirror, mirror.as_posix())
        )

    plugin_root = repo_root / PLUGIN_DIR
    for item in PLUGIN_ITEMS:
        src = repo_root / item
        dst = plugin_root / item
        label = f"{PLUGIN_DIR.as_posix()}/{item}"
        if src.is_dir():
            issues.extend(_check_directory(src, dst, label))
        elif src.is_file():
            if not dst.exists():
                issues.append(f"MISSING in {PLUGIN_DIR.as_posix()}: {item}")
            elif _sha256(src) != _sha256(dst):
                issues.append(f"DRIFT in {PLUGIN_DIR.as_posix()}: {item}")

    if issues:
        print(f"❌ Found {len(issues)} distribution mirror drift issue(s):", file=sys.stderr)
        for issue in issues:
            print(f"  - {issue}", file=sys.stderr)
        return 1

    print("✅ All distribution mirrors are synchronized with root sources.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Synchronize or check local skill, template, and plugin mirrors."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify mirrors without modifying files (exit 1 on drift)",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    if args.check:
        return check_all(repo_root)
    return sync_all(repo_root)


if __name__ == "__main__":
    sys.exit(main())
