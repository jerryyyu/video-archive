"""Shared helpers: config loading, filename parsing, file discovery, safe copying."""

from __future__ import annotations

import filecmp
import fnmatch
import json
import re
import shutil
import sys
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DJI_NAME_RE = re.compile(r"DJI_(\d{4})(\d{2})\d{2}\d{6}_\d+_[A-Z]\.[A-Za-z0-9]+$")
UNSORTED = "unsorted"  # bucket for names without a DJI timestamp
CAPCUT = "capcut"  # bucket and external folder for CapCut exports


@dataclass(frozen=True)
class Config:
    camera_mount: Path
    local_archive: Path
    local_scan_roots: tuple[Path, ...]
    external_archive: Path | None
    capcut_exports: Path | None
    exclude_extensions: tuple[str, ...]
    exclude_glob: tuple[str, ...]
    exclude_dirs: frozenset[str]


@dataclass(frozen=True)
class Transfer:
    src: Path
    dest: Path


def load_config() -> Config:
    layers = [REPO_ROOT / "config.json", REPO_ROOT / "config.local.json"]
    raw = [json.loads(p.read_text()) for p in layers if p.exists()]
    # Untyped JSON stops here: later files override earlier ones key by key.
    paths: dict[str, Any] = {k: v for layer in raw for k, v in layer.get("paths", {}).items()}
    rules: dict[str, Any] = {k: v for layer in raw for k, v in layer.get("rules", {}).items()}

    mounts = [Path(p).expanduser() for p in paths.get("camera_mounts") or [paths["camera_mount"]]]
    local_archive = Path(paths["local_archive"]).expanduser()
    extras = (Path(p).expanduser() for p in paths.get("local_scan_extras", []))
    return Config(
        # The first mount that's plugged in, else the first configured.
        camera_mount=next((m for m in mounts if (m / "DCIM").exists()), mounts[0]),
        local_archive=local_archive,
        local_scan_roots=(local_archive, *extras),
        external_archive=_optional_path(paths["external_archive"]),
        capcut_exports=_optional_path(paths.get("capcut_exports", "")),
        exclude_extensions=tuple(e.lower() for e in rules["exclude_extensions"]),
        exclude_glob=tuple(rules["exclude_glob"]),
        exclude_dirs=frozenset(rules.get("exclude_dirs", [])),
    )


def _optional_path(text: str) -> Path | None:
    return Path(text.strip()).expanduser() if text.strip() else None


def require_external(cfg: Config, hint: str = "") -> Path:
    if cfg.external_archive is None:
        sys.exit(f"external_archive is not set in config{hint}")
    return cfg.external_archive


def require_mounted_external(cfg: Config) -> Path:
    external = require_external(cfg)
    if not external.exists():
        sys.exit(f"external archive not mounted: {external}")
    return external


def year_month_bucket(name: str) -> str | None:
    """Return "YYYY-MM" parsed from a DJI filename, or None."""
    m = DJI_NAME_RE.search(name)
    return f"{m[1]}-{m[2]}" if m else None


def iter_files(root: Path, cfg: Config) -> Iterator[Path]:
    """Yield every video file under root (none if it's missing), excluding rule matches."""
    if not root.exists():
        return
    for p in root.rglob("*"):
        excluded = (
            p.name.lower().endswith(cfg.exclude_extensions)
            or any(fnmatch.fnmatch(p.name, pat) for pat in cfg.exclude_glob)
            or not cfg.exclude_dirs.isdisjoint(p.relative_to(root).parts[:-1])
        )
        if p.is_file() and not excluded:
            yield p


def names_under(roots: Iterable[Path], cfg: Config) -> set[str]:
    return {p.name for root in roots for p in iter_files(root, cfg)}


def format_gb(size: int) -> str:
    return f"{size / 1_073_741_824:.2f} GB"


def print_total(transfers: list[Transfer], verb: str) -> None:
    size = sum(t.src.stat().st_size for t in transfers)
    print(f"{len(transfers)} file(s) to {verb}, {format_gb(size)} total")


def print_bucket_counts(transfers: list[Transfer], prefix: str) -> None:
    for bucket, n in sorted(Counter(t.dest.parent.name for t in transfers).items()):
        print(f"  {prefix}{bucket}: {n}")


def copy_files(transfers: list[Transfer], done: str, *, apply: bool) -> None:
    """Copy each file, never overwriting one that already exists. Dry run unless apply.

    Exits with an error at the end if another file was in the way of any of them."""
    if not apply:
        print("(dry run — pass --apply to copy)")
        return
    collisions = 0
    for t in transfers:
        if t.dest.exists():
            if not same_contents(t.src, t.dest):
                collisions += 1
                print(f"NOT COPIED, another file is there: {t.src} -> {t.dest}", file=sys.stderr)
            continue
        t.dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(t.src, t.dest)
        print(f"{done} {t.src.name} -> {t.dest.parent.name}/")
    if collisions:
        print(f"{collisions} file(s) NOT copied; rename them and run again", file=sys.stderr)
        sys.exit(1)


def same_contents(a: Path, b: Path) -> bool:
    """False also when they can't be compared."""
    try:
        return filecmp.cmp(a, b, shallow=False)
    except OSError:
        return False
