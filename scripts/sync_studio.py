#!/usr/bin/env python3
"""Synchronize or inspect the external ai-studio offline cache.

- GitHub Releases : https://github.com/Pi0up/ai-studio/releases
- Web App         : https://pi0up.github.io/ai-studio/
- Standalone URL  : https://pi0up.github.io/ai-studio/standalone.html
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Add project root to sys.path
root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from ia_tools.studio_sync import DEFAULT_REPO, get_studio_status, sync_studio

# Fix Windows console encoding for UTF-8 emojis
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Synchroniser ou vérifier la dépendance externe ai-studio (cache hors dépôt)."
    )
    parser.add_argument(
        "--tag",
        default=None,
        help="Tag de la release GitHub (ex: v1.3.0, défaut: latest)",
    )
    parser.add_argument(
        "--repo",
        default=DEFAULT_REPO,
        help=f"Dépôt GitHub source (défaut: {DEFAULT_REPO})",
    )
    parser.add_argument(
        "--cache-dir",
        default=None,
        help="Répertoire de cache cible pour le bundle standalone",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Vérifier le manifeste de compatibilité et l'état du cache sans écriture ni réseau",
    )
    args = parser.parse_args()

    cache_dir = Path(args.cache_dir).resolve() if args.cache_dir else None

    if args.check:
        try:
            status = get_studio_status(cache_dir=cache_dir)
            print("🎨 Contrat de compatibilité ai-studio :")
            print(f"  • Dépôt            : https://github.com/{status['repo']}")
            print(f"  • Web App          : {status['webapp_url']}")
            print(f"  • Version cible    : {status['recommended_version']} (template v{status['template_version']})")
            print(f"  • Cache offline    : {'présent' if status['cached'] else 'absent'} ({status['cache_path']})")
            if status["cached_version"]:
                print(f"  • Version en cache : {status['cached_version']}")
            return 0
        except Exception as exc:
            print(f"❌ Erreur de vérification : {exc}", file=sys.stderr)
            return 1

    try:
        return sync_studio(
            tag=args.tag,
            repo=args.repo,
            verbose=True,
            cache_dir=cache_dir,
        )
    except Exception as exc:
        print(f"❌ Erreur : {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
