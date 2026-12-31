"""Pull specific files/buckets from external drive -> local archive.

Usage:
    python scripts/pull.py --bucket 2025-12              # dry run
    python scripts/pull.py --bucket 2025-12 --apply
    python scripts/pull.py --name DJI_20251215123456_0042_D.MP4 --apply
"""

from __future__ import annotations

import argparse
import sys

from common import (
    CAPCUT,
    Config,
    Transfer,
    copy_files,
    iter_files,
    load_config,
    names_under,
    print_total,
    require_mounted_external,
)


def plan(cfg: Config, bucket: str | None, name: str | None) -> list[Transfer]:
    external = require_mounted_external(cfg)
    if not bucket and not name:
        sys.exit("provide --bucket and/or --name")

    # CapCut exports restore to their own root, not the DJI archive.
    capcut = cfg.capcut_exports or cfg.local_archive / CAPCUT
    existing = names_under((cfg.local_archive, capcut), cfg)
    transfers: list[Transfer] = []
    for src in iter_files(external, cfg):
        rel = src.relative_to(external)
        in_bucket = not bucket or str(rel).startswith(f"{bucket}/")
        if src.name in existing or not in_bucket or name not in (None, "", src.name):
            continue
        is_capcut = rel.parts[0] == CAPCUT
        dest = capcut / rel.relative_to(CAPCUT) if is_capcut else cfg.local_archive / rel
        transfers.append(Transfer(src, dest))
    return transfers


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true", help="actually copy files")
    ap.add_argument("--bucket", help="pull all files in this YYYY-MM bucket")
    ap.add_argument("--name", help="pull a specific filename")
    args = ap.parse_args()

    transfers = plan(load_config(), args.bucket, args.name)
    print_total(transfers, "pull")
    copy_files(transfers, "pulled", apply=args.apply)


if __name__ == "__main__":
    main()
