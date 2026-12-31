"""Reorganize an archive root so all files live in YYYY-MM/ buckets.

Walks the target root, parses each filename's DJI timestamp, and moves the file
into <root>/YYYY-MM/. Files in already-correct buckets are left alone.
Non-DJI filenames go to <root>/unsorted/. Empty source directories are removed
at the end.

Usage:
    python scripts/reorganize.py --target external         # dry-run
    python scripts/reorganize.py --target external --apply
    python scripts/reorganize.py --target local --apply
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

from common import (
    CAPCUT,
    UNSORTED,
    Config,
    Transfer,
    iter_files,
    load_config,
    print_bucket_counts,
    require_external,
    year_month_bucket,
)

BUCKET_RE = re.compile(rf"\d{{4}}-\d{{2}}|{UNSORTED}|{CAPCUT}")


def plan(cfg: Config, root: Path) -> list[Transfer]:
    transfers: list[Transfer] = []
    for src in iter_files(root, cfg):
        bucket = year_month_bucket(src.name) or UNSORTED
        # CapCut exports keep their project layout.
        if src.relative_to(root).parts[0] not in (CAPCUT, bucket):
            transfers.append(Transfer(src, root / bucket / src.name))
    return transfers


def move_files(transfers: list[Transfer]) -> int:
    """Move each file unless its destination exists; return how many were skipped."""
    collisions = 0
    for t in transfers:
        t.dest.parent.mkdir(parents=True, exist_ok=True)
        if t.dest.exists():
            collisions += 1
            print(f"skip (already at dest): {t.src.name}")
        else:
            shutil.move(str(t.src), str(t.dest))
    return collisions


def remove_empty_dirs(root: Path) -> int:
    """Remove empty top-level folders that aren't buckets; return how many went."""
    removed = 0
    for d in sorted(root.iterdir()):
        if not d.is_dir() or BUCKET_RE.fullmatch(d.name):
            continue
        try:
            d.rmdir()
        except OSError:
            remaining = [p.name for p in d.iterdir()]
            print(f"kept {d.name} ({len(remaining)} file(s) left): {remaining[:5]}")
        else:
            removed += 1
            print(f"removed empty dir: {d.name}")
    return removed


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--target", choices=("local", "external"), required=True)
    ap.add_argument("--apply", action="store_true", help="actually move files")
    args = ap.parse_args()

    cfg = load_config()
    root = cfg.local_archive if args.target == "local" else require_external(cfg)
    if not root.exists():
        sys.exit(f"root does not exist: {root}")

    transfers = plan(cfg, root)
    print(f"{len(transfers)} file(s) to move under {root}")
    print_bucket_counts(transfers, "-> ")
    if not args.apply:
        print("\n(dry run — pass --apply to move)")
        return

    collisions = move_files(transfers)
    removed = remove_empty_dirs(root)
    print(f"\nmoved {len(transfers) - collisions} file(s), removed {removed} empty dir(s)")
    if collisions:
        print(f"{collisions} file(s) already at destination (skipped)")


if __name__ == "__main__":
    main()
