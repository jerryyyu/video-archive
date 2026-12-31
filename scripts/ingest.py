"""Ingest from camera SD card -> local archive (default) or external drive.

Usage:
    python scripts/ingest.py                          # dry-run, target=local
    python scripts/ingest.py --apply                  # camera -> local
    python scripts/ingest.py --apply --target external  # camera -> external (skip computer)
    python scripts/ingest.py --apply --year 2026 --month 4
"""

from __future__ import annotations

import argparse
import sys

import manifest
from common import (
    UNSORTED,
    Config,
    Transfer,
    copy_files,
    iter_files,
    load_config,
    names_under,
    print_bucket_counts,
    print_total,
    require_mounted_external,
    year_month_bucket,
)


def in_period(bucket: str, year: int | None, month: int | None) -> bool:
    """Whether a bucket passes the filters. Unsorted always does, so nothing is lost."""
    if bucket == UNSORTED:
        return True
    return year in (None, int(bucket[:4])) and month in (None, int(bucket[5:]))


def plan(cfg: Config, year: int | None, month: int | None, target: str) -> list[Transfer]:
    camera_root = cfg.camera_mount / "DCIM"
    if not camera_root.exists():
        sys.exit(f"camera DCIM not found at {camera_root} — is the SD card mounted?")

    if target == "local":
        dest_root, skip_roots = cfg.local_archive, cfg.local_scan_roots
    else:
        dest_root = require_mounted_external(cfg)
        skip_roots = (dest_root,)

    # A file counts as "already have it" if it's physically under a skip root,
    # OR the manifest records it as present anywhere (local or external). The
    # manifest is the source of truth, so this skips footage already archived to
    # the external SSD even when that drive isn't mounted. Only net-new files
    # (absent from every tier) are ingested.
    existing = names_under(skip_roots, cfg)
    existing |= {n for n, r in manifest.load().items() if r["local"] or r["external"]}

    transfers: list[Transfer] = []
    for src in iter_files(camera_root, cfg):
        bucket = year_month_bucket(src.name) or UNSORTED
        if src.name not in existing and in_period(bucket, year, month):
            transfers.append(Transfer(src, dest_root / bucket / src.name))
    return transfers


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true", help="actually copy files")
    ap.add_argument("--year", type=int, help="only files from this year")
    ap.add_argument("--month", type=int, help="only files from this month")
    ap.add_argument(
        "--target",
        choices=("local", "external"),
        default="local",
        help="destination tier (default: local)",
    )
    args = ap.parse_args()

    transfers = plan(load_config(), args.year, args.month, args.target)
    print_total(transfers, "ingest")
    print_bucket_counts(transfers, "")
    if not args.apply:
        print()
    copy_files(transfers, "copied", apply=args.apply)


if __name__ == "__main__":
    main()
