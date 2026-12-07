"""Synchronization and compatibility module for the external ai-studio visualizer."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

# Fix Windows console encoding for UTF-8 emojis
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

DEFAULT_REPO = "Pi0up/ai-studio"
WEBAPP_URL = "https://pi0up.github.io/ai-studio/"
STANDALONE_WEBAPP_URL = "https://pi0up.github.io/ai-studio/standalone.html"
MIN_STANDALONE_BYTES = 50_000

_MODULAR_BUILD_MARKERS = (
    'src="./js/',
    "src='./js/",
    'href="./css/',
    "href='./css/",
    'type="module"',
    "type='module'",
)


def load_studio_compat() -> Dict[str, Any]:
    """Load the studio compatibility manifest bundled with ia_tools."""
    compat_path = Path(__file__).resolve().parent / "studio_compat.json"
    with compat_path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def get_cache_dir(cache_dir: Optional[Path] = None) -> Path:
    """Return the user cache directory for offline ai-studio bundles."""
    if cache_dir is not None:
        return Path(cache_dir)
    env_dir = os.environ.get("IA_STUDIO_CACHE_DIR")
    if env_dir:
        return Path(env_dir)
    return Path.home() / ".cache" / "ia-tools" / "studio"


def get_cached_studio_path(cache_dir: Optional[Path] = None) -> Path:
    """Return the path to the cached standalone ai-studio HTML file."""
    return get_cache_dir(cache_dir) / "studio-standalone.html"


def get_cache_meta_path(cache_dir: Optional[Path] = None) -> Path:
    """Return the path to the cached ai-studio metadata JSON file."""
    return get_cache_dir(cache_dir) / "studio-meta.json"


def get_release_url(repo: str = DEFAULT_REPO, tag: Optional[str] = None) -> str:
    """Build the GitHub release asset URL for the standalone ai-studio bundle."""
    if tag:
        return f"https://github.com/{repo}/releases/download/{tag}/index.html"
    return f"https://github.com/{repo}/releases/latest/download/index.html"


def download_studio_bundle(
    tag: Optional[str] = None, repo: str = DEFAULT_REPO
) -> tuple[str, str]:
    """Download the standalone HTML bundle from GitHub Releases or standalone.html."""
    urls_to_try = [get_release_url(repo, tag)]
    if not tag:
        urls_to_try.append(STANDALONE_WEBAPP_URL)

    last_error: Optional[Exception] = None
    headers = {"User-Agent": "information-architecture-sync/2.0"}

    for url in urls_to_try:
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=15) as resp:
                content = resp.read().decode("utf-8")
                return content, url
        except (urllib.error.URLError, urllib.error.HTTPError, OSError) as exc:
            last_error = exc
            continue

    raise RuntimeError(
        f"Échec du téléchargement du Studio depuis {urls_to_try} : {last_error}"
    )


def validate_studio_content(content: str) -> bool:
    """Validate that content is a self-contained standalone ai-studio bundle."""
    if not content:
        return False
    if len(content.encode("utf-8")) < MIN_STANDALONE_BYTES:
        return False

    lower = content.lower()
    if any(marker in lower for marker in _MODULAR_BUILD_MARKERS):
        return False

    has_studio_marker = (
        "information architecture studio" in lower or "render-target" in lower
    )
    return (
        "<html" in lower
        and has_studio_marker
        and "<style" in lower
        and "<script" in lower
    )


def extract_studio_version(content: str) -> Optional[str]:
    """Extract semantic version from <title> or __APP_VERSION__ in the HTML bundle."""
    if not content:
        return None
    title_match = re.search(
        r"<title[^>]*>.*?\bv(\d+\.\d+\.\d+)\b.*?</title>",
        content,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if title_match:
        return title_match.group(1)
    app_ver_match = re.search(
        r"__APP_VERSION__\s*[:=]\s*[\"']v?(\d+\.\d+\.\d+)[\"']",
        content,
    )
    if app_ver_match:
        return app_ver_match.group(1)
    generic_match = re.search(
        r"Information Architecture Studio[^<\n]*\bv(\d+\.\d+\.\d+)\b",
        content,
        flags=re.IGNORECASE,
    )
    if generic_match:
        return generic_match.group(1)
    return None


def sync_studio(
    tag: Optional[str] = None,
    repo: str = DEFAULT_REPO,
    verbose: bool = True,
    cache_dir: Optional[Path] = None,
) -> int:
    """Download and cache the standalone ai-studio bundle into the user cache."""
    target_dir = get_cache_dir(cache_dir)
    bundle_path = get_cached_studio_path(target_dir)
    meta_path = get_cache_meta_path(target_dir)

    if verbose:
        print(
            f"📥 Téléchargement du Studio standalone depuis {repo} (tag: {tag or 'latest'})...",
            flush=True,
        )

    content, source_url = download_studio_bundle(tag=tag, repo=repo)

    if not validate_studio_content(content):
        raise ValueError(
            f"Le contenu téléchargé depuis {source_url} n'est pas un bundle standalone valide."
        )

    encoded = content.encode("utf-8")
    sha256 = hashlib.sha256(encoded).hexdigest()
    version = extract_studio_version(content) or (tag.lstrip("v") if tag else None)

    target_dir.mkdir(parents=True, exist_ok=True)
    bundle_path.write_text(content, encoding="utf-8")

    meta = {
        "version": version,
        "tag": tag or (f"v{version}" if version else "latest"),
        "repo": repo,
        "source_url": source_url,
        "sha256": sha256,
        "size_bytes": len(encoded),
        "updated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    if verbose:
        print(
            f"✅ Studio standalone mis en cache ({len(encoded)} octets, version: {version or 'inconnue'}, sha256: {sha256[:12]}...)",
            flush=True,
        )
        print(f"  ✓ Bundle : {bundle_path}", flush=True)
        print(f"  ✓ Métadonnées : {meta_path}", flush=True)

    return 0


def get_studio_status(cache_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Return compatibility manifest details combined with local offline cache state."""
    compat = load_studio_compat()
    target_dir = get_cache_dir(cache_dir)
    bundle_path = get_cached_studio_path(target_dir)
    meta_path = get_cache_meta_path(target_dir)

    cached_meta: Optional[Dict[str, Any]] = None
    cached_version: Optional[str] = None
    cached_sha256: Optional[str] = None
    is_cached = bundle_path.exists()

    if meta_path.exists():
        try:
            cached_meta = json.loads(meta_path.read_text(encoding="utf-8"))
            cached_version = cached_meta.get("version")
            cached_sha256 = cached_meta.get("sha256")
        except (OSError, json.JSONDecodeError):
            cached_meta = None

    if is_cached and not cached_sha256:
        try:
            raw_bytes = bundle_path.read_bytes()
            cached_sha256 = hashlib.sha256(raw_bytes).hexdigest()
            if not cached_version:
                cached_version = extract_studio_version(raw_bytes.decode("utf-8", errors="ignore"))
        except OSError:
            pass

    return {
        **compat,
        "cached": is_cached,
        "cache_path": str(bundle_path),
        "cached_version": cached_version,
        "cached_sha256": cached_sha256,
        "cached_meta": cached_meta,
    }
